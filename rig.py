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
ACTIONS = ("walk_in_left", "walk_in_right", "jump_shock", "head_nod",
           "wave", "lean_in", "shake_no", "carry_walk")
PROPS = ("cardboard_boxes", "wardrobe", "held_box", "water_cup")
HELD_PROPS = ("held_box", "water_cup")
FLOOR_PROPS = ("cardboard_boxes", "wardrobe")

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


def _clamp01(p):
    return min(1.0, max(0.0, float(p)))


def ease_out_cubic(p):
    """Fast start with a soft settle."""
    p = _clamp01(p)
    return 1.0 - (1.0 - p) ** 3


def ease_in_out_sine(p):
    """Symmetric ease in and out."""
    p = _clamp01(p)
    return 0.5 - 0.5 * math.cos(math.pi * p)


def spring_bounce(p):
    """Damped spring easing, clamped to [0.0, 1.0]."""
    p = _clamp01(p)
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    value = 1.0 - math.exp(-5.5 * p) * math.cos(2.0 * math.pi * 1.6 * p)
    return _clamp01(value)


def _action_state(action, t=0.0, progress=0.0):
    """Resolve an optional action into per-frame skeletal offsets."""
    p = _clamp01(progress)
    state = {
        "dx": 0.0, "body_dy": 0.0, "body_rot": 0.0, "body_scale": 1.0,
        "leg_left": 0.0, "leg_right": 0.0, "arm_left": 0.0, "arm_right": 0.0,
        "head_dx": 0.0, "head_dy": 0.0, "head_pitch": 0.0,
        "scale_x": 1.0, "scale_y": 1.0, "wave": None, "wave_angle": 0.0,
    }
    if action in ("walk_in_left", "walk_in_right"):
        q = min(1.0, p / 0.35)
        eased = ease_out_cubic(q)
        direction = -1.0 if action == "walk_in_left" else 1.0
        state["dx"] = direction * 180.0 * (1.0 - eased)
        phase = q * math.tau * 2.5 * (1.0 if action == "walk_in_left" else -1.0)
        swing = math.sin(phase)
        leg = 10.0 * swing
        state["leg_left"] = leg
        state["leg_right"] = -leg
        state["arm_left"] = -0.8 * leg
        state["arm_right"] = 0.8 * leg
        # Lower the body just enough to keep the swinging feet on the ground.
        state["body_dy"] = 298.0 * (1.0 - math.cos(math.radians(abs(leg))))
    elif action == "jump_shock":
        if p < 0.12:
            a = ease_in_out_sine(p / 0.12)
            state["scale_x"] = 1.0 + 0.05 * a
            state["scale_y"] = 1.0 - 0.08 * a
            state["body_dy"] = 2.0 * a
        elif p < 0.32:
            a = ease_out_cubic((p - 0.12) / 0.20)
            state["body_dy"] = -62.0 * a
            state["scale_x"] = 1.0 - 0.015 * a
            state["scale_y"] = 1.0 + 0.02 * a
        elif p < 0.55:
            a = (p - 0.32) / 0.23
            settle = spring_bounce(a)
            bounce = abs(math.cos(3.0 * math.pi * a)) * (1.0 - a) * math.exp(-2.0 * a)
            state["body_dy"] = -62.0 * bounce
            state["scale_x"] = 1.0 - 0.015 * (1.0 - settle)
            state["scale_y"] = 1.0 + 0.02 * (1.0 - settle)
    elif action == "head_nod":
        env = math.sin(math.pi * _clamp01((p - 0.02) / 0.96))
        nod = math.sin(t * math.tau * 1.7)
        state["head_dy"] = 5.0 * nod * env
        state["head_pitch"] = 2.8 * math.sin(t * math.tau * 1.7 - 0.55) * env
    elif action == "wave":
        raise_in = ease_out_cubic(min(1.0, p / 0.10))
        lower = ease_in_out_sine(min(1.0, max(0.0, (p - 0.90) / 0.10)))
        state["wave"] = raise_in * (1.0 - lower)
        state["wave_angle"] = 14.0 * math.sin(t * math.tau * 2.1) * state["wave"]
    elif action == "lean_in":
        env = ease_out_cubic(min(1.0, p / 0.22))
        state["body_rot"] = -3.2 * env
        state["body_scale"] = 1.0 + 0.04 * env
        state["body_dy"] = -4.0 * env
    elif action == "shake_no":
        env = min(1.0, p / 0.05) * math.exp(-3.0 * p)
        state["head_dx"] = 13.0 * math.sin(t * math.tau * 3.4) * env
        state["head_pitch"] = 1.5 * math.sin(t * math.tau * 3.4 + 0.8) * env
    elif action == "carry_walk":
        q = min(1.0, p / 0.65)
        eased = ease_in_out_sine(q)
        state["dx"] = -150.0 * (1.0 - eased)
        env = min(1.0, q / 0.08) * min(1.0, max(0.0, (1.0 - q) / 0.10))
        phase = q * math.tau * 2.0
        swing = math.sin(phase)
        leg = 8.5 * swing * env
        state["leg_left"] = leg
        state["leg_right"] = -leg
        state["arm_left"] = -0.25 * leg
        state["arm_right"] = 0.25 * leg
        ground_keep = 298.0 * (1.0 - math.cos(math.radians(abs(leg))))
        weighted_bob = 5.0 * (0.5 - 0.5 * math.cos(phase * 2.0)) * env
        state["body_dy"] = ground_keep + weighted_bob
    return state


def action_offset(action, progress=0.0, t=0.0):
    """Horizontal scene offset (in output pixels) for an action."""
    if action not in ACTIONS:
        return 0.0
    return _action_state(action, t, progress)["dx"]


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


def _wave_arm(raise_amount, wave_angle, shirt_edge=SHIRT_EDGE, skin_shade=SKIN_SHADE):
    """Raised right arm with a forearm that pivots around the elbow."""
    r = _clamp01(raise_amount)
    arm = partial(_arm, shirt_edge=shirt_edge)
    hand = partial(_hand, skin_shade=skin_shade)
    ex, ey = 422.0 + 36.0 * r, 620.0 - 192.0 * r
    wx, wy = 422.0 + 56.0 * r, 709.0 - 397.0 * r
    ucx, ucy = 427.0 + 25.0 * r, 569.0 - 99.0 * r
    fcx, fcy = 427.0 + 63.0 * r, 660.0 - 290.0 * r
    upper = arm(f"M 389 514 Q {ucx:.1f} {ucy:.1f} {ex:.1f} {ey:.1f}")
    forearm = (arm(f"M {ex:.1f} {ey:.1f} Q {fcx:.1f} {fcy:.1f} {wx:.1f} {wy:.1f}")
               + hand(wx, wy, -15.0 + 10.0 * r, "palm"))
    return (upper + f'<g transform="rotate({wave_angle:.2f} {ex:.1f} {ey:.1f})">'
            + forearm + "</g>")


def _arms(pose, shirt_edge=SHIRT_EDGE, skin_shade=SKIN_SHADE,
          left_swing=0.0, right_swing=0.0, wave_raise=None, wave_angle=0.0):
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
    elif pose == "checking_watch":
        left = (arm("M 171 514 Q 116 592 194 604 Q 278 616 340 520")
                + '<g transform="rotate(-20 332 512)">'
                  '<rect x="318" y="494" width="30" height="34" rx="7" fill="#334155"/>'
                  '<circle cx="333" cy="511" r="16" fill="#f8fafc" stroke="#f59e0b" stroke-width="4"/>'
                  '<path d="M333 511 V500 M333 511 L341 517" stroke="#0f172a" stroke-width="3" '
                  'stroke-linecap="round"/></g>' + hand(354, 488, 32))
        right = (arm("M 389 514 Q 468 470 442 394 Q 434 366 420 340")
                 + '<g transform="rotate(9 406 274)"><rect x="378" y="216" width="56" height="116" '
                   'rx="12" fill="#111827" stroke="#a5f3fc" stroke-width="4"/>'
                   '<rect x="386" y="234" width="40" height="76" rx="4" fill="#38bdf8"/>'
                   '<circle cx="406" cy="322" r="4" fill="#e0f2fe"/></g>' + hand(420, 346, -28))
    elif pose == "shrug":
        left = arm("M 171 514 Q 123 619 91 588 Q 67 568 65 508") + hand(62, 479, -56, "palm")
        right = arm("M 389 514 Q 437 619 469 588 Q 493 568 495 508") + hand(498, 479, 56, "palm")
    elif pose == "crossed":
        left = arm("M 171 514 Q 137 617 186 621 Q 257 622 351 559") + hand(357, 550, 46)
        right = arm("M 389 514 Q 431 618 372 635 Q 298 647 209 593") + hand(200, 589, -54)
    if wave_raise is not None:
        right = _wave_arm(wave_raise, wave_angle, shirt_edge, skin_shade)
    if left_swing:
        left = f'<g transform="rotate({left_swing:.2f} 171 514)">{left}</g>'
    if right_swing:
        right = f'<g transform="rotate({right_swing:.2f} 389 514)">{right}</g>'
    return left + right


def _shoe(x, side):
    return f'''<g transform="translate({x} {FULL_GROUND_Y}) scale({side} 1)">
      <path d="M -37 -11 Q -36 -38 -30 -47 Q -3 -57 20 -39 L 48 -31 Q 67 -26 67 -11 V -8 H -37 Z"
            fill="#1e293b" stroke="#111827" stroke-width="4" stroke-linejoin="round"/>
      <path d="M -37 -12 H 67 V -7 Q 67 0 59 0 H -29 Q -37 0 -37 -8 Z" fill="#f1f5f9"/>
      <path d="M 1 -39 l 20 4 m -22 5 l 20 4" fill="none" stroke="#a5b4c8" stroke-width="4" stroke-linecap="round"/>
    </g>'''


def _lower_body(pose, pants_edge, shorts, skin_shade, leg_angles=(0.0, 0.0),
                include_shadow=True):
    left, right, knee_y = {
        "pointing_up": (206, 341, 845), "holding_phone": (226, 350, 855),
        "shrug": (201, 359, 850), "crossed": (226, 334, 866),
    }.get(pose, (216, 344, 853))
    parts = []
    if include_shadow:
        parts.append(f'<ellipse cx="280" cy="{FULL_GROUND_Y}" rx="172" ry="19" fill="#000000" opacity="0.28"/>')
    for (side, hip, knee, ankle), angle in zip(((-1, 217, left, 209), (1, 343, right, 351)),
                                               leg_angles):
        leg = []
        if shorts:
            leg.append(f'<path d="M {knee - 29} {knee_y - 15} L {ankle - 24} 995 H {ankle + 24} '
                       f'L {knee + 29} {knee_y - 15} Z" fill="url(#skin)" stroke="{skin_shade}" stroke-width="4"/>')
            hem = f'Q {knee} {knee_y + 23} {knee + 41} {knee_y}'
        else:
            hem = f'L {ankle - 32} 990 Q {ankle} 1006 {ankle + 32} 990 L {knee + 41} {knee_y}'
        leg.append(f'<path d="M {hip - 51} 732 L {knee - 41} {knee_y} {hem} L {hip + 51} 732 Z" '
                   f'fill="url(#pants)" stroke="{pants_edge}" stroke-width="5" stroke-linejoin="round"/>')
        leg.append(f'<path d="M {knee - 22} {knee_y - 14} q 14 12 36 6" '
                   f'fill="none" stroke="{pants_edge}" opacity="0.75" stroke-width="4" stroke-linecap="round"/>')
        leg.append(_shoe(ankle, side))
        if angle:
            parts.append(f'<g transform="rotate({angle:.2f} {hip} 732)">{"".join(leg)}</g>')
        else:
            parts.extend(leg)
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


def _character_prop_svg(prop, body_mode, pose, skin_shade):
    """SVG overlay for props carried by the active character."""
    if prop not in HELD_PROPS or body_mode == "reclining":
        return ""
    if prop == "held_box":
        return '''<g>
    <rect x="166" y="526" width="228" height="190" rx="8" fill="#c58a52" stroke="#7c4a22" stroke-width="5"/>
    <path d="M 166 570 H 394" stroke="#9a6235" stroke-width="4" opacity="0.75"/>
    <path d="M 166 684 Q 280 704 394 684" fill="none" stroke="#9a6235" stroke-width="4" opacity="0.45"/>
    <rect x="252" y="526" width="46" height="58" rx="2" fill="#efd7a4" opacity="0.92"/>
    <path d="M 275 584 V 692" stroke="#efd7a4" stroke-width="26" opacity="0.9"/>
    <path d="M 262 584 V 692 M 288 584 V 692" stroke="#c9a66b" stroke-width="3" opacity="0.65"/>
    <rect x="184" y="598" width="48" height="32" rx="4" fill="#f5ead4" stroke="#b08958" stroke-width="3"/>
    <path d="M 193 610 H 223 M 193 620 H 215" stroke="#b08958" stroke-width="3" stroke-linecap="round" opacity="0.8"/>
    <path d="M 356 606 v 34 m -12 -11 l 12 -12 l 12 12" fill="none" stroke="#8c572c" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="0.8"/>
    <path d="M 336 656 q 18 8 36 0" fill="none" stroke="#9a6235" stroke-width="4" stroke-linecap="round" opacity="0.55"/>
  </g>'''
    if prop != "water_cup":
        return ""
    if pose in ("shrug", "crossed", "checking_watch"):
        cup_x = 466.0
        cup_y = 928.0 if body_mode == "full" else 640.0
        flip = False
    elif pose in ("pointing_up", "holding_phone"):
        cup_x, cup_y, flip = 104.0, 635.0, True
    else:
        cup_x, cup_y, flip = 456.0, 635.0, False
    cup_transform = f'translate({cup_x:.1f} {cup_y:.1f})' + (" scale(-1 1)" if flip else "")
    grip = ""
    if pose not in ("shrug", "crossed", "checking_watch"):
        hand_x, hand_y = (138.0, 709.0) if flip else (422.0, 709.0)
        grip = (f'<ellipse cx="{hand_x:.1f}" cy="{hand_y:.1f}" rx="24" ry="25" '
                f'fill="url(#skin)" stroke="{skin_shade}" stroke-width="3"/>'
                f'<path d="M {hand_x - 9:.1f} {hand_y + 2:.1f} Q {hand_x - 4:.1f} {hand_y - 10:.1f} '
                f'{hand_x + 5:.1f} {hand_y - 8:.1f}" fill="none" stroke="{skin_shade}" '
                f'stroke-width="3" stroke-linecap="round"/>')
    return f'''<g>
    <g transform="{cup_transform}">
      <path d="M -34 0 L 34 0 L 27 76 Q 26 86 17 86 H -17 Q -26 86 -27 76 Z" fill="#e0f2fe" fill-opacity="0.5" stroke="#38bdf8" stroke-width="4" stroke-linejoin="round"/>
      <path d="M -29 30 Q -15 23 0 30 T 29 30 L 25 74 Q 24 82 17 82 H -17 Q -24 82 -25 74 Z" fill="#38bdf8" opacity="0.72"/>
      <path d="M -29 30 Q -15 23 0 30 T 29 30" fill="none" stroke="#e0f2fe" stroke-width="3" stroke-linecap="round"/>
      <ellipse cx="0" cy="0" rx="34" ry="9" fill="#f0f9ff" fill-opacity="0.75" stroke="#38bdf8" stroke-width="4"/>
      <path d="M -19 14 L -15 58" stroke="#ffffff" stroke-width="5" stroke-linecap="round" opacity="0.55"/>
    </g>
    {grip}
  </g>'''


def _character_svg(emotion, mouth, blink, t, pose, body_mode, style,
                   action=None, action_t=0.0, action_progress=0.0, prop=None):
    shirt, pants, skin, hair_style, accessory, shorts = style
    shirt_dark = SHIRT_DARK if shirt == SHIRT else _shade(shirt, 0.65)
    shirt_edge = SHIRT_EDGE if shirt == SHIRT else _shade(shirt, 0.46)
    skin_shade = SKIN_SHADE if skin == SKIN else _shade(skin, 0.84)
    state = _action_state(action, action_t, action_progress)
    grounded = action in ("walk_in_left", "walk_in_right", "jump_shock", "carry_walk")
    prop_overlay = _character_prop_svg(prop, body_mode, pose, skin_shade)
    height, hem, pants_gradient = CHAR_VIEW_H, 742, ""
    shadow = ""
    lower_body = '<ellipse cx="280" cy="726" rx="190" ry="26" fill="#000000" opacity="0.28"/>'
    if body_mode == "full":
        height, hem = FULL_CHAR_VIEW_H, 710
        pants_edge = _shade(pants, 0.57)
        pants_gradient = (f'<linearGradient id="pants" x2="0" y2="1">'
                          f'<stop offset="0%" stop-color="{pants}"/>'
                          f'<stop offset="100%" stop-color="{_shade(pants, 0.77)}"/></linearGradient>')
        lower_body = _lower_body(pose, pants_edge, shorts, skin_shade,
                                 (state["leg_left"], state["leg_right"]),
                                 include_shadow=not grounded)
        if grounded:
            shadow = f'<ellipse cx="280" cy="{FULL_GROUND_Y}" rx="172" ry="19" fill="#000000" opacity="0.28"/>'
    elif grounded:
        shadow, lower_body = lower_body, ""
    motion = idle_motion(t)
    bob, tilt = motion["bob_y"], motion["tilt"]
    eyes = "shocked" if body_mode == "reclining" and emotion == "serious" else emotion
    cheeks = ""
    if emotion == "happy":
        cheeks = (f'<ellipse cx="192" cy="304" rx="26" ry="15" fill="{BLUSH}" opacity="0.55"/>'
                  f'<ellipse cx="368" cy="304" rx="26" ry="15" fill="{BLUSH}" opacity="0.55"/>')
    torso = (f'<path d="M 148 {hem} L 148 566 Q 148 440 280 428 Q 412 440 412 566 L 412 {hem} Z" fill="url(#shirt)"/>\n'
             f'  <path d="M 220 432 L 280 500 L 340 432 Q 310 424 280 424 Q 250 424 220 432 Z" fill="#e0f7fa" opacity="0.9"/>')
    arms = _arms(pose, shirt_edge, skin_shade, state["arm_left"], state["arm_right"],
                 state["wave"], state["wave_angle"])
    neck = f'<rect x="252" y="352" width="56" height="86" rx="22" fill="{skin_shade}"/>'
    if action in ("head_nod", "shake_no"):
        head_transform = (f'translate({state["head_dx"]:.2f} {bob + state["head_dy"]:.2f}) '
                          f'rotate({tilt + state["head_pitch"]:.2f} 280 250)')
    else:
        head_transform = f'translate(0 {bob:.2f}) rotate({tilt:.2f} 280 250)'
    head = f'''<g transform="{head_transform}">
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
  </g>'''
    if action is None:
        return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{CHAR_VIEW_W}" height="{height}" viewBox="0 0 {CHAR_VIEW_W} {height}">
  <defs>
    <linearGradient id="shirt" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{shirt}"/><stop offset="100%" stop-color="{shirt_dark}"/></linearGradient>
    <linearGradient id="skin" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{skin}"/><stop offset="100%" stop-color="{skin_shade}"/></linearGradient>
    {pants_gradient}
  </defs>
  {lower_body}
  {torso}
  {arms}{prop_overlay}
  {neck}
  {head}
</svg>'''
    if action in ("walk_in_left", "walk_in_right", "carry_walk"):
        body = (f'<g transform="translate(0 {state["body_dy"]:.2f})">'
                f'{lower_body}{torso}{arms}{prop_overlay}{neck}{head}</g>')
        content = f'{shadow}\n  {body}'
    elif action == "jump_shock":
        ground = FULL_GROUND_Y if body_mode == "full" else 726
        body = (f'<g transform="translate(0 {state["body_dy"]:.2f}) '
                f'translate(0 {ground}) scale({state["scale_x"]:.3f} {state["scale_y"]:.3f}) '
                f'translate(0 -{ground})">{lower_body}{torso}{arms}{prop_overlay}{neck}{head}</g>')
        content = f'{shadow}\n  {body}'
    elif action == "lean_in":
        body = (f'<g transform="translate(0 {state["body_dy"]:.2f}) translate(280 760) '
                f'rotate({state["body_rot"]:.2f}) scale({state["body_scale"]:.3f}) translate(-280 -760)">'
                f'{torso}{arms}{prop_overlay}{neck}{head}</g>')
        content = f'{lower_body}\n  {body}'
    else:
        content = f'{lower_body}\n  {torso}{arms}{prop_overlay}{neck}{head}'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{CHAR_VIEW_W}" height="{height}" viewBox="0 0 {CHAR_VIEW_W} {height}">
  <defs>
    <linearGradient id="shirt" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{shirt}"/><stop offset="100%" stop-color="{shirt_dark}"/></linearGradient>
    <linearGradient id="skin" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{skin}"/><stop offset="100%" stop-color="{skin_shade}"/></linearGradient>
    {pants_gradient}
  </defs>
  {content}
</svg>'''


def character_svg(emotion="neutral", mouth="closed", blink=False, t=0.0, pose="neutral",
                  body_mode="half", appearance=None, action=None, action_t=0.0,
                  action_progress=0.0, prop=None):
    return _character_svg(emotion, mouth, blink, t, pose, body_mode, _character_style(appearance),
                          action, action_t, action_progress, prop=prop)


_CHAR_CACHE = {}


def render_character(emotion="neutral", mouth="closed", blink=False, t=0.0, render_width=600, pose="neutral",
                     body_mode="half", appearance=None, action=None, action_t=0.0,
                     action_progress=0.0, prop=None):
    """Return a cached RGBA pose; apply idle motion when compositing."""
    style = _character_style(appearance)
    held_prop = prop if prop in HELD_PROPS and body_mode != "reclining" else None
    if action in ACTIONS and body_mode != "reclining":
        view_height = FULL_CHAR_VIEW_H if body_mode == "full" else CHAR_VIEW_H
        height = round(render_width * view_height / CHAR_VIEW_W)
        svg = _character_svg(emotion, mouth, bool(blink), 0.0, pose, body_mode, style,
                             action, action_t, action_progress, prop=held_prop)
        return render_svg(svg, render_width, height)
    key = (emotion, mouth, bool(blink), pose, int(render_width), body_mode, style, held_prop)
    if key not in _CHAR_CACHE:
        view_height = FULL_CHAR_VIEW_H if body_mode == "full" else CHAR_VIEW_H
        height = round(render_width * view_height / CHAR_VIEW_W)
        svg = _character_svg(emotion, mouth, bool(blink), 0.0, pose, body_mode, style,
                             prop=held_prop)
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


TABLE_STATES = ("food_full", "food_half", "food_empty")
TABLE_LAYER_TOP = 1095


@lru_cache(maxsize=3)
def _table_prop_layer(state):
    """Warm foreground dining table with a plate that empties across the episode."""
    steam = ""
    if state != "food_empty":
        specs = ((482, 112), (540, 104), (598, 114))[:(2 if state == "food_half" else 3)]
        steam = "".join(
            f'<path d="M {x} {y} q -12 -14 0 -28 q 12 -14 0 -28" fill="none" stroke="#f8fafc" '
            f'stroke-width="6" stroke-linecap="round" opacity="0.55"/>' for x, y in specs)
    crumbs = food = ""
    if state == "food_full":
        fries = "".join(
            f'<rect x="{x}" y="{y}" width="16" height="68" rx="7" fill="#fbbf24" stroke="#d97706" '
            f'stroke-width="3" transform="rotate({r} {x + 8} {y + 34})"/>'
            for x, y, r in ((472, 126, -16), (492, 116, -5), (512, 120, 6), (532, 132, 16)))
        food = fries + '''
          <path d="M 428 202 Q 424 158 480 148 Q 536 140 558 172 Q 572 198 544 206 Q 480 216 428 202 Z" fill="#fffdf4" stroke="#e2d3b3" stroke-width="4"/>
          <g fill="none" stroke="#dbc9a3" stroke-width="3" stroke-linecap="round"><path d="M 452 178 q 6 -5 12 0 M 476 164 q 6 -5 12 0 M 502 182 q 6 -5 12 0 M 526 168 q 6 -5 12 0"/></g>
          <g transform="rotate(-18 604 178)">
            <rect x="628" y="164" width="36" height="15" rx="7" fill="#f5ead4" stroke="#d6c3a0" stroke-width="3"/>
            <path d="M 566 150 Q 606 138 634 162 Q 646 190 614 204 Q 574 212 562 184 Q 556 164 566 150 Z" fill="#d97706" stroke="#92400e" stroke-width="4"/>
            <path d="M 586 166 Q 606 158 622 170" fill="none" stroke="#fbbf24" stroke-width="5" stroke-linecap="round"/>
          </g>
          <circle cx="548" cy="198" r="7" fill="#22c55e"/><circle cx="564" cy="204" r="6" fill="#16a34a"/>'''
    elif state == "food_half":
        food = '''
          <rect x="458" y="132" width="15" height="64" rx="7" fill="#fbbf24" stroke="#d97706" stroke-width="3" transform="rotate(-12 465 164)"/>
          <rect x="478" y="122" width="15" height="70" rx="7" fill="#fbbf24" stroke="#d97706" stroke-width="3" transform="rotate(4 485 157)"/>
          <path d="M 426 200 Q 424 166 466 156 Q 506 150 520 174 Q 528 196 506 204 Q 462 212 426 200 Z" fill="#fffdf4" stroke="#e2d3b3" stroke-width="4"/>
          <g fill="none" stroke="#dbc9a3" stroke-width="3" stroke-linecap="round"><path d="M 446 180 q 6 -5 12 0 M 472 168 q 6 -5 12 0 M 494 184 q 6 -5 12 0"/></g>
          <path d="M 512 168 Q 538 152 554 176 Q 558 198 536 204 Q 514 204 508 186 Z" fill="#d97706" stroke="#92400e" stroke-width="4"/>
          <path d="M 524 174 Q 538 168 546 178" fill="none" stroke="#fbbf24" stroke-width="4" stroke-linecap="round"/>
          <circle cx="556" cy="206" r="4" fill="#d6b284"/><circle cx="580" cy="196" r="3" fill="#c9a273"/>'''
    else:
        crumbs = '''<g fill="#c9a273"><circle cx="480" cy="188" r="5"/><circle cx="512" cy="204" r="4"/><circle cx="566" cy="192" r="5"/><circle cx="600" cy="206" r="3.5"/><circle cx="546" cy="176" r="3"/></g>
          <g fill="#a9794a"><circle cx="596" cy="178" r="3"/><circle cx="466" cy="204" r="3"/></g>'''
        food = '''
          <g transform="rotate(-30 546 190)">
            <path d="M 454 190 H 598" stroke="#64748b" stroke-width="15" stroke-linecap="round"/>
            <path d="M 454 190 H 598" stroke="#e2e8f0" stroke-width="9" stroke-linecap="round"/>
            <path d="M 598 190 L 622 177 M 598 190 L 624 190 M 598 190 L 622 203" stroke="#64748b" stroke-width="13" stroke-linecap="round"/>
            <path d="M 598 190 L 620 178 M 598 190 L 622 190 M 598 190 L 620 202" stroke="#e2e8f0" stroke-width="8" stroke-linecap="round"/>
          </g>
          <g transform="rotate(26 534 190)">
            <path d="M 462 190 H 606" stroke="#64748b" stroke-width="15" stroke-linecap="round"/>
            <path d="M 462 190 H 606" stroke="#cbd5e1" stroke-width="9" stroke-linecap="round"/>
            <ellipse cx="450" cy="190" rx="21" ry="15" fill="#cbd5e1" stroke="#64748b" stroke-width="4"/>
          </g>'''
    art = f'''<defs>
      <linearGradient id="tableTop" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#c97b3d"/><stop offset="100%" stop-color="#a85f2b"/></linearGradient>
      <linearGradient id="tableFront" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#8a4b22"/><stop offset="100%" stop-color="#5f3016"/></linearGradient>
    </defs>
    <ellipse cx="540" cy="212" rx="172" ry="48" fill="#000000" opacity="0.18"/>
    <path d="M 88 145 H 992 L 1080 225 H 0 Z" fill="url(#tableTop)" stroke="#7c3f18" stroke-width="5" stroke-linejoin="round"/>
    <path d="M 88 145 H 992" stroke="#e7a467" stroke-width="5" opacity="0.65" stroke-linecap="round"/>
    <path d="M 0 225 H 1080 V 288 Q 1080 298 1070 298 H 10 Q 0 298 0 288 Z" fill="url(#tableFront)"/>
    <path d="M 0 225 H 1080 V 239 H 0 Z" fill="#b86f38" opacity="0.85"/>
    <g stroke="#4f2812" stroke-width="3" opacity="0.4" stroke-linecap="round"><path d="M 120 264 H 380 M 700 264 H 960 M 260 278 H 520 M 620 278 H 860"/></g>
    <ellipse cx="540" cy="190" rx="155" ry="44" fill="#f8fafc" stroke="#b8c4d4" stroke-width="5"/>
    <ellipse cx="540" cy="192" rx="122" ry="31" fill="#e9eef5" stroke="#d2dbe6" stroke-width="3"/>
    {food}{crumbs}{steam}'''
    return render_svg(_svg(1080, 300, art))


def draw_table_prop(frame, state):
    if state not in TABLE_STATES:
        return
    frame.alpha_composite(_table_prop_layer(state), (0, TABLE_LAYER_TOP))


PROP_BASE_CHAR_WIDTH = 600.0
FLOOR_PROP_BASELINES = {"cardboard_boxes": 304, "wardrobe": 476}


def character_ground_y(char_top, char_height, body_mode="half"):
    """Floor contact Y for a composited character in output pixels."""
    if body_mode == "full":
        return char_top + round(char_height * FULL_GROUND_Y / FULL_CHAR_VIEW_H)
    return char_top + round(char_height * 742 / CHAR_VIEW_H)


def _cardboard_boxes_art():
    w, h = 300, 320
    art = '''<defs>
      <linearGradient id="box1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#d29a5c"/><stop offset="100%" stop-color="#b97942"/></linearGradient>
      <linearGradient id="box2" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#c68a50"/><stop offset="100%" stop-color="#aa6d3a"/></linearGradient>
      <linearGradient id="box3" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#d8a267"/><stop offset="100%" stop-color="#be8048"/></linearGradient>
    </defs>
    <ellipse cx="150" cy="304" rx="132" ry="16" fill="#000000" opacity="0.22"/>
    <rect x="20" y="190" width="260" height="114" rx="7" fill="url(#box1)" stroke="#7c4a22" stroke-width="5"/>
    <path d="M 20 212 H 280" stroke="#8f5a2f" stroke-width="4" opacity="0.7"/>
    <rect x="129" y="190" width="42" height="62" rx="2" fill="#efd9ad" opacity="0.92"/>
    <path d="M 150 252 V 300" stroke="#efd9ad" stroke-width="26" opacity="0.35"/>
    <rect x="38" y="250" width="54" height="34" rx="4" fill="#f5ead4" stroke="#b08958" stroke-width="3" opacity="0.9"/>
    <path d="M 47 262 H 80 M 47 271 H 72" stroke="#b08958" stroke-width="3" stroke-linecap="round" opacity="0.75"/>
    <path d="M 238 230 l 0 26 m -10 -9 l 10 -10 l 10 10" fill="none" stroke="#8c572c" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="0.75"/>
    <rect x="48" y="102" width="204" height="92" rx="7" fill="url(#box2)" stroke="#7c4a22" stroke-width="5"/>
    <path d="M 48 122 H 252" stroke="#8f5a2f" stroke-width="4" opacity="0.7"/>
    <rect x="133" y="102" width="34" height="52" rx="2" fill="#f1ddb4" opacity="0.92"/>
    <path d="M 62 156 H 108" stroke="#8f5a2f" stroke-width="4" stroke-linecap="round" opacity="0.6"/>
    <rect x="176" y="146" width="52" height="30" rx="4" fill="#f5ead4" stroke="#b08958" stroke-width="3" opacity="0.88"/>
    <path d="M 185 157 H 217 M 185 166 H 210" stroke="#b08958" stroke-width="3" stroke-linecap="round" opacity="0.75"/>
    <rect x="74" y="24" width="152" height="82" rx="7" fill="url(#box3)" stroke="#7c4a22" stroke-width="5"/>
    <path d="M 74 42 H 226" stroke="#8f5a2f" stroke-width="4" opacity="0.7"/>
    <rect x="134" y="24" width="32" height="46" rx="2" fill="#f1ddb4" opacity="0.92"/>
    <path d="M 94 72 H 124" stroke="#8f5a2f" stroke-width="4" stroke-linecap="round" opacity="0.55"/>
    <path d="M 196 58 l 0 22 m -8 -8 l 8 -8 l 8 8" fill="none" stroke="#8c572c" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.7"/>'''
    return w, h, art


def _wardrobe_art():
    w, h = 240, 484
    art = '''<defs>
      <linearGradient id="wdBody" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#b97a3a"/><stop offset="100%" stop-color="#8a5528"/></linearGradient>
      <linearGradient id="wdDoor" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#c98a4c"/><stop offset="100%" stop-color="#9b6233"/></linearGradient>
      <linearGradient id="wdPanel" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#b8783c"/><stop offset="100%" stop-color="#8f582b"/></linearGradient>
    </defs>
    <ellipse cx="120" cy="468" rx="106" ry="13" fill="#000000" opacity="0.22"/>
    <rect x="18" y="12" width="204" height="28" rx="7" fill="#c98a4c" stroke="#4f2b16" stroke-width="5"/>
    <path d="M 30 22 H 210" stroke="#e2ad73" stroke-width="4" stroke-linecap="round" opacity="0.5"/>
    <rect x="28" y="34" width="184" height="426" rx="6" fill="url(#wdBody)" stroke="#4f2b16" stroke-width="6"/>
    <rect x="42" y="54" width="74" height="386" rx="4" fill="url(#wdDoor)" stroke="#5f361d" stroke-width="4"/>
    <rect x="124" y="54" width="74" height="386" rx="4" fill="url(#wdDoor)" stroke="#5f361d" stroke-width="4"/>
    <rect x="52" y="68" width="54" height="164" rx="4" fill="url(#wdPanel)" stroke="#6b3e20" stroke-width="3"/>
    <rect x="52" y="242" width="54" height="176" rx="4" fill="url(#wdPanel)" stroke="#6b3e20" stroke-width="3"/>
    <rect x="134" y="68" width="54" height="164" rx="4" fill="url(#wdPanel)" stroke="#6b3e20" stroke-width="3"/>
    <rect x="134" y="242" width="54" height="176" rx="4" fill="url(#wdPanel)" stroke="#6b3e20" stroke-width="3"/>
    <g stroke="#6b3e20" stroke-width="3" opacity="0.35" stroke-linecap="round">
      <path d="M 62 92 V 206 M 70 110 V 190 M 146 84 V 212 M 154 102 V 196"/>
      <path d="M 64 270 V 390 M 74 286 V 372 M 148 262 V 398 M 158 282 V 380"/>
      <path d="M 36 58 V 438 M 206 66 V 430"/>
    </g>
    <path d="M 120 50 V 442" stroke="#4f2b16" stroke-width="4" opacity="0.85"/>
    <rect x="108" y="236" width="8" height="38" rx="4" fill="#f5c76d" stroke="#7c4a22" stroke-width="2.5"/>
    <rect x="124" y="236" width="8" height="38" rx="4" fill="#f5c76d" stroke="#7c4a22" stroke-width="2.5"/>
    <rect x="24" y="452" width="192" height="18" rx="5" fill="#7c4a22" stroke="#4f2b16" stroke-width="4"/>
    <rect x="40" y="468" width="18" height="8" rx="3" fill="#5f361d"/>
    <rect x="182" y="468" width="18" height="8" rx="3" fill="#5f361d"/>'''
    return w, h, art


@lru_cache(maxsize=4)
def _floor_prop_layer(prop):
    if prop == "cardboard_boxes":
        w, h, art = _cardboard_boxes_art()
    elif prop == "wardrobe":
        w, h, art = _wardrobe_art()
    else:
        return None
    return render_svg(_svg(w, h, art))


def draw_scene_prop(frame, prop, center_x, ground_y, char_width=PROP_BASE_CHAR_WIDTH,
                    bounds=None, clip_box=None):
    """Composite a floor-standing prop beside the active character."""
    if prop not in FLOOR_PROPS:
        return
    layer = _floor_prop_layer(prop)
    if layer is None:
        return
    scale = max(0.1, float(char_width) / PROP_BASE_CHAR_WIDTH)
    if abs(scale - 1.0) > 1e-3:
        size = (max(1, round(layer.width * scale)), max(1, round(layer.height * scale)))
        layer = layer.resize(size, Image.LANCZOS)
    baseline = FLOOR_PROP_BASELINES[prop] * scale
    left, right = bounds if bounds is not None else (0, frame.width)
    half_w = layer.width / 2.0
    margin = 6.0
    if right - half_w - margin <= left + half_w + margin:
        anchor_x = (left + right) / 2.0
    else:
        side = 1.0 if right - center_x >= center_x - left else -1.0
        anchor_x = center_x + side * (0.58 * float(char_width))
        anchor_x = min(right - half_w - margin, max(left + half_w + margin, anchor_x))
    x = int(round(anchor_x - layer.width / 2.0))
    y = int(round(float(ground_y) - baseline))
    if clip_box is None:
        clip_box = (0, 0, frame.width, frame.height)
    _composite_in_panel(frame, layer, x, y, clip_box)


SPLIT_STAGE_TOP, SPLIT_STAGE_BOTTOM = 336, 1362
SPLIT_PANEL_W = 536
SPLIT_RIGHT_X = 544
SPLIT_DIVIDER_X = 540
SPLIT_DESK_Y = 1008
SPLIT_HERO_W, SPLIT_HERO_X, SPLIT_HERO_FEET_Y = 416, 264, 1322
SPLIT_SCAMMER_W, SPLIT_SCAMMER_X, SPLIT_SCAMMER_TOP = 392, 862, 510
SPLIT_LAPTOP_X, SPLIT_LAPTOP_Y = 630, 862


def _composite_in_panel(frame, layer, x, y, clip_box):
    """Alpha-composite a character layer clipped to its split-call panel."""
    left, top, right, bottom = clip_box
    src_left = max(0, left - x)
    src_top = max(0, top - y)
    src_right = min(layer.width, right - x)
    src_bottom = min(layer.height, bottom - y)
    if src_right <= src_left or src_bottom <= src_top:
        return
    if src_left or src_top or src_right < layer.width or src_bottom < layer.height:
        layer = layer.crop((src_left, src_top, src_right, src_bottom))
        x, y = x + src_left, y + src_top
    frame.alpha_composite(layer, (x, y))


def _split_left_home():
    w, h = SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM - SPLIT_STAGE_TOP
    stripes = "".join(f'<path d="M {x} 0 V 800"/>' for x in range(26, w, 48))
    art = f'''<defs>
      <linearGradient id="lw" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f9ead4"/><stop offset="60%" stop-color="#efd2b0"/>
        <stop offset="100%" stop-color="#dfb187"/>
      </linearGradient>
      <linearGradient id="lf" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#bd7c4a"/><stop offset="100%" stop-color="#88522d"/>
      </linearGradient>
      <radialGradient id="lglow" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#ffe9a8" stop-opacity=".62"/>
        <stop offset="100%" stop-color="#ffe9a8" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="art" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f7c58f"/><stop offset="100%" stop-color="#e88b72"/>
      </linearGradient>
    </defs>
    <rect width="{w}" height="{h}" fill="url(#lw)"/>
    <g stroke="#ffffff" stroke-width="2" opacity=".13">{stripes}</g>
    <rect x="344" y="74" width="150" height="162" rx="10" fill="#6b4328" stroke="#4d2f1c" stroke-width="6"/>
    <rect x="357" y="87" width="124" height="136" rx="4" fill="url(#art)"/>
    <circle cx="443" cy="124" r="19" fill="#fff2be" opacity=".9"/>
    <path d="M357 190 L392 150 L420 178 L448 144 L481 186 V223 H357 Z" fill="#8d5a3f" opacity=".85"/>
    <path d="M357 206 L402 176 L432 198 L466 174 L481 190 V223 H357 Z" fill="#6d4430" opacity=".8"/>
    <ellipse cx="456" cy="196" rx="80" ry="132" fill="url(#lglow)"/>
    <rect x="468" y="258" width="8" height="666" rx="4" fill="#5b3a22"/>
    <ellipse cx="472" cy="924" rx="46" ry="12" fill="#4a2f1e"/>
    <path d="M438 134 H506 L524 258 H420 Z" fill="#f5c76d" stroke="#cf923f" stroke-width="5" stroke-linejoin="round"/>
    <path d="M450 140 L444 252 M472 138 V255 M494 140 L502 252" stroke="#e1a84e" stroke-width="3" opacity=".65"/>
    <rect x="0" y="800" width="{w}" height="16" fill="#fff0db" opacity=".75"/>
    <rect x="0" y="814" width="{w}" height="{h - 814}" fill="url(#lf)"/>
    <g stroke="#6f4122" stroke-width="3" opacity=".35">
      <path d="M0 870 H536 M0 934 H536 M0 1000 H536"/>
      <path d="M90 814 L60 1026 M230 814 L214 1026 M366 814 L390 1026 M486 814 L500 1026"/>
    </g>
    <ellipse cx="266" cy="972" rx="214" ry="44" fill="#f0c9a4" opacity=".65"/>
    <ellipse cx="266" cy="972" rx="186" ry="34" fill="none" stroke="#d99a6c" stroke-width="6" opacity=".7"/>
    <rect x="30" y="656" width="476" height="164" rx="52" fill="#b96348"/>
    <rect x="18" y="714" width="72" height="184" rx="32" fill="#a9523a"/>
    <rect x="446" y="714" width="72" height="184" rx="32" fill="#a9523a"/>
    <rect x="86" y="760" width="174" height="104" rx="28" fill="#cf7b5d"/>
    <rect x="272" y="760" width="174" height="104" rx="28" fill="#cf7b5d"/>
    <rect x="80" y="846" width="376" height="34" rx="14" fill="#a44d36"/>
    <rect x="106" y="878" width="22" height="42" rx="6" fill="#5e3524"/>
    <rect x="408" y="878" width="22" height="42" rx="6" fill="#5e3524"/>
    <path d="M106 708 Q142 678 188 706 Q194 760 150 784 Q100 766 106 708 Z" fill="#e8b36e" opacity=".95"/>
    <path d="M380 728 Q418 698 458 728 Q462 778 422 800 Q382 782 380 728 Z" fill="#dfa25f" opacity=".9"/>
    <ellipse cx="68" cy="900" rx="50" ry="12" fill="#6d3f24"/>
    <rect x="62" y="900" width="12" height="72" fill="#6d3f24"/>
    <ellipse cx="68" cy="974" rx="38" ry="9" fill="#5d351f"/>
    <rect x="46" y="870" width="38" height="30" rx="5" fill="#f2e3ce"/>
    <path d="M84 878 q 18 2 0 16" fill="none" stroke="#f2e3ce" stroke-width="5"/>
    <path d="M54 866 q 6 -8 0 -15 M66 864 q 6 -8 0 -15" stroke="#fff7ec" stroke-width="3" fill="none" opacity=".55" stroke-linecap="round"/>'''
    return render_svg(_svg(w, h, art))


def _split_right_wall():
    w, h = SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM - SPLIT_STAGE_TOP
    slats = "".join(f'<rect x="{x}" y="0" width="34" height="{h}" fill="#ffffff" opacity=".025"/>'
                    for x in range(18, w, 88))
    rows = "".join(
        f'<rect x="44" y="{180 + i * 20}" width="{116 - (i % 3) * 20}" height="8" rx="3" '
        f'fill="{"#5eead4" if i != 1 else "#f87171"}" opacity="{0.5 - i * 0.04:.2f}"/>'
        for i in range(5))
    art = f'''<defs>
      <linearGradient id="rw" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#26344a"/><stop offset="55%" stop-color="#172133"/>
        <stop offset="100%" stop-color="#0b1220"/>
      </linearGradient>
      <radialGradient id="rred" cx="380" cy="250" r="155" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#ef4444" stop-opacity=".55"/>
        <stop offset="60%" stop-color="#ef4444" stop-opacity=".18"/>
        <stop offset="100%" stop-color="#ef4444" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="ramber" cx="132" cy="300" r="132" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stop-color="#f59e0b" stop-opacity=".34"/>
        <stop offset="100%" stop-color="#f59e0b" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="{w}" height="{h}" fill="url(#rw)"/>
    {slats}
    <rect width="{w}" height="{h}" fill="url(#rred)"/>
    <rect width="{w}" height="{h}" fill="url(#ramber)"/>
    <rect x="514" y="140" width="5" height="470" fill="#ef4444" opacity=".35"/>
    <path d="M0 612 H536" stroke="#334155" stroke-width="3" opacity=".5"/>
    <rect x="26" y="132" width="158" height="152" rx="12" fill="#070d18" stroke="#334155" stroke-width="5"/>
    <rect x="36" y="144" width="138" height="126" rx="5" fill="#0b1626"/>
    <rect x="44" y="154" width="122" height="16" rx="4" fill="#ef4444" opacity=".55"/>
    {rows}
    <rect x="94" y="284" width="22" height="24" fill="#1e293b"/>
    <rect x="62" y="306" width="86" height="10" rx="4" fill="#1e293b"/>
    <g transform="translate(436 108)">
      <rect x="-12" y="-56" width="24" height="24" rx="5" fill="#334155"/>
      <circle cx="0" cy="0" r="44" fill="#ef4444" opacity=".16"/>
      <circle cx="0" cy="0" r="30" fill="#7f1d1d" stroke="#f87171" stroke-width="4"/>
      <circle cx="0" cy="0" r="18" fill="#ef4444"/>
      <circle cx="-6" cy="-6" r="6" fill="#fecaca" opacity=".85"/>
      <path d="M-60 -20 l-18 -11 M60 -20 l18 -11 M-64 0 h-20 M64 0 h20" stroke="#f59e0b" stroke-width="5" stroke-linecap="round" opacity=".75"/>
    </g>'''
    return render_svg(_svg(w, h, art))


def _split_desk():
    w, h = SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM - SPLIT_DESK_Y
    art = f'''<defs>
      <linearGradient id="dt" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#3d4b61"/><stop offset="100%" stop-color="#1e293b"/>
      </linearGradient>
      <linearGradient id="df" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#172235"/><stop offset="100%" stop-color="#080d17"/>
      </linearGradient>
    </defs>
    <rect x="0" y="0" width="{w}" height="56" fill="url(#dt)"/>
    <rect x="0" y="0" width="{w}" height="4" fill="#94a3b8" opacity=".6"/>
    <rect x="0" y="50" width="{w}" height="6" fill="#0b1220" opacity=".7"/>
    <rect x="0" y="56" width="{w}" height="{h - 56}" fill="url(#df)"/>
    <rect x="0" y="56" width="{w}" height="4" fill="#f59e0b" opacity=".35"/>
    <rect x="58" y="116" width="184" height="112" rx="12" fill="#111b2e" stroke="#2b3a52" stroke-width="3"/>
    <rect x="298" y="116" width="184" height="112" rx="12" fill="#111b2e" stroke="#2b3a52" stroke-width="3"/>
    <rect x="130" y="164" width="40" height="8" rx="4" fill="#475569"/>
    <rect x="370" y="164" width="40" height="8" rx="4" fill="#475569"/>
    <path d="M0 268 H536 M0 318 H536" stroke="#243147" stroke-width="2" opacity=".55"/>'''
    return render_svg(_svg(w, h, art))


@lru_cache(maxsize=1)
def _split_bedroom_back():
    w, h = SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM - SPLIT_STAGE_TOP
    stripes = "".join(f'<path d="M {x} 0 V 744"/>' for x in range(28, w, 52))
    art = f'''<defs>
      <linearGradient id="bdw" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f6e8d4"/><stop offset="60%" stop-color="#edd4b6"/>
        <stop offset="100%" stop-color="#dcb78f"/>
      </linearGradient>
      <linearGradient id="bdsky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#7dd3fc"/><stop offset="100%" stop-color="#e0f2fe"/>
      </linearGradient>
      <linearGradient id="bdwood" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#b07243"/><stop offset="100%" stop-color="#774724"/>
      </linearGradient>
    </defs>
    <rect width="{w}" height="{h}" fill="url(#bdw)"/>
    <g stroke="#ffffff" stroke-width="2" opacity=".12">{stripes}</g>
    <rect x="0" y="740" width="{w}" height="16" fill="#fff4e2" opacity=".8"/>
    <rect x="326" y="56" width="194" height="238" rx="14" fill="url(#bdwood)" stroke="#4d2f1c" stroke-width="6"/>
    <rect x="340" y="70" width="166" height="210" rx="6" fill="url(#bdsky)"/>
    <circle cx="470" cy="108" r="17" fill="#fff7cc"/>
    <ellipse cx="392" cy="140" rx="36" ry="12" fill="#ffffff" opacity=".9"/>
    <path d="M340 236 Q376 192 414 224 T506 202 V280 H340Z" fill="#86efac" opacity=".55"/>
    <path d="M340 254 Q392 218 438 246 T506 232 V280 H340Z" fill="#4ade80" opacity=".45"/>
    <path d="M423 70 V280 M340 176 H506" stroke="#f8fafc" stroke-width="8" opacity=".8"/>
    <path d="M354 82 L390 116" stroke="#ffffff" stroke-width="7" opacity=".28"/>
    <path d="M312 46 Q336 112 324 198 Q318 252 334 292 L304 292 Q312 208 300 138 Q294 86 312 46Z" fill="#c08457"/>
    <path d="M534 46 Q510 112 522 198 Q528 252 512 292 L542 292 V46Z" fill="#c08457"/>
    <rect x="318" y="286" width="210" height="16" rx="7" fill="#8b5a34"/>
    <rect x="86" y="300" width="104" height="452" rx="26" fill="url(#bdwood)" stroke="#5f3b20" stroke-width="6"/>
    <rect x="100" y="318" width="76" height="416" rx="20" fill="#a97144"/>
    <g fill="#7a4b28" opacity=".5">
      <circle cx="138" cy="380" r="5"/><circle cx="138" cy="470" r="5"/>
      <circle cx="138" cy="560" r="5"/><circle cx="138" cy="650" r="5"/>
    </g>
    <rect x="0" y="530" width="86" height="218" rx="10" fill="url(#bdwood)" stroke="#5f3b20" stroke-width="5"/>
    <rect x="0" y="516" width="94" height="22" rx="8" fill="#a97144"/>
    <rect x="16" y="584" width="54" height="48" rx="6" fill="#a97144" stroke="#6b4328" stroke-width="3"/>
    <circle cx="43" cy="608" r="5" fill="#f5c76d"/>
    <rect x="10" y="748" width="16" height="42" rx="5" fill="#5f3b20"/>
    <rect x="60" y="748" width="16" height="42" rx="5" fill="#5f3b20"/>
    <rect x="12" y="478" width="64" height="40" rx="10" fill="#1e293b" stroke="#0f172a" stroke-width="4"/>
    <rect x="19" y="485" width="50" height="26" rx="5" fill="#bae6fd"/>
    <circle cx="28" cy="472" r="7" fill="#1e293b"/><circle cx="60" cy="472" r="7" fill="#1e293b"/>
    <path d="M36 498 L44 489 M44 498 L44 489" stroke="#0f172a" stroke-width="3" stroke-linecap="round"/>
    <rect x="20" y="518" width="8" height="6" fill="#1e293b"/><rect x="60" y="518" width="8" height="6" fill="#1e293b"/>
    <rect x="86" y="700" width="450" height="228" rx="34" fill="#7c4a2a"/>
    <rect x="94" y="700" width="442" height="142" rx="42" fill="#f8f1e3" stroke="#d9c3a4" stroke-width="5"/>
    <rect x="94" y="816" width="442" height="62" rx="18" fill="#e9d8bd"/>
    <rect x="112" y="890" width="24" height="52" rx="8" fill="#5f3b20"/>
    <rect x="500" y="890" width="24" height="52" rx="8" fill="#5f3b20"/>
    <path d="M116 660 Q206 616 330 656 Q362 690 338 748 Q222 782 106 746 Q80 704 116 660Z"
          fill="#fffaf0" stroke="#dcc6a5" stroke-width="5"/>
    <path d="M144 686 Q228 660 314 690" stroke="#ead9c0" stroke-width="4" fill="none" opacity=".8"/>
    <rect x="0" y="916" width="{w}" height="110" fill="#a66b42"/>
    <g stroke="#84502f" stroke-width="3" opacity=".45">
      <path d="M0 940 H536 M0 966 H536 M0 992 H536"/>
      <path d="M70 916 V1026 M220 916 V1026 M370 916 V1026 M500 916 V1026"/>
    </g>
    <ellipse cx="300" cy="1002" rx="248" ry="28" fill="#c98a5b" opacity=".55"/>'''
    return render_svg(_svg(w, h, art))


@lru_cache(maxsize=1)
def _split_bedroom_blanket():
    w, h = SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM - SPLIT_STAGE_TOP
    art = f'''<defs>
      <linearGradient id="bdq" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#60c5e8"/><stop offset="55%" stop-color="#3b82c4"/>
        <stop offset="100%" stop-color="#24468f"/>
      </linearGradient>
    </defs>
    <path d="M100 838 Q170 806 242 828 Q316 852 392 814 Q456 786 536 816 V946 Q424 980 308 954
             Q184 986 96 950 Q76 900 100 838Z" fill="url(#bdq)" stroke="#1d3b74" stroke-width="7"/>
    <path d="M162 842 Q142 894 150 948 M278 850 Q264 902 270 960 M404 826 Q430 876 418 952
             M482 822 Q506 876 494 944" fill="none" stroke="#b9ecff" stroke-width="6"
          opacity=".32" stroke-dasharray="13 11"/>
    <path d="M104 840 Q180 812 252 832 Q330 856 402 818 Q464 792 534 818"
          fill="none" stroke="#e7fbff" stroke-width="9" opacity=".6"/>
    <path d="M100 838 Q150 872 142 912 L118 954 Q92 910 100 838Z" fill="#8fe6ff" opacity=".9"/>
    <path d="M100 838 Q132 868 130 910" fill="none" stroke="#ffffff" stroke-width="7" opacity=".5"/>'''
    return render_svg(_svg(w, h, art))


@lru_cache(maxsize=1)
def _split_street_back():
    w, h = SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM - SPLIT_STAGE_TOP
    clouds = "".join(
        f'<g opacity=".92" transform="translate({x} {y})"><ellipse rx="52" ry="21" fill="#ffffff"/>'
        f'<ellipse cx="38" cy="6" rx="38" ry="16" fill="#ffffff"/>'
        f'<ellipse cx="-38" cy="7" rx="31" ry="14" fill="#ffffff"/></g>'
        for x, y in ((92, 96), (286, 48), (430, 154)))
    bushes = "".join(
        f'<g transform="translate({x} 772)"><circle cx="0" cy="0" r="34" fill="#15803d"/>'
        f'<circle cx="-26" cy="12" r="26" fill="#166534"/>'
        f'<circle cx="27" cy="10" r="25" fill="#22c55e"/></g>'
        for x in (34, 76, 488, 520))
    bars = "".join(f'<rect x="{x}" y="596" width="8" height="196" rx="3" fill="#334155"/>'
                   for x in range(322, 492, 24))
    art = f'''<defs>
      <linearGradient id="stsky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#0ea5e9"/><stop offset="55%" stop-color="#7dd3fc"/>
        <stop offset="100%" stop-color="#e0f2fe"/>
      </linearGradient>
      <linearGradient id="stwall" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#efe0c4"/><stop offset="100%" stop-color="#c9ad83"/>
      </linearGradient>
      <linearGradient id="stwalk" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#d7dee7"/><stop offset="100%" stop-color="#aeb9c7"/>
      </linearGradient>
      <radialGradient id="stlamp" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#fef3c7" stop-opacity=".85"/>
        <stop offset="100%" stop-color="#fef3c7" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="{w}" height="{h}" fill="url(#stsky)"/>
    <circle cx="430" cy="72" r="34" fill="#fff7cc"/>
    <circle cx="430" cy="72" r="62" fill="#fff7cc" opacity=".22"/>
    {clouds}
    <path d="M0 560 Q80 510 156 548 T332 532 Q430 510 536 552 V620 H0Z" fill="#86efac" opacity=".6"/>
    <rect x="0" y="602" width="{w}" height="190" fill="url(#stwall)"/>
    <rect x="0" y="590" width="{w}" height="16" rx="5" fill="#b49064"/>
    <g stroke="#b99b72" stroke-width="3" opacity=".55">
      <path d="M0 646 H536 M0 698 H536 M0 750 H536"/>
      <path d="M58 606 V792 M126 606 V792 M194 606 V792 M262 606 V792"/>
    </g>
    <rect x="300" y="584" width="214" height="214" rx="8" fill="#7f8fa6" opacity=".35"/>
    {bars}
    <path d="M310 790 V600 Q402 548 494 600 V790" fill="none" stroke="#334155" stroke-width="9"/>
    <circle cx="480" cy="700" r="7" fill="#facc15"/>
    {bushes}
    <rect x="0" y="786" width="{w}" height="214" fill="url(#stwalk)"/>
    <g stroke="#94a3b8" stroke-width="3" opacity=".7">
      <path d="M0 832 H536 M0 884 H536 M0 940 H536 M0 992 H536"/>
      <path d="M46 790 L18 1000 M148 790 L134 1000 M256 790 L260 1000 M362 790 L382 1000 M466 790 L500 1000"/>
    </g>
    <rect x="0" y="1000" width="{w}" height="10" fill="#7c8796"/>
    <rect x="0" y="1010" width="{w}" height="16" fill="#556070"/>
    <g>
      <rect x="40" y="236" width="12" height="656" rx="6" fill="#334155"/>
      <rect x="18" y="880" width="56" height="14" rx="7" fill="#1e293b"/>
      <path d="M46 242 Q46 206 84 206" fill="none" stroke="#334155" stroke-width="12" stroke-linecap="round"/>
      <ellipse cx="98" cy="212" rx="52" ry="52" fill="url(#stlamp)"/>
      <path d="M82 190 H114 L124 224 H72Z" fill="#1e293b" stroke="#0f172a" stroke-width="4" stroke-linejoin="round"/>
      <rect x="86" y="220" width="24" height="12" rx="4" fill="#fef3c7"/>
    </g>
    <path d="M0 810 Q30 780 62 812 Q94 780 126 812" fill="none" stroke="#16a34a" stroke-width="22" stroke-linecap="round"/>
    <path d="M410 812 Q434 786 460 812 Q486 786 514 812" fill="none" stroke="#16a34a" stroke-width="22" stroke-linecap="round"/>'''
    return render_svg(_svg(w, h, art))


def _split_laptop():
    w, h = 300, 210
    rows = "".join(
        f'<rect x="78" y="{60 + i * 18}" width="{130 - (i % 3) * 26}" height="8" rx="3" '
        f'fill="{"#a5f3fc" if i != 2 else "#fca5a5"}" opacity="{0.68 - i * 0.07:.2f}"/>'
        for i in range(4))
    art = f'''<defs>
      <radialGradient id="lpg" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#67e8f9" stop-opacity=".34"/>
        <stop offset="100%" stop-color="#67e8f9" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="lps" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#0e7490"/><stop offset="100%" stop-color="#082f49"/>
      </linearGradient>
    </defs>
    <ellipse cx="145" cy="98" rx="140" ry="92" fill="url(#lpg)"/>
    <rect x="57" y="20" width="176" height="132" rx="10" fill="#1e293b" stroke="#475569" stroke-width="4"/>
    <rect x="67" y="30" width="156" height="112" rx="4" fill="url(#lps)"/>
    <rect x="77" y="40" width="62" height="10" rx="4" fill="#a5f3fc" opacity=".85"/>
    <rect x="187" y="40" width="26" height="10" rx="4" fill="#f87171" opacity=".9"/>
    {rows}
    <rect x="78" y="118" width="134" height="16" rx="4" fill="#7f1d1d" stroke="#f87171" stroke-width="2" opacity=".9"/>
    <path d="M39 154 H251 L270 174 Q272 180 264 180 H26 Q18 180 20 174 Z" fill="#334155" stroke="#64748b" stroke-width="3"/>
    <path d="M52 158 H238 L248 168 H42 Z" fill="#0f172a" opacity=".8"/>
    <rect x="136" y="172" width="28" height="4" rx="2" fill="#94a3b8" opacity=".6"/>'''
    return render_svg(_svg(w, h, art))


def _split_divider():
    h = SPLIT_STAGE_BOTTOM - SPLIT_STAGE_TOP
    art = f'''<rect x="7" y="0" width="10" height="{h}" fill="#38bdf8" opacity=".2"/>
    <rect x="8" y="0" width="8" height="{h}" fill="#e0f2fe"/>
    <rect x="8" y="0" width="3" height="{h}" fill="#ffffff" opacity=".9"/>
    <rect x="13" y="0" width="3" height="{h}" fill="#7dd3fc" opacity=".85"/>'''
    return render_svg(_svg(24, h, art))


@lru_cache(maxsize=1)
def _split_on_call_badge():
    font = _font(20)
    label = "ON CALL"
    text_w = math.ceil(font.getlength(label))
    w, h = 53 + text_w, 38
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((1, 1, w - 2, h - 2), radius=(h - 2) // 2,
                           fill=(8, 13, 24, 232), outline=(125, 211, 252, 130), width=2)
    draw.ellipse((16, 14, 26, 24), fill=(248, 113, 113, 255))
    draw.text((37, h // 2 - 1), label, font=font, fill=(224, 242, 254, 255), anchor="lm")
    return img


@lru_cache(maxsize=1)
def _split_call_layers():
    return (_split_left_home(), _split_right_wall(), _split_desk(),
            _split_laptop(), _split_divider(), _split_on_call_badge())


def _draw_bedroom_peek(frame, appearance, t, emotion, mouth, action=None, progress=0.0):
    """Draw the caller's friend peeking through the bedroom window glass."""
    face = render_character(emotion, mouth, blink_at(t + 0.4), render_width=200,
                            body_mode="half", appearance=appearance,
                            action=action, action_t=t, action_progress=progress)
    face = face.crop((30, 10, 170, 220))
    x = 350 + (int(action_offset(action, progress, t)) if action else 0)
    y = SPLIT_STAGE_TOP + 70
    _composite_in_panel(frame, face, x, y,
                        (0, SPLIT_STAGE_TOP, SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM))
    glass = Image.new("RGBA", (166, 210), (125, 211, 252, 34))
    frame.alpha_composite(glass, (340, y))
    draw = ImageDraw.Draw(frame, "RGBA")
    draw.line((423, y, 423, y + 210), fill=(248, 250, 252, 225), width=8)
    draw.line((340, y + 106, 506, y + 106), fill=(248, 250, 252, 225), width=8)
    draw.line((356, y + 46, 396, y + 12), fill=(255, 255, 255, 70), width=6)
    draw.line((366, y + 76, 410, y + 24), fill=(255, 255, 255, 50), width=4)


def draw_split_call_scene(frame, cast, speaker, emotion, listener_emotion, mouth, t, progress=0.0,
                          left_scene="living_room", right_scene="scammer_desk", window_peek=False,
                          action=None, prop=None):
    """Stage a two-location phone call with optional per-panel scene staging and actions."""
    cast = cast or {}
    if len(cast) < 2:
        return
    hero_name = "hero" if "hero" in cast else next(iter(cast), None)
    scammer_name = "scammer" if "scammer" in cast and "scammer" != hero_name else next(
        (name for name in cast if name != hero_name), None)
    if hero_name is None or scammer_name is None:
        return
    if left_scene not in ("living_room", "bedroom_bed"):
        left_scene = "living_room"
    if right_scene not in ("scammer_desk", "street_outside"):
        right_scene = "scammer_desk"
    hero_speaks = speaker == hero_name
    scammer_speaks = speaker == scammer_name
    hero_action = action if hero_speaks else None
    scammer_action = action if scammer_speaks else None
    active_prop = prop if prop in PROPS else None
    hero_prop = active_prop if hero_speaks else None
    scammer_prop = active_prop if scammer_speaks else None
    left_clip = (0, SPLIT_STAGE_TOP, SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM)
    right_clip = (SPLIT_RIGHT_X, SPLIT_STAGE_TOP,
                  SPLIT_RIGHT_X + SPLIT_PANEL_W, SPLIT_STAGE_BOTTOM)
    left, right_wall, desk, laptop, divider, badge = _split_call_layers()

    if left_scene == "bedroom_bed":
        frame.alpha_composite(_split_bedroom_back(), (0, SPLIT_STAGE_TOP))
        if hero_prop in FLOOR_PROPS:
            draw_scene_prop(frame, hero_prop, SPLIT_HERO_X, SPLIT_STAGE_BOTTOM - 26,
                            char_width=SPLIT_HERO_W, bounds=(0, SPLIT_PANEL_W),
                            clip_box=left_clip)
        if window_peek:
            peek_emotion = emotion if scammer_speaks else "happy"
            _draw_bedroom_peek(frame, cast[scammer_name], t, peek_emotion,
                               mouth if scammer_speaks else "closed",
                               action=scammer_action, progress=progress)
        hero = render_character(emotion if hero_speaks else listener_emotion,
                                mouth if hero_speaks else "closed", blink_at(t),
                                render_width=380, pose="holding_phone",
                                body_mode="reclining", appearance=cast[hero_name],
                                action=hero_action, action_t=t, action_progress=progress,
                                prop=hero_prop)
        hero_bob = round(idle_motion(t)["bob_y"] * 0.35)
        hero_dx = action_offset(hero_action, progress, t) if hero_action else 0.0
        _composite_in_panel(frame, hero, 18 + int(hero_dx),
                            SPLIT_STAGE_TOP + 390 + hero_bob, left_clip)
        frame.alpha_composite(_split_bedroom_blanket(), (0, SPLIT_STAGE_TOP))
    else:
        frame.alpha_composite(left, (0, SPLIT_STAGE_TOP))
        if hero_prop in FLOOR_PROPS:
            draw_scene_prop(frame, hero_prop, SPLIT_HERO_X, SPLIT_HERO_FEET_Y,
                            char_width=SPLIT_HERO_W, bounds=(0, SPLIT_PANEL_W),
                            clip_box=left_clip)
        hero_phase = t
        hero = render_character(emotion if hero_speaks else listener_emotion,
                                mouth if hero_speaks else "closed", blink_at(hero_phase),
                                render_width=SPLIT_HERO_W, pose="holding_phone",
                                body_mode="full", appearance=cast[hero_name],
                                action=hero_action, action_t=t, action_progress=progress,
                                prop=hero_prop)
        hero_ground = round(hero.height * FULL_GROUND_Y / FULL_CHAR_VIEW_H)
        hero_top = SPLIT_HERO_FEET_Y - hero_ground + round(idle_motion(hero_phase)["bob_y"] * 0.7)
        hero_dx = action_offset(hero_action, progress, t) if hero_action else 0.0
        _composite_in_panel(frame, hero, int(SPLIT_HERO_X - hero.width // 2 + hero_dx),
                            hero_top, left_clip)

    if right_scene == "street_outside":
        frame.alpha_composite(_split_street_back(), (SPLIT_RIGHT_X, SPLIT_STAGE_TOP))
        if scammer_prop in FLOOR_PROPS:
            draw_scene_prop(frame, scammer_prop, SPLIT_SCAMMER_X, SPLIT_HERO_FEET_Y,
                            char_width=380, bounds=(SPLIT_RIGHT_X, SPLIT_RIGHT_X + SPLIT_PANEL_W),
                            clip_box=right_clip)
        friend_phase = t + 0.8
        friend_emotion = emotion if scammer_speaks else listener_emotion
        friend = render_character(friend_emotion, mouth if scammer_speaks else "closed",
                                  blink_at(friend_phase), render_width=380,
                                  pose="checking_watch", body_mode="full",
                                  appearance=cast[scammer_name],
                                  action=scammer_action, action_t=t, action_progress=progress,
                                  prop=scammer_prop)
        friend_ground = round(friend.height * FULL_GROUND_Y / FULL_CHAR_VIEW_H)
        if scammer_speaks:
            friend_dy = round(idle_motion(friend_phase)["bob_y"] * 0.5)
        elif listener_emotion in ("serious", "shocked"):
            friend_dy = round(2.0 * math.sin(t * 16) * (0.45 + 0.55 * progress))
        else:
            friend_dy = round(idle_motion(friend_phase)["bob_y"] * 0.4)
        friend_dx = action_offset(scammer_action, progress, t) if scammer_action else 0.0
        _composite_in_panel(frame, friend,
                            int(SPLIT_SCAMMER_X - friend.width // 2 + friend_dx),
                            SPLIT_HERO_FEET_Y - friend_ground + friend_dy, right_clip)
    else:
        frame.alpha_composite(right_wall, (SPLIT_RIGHT_X, SPLIT_STAGE_TOP))
        scammer_phase = t + 0.8
        scammer_emotion = emotion if scammer_speaks else listener_emotion
        scammer = render_character(scammer_emotion, mouth if scammer_speaks else "closed",
                                   blink_at(scammer_phase), render_width=SPLIT_SCAMMER_W,
                                   pose="holding_phone", body_mode="half", appearance=cast[scammer_name],
                                   action=scammer_action, action_t=t, action_progress=progress,
                                   prop=scammer_prop)
        if scammer_speaks:
            scammer_dy = round(idle_motion(scammer_phase)["bob_y"] * 0.5)
        elif listener_emotion in ("serious", "shocked"):
            scammer_dy = round(2.0 * math.sin(t * 16) * (0.45 + 0.55 * progress))
        else:
            scammer_dy = round(idle_motion(scammer_phase)["bob_y"] * 0.4)
        scammer_dx = action_offset(scammer_action, progress, t) if scammer_action else 0.0
        _composite_in_panel(frame, scammer,
                            int(SPLIT_SCAMMER_X - scammer.width // 2 + scammer_dx),
                            SPLIT_SCAMMER_TOP + scammer_dy, right_clip)
        frame.alpha_composite(desk, (SPLIT_RIGHT_X, SPLIT_DESK_Y))
        frame.alpha_composite(laptop, (SPLIT_LAPTOP_X, SPLIT_LAPTOP_Y))
        if scammer_prop in FLOOR_PROPS:
            draw_scene_prop(frame, scammer_prop, SPLIT_SCAMMER_X, SPLIT_STAGE_BOTTOM - 22,
                            char_width=SPLIT_SCAMMER_W,
                            bounds=(SPLIT_RIGHT_X, SPLIT_RIGHT_X + SPLIT_PANEL_W),
                            clip_box=right_clip)
        if not scammer_speaks and listener_emotion in ("serious", "shocked"):
            draw = ImageDraw.Draw(frame)
            alpha = int(120 + 90 * min(1.0, max(0.0, progress)))
            base_x, base_y = 986, 610 + scammer_dy
            for (x1, y1), (x2, y2) in (((0, 0), (13, -17)), ((9, 12), (27, 8)), ((21, -9), (33, -25))):
                draw.line((base_x + x1, base_y + y1, base_x + x2, base_y + y2),
                          fill=(248, 113, 113, alpha), width=5)

    frame.alpha_composite(divider, (SPLIT_DIVIDER_X - 12, SPLIT_STAGE_TOP))
    frame.alpha_composite(badge, ((frame.width - badge.width) // 2, 350))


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
