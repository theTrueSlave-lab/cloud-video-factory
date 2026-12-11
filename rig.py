"""Procedural 2D SVG scene engine: background layers and camera motion."""

from __future__ import annotations

import io
import math
import re
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageFont

BG_THEMES = ("studio_dark", "classroom", "cyber_grid", "outdoor_sky")
CAMERAS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "static")
EMOTIONS = ("neutral", "happy", "shocked", "serious")
MOUTH_SHAPES = ("closed", "small", "open", "wide")

CHAR_VIEW_W, CHAR_VIEW_H = 560, 760
BLINK_INTERVAL, BLINK_DURATION = 3.2, 0.12


def render_svg(svg, width=None, height=None):
    kwargs = {}
    if width and height:
        kwargs = {"output_width": int(width), "output_height": int(height)}
    png = cairosvg.svg2png(bytestring=svg.encode("utf-8"), **kwargs)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def _svg(w, h, body):
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
    return head + body + "</svg>"


def _layers(w, h, far, mid, near):
    return [(_svg(w, h, far), 0.35), (_svg(w, h, mid), 0.75), (_svg(w, h, near), 1.2)]


def _grid_floor(w, h, horizon, color, opacity=0.3):
    parts = [f'<line x1="{w / 2:.0f}" y1="{horizon:.0f}" x2="{x}" y2="{h}" stroke="{color}" stroke-width="2" opacity="{opacity}"/>' for x in range(-400, w + 401, 110)]
    for i in range(1, 10):
        y = horizon + (h - horizon) * (i / 10) ** 1.8
        parts.append(f'<line x1="0" y1="{y:.0f}" x2="{w}" y2="{y:.0f}" stroke="{color}" stroke-width="2" opacity="{opacity * (0.4 + i / 12):.2f}"/>')
    return "".join(parts)


def _studio_dark(w, h):
    far = f'''<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0b1022"/><stop offset="100%" stop-color="#182238"/></linearGradient><radialGradient id="glow" cx="50%" cy="30%" r="60%"><stop offset="0%" stop-color="#2b4a7a" stop-opacity="0.9"/><stop offset="100%" stop-color="#0b1022" stop-opacity="0"/></radialGradient><pattern id="dots" width="90" height="90" patternUnits="userSpaceOnUse"><circle cx="10" cy="10" r="2" fill="#fff" opacity="0.08"/></pattern></defs><rect width="{w}" height="{h}" fill="url(#bg)"/><rect width="{w}" height="{h}" fill="url(#glow)"/><rect width="{w}" height="{h}" fill="url(#dots)"/>'''
    bars = "".join(f'<rect x="{x}" y="{h * 0.06:.0f}" width="24" height="{h * 0.58:.0f}" rx="12" fill="#60a5fa" opacity="{0.05 + 0.04 * (i % 3)}"/>' for i, x in enumerate(range(90, w, 190)))
    mid = f'''{bars}<circle cx="{w // 2}" cy="{h * 0.30:.0f}" r="{w * 0.20:.0f}" fill="none" stroke="#3b82f6" stroke-width="3" opacity="0.35"/><circle cx="{w // 2}" cy="{h * 0.30:.0f}" r="{w * 0.14:.0f}" fill="none" stroke="#22d3ee" stroke-width="2" opacity="0.25"/><rect x="0" y="{h * 0.64:.0f}" width="{w}" height="3" fill="#3b82f6" opacity="0.25"/>'''
    near = f'''<defs><linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0a0f1d" stop-opacity="0"/><stop offset="100%" stop-color="#04060c" stop-opacity="0.95"/></linearGradient></defs><rect x="0" y="{h * 0.64:.0f}" width="{w}" height="{h * 0.36:.0f}" fill="url(#floor)"/>{_grid_floor(w, h, h * 0.66, "#38bdf8", 0.13)}<rect x="-40" y="0" width="120" height="{h}" fill="#05070d" opacity="0.55"/><rect x="{w - 80}" y="0" width="120" height="{h}" fill="#05070d" opacity="0.55"/>'''
    return _layers(w, h, far, mid, near)


def _classroom(w, h):
    bx, by, bw, bh = w * 0.16, h * 0.10, w * 0.68, h * 0.32
    chalk = "".join(f'<path d="M {bx + 50:.0f} {by + 70 + i * 46:.0f} q 60 -18 120 0 t 120 0 t 120 0" fill="none" stroke="#e7f5e9" stroke-width="4" opacity="{0.35 - i * 0.05:.2f}" stroke-linecap="round"/>' for i in range(5))
    far = f'''<defs><linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#f6ecd9"/><stop offset="100%" stop-color="#e7d7bd"/></linearGradient></defs><rect width="{w}" height="{h}" fill="url(#wall)"/><rect x="{bx - 16:.0f}" y="{by - 16:.0f}" width="{bw + 32:.0f}" height="{bh + 32:.0f}" rx="18" fill="#8b5e34"/><rect x="{bx:.0f}" y="{by:.0f}" width="{bw:.0f}" height="{bh:.0f}" rx="8" fill="#21443a"/>{chalk}<circle cx="{bx + bw - 70:.0f}" cy="{by + bh - 64:.0f}" r="28" fill="none" stroke="#f8fafc" stroke-width="4" opacity="0.55"/><rect x="{w * 0.10:.0f}" y="{h * 0.50:.0f}" width="{w * 0.13:.0f}" height="{h * 0.10:.0f}" rx="6" fill="#fef3c7" stroke="#d6b98c" stroke-width="4"/>'''
    books = "".join(f'<rect x="{70 + (i % 5) * 34}" y="{h * 0.42 - (i % 4) * 30:.0f}" width="24" height="{40 + (i % 4) * 30}" rx="3" fill="{["#ef4444", "#f59e0b", "#22c55e", "#3b82f6", "#a855f7"][i % 5]}"/>' for i in range(15))
    mid = f'''<rect x="40" y="{h * 0.44:.0f}" width="{w * 0.18:.0f}" height="18" fill="#a16207"/>{books}<rect x="{w * 0.40:.0f}" y="{h * 0.52:.0f}" width="{w * 0.22:.0f}" height="{h * 0.12:.0f}" rx="8" fill="#d6b98c" stroke="#92400e" stroke-width="4"/><rect x="{w * 0.44:.0f}" y="{h * 0.60:.0f}" width="12" height="{h * 0.14:.0f}" fill="#92400e"/><rect x="{w * 0.72:.0f}" y="{h * 0.52:.0f}" width="{w * 0.20:.0f}" height="{h * 0.12:.0f}" rx="8" fill="#d6b98c" stroke="#92400e" stroke-width="4"/>'''
    near = f'''<defs><linearGradient id="desk" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#b97a3a"/><stop offset="100%" stop-color="#7c4a21"/></linearGradient></defs><rect x="-20" y="{h * 0.80:.0f}" width="{w + 40}" height="{h * 0.2:.0f}" fill="url(#desk)"/><rect x="{w * 0.18:.0f}" y="{h * 0.72:.0f}" width="{w * 0.26:.0f}" height="{h * 0.09:.0f}" rx="6" fill="#fffdf5" transform="rotate(-4 {w * 0.31:.0f} {h * 0.76:.0f})"/><rect x="{w * 0.55:.0f}" y="{h * 0.74:.0f}" width="{w * 0.22:.0f}" height="18" rx="9" fill="#fbbf24" transform="rotate(6 {w * 0.66:.0f} {h * 0.75:.0f})"/><circle cx="{w * 0.84:.0f}" cy="{h * 0.72:.0f}" r="26" fill="#ef4444"/>'''
    return _layers(w, h, far, mid, near)


def _cyber_grid(w, h):
    stars = "".join(f'<circle cx="{(i * 137) % w}" cy="{(i * 89) % int(h * 0.55)}" r="{1.5 + i % 3}" fill="#e0f2fe" opacity="{0.25 + 0.15 * (i % 4):.2f}"/>' for i in range(60))
    far = f'''<defs><linearGradient id="cbg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#07001a"/><stop offset="60%" stop-color="#1c0a3d"/><stop offset="100%" stop-color="#35105e"/></linearGradient><linearGradient id="sun" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#ffd166"/><stop offset="100%" stop-color="#ff5d8f"/></linearGradient></defs><rect width="{w}" height="{h}" fill="url(#cbg)"/>{stars}<circle cx="{w * 0.20:.0f}" cy="{h * 0.13:.0f}" r="{w * 0.08:.0f}" fill="url(#sun)" opacity="0.85"/>'''
    towers = "".join(f'<rect x="{x}" y="{h * 0.60 - 60 - (i % 4) * 40:.0f}" width="{60 + (i % 3) * 24}" height="{60 + (i % 4) * 40}" fill="#12032b" stroke="#7c3aed" stroke-width="1.5"/>' for i, x in enumerate(range(-30, w, 96)))
    mid = f'''{towers}<rect x="0" y="{h * 0.60:.0f}" width="{w}" height="4" fill="#22d3ee" opacity="0.5"/><rect x="0" y="{h * 0.60 + 4:.0f}" width="{w}" height="{h * 0.06:.0f}" fill="#22d3ee" opacity="0.08"/>'''
    near = f'''{_grid_floor(w, h, h * 0.62, "#22d3ee", 0.25)}<rect x="0" y="0" width="14" height="{h}" fill="#22d3ee" opacity="0.35"/><rect x="{w - 14}" y="0" width="14" height="{h}" fill="#a855f7" opacity="0.35"/>'''
    return _layers(w, h, far, mid, near)


def _outdoor_sky(w, h):
    clouds = "".join(f'<g opacity="0.9" transform="translate({x:.0f} {y:.0f})"><ellipse rx="70" ry="30" fill="#fff"/><ellipse cx="55" cy="8" rx="55" ry="24" fill="#fff"/><ellipse cx="-55" cy="10" rx="45" ry="20" fill="#fff"/></g>' for x, y in ((w * 0.2, h * 0.12), (w * 0.7, h * 0.18), (w * 0.45, h * 0.07)))
    far = f'''<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#38bdf8"/><stop offset="70%" stop-color="#bae6fd"/><stop offset="100%" stop-color="#e0f2fe"/></linearGradient></defs><rect width="{w}" height="{h}" fill="url(#sky)"/><circle cx="{w * 0.29:.0f}" cy="{h * 0.165:.0f}" r="{w * 0.07:.0f}" fill="#fff7cc"/><circle cx="{w * 0.29:.0f}" cy="{h * 0.165:.0f}" r="{w * 0.11:.0f}" fill="#fff7cc" opacity="0.25"/>{clouds}'''
    trees = "".join(f'<g transform="translate({x:.0f} {y:.0f})"><rect x="-8" y="0" width="16" height="60" rx="6" fill="#7c4a21"/><circle cy="-14" r="38" fill="#15803d"/><circle cx="-26" cy="6" r="26" fill="#166534"/><circle cx="26" cy="4" r="24" fill="#166534"/></g>' for x, y in ((w * 0.12, h * 0.60), (w * 0.86, h * 0.58), (w * 0.30, h * 0.56)))
    mid = f'''<ellipse cx="{w * 0.18:.0f}" cy="{h * 0.62:.0f}" rx="{w * 0.55:.0f}" ry="{h * 0.11:.0f}" fill="#4ade80"/><ellipse cx="{w * 0.82:.0f}" cy="{h * 0.64:.0f}" rx="{w * 0.60:.0f}" ry="{h * 0.12:.0f}" fill="#22c55e"/><ellipse cx="{w * 0.5:.0f}" cy="{h * 0.68:.0f}" rx="{w * 0.75:.0f}" ry="{h * 0.10:.0f}" fill="#16a34a"/>{trees}'''
    flowers = "".join(f'<circle cx="{(i * 211) % w}" cy="{h * 0.86 + (i % 5) * 18:.0f}" r="6" fill="{"#f472b6" if i % 2 else "#fbbf24"}"/>' for i in range(24))
    near = f'''<defs><linearGradient id="grass" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#22c55e"/><stop offset="100%" stop-color="#14532d"/></linearGradient></defs><rect x="0" y="{h * 0.80:.0f}" width="{w}" height="{h * 0.20:.0f}" fill="url(#grass)"/><rect x="0" y="{h * 0.78:.0f}" width="{w}" height="10" fill="#15803d"/>{flowers}'''
    return _layers(w, h, far, mid, near)


_THEME_BUILDERS = {
    "studio_dark": _studio_dark,
    "classroom": _classroom,
    "cyber_grid": _cyber_grid,
    "outdoor_sky": _outdoor_sky,
}


def background_layers(theme, width, height):
    return _THEME_BUILDERS.get(theme, _studio_dark)(width, height)


def camera_transform(mode, progress):
    p = min(1.0, max(0.0, progress))
    if mode == "zoom_in":
        return 1.0 + 0.12 * p, 0.0, 0.0
    if mode == "zoom_out":
        return 1.12 - 0.12 * p, 0.0, 0.0
    if mode == "pan_left":
        return 1.05, 50.0 - 100.0 * p, 0.0
    if mode == "pan_right":
        return 1.05, -50.0 + 100.0 * p, 0.0
    return 1.0 + 0.01 * math.sin(p * math.pi), 10.0 * math.sin(p * math.pi), 0.0


SKIN, SKIN_SHADE = "#f4c9a3", "#e2ab84"
HAIR, HAIR_LIGHT = "#2b2438", "#3d3550"
INK, MOUTH_DARK, TONGUE, BLUSH = "#241c2e", "#4a1d2b", "#e8798a", "#f0a3a3"
VOWEL_TO_MOUTH = {"a": "wide", "o": "open", "e": "small", "i": "small", "u": "open", "y": "small"}


def idle_motion(t):
    """Subtle sinusoidal breathing / head bob."""
    return {
        "bob_y": 6.0 * math.sin(t * 2 * math.pi / 2.8),
        "tilt": 1.6 * math.sin(t * 2 * math.pi / 4.4),
        "breath": 0.5 + 0.5 * math.sin(t * 2 * math.pi / 3.4),
    }


def blink_at(t):
    """A ~120 ms blink every 3.2 seconds."""
    return (t % BLINK_INTERVAL) < BLINK_DURATION


def _vowel_groups(word):
    return re.findall(r"[aeiouy]+", word.lower())


def mouth_shape_at(t, word, start, end):
    """Pick one of the 4 mouth shapes from word timing + vowel cadence."""
    if not word or end <= start or t < start or t > end:
        return "closed"
    groups = _vowel_groups(word)
    syllables = max(1, len(groups))
    phase = min(0.9999, max(0.0, (t - start) / (end - start)))
    slot = int(phase * syllables)
    vowel = groups[slot % len(groups)][0] if groups else "a"
    if phase * syllables - slot > 0.82:
        return "small"
    return VOWEL_TO_MOUTH.get(vowel, "open")


def _eye(emotion, blink, cx, cy):
    if blink:
        return f'<path d="M {cx - 28} {cy} Q {cx} {cy + 15} {cx + 28} {cy}" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
    rx, ry, pupil = {
        "shocked": (32, 34, 8),
        "happy": (27, 20, 12),
        "serious": (27, 14, 9),
    }.get(emotion, (27, 23, 11))
    py = cy + (4 if emotion == "serious" else 1)
    parts = [f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#ffffff"/>',
             f'<circle cx="{cx}" cy="{py}" r="{pupil}" fill="{INK}"/>',
             f'<circle cx="{cx + pupil * 0.35:.1f}" cy="{py - pupil * 0.35:.1f}" r="{max(2.0, pupil * 0.3):.1f}" fill="#ffffff" opacity="0.9"/>']
    if emotion == "serious":
        parts.append(f'<path d="M {cx - rx} {cy - 6} L {cx + rx} {cy - 6}" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>')
    return "".join(parts)


def _brow(emotion, cx, cy, side):
    angle = {"neutral": 0.0, "happy": -6.0 * side, "shocked": 0.0, "serious": -15.0 * side}[emotion]
    dy = {"neutral": 0, "happy": -6, "shocked": -16, "serious": 4}[emotion]
    return (f'<g transform="rotate({angle} {cx} {cy})">'
            f'<rect x="{cx - 32}" y="{cy + dy}" width="64" height="10" rx="5" fill="{INK}"/></g>')


def _mouth(shape, emotion):
    cx, cy = 280, 338
    if shape == "closed":
        if emotion == "happy":
            return f'<path d="M {cx - 34} {cy - 4} Q {cx} {cy + 24} {cx + 34} {cy - 4}" fill="none" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>'
        if emotion == "serious":
            return f'<path d="M {cx - 26} {cy + 2} L {cx + 26} {cy + 2}" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
        if emotion == "shocked":
            return f'<ellipse cx="{cx}" cy="{cy}" rx="12" ry="15" fill="{MOUTH_DARK}" stroke="{INK}" stroke-width="4"/>'
        return f'<path d="M {cx - 22} {cy - 2} Q {cx} {cy + 12} {cx + 22} {cy - 2}" fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>'
    if shape == "small":
        return f'<ellipse cx="{cx}" cy="{cy + 2}" rx="15" ry="10" fill="{MOUTH_DARK}" stroke="{INK}" stroke-width="4"/>'
    if shape == "open":
        return (f'<ellipse cx="{cx}" cy="{cy + 4}" rx="24" ry="19" fill="{MOUTH_DARK}" stroke="{INK}" stroke-width="4"/>'
                f'<ellipse cx="{cx}" cy="{cy + 13}" rx="14" ry="7" fill="{TONGUE}"/>')
    return (f'<ellipse cx="{cx}" cy="{cy + 6}" rx="33" ry="26" fill="{MOUTH_DARK}" stroke="{INK}" stroke-width="4"/>'
            f'<path d="M {cx - 30} {cy - 12} Q {cx} {cy - 4} {cx + 30} {cy - 12} L {cx + 30} {cy - 16} L {cx - 30} {cy - 16} Z" fill="#ffffff"/>'
            f'<ellipse cx="{cx}" cy="{cy + 20}" rx="18" ry="9" fill="{TONGUE}"/>')


def character_svg(emotion="neutral", mouth="closed", blink=False, t=0.0):
    motion = idle_motion(t)
    bob, tilt = motion["bob_y"], motion["tilt"]
    cheeks = ""
    if emotion == "happy":
        cheeks = (f'<ellipse cx="192" cy="304" rx="26" ry="15" fill="{BLUSH}" opacity="0.55"/>'
                  f'<ellipse cx="368" cy="304" rx="26" ry="15" fill="{BLUSH}" opacity="0.55"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{CHAR_VIEW_W}" height="{CHAR_VIEW_H}" viewBox="0 0 {CHAR_VIEW_W} {CHAR_VIEW_H}">
  <defs>
    <linearGradient id="shirt" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#22d3ee"/><stop offset="100%" stop-color="#0e7490"/></linearGradient>
    <linearGradient id="skin" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{SKIN}"/><stop offset="100%" stop-color="{SKIN_SHADE}"/></linearGradient>
  </defs>
  <ellipse cx="280" cy="726" rx="190" ry="26" fill="#000000" opacity="0.28"/>
  <path d="M 148 742 L 148 566 Q 148 440 280 428 Q 412 440 412 566 L 412 742 Z" fill="url(#shirt)"/>
  <path d="M 220 432 L 280 500 L 340 432 Q 310 424 280 424 Q 250 424 220 432 Z" fill="#e0f7fa" opacity="0.9"/>
  <rect x="112" y="520" width="52" height="190" rx="26" fill="url(#shirt)"/>
  <rect x="396" y="520" width="52" height="190" rx="26" fill="url(#shirt)"/>
  <circle cx="138" cy="722" r="28" fill="url(#skin)"/>
  <circle cx="422" cy="722" r="28" fill="url(#skin)"/>
  <rect x="252" y="352" width="56" height="86" rx="22" fill="{SKIN_SHADE}"/>
  <g transform="translate(0 {bob:.2f}) rotate({tilt:.2f} 280 250)">
    <ellipse cx="152" cy="262" rx="24" ry="32" fill="url(#skin)"/>
    <ellipse cx="408" cy="262" rx="24" ry="32" fill="url(#skin)"/>
    <ellipse cx="280" cy="250" rx="126" ry="136" fill="url(#skin)"/>
    <path d="M 152 250 Q 148 96 280 96 Q 412 96 408 250 Q 398 168 350 150 Q 316 186 272 150 Q 214 158 152 250 Z" fill="{HAIR}"/>
    <path d="M 168 208 Q 200 142 280 134 Q 356 142 392 206 Q 360 168 280 162 Q 206 166 168 208 Z" fill="{HAIR_LIGHT}" opacity="0.7"/>
    {_brow(emotion, 232, 196, -1)}
    {_brow(emotion, 328, 196, 1)}
    {_eye(emotion, blink, 232, 252)}
    {_eye(emotion, blink, 328, 252)}
    <path d="M 280 276 Q 290 300 276 306" fill="none" stroke="{SKIN_SHADE}" stroke-width="6" stroke-linecap="round"/>
    {_mouth(mouth, emotion)}
    {cheeks}
  </g>
</svg>'''


_CHAR_CACHE = {}


def render_character(emotion="neutral", mouth="closed", blink=False, t=0.0, render_width=600):
    """Return a cached RGBA render keyed by (emotion, mouth, blink, scale); apply idle_motion when compositing."""
    key = (emotion, mouth, bool(blink), int(render_width))
    if key not in _CHAR_CACHE:
        height = round(render_width * CHAR_VIEW_H / CHAR_VIEW_W)
        _CHAR_CACHE[key] = render_svg(character_svg(emotion, mouth, bool(blink), 0.0), render_width, height)
    return _CHAR_CACHE[key]


HEADER_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
_FONTS = {}
ACCENT = (34, 211, 238)


def _font(size):
    if size not in _FONTS:
        font = None
        for path in HEADER_FONTS:
            if Path(path).exists():
                font = ImageFont.truetype(path, size)
                break
        if font is None:
            try:
                font = ImageFont.load_default(size=size)
            except TypeError:
                font = ImageFont.load_default()
        _FONTS[size] = font
    return _FONTS[size]


def render_header_badge(label):
    """Per-scene glass header badge with an accent tick."""
    font = _font(38)
    pill_w = int(font.getlength(label)) + 92
    pill_h = 66
    img = Image.new("RGBA", (pill_w, pill_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, pill_w - 1, pill_h - 1), radius=pill_h // 2,
                           fill=(8, 12, 22, 195), outline=(255, 255, 255, 42), width=2)
    draw.rounded_rectangle((22, pill_h // 2 - 4, 42, pill_h // 2 + 4), radius=4,
                           fill=ACCENT + (255,))
    draw.text((56, pill_h // 2 - 1), label, font=font, fill=(240, 248, 255, 255), anchor="lm")
    return img


def wrap_text(text, font, max_width, max_lines=2):
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and font.getlength(candidate) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip() + " ..."
    return lines


def render_prop_card(header, body="", width=780):
    """Sleek glass card: bold header, accent bar, wrapped text and waveform."""
    header_font, body_font = _font(46), _font(29)
    padding, text_x = 38, 74
    lines = wrap_text(body, body_font, width - text_x - padding, max_lines=3) if body else []
    height = 164 + len(lines) * 42
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=36,
                           fill=(10, 16, 28, 132), outline=(255, 255, 255, 48), width=2)
    draw.rounded_rectangle((padding, 32, padding + 8, 90), radius=4, fill=ACCENT + (255,))
    draw.text((text_x, 38), header, font=header_font, fill=(248, 250, 252, 255))
    y = 110
    for line in lines:
        draw.text((text_x, y), line, font=body_font, fill=(148, 163, 184, 255))
        y += 42
    bars_y = height - 26
    for i in range(24):
        bar_h = 6 + int(12 * abs(math.sin(i * 1.7 + 0.4)))
        x = text_x + i * 14
        draw.rounded_rectangle((x, bars_y - bar_h, x + 6, bars_y), radius=3,
                               fill=ACCENT + (80 + (i % 4) * 35,))
    return img
