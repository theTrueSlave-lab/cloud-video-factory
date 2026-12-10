#!/usr/bin/env python3
"""Render a 1080x1920 karaoke-style video entirely from script.json.

Narration is synthesized with edge-tts (word boundaries become captions),
frames are drawn with Pillow + CairoSVG, and raw RGBA bytes are streamed
straight into ffmpeg's stdin. No intermediate frame files are ever written
to disk, so memory stays flat regardless of video length.
"""

import argparse
import asyncio
import io
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cairosvg
import edge_tts
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT = 1080, 1920
FPS = 30
TAIL_SECONDS = 0.5
GRAPHIC_SIZE = 640
CAPTION_FONT_SIZE = 58

ROOT = Path(__file__).resolve().parent
SCRIPT_PATH = ROOT / "script.json"
OUT_DIR = ROOT / "out"
VOICE_PATH = OUT_DIR / "voice.mp3"
TIMINGS_PATH = OUT_DIR / "timings.json"
VIDEO_PATH = OUT_DIR / "final_video.mp4"

ACCENT = (34, 211, 238, 255)
TITLE_COLOR = (248, 250, 252, 255)
PAST_COLOR = (226, 232, 240, 255)
FUTURE_COLOR = (148, 163, 184, 255)

BOLD_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def load_font(candidates, size):
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def require_tool(name):
    if shutil.which(name) is None:
        sys.exit(f"error: '{name}' not found in PATH (install ffmpeg)")


async def synthesize(text, voice, mp3_path):
    communicate = edge_tts.Communicate(text, voice, boundary="WordBoundary")
    words = []
    with mp3_path.open("wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000
                end = start + chunk["duration"] / 10_000_000
                words.append(
                    {"word": chunk["text"], "start": round(start, 3), "end": round(end, 3)}
                )
    return words


async def synthesize_with_retry(text, voice, mp3_path, attempts=3):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return await synthesize(text, voice, mp3_path)
        except Exception as error:  # network hiccups are common in CI
            last_error = error
            print(f"edge-tts attempt {attempt}/{attempts} failed: {error}", file=sys.stderr)
            await asyncio.sleep(2 * attempt)
    raise RuntimeError(f"edge-tts failed after {attempts} attempts") from last_error


def probe_duration(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def make_background(bg_color, title):
    img = Image.new("RGBA", (WIDTH, HEIGHT), tuple(bg_color) + (255,))
    draw = ImageDraw.Draw(img)

    top = tuple(bg_color)
    bottom = tuple(max(0, int(channel * 0.35)) for channel in bg_color)
    for y in range(HEIGHT):
        ratio = y / (HEIGHT - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        draw.line([(0, y), (WIDTH, y)], fill=color + (255,))

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    cx, cy = WIDTH // 2, int(HEIGHT * 0.32)
    for radius, alpha in ((560, 26), (400, 30), (250, 34)):
        glow_draw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            fill=(56, 130, 246, alpha),
        )
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(140)))

    title_font = load_font(BOLD_FONTS, 74)
    draw.text((WIDTH // 2, 150), title, font=title_font, fill=TITLE_COLOR, anchor="mm")
    bar_w, bar_h = 140, 8
    draw.rounded_rectangle(
        ((WIDTH - bar_w) // 2, 214, (WIDTH + bar_w) // 2, 214 + bar_h),
        radius=bar_h // 2,
        fill=ACCENT,
    )
    return img


def graphic_svg(t):
    size = GRAPHIC_SIZE
    c = size / 2
    ring1, ring2, ring3 = size * 0.36, size * 0.27, size * 0.18
    circ1, circ2, circ3 = 2 * math.pi * ring1, 2 * math.pi * ring2, 2 * math.pi * ring3
    rot1 = (t * 70) % 360
    rot2 = (-t * 110) % 360
    rot3 = (t * 150) % 360
    pulse = 1.0 + 0.12 * math.sin(t * 3.2)
    glow_alpha = 0.5 + 0.3 * math.sin(t * 3.2)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">
  <defs>
    <linearGradient id="accent" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#22d3ee"/>
      <stop offset="100%" stop-color="#a78bfa"/>
    </linearGradient>
  </defs>
  <circle cx="{c}" cy="{c}" r="{ring1}" fill="none" stroke="#1e293b" stroke-width="10"/>
  <circle cx="{c}" cy="{c}" r="{ring1}" fill="none" stroke="url(#accent)" stroke-width="14"
          stroke-linecap="round" stroke-dasharray="{circ1 * 0.22:.2f} {circ1:.2f}"
          transform="rotate({rot1:.2f} {c} {c})"/>
  <circle cx="{c}" cy="{c}" r="{ring2}" fill="none" stroke="#1e293b" stroke-width="8"/>
  <circle cx="{c}" cy="{c}" r="{ring2}" fill="none" stroke="url(#accent)" stroke-width="10"
          stroke-linecap="round" stroke-dasharray="{circ2 * 0.3:.2f} {circ2:.2f}"
          transform="rotate({rot2:.2f} {c} {c})" opacity="0.8"/>
  <circle cx="{c}" cy="{c}" r="{ring3}" fill="none" stroke="url(#accent)" stroke-width="6"
          stroke-linecap="round" stroke-dasharray="{circ3 * 0.5:.2f} {circ3:.2f}"
          transform="rotate({rot3:.2f} {c} {c})" opacity="0.55"/>
  <circle cx="{c}" cy="{c}" r="{20 * pulse:.2f}" fill="url(#accent)"/>
  <circle cx="{c}" cy="{c}" r="{46 * pulse:.2f}" fill="none" stroke="url(#accent)"
          stroke-width="3" opacity="{glow_alpha:.2f}"/>
</svg>"""


def render_graphic(t):
    png = cairosvg.svg2png(
        bytestring=graphic_svg(t).encode("utf-8"),
        output_width=GRAPHIC_SIZE,
        output_height=GRAPHIC_SIZE,
    )
    return Image.open(io.BytesIO(png)).convert("RGBA")


def layout_caption_lines(words, font, max_width):
    lines = []
    current = []
    current_width = 0.0
    space = font.getlength(" ")
    for idx, entry in enumerate(words):
        word = entry["word"]
        advance = font.getlength(word) + space
        if current and current_width + font.getlength(word) > max_width:
            lines.append({"words": current, "width": current_width - space})
            current = []
            current_width = 0.0
        current.append({"idx": idx, "advance": advance})
        current_width += advance
    if current:
        lines.append({"words": current, "width": current_width - space})
    return lines


def draw_captions(frame, t, words, lines, font):
    if not words or not lines:
        return

    active = -1
    for idx, entry in enumerate(words):
        if t >= entry["start"]:
            active = idx
        else:
            break

    line_height = int(CAPTION_FONT_SIZE * 1.5)
    pad_x, pad_y = 48, 34
    block_w = min(int(max(line["width"] for line in lines)) + pad_x * 2, WIDTH - 80)
    block_h = line_height * len(lines) + pad_y * 2
    x0 = (WIDTH - block_w) // 2
    y0 = int(HEIGHT * 0.74) - block_h // 2

    overlay = Image.new("RGBA", (block_w, block_h), (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    overlay_draw.rounded_rectangle(
        (0, 0, block_w - 1, block_h - 1),
        radius=40,
        fill=(8, 12, 22, 168),
        outline=(255, 255, 255, 30),
        width=2,
    )
    frame.alpha_composite(overlay, (x0, y0))

    draw = ImageDraw.Draw(frame)
    y = y0 + pad_y
    for line in lines:
        x = (WIDTH - line["width"]) / 2
        for item in line["words"]:
            entry = words[item["idx"]]
            if item["idx"] == active:
                fill = ACCENT
            elif t >= entry["end"]:
                fill = PAST_COLOR
            else:
                fill = FUTURE_COLOR
            draw.text((x, y), entry["word"], font=font, fill=fill)
            if item["idx"] == active:
                underline_y = y + CAPTION_FONT_SIZE + 8
                draw.rounded_rectangle(
                    (x, underline_y, x + font.getlength(entry["word"]), underline_y + 5),
                    radius=2,
                    fill=ACCENT,
                )
            x += item["advance"]
        y += line_height


def render_frame(t, background, words, lines, caption_font):
    frame = background.copy()
    graphic = render_graphic(t)
    frame.alpha_composite(
        graphic, ((WIDTH - GRAPHIC_SIZE) // 2, int(HEIGHT * 0.32) - GRAPHIC_SIZE // 2)
    )
    draw_captions(frame, t, words, lines, caption_font)
    return frame.tobytes()


def stream_to_ffmpeg(total_frames, background, words, lines, caption_font, smoke_test):
    command = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-i",
        str(VOICE_PATH),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
    ]
    if smoke_test:
        command += ["-t", "1"]
    command.append(str(VIDEO_PATH))

    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for index in range(total_frames):
            process.stdin.write(
                render_frame(index / FPS, background, words, lines, caption_font)
            )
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
    parser = argparse.ArgumentParser(description="Render a vertical karaoke video.")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="render only 1 second (30 frames) for fast local verification",
    )
    args = parser.parse_args()

    require_tool("ffmpeg")
    require_tool("ffprobe")

    script = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    title = script.get("title", "Untitled")
    voice = script["voice"]
    narration = script["narration"]
    bg_color = tuple(script.get("bg_color", [18, 22, 36]))

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"voice: {voice}")
    print("synthesizing narration with edge-tts ...")
    words = asyncio.run(synthesize_with_retry(narration, voice, VOICE_PATH))
    if not words:
        raise RuntimeError("edge-tts returned no word boundaries")

    duration = probe_duration(VOICE_PATH)
    TIMINGS_PATH.write_text(
        json.dumps(
            {"voice": voice, "audio_duration": round(duration, 3), "words": words}, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"audio: {duration:.2f}s, {len(words)} word boundaries -> {TIMINGS_PATH}")

    total_frames = FPS if args.smoke_test else math.ceil((duration + TAIL_SECONDS) * FPS)

    caption_font = load_font(BOLD_FONTS, CAPTION_FONT_SIZE)
    lines = layout_caption_lines(words, caption_font, WIDTH - 200)
    background = make_background(bg_color, title)

    print(f"rendering {total_frames} frames at {WIDTH}x{HEIGHT} @ {FPS}fps ...")
    stream_to_ffmpeg(total_frames, background, words, lines, caption_font, args.smoke_test)

    size_mb = VIDEO_PATH.stat().st_size / (1024 * 1024)
    suffix = " [smoke test]" if args.smoke_test else ""
    print(f"done: {VIDEO_PATH} ({size_mb:.1f} MB, {total_frames} frames){suffix}")


if __name__ == "__main__":
    main()
