"""Procedural 2D SVG scene engine: background layers and camera motion."""

from __future__ import annotations

import io
import math
import re
from functools import lru_cache, partial
from pathlib import Path

import cairosvg
from PIL import Image, ImageColor, ImageDraw, ImageFont

BG_THEMES = ("studio_dark", "classroom", "cyber_grid", "outdoor_sky", "bedroom_night")
CAMERAS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "static")
EMOTIONS = ("neutral", "happy", "shocked", "serious")
MOUTH_SHAPES = ("closed", "small", "open", "wide")

CHAR_VIEW_W, CHAR_VIEW_H = 560, 760
FULL_CHAR_VIEW_H, FULL_GROUND_Y = 1060, 1030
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


def _bedroom_night(w, h):
    stars = ''.join(f'<circle cx="{108 + i * 67 % 212}" cy="{456 + i * 113 % 268}" r="{2 + i % 3}"/>'
                    for i in range(21))
    wall = f'''<defs>
      <radialGradient id="night" cx="30%" cy="35%" r="55%">
        <stop stop-color="#344d82"/><stop offset="1" stop-color="#0a1029"/>
      </radialGradient>
      <linearGradient id="sky" x2="0" y2="1">
        <stop stop-color="#111840"/><stop offset="1" stop-color="#516bd3"/>
      </linearGradient></defs>
      <rect width="{w}" height="{h}" fill="url(#night)"/>
      <g transform="translate({w/2 - 540} {h/2 - 960})">
        <rect x="90" y="430" width="245" height="335" rx="12" fill="url(#sky)" stroke="#121c40" stroke-width="22"/>
        <g fill="#e2efff">{stars}</g>
        <circle cx="181" cy="536" r="80" fill="#c4edff" opacity=".13"/>
        <path d="M201 473 A65 65 0 1 0 244 558 A62 62 0 0 1 201 473" fill="#fff4cd"/>
        <path d="M93 710 l52 -45 66 43 69 -62 52 40 V758 H93Z" fill="#202e62"/>
        <path d="M90 632 H335 M266 430 V765" stroke="#192447" stroke-width="14"/>
        <rect x="62" y="760" width="300" height="24" rx="8" fill="#798aba"/>
        <path d="M90 785 H335 L930 1300 H280Z" fill="#99cbff" opacity=".07"/>
      </g>'''
    return [(_svg(w, h, wall), 0.35)]


_THEME_BUILDERS = {
    "bedroom_night": _bedroom_night,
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
SHIRT, SHIRT_DARK, SHIRT_EDGE = "#22d3ee", "#0e7490", "#12617a"
PANTS = "#435672"
HAIR, HAIR_LIGHT = "#2b2438", "#3d3550"
INK, MOUTH_DARK, TONGUE, BLUSH = "#241c2e", "#4a1d2b", "#e8798a", "#f0a3a3"
SKIN_TONES = {"light": SKIN, "medium": "#c78e68", "dark": "#915d43"}
VOWEL_TO_MOUTH = {"a": "wide", "o": "open", "e": "small", "i": "small", "u": "open", "y": "small"}


def _color(value, default):
    if isinstance(value, str):
        try:
            rgb = ImageColor.getcolor(value.strip(), "RGB")
            if all(0 <= channel <= 255 for channel in rgb):
                return "#{:02x}{:02x}{:02x}".format(*rgb)
        except ValueError:
            pass
    return default


def _shade(color, factor):
    return "#{:02x}{:02x}{:02x}".format(*(round(channel * factor) for channel in ImageColor.getrgb(color)))


def _character_style(appearance):
    appearance = appearance or {}
    skin = str(appearance.get("skin_tone") or "").strip().lower()
    return (
        _color(appearance.get("shirt_color"), SHIRT),
        _color(appearance.get("pants_color"), PANTS),
        _color(SKIN_TONES.get(skin, skin), SKIN),
        str(appearance.get("hair_style") or "short").strip().lower(),
        str(appearance.get("accessory") or "none").strip().lower(),
        appearance.get("pants_style") == "shorts",
    )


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


def _arm(path, shirt_edge=SHIRT_EDGE):
    return (f'<path d="{path}" fill="none" stroke="{shirt_edge}" stroke-width="59" stroke-linecap="round"/>'
            f'<path d="{path}" fill="none" stroke="url(#shirt)" stroke-width="50" stroke-linecap="round"/>')


def _hand(x, y, angle=0, gesture="rest", skin_shade=SKIN_SHADE):
    fingers = {
        "point": '<path d="M -5 -10 V -57 Q -5 -68 4 -68 Q 13 -68 13 -57 V -10 Z"/>',
        "palm": '<path d="M -22 -2 L -33 -17 Q -36 -26 -28 -27 L -15 -16 L -18 -39 '
                'Q -17 -48 -10 -45 L -3 -29 L 1 -48 Q 7 -54 12 -47 L 11 -27 '
                'L 20 -40 Q 28 -44 31 -36 L 23 -8 Z"/>',
    }.get(gesture, "")
    return (f'<g transform="translate({x} {y}) rotate({angle})" fill="url(#skin)" '
             f'stroke="{skin_shade}" stroke-width="3">{fingers}'
             '<ellipse rx="24" ry="25"/><path d="M -13 2 Q -8 -10 2 -8" fill="none"/></g>')


def _arms(pose, shirt_edge=SHIRT_EDGE, skin_shade=SKIN_SHADE):
    arm = partial(_arm, shirt_edge=shirt_edge)
    hand = partial(_hand, skin_shade=skin_shade)
    left = arm("M 171 514 Q 133 569 138 681") + hand(138, 709, 15)
    right = arm("M 389 514 Q 427 569 422 681") + hand(422, 709, -15)
    if pose == "pointing_up":
        right = arm("M 389 514 Q 475 614 484 510 Q 489 455 475 406") + hand(475, 386, -8, "point")
    elif pose == "holding_phone":
        right = (arm("M 389 514 Q 451 614 426 633 Q 400 652 351 579")
                 + '<g transform="rotate(12 350 548)"><rect x="321" y="488" width="58" height="118" '
                   'rx="12" fill="#111827" stroke="#a5f3fc" stroke-width="4"/>'
                   '<rect x="329" y="507" width="42" height="77" rx="4" fill="#38bdf8"/>'
                   '<circle cx="350" cy="595" r="4" fill="#e0f2fe"/></g>' + hand(363, 584, -38))
    elif pose == "shrug":
        left = arm("M 171 514 Q 123 619 91 588 Q 67 568 65 508") + hand(62, 479, -56, "palm")
        right = arm("M 389 514 Q 437 619 469 588 Q 493 568 495 508") + hand(498, 479, 56, "palm")
    elif pose == "crossed":
        left = arm("M 171 514 Q 137 617 186 621 Q 257 622 351 559") + hand(357, 550, 46)
        right = arm("M 389 514 Q 431 618 372 635 Q 298 647 209 593") + hand(200, 589, -54)
    return left + right


def _shoe(x, side):
    return f'''<g transform="translate({x} {FULL_GROUND_Y}) scale({side} 1)">
      <path d="M -37 -11 Q -36 -38 -30 -47 Q -3 -57 20 -39 L 48 -31 Q 67 -26 67 -11 V -8 H -37 Z"
            fill="#1e293b" stroke="#111827" stroke-width="4" stroke-linejoin="round"/>
      <path d="M -37 -12 H 67 V -7 Q 67 0 59 0 H -29 Q -37 0 -37 -8 Z" fill="#f1f5f9"/>
      <path d="M 1 -39 l 20 4 m -22 5 l 20 4" fill="none" stroke="#a5b4c8" stroke-width="4" stroke-linecap="round"/>
    </g>'''


def _lower_body(pose, pants_edge, shorts, skin_shade):
    left, right, knee_y = {
        "pointing_up": (206, 341, 845), "holding_phone": (226, 350, 855),
        "shrug": (201, 359, 850), "crossed": (226, 334, 866),
    }.get(pose, (216, 344, 853))
    parts = [f'<ellipse cx="280" cy="{FULL_GROUND_Y}" rx="172" ry="19" fill="#000000" opacity="0.28"/>']
    for side, hip, knee, ankle in ((-1, 217, left, 209), (1, 343, right, 351)):
        if shorts:
            parts.append(f'<path d="M {knee - 29} {knee_y - 15} L {ankle - 24} 995 H {ankle + 24} '
                         f'L {knee + 29} {knee_y - 15} Z" fill="url(#skin)" stroke="{skin_shade}" stroke-width="4"/>')
            hem = f'Q {knee} {knee_y + 23} {knee + 41} {knee_y}'
        else:
            hem = f'L {ankle - 32} 990 Q {ankle} 1006 {ankle + 32} 990 L {knee + 41} {knee_y}'
        parts.append(f'<path d="M {hip - 51} 732 L {knee - 41} {knee_y} {hem} L {hip + 51} 732 Z" '
                     f'fill="url(#pants)" stroke="{pants_edge}" stroke-width="5" stroke-linejoin="round"/>')
        parts.append(f'<path d="M {knee - 22} {knee_y - 14} q 14 12 36 6" '
                     f'fill="none" stroke="{pants_edge}" opacity="0.75" stroke-width="4" stroke-linecap="round"/>')
        parts.append(_shoe(ankle, side))
    parts.append('<path d="M 158 688 H 402 L 392 752 Q 376 776 328 772 L 280 760 L 232 772 '
                 'Q 184 776 168 752 Z" fill="url(#pants)"/>')
    return "".join(parts)


def _hair(style):
    if style in ("bald", "none"):
        return ""
    if style == "curly":
        curls = ((169, 195, 32), (194, 149, 36), (235, 123, 38), (281, 119, 41),
                 (327, 128, 38), (366, 153, 35), (393, 195, 30))
        return "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{HAIR}"/>' for x, y, r in curls)
    if style == "spiky":
        return (f'<path d="M 152 250 L 145 159 L 175 170 L 182 107 L 227 134 L 261 84 L 289 121 '
                f'L 351 91 L 345 133 L 399 117 L 385 156 L 418 157 L 408 250 Q 395 174 353 164 '
                f'Q 309 185 274 157 Q 201 156 152 250 Z" fill="{HAIR}"/>')
    if style == "long":
        return (f'<path d="M 151 187 Q 170 97 280 95 Q 382 95 408 186 L 422 335 Q 423 365 390 374 '
                f'Q 402 317 387 229 Q 369 178 317 149 Q 279 182 206 181 Q 173 200 173 252 '
                f'Q 161 327 173 373 Q 132 351 140 314 Z" fill="{HAIR}"/>')
    return (f'<path d="M 152 250 Q 148 96 280 96 Q 412 96 408 250 Q 398 168 350 150 Q 316 186 272 150 Q 214 158 152 250 Z" fill="{HAIR}"/>'
            f'<path d="M 168 208 Q 200 142 280 134 Q 356 142 392 206 Q 360 168 280 162 Q 206 166 168 208 Z" fill="{HAIR_LIGHT}" opacity="0.7"/>')


def _accessory(style, shirt_edge):
    if style == "glasses":
        return (f'<g fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round">'
                '<rect x="192" y="223" width="79" height="59" rx="22"/>'
                '<rect x="289" y="223" width="79" height="59" rx="22"/>'
                '<path d="M 271 245 Q 280 236 289 245 M 192 242 L 160 230 M 368 242 L 400 230"/></g>')
    if style == "cap":
        return (f'<path d="M 153 196 Q 145 77 275 77 Q 376 77 396 167 L 398 194 Z" '
                f'fill="url(#shirt)" stroke="{shirt_edge}" stroke-width="5"/>'
                f'<path d="M 237 171 Q 335 143 424 166 Q 464 182 439 195 Q 390 211 276 190 Z" '
                f'fill="{shirt_edge}"/><circle cx="274" cy="78" r="9" fill="{shirt_edge}"/>')
    return ""


def _character_svg(emotion, mouth, blink, t, pose, body_mode, style):
    shirt, pants, skin, hair_style, accessory, shorts = style
    shirt_dark = SHIRT_DARK if shirt == SHIRT else _shade(shirt, 0.65)
    shirt_edge = SHIRT_EDGE if shirt == SHIRT else _shade(shirt, 0.46)
    skin_shade = SKIN_SHADE if skin == SKIN else _shade(skin, 0.84)
    height, hem, pants_gradient = CHAR_VIEW_H, 742, ""
    lower_body = '<ellipse cx="280" cy="726" rx="190" ry="26" fill="#000000" opacity="0.28"/>'
    if body_mode == "full":
        height, hem = FULL_CHAR_VIEW_H, 710
        pants_edge = _shade(pants, 0.57)
        pants_gradient = (f'<linearGradient id="pants" x2="0" y2="1">'
                          f'<stop offset="0%" stop-color="{pants}"/>'
                          f'<stop offset="100%" stop-color="{_shade(pants, 0.77)}"/></linearGradient>')
        lower_body = _lower_body(pose, pants_edge, shorts, skin_shade)
    motion = idle_motion(t)
    bob, tilt = motion["bob_y"], motion["tilt"]
    eyes = "shocked" if body_mode == "reclining" and emotion == "serious" else emotion
    cheeks = ""
    if emotion == "happy":
        cheeks = (f'<ellipse cx="192" cy="304" rx="26" ry="15" fill="{BLUSH}" opacity="0.55"/>'
                  f'<ellipse cx="368" cy="304" rx="26" ry="15" fill="{BLUSH}" opacity="0.55"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{CHAR_VIEW_W}" height="{height}" viewBox="0 0 {CHAR_VIEW_W} {height}">
  <defs>
    <linearGradient id="shirt" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{shirt}"/><stop offset="100%" stop-color="{shirt_dark}"/></linearGradient>
    <linearGradient id="skin" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{skin}"/><stop offset="100%" stop-color="{skin_shade}"/></linearGradient>
    {pants_gradient}
  </defs>
  {lower_body}
  <path d="M 148 {hem} L 148 566 Q 148 440 280 428 Q 412 440 412 566 L 412 {hem} Z" fill="url(#shirt)"/>
  <path d="M 220 432 L 280 500 L 340 432 Q 310 424 280 424 Q 250 424 220 432 Z" fill="#e0f7fa" opacity="0.9"/>
  {_arms(pose, shirt_edge, skin_shade)}
  <rect x="252" y="352" width="56" height="86" rx="22" fill="{skin_shade}"/>
  <g transform="translate(0 {bob:.2f}) rotate({tilt:.2f} 280 250)">
    <ellipse cx="152" cy="262" rx="24" ry="32" fill="url(#skin)"/>
    <ellipse cx="408" cy="262" rx="24" ry="32" fill="url(#skin)"/>
    <ellipse cx="280" cy="250" rx="126" ry="136" fill="url(#skin)"/>
    {_hair(hair_style)}
    {_brow(emotion, 232, 196, -1)}
    {_brow(emotion, 328, 196, 1)}
    {_eye(eyes, blink, 232, 252)}
    {_eye(eyes, blink, 328, 252)}
    <path d="M 280 276 Q 290 300 276 306" fill="none" stroke="{skin_shade}" stroke-width="6" stroke-linecap="round"/>
    {_mouth(mouth, emotion)}
    {cheeks}
    {_accessory(accessory, shirt_edge)}
  </g>
</svg>'''


def character_svg(emotion="neutral", mouth="closed", blink=False, t=0.0, pose="neutral",
                  body_mode="half", appearance=None):
    return _character_svg(emotion, mouth, blink, t, pose, body_mode, _character_style(appearance))


_CHAR_CACHE = {}


def render_character(emotion="neutral", mouth="closed", blink=False, t=0.0, render_width=600, pose="neutral",
                     body_mode="half", appearance=None):
    """Return a cached RGBA pose; apply idle motion when compositing."""
    style = _character_style(appearance)
    key = (emotion, mouth, bool(blink), pose, int(render_width), body_mode, style)
    if key not in _CHAR_CACHE:
        view_height = FULL_CHAR_VIEW_H if body_mode == "full" else CHAR_VIEW_H
        height = round(render_width * view_height / CHAR_VIEW_W)
        svg = _character_svg(emotion, mouth, bool(blink), 0.0, pose, body_mode, style)
        _CHAR_CACHE[key] = render_svg(svg, render_width, height)
    return _CHAR_CACHE[key]


@lru_cache(maxsize=1)
def _bed_layers():
    # Screen-space layers keep the sleeper on the pillow throughout camera moves.
    bed = '''<g stroke="#41213a" stroke-width="7" fill="#985344">
      <rect x="40" y="54" width="83" height="472" rx="24"/>
      <rect x="29" y="48" width="105" height="43" rx="18" fill="#d98c60"/>
      <rect x="951" y="410" width="65" height="116" rx="15"/>
      <rect x="60" y="365" width="970" height="120" rx="44" fill="#b1c3ed"/>
      <rect x="40" y="439" width="1000" height="62" rx="14"/>
      <path d="M55 452 H1025 M56 111 V417" stroke="#dd8f63" stroke-linecap="round"/>
      </g>
      <path d="M108 147 Q91 97 148 111 Q337 60 454 233 L520 391
        Q329 431 119 402 Q79 411 99 365 Q74 234 108 147Z" fill="#edf6ff" stroke="#95addf" stroke-width="8"/>
      <path d="M112 358 Q169 396 396 343 L489 393 Q281 419 113 395Z" fill="#c0cff3"/>'''
    blanket = '''<defs><linearGradient id="quilt" x2="0" y2="1">
      <stop stop-color="#52badf"/><stop offset="1" stop-color="#274394"/></linearGradient></defs>
      <path d="M485 220 Q588 159 726 216 C835 254 941 158 1018 269 Q1042 301 1033 440
        Q900 417 807 439 T561 436 L378 439Z" fill="url(#quilt)" stroke="#172959" stroke-width="7"/>
      <path d="M609 235 Q568 318 574 423 M777 251 Q749 300 757 426 M934 240 Q980 294 962 418"
        fill="none" stroke="#afeaff" stroke-width="6" opacity=".33" stroke-dasharray="13 10"/>
      <path d="M475 210 Q520 191 563 203 Q474 284 482 444 L358 444 Q375 306 475 210Z"
        fill="#9aeaff" stroke="#213766" stroke-width="7"/>
      <path d="M386 429 Q407 302 489 225" stroke="#fff" stroke-width="8" fill="none" opacity=".6"/>'''
    return render_svg(_svg(1080, 540, bed)), render_svg(_svg(1080, 540, blanket))


@lru_cache(maxsize=1)
def _thought_cloud():
    outline = '''M114 178 C85 87 184 28 260 67 C308 3 426 16 464 89
      C567 56 646 159 610 237 C695 283 672 402 607 425
      C651 528 541 601 464 574 C412 654 285 645 248 589
      C154 625 68 542 95 464 C9 436 8 312 67 278 Q40 212 114 178Z'''
    cloud = render_svg(_svg(690, 660, f'''
      <path d="{outline}" fill="#f8fbff" stroke="#82cbff" stroke-width="38" stroke-opacity=".18"/>
      <path d="{outline}" fill="none" stroke="#b2dbff" stroke-width="10"/>'''))
    mask = render_svg(_svg(690, 660, f'<path d="{outline}"/>')).getchannel('A')
    return cloud, mask


def draw_bed(frame, head=None, shirt=SHIRT):
    bed, blanket = _bed_layers()
    frame.alpha_composite(bed, (0, 850))
    if head is not None:
        ImageDraw.Draw(frame).ellipse((301, 1094, 597, 1247), fill=shirt)
        frame.alpha_composite(head, (62, 880))
    frame.alpha_composite(blanket, (0, 850))


def draw_thought_scene(frame, cast, speaker, emotion, listener_emotion, pose, listener_pose, mouth, t):
    hero_speaks = speaker == 'hero'
    asleep = not hero_speaks and emotion in ('neutral', 'happy')
    reaction = 'neutral' if asleep else emotion
    hero = render_character(reaction, mouth if hero_speaks else 'closed',
                            asleep or (hero_speaks and blink_at(t)), appearance=cast['hero'],
                            body_mode="reclining", render_width=CHAR_VIEW_W)
    # Rotate about the face, cropping above the shoulders hidden by the duvet.
    head = hero.crop((60, 30, 500, 470)).rotate(63, Image.BICUBIC)
    draw_bed(frame, head, _character_style(cast['hero'])[0])

    brain = render_character(listener_emotion if hero_speaks else emotion, 'closed' if hero_speaks else mouth,
                             blink_at(t + 0.7), pose=listener_pose if hero_speaks else pose,
                             appearance=cast['brain'], render_width=500)
    cloud, mask = _thought_cloud()
    inside = cloud.copy()
    inside.alpha_composite(brain, ((cloud.width - brain.width) // 2, 12))
    bubble = Image.composite(inside, cloud, mask)
    bob = round(idle_motion(t)['bob_y'])
    frame.alpha_composite(bubble, (380, 337 + bob))
    draw = ImageDraw.Draw(frame)
    for x, y, r in ((339, 923, 13), (386, 888, 21), (424, 834, 30)):
        draw.ellipse((x-r, y-r, x+r, y+r), fill='white', outline='#b2dbff', width=4)


HEADER_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
_FONTS = {}
ACCENT = (34, 211, 238)
PROP_BANNER_HEIGHT = 124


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
    font_size = 38
    font = _font(font_size)
    while font_size > 20 and font.getlength(label) + 92 > 1000:
        font_size -= 1
        font = _font(font_size)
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


def _fit_line(text, font, width):
    if font.getlength(text) <= width:
        return text
    while text and font.getlength(text + "…") > width:
        text = text[:-1]
    return text.rstrip() + "…"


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
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return [_fit_line(line, font, max_width) for line in lines]


def _network_flow(width, progress):
    left, center, right = width * 0.14, width * 0.50, width * 0.86
    packet_x = left + (right - left) * progress
    arrows = "".join(f'<path d="M {x - 6} 66 l 7 7 -7 7"/>' for x in ((left + center) / 2, (center + right) / 2))
    art = f'''
    <g fill="none" stroke="#4a799d" stroke-width="3" stroke-linejoin="round">
      <path d="M {left} 73 H {right}" stroke-dasharray="6 8"/>{arrows}
      <path d="M {left} 59 V 73 M {center} 59 V 73 M {right} 59 V 73"/>
    </g>
    <g fill="#12283d" stroke="#67e8f9" stroke-width="3" stroke-linejoin="round">
      <g transform="translate({left} 0)">
        <rect x="-16" y="6" width="32" height="50" rx="7"/>
        <path d="M -4 47 H 4" stroke-linecap="round"/>
      </g>
      <g transform="translate({center} 0)" stroke="#fbbf24">
        <rect x="-33" y="9" width="66" height="38" rx="5"/>
        <path d="M -33 47 H 33 L 42 56 H -42 Z"/>
        <path d="M -10 30 L -3 24 M -10 30 L -3 36 M 4 24 L 11 30 L 4 36" fill="none"/>
      </g>
      <path transform="translate({right} 0)" d="M -26 53 A 14 14 0 0 1 -27 25
        A 21 21 0 0 1 13 19 A 17 17 0 1 1 25 53 Z"/>
    </g>
    <circle cx="{packet_x}" cy="73" r="16" fill="#22d3ee" opacity=".18"/>
    <circle cx="{packet_x}" cy="73" r="10" fill="#22d3ee" opacity=".42"/>
    <circle cx="{packet_x}" cy="73" r="5" fill="#ecfeff"/>'''
    return render_svg(_svg(width, 92, art))


def _warning_alert(progress):
    pulse = 0.5 + 0.5 * math.sin(math.tau * progress * 3)
    color = "#fb923c" if pulse < 0.55 else "#f87171"
    bars = []
    for i in range(5):
        h = 6 + 19 * abs(math.sin(math.tau * progress * 2 + i * 0.85))
        bars.append(f'<rect x="{27 + 18 * i}" y="{137 - h}" width="10" height="{h}" rx="5"/>')
    art = f'''
    <circle cx="68" cy="55" r="{42 + pulse * 10}" fill="{color}" opacity=".20"/>
    <path d="M 64 16 Q 68 9 72 16 L 107 81 Q 112 91 101 91 H 35 Q 24 91 29 81 Z"
          fill="#482432" stroke="{color}" stroke-width="4"/>
    <rect x="64" y="39" width="8" height="25" rx="4" fill="#fef3c7"/>
    <circle cx="68" cy="76" r="4.5" fill="#fef3c7"/>
    <g fill="{color}">{''.join(bars)}</g>'''
    return render_svg(_svg(136, 140, art))


def _shield_check(progress):
    shield = "M 68 8 Q 90 24 119 26 V 65 Q 116 101 68 130 Q 20 101 17 65 V 26 Q 46 24 68 8 Z"
    fill = min(1, progress * 1.5) * 132
    checks = ""
    for path, length, start in (("M 41 62 L 59 79 L 95 43", 76, 0.22),
                                ("M 94 105 L 105 115 L 125 94", 45, 0.54)):
        shown = min(1, max(0, (progress - start) * 4)) * length
        if shown:
            checks += f'<path d="{path}" stroke-dasharray="{shown} {length}"/>'
    art = f'''
    <defs><clipPath id="shield"><path d="{shield}"/></clipPath>
      <linearGradient id="fill" x2="0%" y2="100%"><stop stop-color="#22d3ee"/>
        <stop offset="100%" stop-color="#10b981"/></linearGradient></defs>
    <path d="{shield}" fill="#123044"/>
    <rect y="{132 - fill}" width="136" height="{fill}" fill="url(#fill)" clip-path="url(#shield)" opacity=".75"/>
    <path d="{shield}" fill="none" stroke="#5eead4" stroke-width="4"/>
    <g fill="none" stroke="#ecfdf5" stroke-width="7" stroke-linecap="round" stroke-linejoin="round">{checks}</g>'''
    return render_svg(_svg(136, 140, art))


def _checklist(draw, lines, font, progress, step):
    spacing = 0.72 / max(4, len(lines))
    radius = max(1, min(13, int(step / 3)))
    for i, line in enumerate(lines):
        fade = min(1, max(0, (progress - 0.06 - i * spacing) * 8))
        if not fade:
            continue
        y = 112 + round(i * step + min(8, step / 5) * (1 - fade))
        opacity = round(255 * fade)
        draw.rounded_rectangle((55 - radius, y - radius, 55 + radius, y + radius),
                               radius=radius // 2, fill=(20, 93, 90, opacity))
        draw.line([(55 - radius * 0.55, y), (55 - radius * 0.15, y + radius * 0.4),
                   (55 + radius * 0.55, y - radius * 0.4)],
                  fill=(110, 231, 183, opacity), width=max(1, radius // 4))
        draw.text((83, y), line, font=font, fill=(226, 232, 240, opacity), anchor="lm")


def render_prop_card(header, body="", width=780, visual_type="card", progress=0.0):
    """Composite a frame of the glass card and its animated diagram."""
    progress = min(1.0, max(0.0, progress))
    side_icon = visual_type in ("warning_alert", "shield_check")
    text_x, padding = (218 if side_icon else 42), 38
    header_size = 42
    header_font = _font(header_size)
    header_width = width - 62 - padding
    while header_size > 24 and header_font.getlength(header) > header_width:
        header_size -= 1
        header_font = _font(header_size)
    body_font = _font(29)
    body_y = 220 if visual_type == "network_flow" else 126 if side_icon else 112
    lines = wrap_text(body, body_font, width - text_x - padding, 2 if visual_type == "network_flow" else 3)
    step = 43
    if visual_type == "checklist":
        items = [item.strip() for item in body.split("|") if item.strip()]
        step = min(43, 129 / max(1, len(items) - 1))
        body_font = _font(max(1, min(29, int(step * 0.72))))
        lines = [_fit_line(item, body_font, width - 83 - padding) for item in items]
    height = max(200, body_y + round(step * max(0, len(lines) - 1)) + 50, 264 if side_icon else 0)
    img = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=36,
                           fill=(10, 16, 28, 224), outline=(123, 160, 185, 128), width=2)
    draw.rounded_rectangle((38, 33, 45, 72), radius=4, fill=ACCENT + (255,))
    draw.text((62, 53), _fit_line(header, header_font, width - 62 - padding), font=header_font,
              fill=(248, 250, 252, 255), anchor="lm")
    if visual_type == "network_flow":
        diagram_w = width - 2 * padding
        img.alpha_composite(_network_flow(diagram_w, progress), (padding, 90))
        for fraction, name in ((0.14, "Phone"), (0.5, "Attacker Laptop"), (0.86, "Internet")):
            draw.text((padding + fraction * diagram_w, 190), name, font=_font(22), anchor="mm",
                      fill=(251, 191, 36, 255) if fraction == 0.5 else (165, 243, 252, 255))
    elif side_icon:
        icon = _warning_alert(progress) if visual_type == "warning_alert" else _shield_check(progress)
        img.alpha_composite(icon, (45, 102))
    if visual_type == "checklist":
        overlay = Image.new("RGBA", img.size)
        _checklist(ImageDraw.Draw(overlay), lines, body_font, progress, step)
        img.alpha_composite(overlay)
    else:
        for i, line in enumerate(lines):
            draw.text((text_x, body_y + i * 43), line, font=body_font, anchor="lm", fill=(203, 213, 225, 255))
        if not side_icon and visual_type != "network_flow":
            end = width - padding
            y = height - 30
            draw.rounded_rectangle((text_x, y, end, y + 7), radius=4, fill=(45, 67, 87, 255))
            if progress > 0:
                draw.rounded_rectangle((text_x, y, text_x + progress * (end - text_x), y + 7),
                                       radius=4, fill=ACCENT + (255,))
    return img


def render_prop_banner(header, body="", width=940, visual_type="card", progress=0.0):
    progress = min(1.0, max(0.0, progress))
    height = PROP_BANNER_HEIGHT
    img = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=28,
                           fill=(10, 16, 28, 224), outline=(123, 160, 185, 128), width=2)
    draw.rounded_rectangle((25, 20, 30, 46), radius=3, fill=ACCENT + (255,))
    art = None
    if visual_type == "network_flow":
        art = _network_flow(320, progress)
    elif visual_type == "warning_alert":
        art = _warning_alert(progress)
    elif visual_type == "shield_check":
        art = _shield_check(progress)
    text_x, text_end = 44, width - 26
    if art is not None:
        art.thumbnail((204, 84), Image.LANCZOS)
        art_x = width - art.width - 25
        img.alpha_composite(art, (art_x, (height - art.height) // 2 - 4))
        text_end = art_x - 20
    title_font, body_font = _font(32), _font(23)
    draw.text((text_x, 33), _fit_line(header, title_font, text_end - text_x), font=title_font,
              anchor="lm", fill=(248, 250, 252, 255))
    body = "  •  ".join(item.strip() for item in body.split("|") if item.strip())
    for i, line in enumerate(wrap_text(body, body_font, text_end - text_x, 2)):
        draw.text((text_x, 65 + i * 24), line, font=body_font, anchor="lm", fill=(203, 213, 225, 255))
    draw.rounded_rectangle((25, 110, width - 25, 114), radius=2, fill=(45, 67, 87, 255))
    if progress > 0:
        draw.rounded_rectangle((25, 110, 25 + progress * (width - 50), 114), radius=2, fill=ACCENT + (255,))
    return img
