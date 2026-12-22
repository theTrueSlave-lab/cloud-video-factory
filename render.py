#!/usr/bin/env python3
"""Multi-scene 1080x1920 cartoon renderer.

Each scene's narration is synthesized with edge-tts, word boundaries are
offset into one global timeline, and raw RGBA frames are streamed straight
into ffmpeg's stdin - no intermediate frame files ever touch the disk.
"""

from __future__ import annotations

import argparse
import asyncio
import bisect
import hashlib
import json
import math
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import rig
import sound

WIDTH, HEIGHT = 1080, 1920
DEFAULT_FPS = 30
DEFAULT_VOICE = "en-US-AndrewNeural"
TAIL_SECONDS = 0.5
CAPTION_FONT_SIZE = 56
CHAR_RENDER_W = 600
CHAR_BOTTOM_Y = int(HEIGHT * 0.72)
PROP_BANNER_Y = 205
MARGIN = 140
WORLD_W, WORLD_H = WIDTH + 2 * MARGIN, HEIGHT + 2 * MARGIN
CAPTION_CENTER_Y = 0.85
CAPTION_SAFE_SHIFT = 110
CAPTION_BOTTOM_MARGIN = 260
CAPTION_WINDOW_WORDS = 8
CAPTION_MAX_LINES = 2
WORDS_PER_SECOND = 2.6

ROOT = Path(__file__).resolve().parent
SCRIPT_PATH = ROOT / "script.json"
OUT_DIR = ROOT / "out"
TIMINGS_PATH = OUT_DIR / "timings.json"
NARRATION_PATH = OUT_DIR / "narration.wav"
SOUND_PATH = OUT_DIR / "soundtrack.wav"
AUDIO_MIX_FILTER = (
    f"[1:a]aformat=sample_rates={sound.RATE}:channel_layouts=mono,volume=0.85[voice];"
    "[voice][2:a]amix=inputs=2:duration=longest:normalize=0[audio]"
)
VIDEO_PATH = OUT_DIR / "final_video.mp4"

ACCENT = (34, 211, 238, 255)
PARTNER_ACCENT = (253, 186, 116, 255)
PAST_COLOR = (226, 232, 240, 255)
FUTURE_COLOR = (148, 163, 184, 255)

BOLD_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


_FONT_CACHE = {}


def load_font(candidates, size):
    key = (tuple(candidates), size)
    if key not in _FONT_CACHE:
        font = None
        for path in candidates:
            if Path(path).exists():
                font = ImageFont.truetype(path, size)
                break
        if font is None:
            try:
                font = ImageFont.load_default(size=size)
            except TypeError:
                font = ImageFont.load_default()
        _FONT_CACHE[key] = font
    return _FONT_CACHE[key]


def require_tool(name):
    if shutil.which(name) is None:
        sys.exit(f"error: '{name}' not found in PATH (install ffmpeg)")


def load_script():
    script = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    if not script.get("scenes"):
        sys.exit("error: script.json needs a non-empty 'scenes' array")
    return script


def scene_voice(scene, voice, cast=None):
    member = (cast or {}).get(scene.get("speaker")) or {}
    return member.get("voice") or scene.get("voice") or voice or DEFAULT_VOICE


def script_fingerprint(script):
    voice, cast = script.get("voice"), script.get("cast")
    scenes = script["scenes"]
    payload = {"voice": voice, "scenes": [(scene["narration"], scene.get("duration")) for scene in scenes]}
    voices = [scene_voice(scene, voice, cast) for scene in scenes]
    if any(resolved != (voice or DEFAULT_VOICE) for resolved in voices):
        payload["scene_voices"] = voices
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


async def synthesize(text, voice, mp3_path):
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, boundary="WordBoundary")
    words = []
    with mp3_path.open("wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000
                end = start + chunk["duration"] / 10_000_000
                words.append({"word": chunk["text"], "start": round(start, 3), "end": round(end, 3)})
    return words


async def synthesize_with_retry(text, voice, mp3_path, attempts=3):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return await synthesize(text, voice, mp3_path)
        except Exception as error:  # network hiccups are common in CI
            last_error = error
            print(f"  edge-tts attempt {attempt}/{attempts} failed: {error}", file=sys.stderr)
            await asyncio.sleep(2 * attempt)
    raise RuntimeError(f"edge-tts failed after {attempts} attempts") from last_error


async def synthesize_all(scenes, voice, cast=None):
    results = []
    for index, scene in enumerate(scenes):
        print(f"  scene {index + 1}/{len(scenes)}: synthesizing narration ...")
        resolved = scene_voice(scene, voice, cast)
        results.append(await synthesize_with_retry(scene["narration"], resolved, OUT_DIR / f"scene_{index:02d}.mp3"))
    return results


def probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def decode_to_wav(mp3_path, wav_path, duration=None, tempo=1.0):
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp3_path)]
    if duration is not None:
        filters = [f"atempo={tempo:.8f}"] if tempo > 1.0 else []
        filters.extend(("apad", f"atrim=duration={duration}"))
        command += ["-af", ",".join(filters)]
    subprocess.run(command + ["-c:a", "pcm_s16le", str(wav_path)], check=True)


def concat_wavs(paths, target):
    params = None
    with wave.open(str(target), "wb") as out:
        for path in paths:
            with wave.open(str(path), "rb") as src:
                current = (src.getnchannels(), src.getsampwidth(), src.getframerate())
                if params is None:
                    params = current
                    out.setnchannels(current[0])
                    out.setsampwidth(current[1])
                    out.setframerate(current[2])
                elif current != params:
                    raise RuntimeError(f"audio params mismatch in {path}: {current} != {params}")
                out.writeframes(src.readframes(src.getnframes()))


def _even_words(tokens, start, duration):
    step = duration / max(1, len(tokens))
    return [
        {"word": token, "start": round(start + i * step, 3), "end": round(start + (i + 1) * step, 3)}
        for i, token in enumerate(tokens)
    ]


def estimate_timeline(script):
    offset = 0.0
    scenes = []
    for index, scene in enumerate(script["scenes"]):
        tokens = scene["narration"].split()
        duration = float(scene.get("duration", max(2.0, len(tokens) / WORDS_PER_SECOND + 0.5)))
        scenes.append({
            "index": index, "id": scene.get("id", f"scene_{index + 1}"),
            "start": round(offset, 3), "end": round(offset + duration, 3),
            "duration": round(duration, 3), "words": _even_words(tokens, offset, min(duration, len(tokens) / WORDS_PER_SECOND)),
        })
        offset += duration
    return {"voice": script.get("voice"), "fps": int(script.get("fps", DEFAULT_FPS)),
            "total_duration": round(offset, 3), "estimated": True, "scenes": scenes}


def load_or_estimate_timeline(script):
    if TIMINGS_PATH.exists():
        try:
            cached = json.loads(TIMINGS_PATH.read_text(encoding="utf-8"))
            if cached.get("fingerprint") == script_fingerprint(script) and len(cached.get("scenes", [])) == len(script["scenes"]):
                return cached
        except (json.JSONDecodeError, OSError):
            pass
    return estimate_timeline(script)


def build_timeline(script):
    voice = script.get("voice") or DEFAULT_VOICE
    scenes = script["scenes"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    words_by_scene = asyncio.run(synthesize_all(scenes, voice, script.get("cast")))
    offset = 0.0
    entries = []
    wav_paths = []
    for index, scene in enumerate(scenes):
        mp3_path = OUT_DIR / f"scene_{index:02d}.mp3"
        wav_path = OUT_DIR / f"scene_{index:02d}.wav"
        decode_to_wav(mp3_path, wav_path)
        wav_paths.append(wav_path)
        original_duration = probe_duration(wav_path)
        duration = float(scene.get("duration", original_duration))
        tempo = max(1.0, original_duration / duration)
        if duration != original_duration:
            decode_to_wav(mp3_path, wav_path, duration, tempo)
        words = []
        for word in words_by_scene[index]:
            start = min(offset + word["start"] / tempo, offset + duration)
            end = min(offset + word["end"] / tempo, offset + duration)
            words.append({"word": word["word"], "start": round(start, 3), "end": round(max(start, end), 3)})
        if not words:
            words = _even_words(scene["narration"].split(), offset, min(duration, original_duration))
        entries.append({"index": index, "id": scene.get("id", f"scene_{index + 1}"),
                        "start": round(offset, 3), "end": round(offset + duration, 3),
                        "duration": round(duration, 3), "words": words})
        offset += duration
    concat_wavs(wav_paths, NARRATION_PATH)
    timeline = {"voice": voice, "fps": int(script.get("fps", DEFAULT_FPS)),
                "total_duration": round(offset, 3), "estimated": False,
                "fingerprint": script_fingerprint(script), "scenes": entries}
    TIMINGS_PATH.write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
    return timeline


def layout_caption_lines(words, font, max_width):
    lines, current, current_width = [], [], 0.0
    space = font.getlength(" ")
    for idx, entry in enumerate(words):
        advance = font.getlength(entry["word"]) + space
        if current and current_width + font.getlength(entry["word"]) > max_width:
            lines.append({"words": current, "width": current_width - space})
            current, current_width = [], 0.0
        current.append({"idx": idx, "advance": advance})
        current_width += advance
    if current:
        lines.append({"words": current, "width": current_width - space})
    return lines


class SceneAssets:
    def __init__(self, scene, scene_timeline, title, layer_scale=1.0, output_scale=1.0, body_mode="half", cast=None):
        self.output_scale = output_scale
        self.scene = scene
        self.timeline = scene_timeline
        self.words = scene_timeline["words"]
        self.starts = [word["start"] for word in self.words]
        self.emotion = scene.get("character_emotion", "neutral")
        if self.emotion not in rig.EMOTIONS:
            self.emotion = "neutral"
        self.listener_emotion = scene.get("listener_emotion", "neutral")
        if self.listener_emotion not in rig.EMOTIONS:
            self.listener_emotion = "neutral"
        self.listener_pose = scene.get("listener_pose", "neutral")
        self.body_mode = "full" if scene.get("body_mode", body_mode) == "full" else "half"
        cast = cast or {}
        speaker = scene.get("speaker")
        self.speaker = speaker if speaker in cast else next(iter(cast), None)
        self.dialogue = len(cast) == 2
        self.split_call = scene.get("split_call") is True and len(cast) == 2
        self.split_cast = cast if self.split_call else None
        self.left_scene = scene.get("left_scene", "living_room")
        self.right_scene = scene.get("right_scene", "scammer_desk")
        self.window_peek = scene.get("window_peek") is True
        self.thought_cast = (cast if scene.get("thought_bubble") is True and cast.keys() == {"hero", "brain"}
                             and not self.split_call else None)
        self.table_prop = (scene.get("table_prop") if self.dialogue and not self.split_call
                           and not self.thought_cast else None)
        self.compact_layout = self.dialogue or self.body_mode == "full" or self.split_call
        self.camera = scene.get("camera", "static")
        if self.camera not in rig.CAMERAS:
            self.camera = "static"
        self.position = scene.get("character_position", "center")
        self.pose = scene.get("pose", "neutral")
        self.action = scene.get("action")
        self.prop = scene.get("prop")
        self.prop_label = scene.get("prop_label")
        self.prop_text = scene.get("prop_text", "")
        self.visual_type = scene.get("visual_type", "card")
        theme = scene.get("bg_theme", "studio_dark")
        self.bg_theme = theme if theme in rig.BG_THEMES else "studio_dark"
        if self.split_call:
            self.bg_theme = "studio_dark"
            self.camera = "static"
        self.layers = [
            (rig.render_svg(svg, WORLD_W * layer_scale, WORLD_H * layer_scale), depth)
            for svg, depth in rig.background_layers(self.bg_theme, WORLD_W, WORLD_H)
        ]
        self.caption_font = load_font(BOLD_FONTS, CAPTION_FONT_SIZE)
        index = scene_timeline.get("index", 0)
        self.header_label = title if index == 0 else (
            scene.get("section_title") or scene.get("prop_label") or title)
        self.header_badge = rig.render_header_badge(self.header_label)
        self.caption_accent = ACCENT
        self.char_width = CHAR_RENDER_W
        view_height = rig.CHAR_VIEW_H
        if self.body_mode == "full":
            view_height = rig.FULL_CHAR_VIEW_H
            stage_top = PROP_BANNER_Y + rig.PROP_BANNER_HEIGHT + 24
            self.char_width = min(self.char_width, (CHAR_BOTTOM_Y - stage_top) * rig.CHAR_VIEW_W // view_height)
        if self.dialogue:
            left, right = cast
            self.actors = [(left, cast[left], WIDTH * 0.25),
                           (right, {"shirt_color": "#fb923c", **(cast[right] or {})}, WIDTH * 0.75)]
            self.char_width = min(self.char_width, WIDTH // 2 - 24)
            if self.speaker == right:
                self.caption_accent = PARTNER_ACCENT
        else:
            center = {"left": 0.30, "center": 0.50, "right": 0.70}.get(self.position, 0.5) * WIDTH
            self.actors = [(self.speaker, cast.get(self.speaker), center)]
        self.char_height = round(self.char_width * view_height / rig.CHAR_VIEW_W)
        self.char_top = CHAR_BOTTOM_Y - self.char_height
        self.char_render_width = self.char_width if layer_scale >= 1.0 else min(320, self.char_width)

    def _active_word_index(self, t):
        index = bisect.bisect_right(self.starts, t) - 1
        return index if 0 <= index < len(self.words) else -1

    def _draw_character(self, frame, t):
        index = self._active_word_index(t)
        mouth = "closed"
        if index >= 0:
            entry = self.words[index]
            mouth = rig.mouth_shape_at(t, entry["word"], entry["start"], entry["end"])
        duration = self.timeline["duration"] or 1.0
        progress = min(1.0, max(0.0, (t - self.timeline["start"]) / duration))
        scene_t = max(0.0, t - self.timeline["start"])
        if self.split_call:
            rig.draw_split_call_scene(frame, self.split_cast, self.speaker, self.emotion,
                                      self.listener_emotion, mouth, t, progress,
                                      left_scene=self.left_scene, right_scene=self.right_scene,
                                      window_peek=self.window_peek, action=self.action,
                                      prop=self.prop)
            return
        if self.thought_cast:
            rig.draw_thought_scene(frame, self.thought_cast, self.speaker, self.emotion, self.listener_emotion,
                                   self.pose, self.listener_pose, mouth, t)
            return
        if self.bg_theme == "bedroom_night":
            rig.draw_bed(frame)
        if self.prop in rig.FLOOR_PROPS:
            center = next((actor_center for name, _, actor_center in self.actors
                           if name == self.speaker), self.actors[0][2])
            ground_y = rig.character_ground_y(self.char_top, self.char_height, self.body_mode)
            rig.draw_scene_prop(frame, self.prop, center, ground_y, char_width=self.char_width)
        for slot, (name, appearance, center) in enumerate(self.actors):
            speaking = name == self.speaker
            phase = t + slot * 0.7
            action = self.action if speaking else None
            prop = self.prop if speaking else None
            char = rig.render_character(self.emotion if speaking else self.listener_emotion,
                                        mouth if speaking else "closed", rig.blink_at(phase),
                                        render_width=self.char_render_width, pose=self.pose if speaking else self.listener_pose,
                                        body_mode=self.body_mode, appearance=appearance,
                                        action=action, action_t=scene_t, action_progress=progress,
                                        prop=prop)
            if char.width != self.char_width:
                char = char.resize((self.char_width, self.char_height), Image.BILINEAR)
            bob = 0 if self.body_mode == "full" else round(rig.idle_motion(phase)["bob_y"])
            offset_x = rig.action_offset(action, progress, scene_t) if action else 0.0
            frame.alpha_composite(char, (int(center - char.width / 2 + offset_x), self.char_top + bob))

    def _draw_header(self, frame):
        frame.alpha_composite(self.header_badge, ((WIDTH - self.header_badge.width) // 2, 96))

    def _draw_prop_card(self, frame, progress):
        if not self.prop_label:
            return
        if self.thought_cast:
            card = rig.render_prop_banner(self.prop_label, self.prop_text, width=810,
                                          visual_type=self.visual_type, progress=progress)
            frame.alpha_composite(card, ((WIDTH - card.width) // 2, PROP_BANNER_Y))
            return
        builder, y = (rig.render_prop_banner, PROP_BANNER_Y) if self.compact_layout else (rig.render_prop_card, 310)
        card = builder(self.prop_label, self.prop_text, visual_type=self.visual_type, progress=progress)
        frame.alpha_composite(card, ((WIDTH - card.width) // 2, y))

    def _caption_window(self, active):
        anchor = max(active, 0)
        size = CAPTION_WINDOW_WORDS
        start = max(0, min(anchor - size // 2, len(self.words) - size))
        while size > 1:
            end = min(len(self.words), start + size)
            lines = layout_caption_lines(self.words[start:end], self.caption_font, WIDTH - 200)
            if len(lines) <= CAPTION_MAX_LINES:
                break
            size -= 1
            start = max(0, min(anchor - size // 2, len(self.words) - size))
        else:
            end = start + 1
            lines = layout_caption_lines(self.words[start:end], self.caption_font, WIDTH - 200)
        for line in lines:
            for item in line["words"]:
                item["idx"] += start
        return lines

    def _draw_captions(self, frame, t):
        if not self.words:
            return
        active = self._active_word_index(t)
        caption_lines = self._caption_window(active)
        line_height = int(CAPTION_FONT_SIZE * 1.5)
        pad_x, pad_y = 48, 34
        block_w = min(int(max(line["width"] for line in caption_lines)) + pad_x * 2, WIDTH - 80)
        block_h = line_height * len(caption_lines) + pad_y * 2
        x0 = (WIDTH - block_w) // 2
        y0 = HEIGHT - CAPTION_BOTTOM_MARGIN - block_h
        overlay = Image.new("RGBA", (block_w, block_h), (0, 0, 0, 0))
        outline = self.caption_accent[:3] + (110,) if self.dialogue else (255, 255, 255, 30)
        ImageDraw.Draw(overlay).rounded_rectangle(
            (0, 0, block_w - 1, block_h - 1), radius=40,
            fill=(8, 12, 22, 168), outline=outline, width=2)
        frame.alpha_composite(overlay, (x0, y0))
        draw = ImageDraw.Draw(frame)
        y = y0 + pad_y
        for line in caption_lines:
            x = (WIDTH - line["width"]) / 2
            for item in line["words"]:
                entry = self.words[item["idx"]]
                if item["idx"] == active:
                    fill = self.caption_accent
                elif t >= entry["end"]:
                    fill = PAST_COLOR
                else:
                    fill = FUTURE_COLOR
                draw.text((x, y), entry["word"], font=self.caption_font, fill=fill)
                if item["idx"] == active:
                    uy = y + CAPTION_FONT_SIZE + 8
                    draw.rounded_rectangle(
                        (x, uy, x + self.caption_font.getlength(entry["word"]), uy + 5),
                        radius=2, fill=self.caption_accent)
                x += item["advance"]
            y += line_height

    def _draw_progress(self, frame, progress):
        draw = ImageDraw.Draw(frame)
        margin, y = 80, CHAR_BOTTOM_Y + 22
        draw.rounded_rectangle((margin, y, WIDTH - margin, y + 6), radius=3, fill=(70, 80, 100, 255))
        filled = margin + (WIDTH - 2 * margin) * max(0.0, min(1.0, progress))
        if filled > margin:
            draw.rounded_rectangle((margin, y, filled, y + 6), radius=3, fill=ACCENT)

    def render_frame(self, t, global_progress):
        duration = self.timeline["duration"] or 1.0
        progress = min(1.0, max(0.0, (t - self.timeline["start"]) / duration))
        frame = compose_background(self.layers, self.camera, progress, self.output_scale)
        self._draw_character(frame, t)
        if self.table_prop:
            rig.draw_table_prop(frame, self.table_prop)
        self._draw_header(frame)
        self._draw_prop_card(frame, progress)
        self._draw_captions(frame, t)
        self._draw_progress(frame, global_progress)
        return frame


def compose_background(layers, camera, progress, output_scale=1.0):
    zoom, pan_x, pan_y = rig.camera_transform(camera, progress)
    out_w, out_h = max(1, int(WIDTH * output_scale)), max(1, int(HEIGHT * output_scale))
    frame = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 255))
    for layer, depth in layers:
        z = 1.0 + (zoom - 1.0) * depth
        half_w, half_h = WIDTH / z / 2, HEIGHT / z / 2
        center_x = WORLD_W / 2 + pan_x * depth
        center_y = WORLD_H / 2 + pan_y * depth
        left = max(0.0, min(center_x - half_w, WORLD_W - 2 * half_w))
        top = max(0.0, min(center_y - half_h, WORLD_H - 2 * half_h))
        sx, sy = layer.width / WORLD_W, layer.height / WORLD_H
        box = (left * sx, top * sy, (left + 2 * half_w) * sx, (top + 2 * half_h) * sy)
        frame.alpha_composite(layer.resize((out_w, out_h), Image.BILINEAR, box=box))
    if output_scale != 1.0:
        frame = frame.resize((WIDTH, HEIGHT), Image.BILINEAR)
    return frame


def run_preview(script, timeline):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    source = "estimated" if timeline.get("estimated") else "cached"
    print(f"preview: {len(script['scenes'])} scenes ({source} timeline, no audio/encoding)")
    title = script.get("title", "Untitled")
    started = time.perf_counter()
    columns, gutter = 3, 12
    tile_w, tile_h = WIDTH // 3, HEIGHT // 3
    rows = math.ceil(len(script["scenes"]) / columns)
    sheet = Image.new("RGB", (columns * tile_w + (columns + 1) * gutter,
                              rows * tile_h + (rows + 1) * gutter), "#101827")
    preview_progress = {"checklist": 0.76, "shield_check": 0.72, "network_flow": 0.68}
    for index, scene in enumerate(script["scenes"]):
        scene_timeline = timeline["scenes"][index]
        assets = SceneAssets(scene, scene_timeline, title, layer_scale=0.25, output_scale=0.4,
                             body_mode=script.get("body_mode", "half"), cast=script.get("cast"))
        progress = preview_progress.get(assets.visual_type, 0.5)
        t = scene_timeline["start"] + scene_timeline["duration"] * progress
        frame = assets.render_frame(t, t / max(0.001, timeline["total_duration"])).convert("RGB")
        path = OUT_DIR / f"preview_scene_{index}.png"
        frame.save(path, compress_level=0)
        row, column = divmod(index, columns)
        sheet.paste(frame.resize((tile_w, tile_h), Image.LANCZOS),
                    (gutter + column * (tile_w + gutter), gutter + row * (tile_h + gutter)))
        print(f"  {path} ({scene_timeline['id']} @ {t:.2f}s)")
        del assets
    sheet_path = OUT_DIR / "preview_sheet.jpg"
    sheet.save(sheet_path, quality=92)
    print(f"  {sheet_path}")
    print(f"preview rendered in {time.perf_counter() - started:.2f}s")


def stream_to_ffmpeg(total_frames, script, timeline, fps, smoke_test):
    command = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgba",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps), "-i", "pipe:0",
        "-i", str(NARRATION_PATH), "-i", str(SOUND_PATH),
        "-filter_complex", AUDIO_MIX_FILTER, "-map", "0:v:0", "-map", "[audio]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
    ]
    if smoke_test:
        command += ["-t", "1"]
    command.append(str(VIDEO_PATH))
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    title = script.get("title", "Untitled")
    total_video = total_frames / fps
    scene_index, assets = -1, None
    try:
        for index in range(total_frames):
            t = index / fps
            while scene_index + 1 < len(timeline["scenes"]) and t >= timeline["scenes"][scene_index + 1]["start"]:
                scene_index += 1
                assets = SceneAssets(script["scenes"][scene_index], timeline["scenes"][scene_index], title,
                                     body_mode=script.get("body_mode", "half"), cast=script.get("cast"))
            process.stdin.write(assets.render_frame(t, t / total_video).tobytes())
            if (index + 1) % 30 == 0 or index + 1 == total_frames:
                print(f"  frame {index + 1}/{total_frames}", file=sys.stderr)
    except BrokenPipeError:
        pass
    finally:
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
    stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
    returncode = process.wait()
    if returncode != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {returncode}:\n{stderr}")


def main():
    parser = argparse.ArgumentParser(description="Render a multi-scene vertical cartoon video.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--preview", action="store_true", help="render one PNG per scene and a contact sheet")
    group.add_argument("--smoke-test", action="store_true", help="render only the first second (30 frames)")
    args = parser.parse_args()

    script = load_script()
    fps = int(script.get("fps", DEFAULT_FPS))

    if args.preview:
        run_preview(script, load_or_estimate_timeline(script))
        return

    require_tool("ffmpeg")
    require_tool("ffprobe")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    voices = dict.fromkeys(scene_voice(scene, script.get("voice"), script.get("cast")) for scene in script["scenes"])
    print(f"voice: {', '.join(voices)} | scenes: {len(script['scenes'])} | fps: {fps}")
    timeline = build_timeline(script)
    print(f"audio: {timeline['total_duration']:.2f}s across {len(timeline['scenes'])} scenes -> {NARRATION_PATH}")
    total_frames = fps if args.smoke_test else math.ceil((timeline["total_duration"] + TAIL_SECONDS) * fps)
    sound.render_soundtrack(SOUND_PATH, total_frames / fps,
                            boundaries=(scene["start"] for scene in timeline["scenes"][1:]),
                            words=(word for scene in timeline["scenes"] for word in scene["words"]))
    print(f"rendering {total_frames} frames at {WIDTH}x{HEIGHT} @ {fps}fps ...")
    stream_to_ffmpeg(total_frames, script, timeline, fps, args.smoke_test)
    size_mb = VIDEO_PATH.stat().st_size / (1024 * 1024)
    suffix = " [smoke test]" if args.smoke_test else ""
    print(f"done: {VIDEO_PATH} ({size_mb:.1f} MB, {total_frames} frames){suffix}")


if __name__ == "__main__":
    main()
