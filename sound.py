"""Procedural transition effects and speech-ducked ambience."""

import math
import random
import struct
import wave

RATE = 44_100
BED_GAIN = 10 ** (-24 / 20)


def _transition():
    rng = random.Random(0)
    noise = 0.0
    samples = []
    for i in range(round(0.28 * RATE)):
        t = i / RATE
        noise += 0.18 * (rng.uniform(-1.0, 1.0) - noise)
        attack = min(1.0, t / 0.016)
        decay = (1.0 - t / 0.28) ** 2
        pop = math.sin(math.tau * (220 * t - 230 * t * t)) * math.exp(-t * 21)
        samples.append(attack * decay * (0.042 * pop + 0.038 * noise))
    return samples


def _speech_ranges(words):
    ranges = []
    for start, end in sorted((word["start"], word["end"]) for word in words if word["end"] > word["start"]):
        start, end = round((start - 0.035) * RATE), round((end + 0.045) * RATE)
        if ranges and start <= ranges[-1][1]:
            ranges[-1] = (ranges[-1][0], max(end, ranges[-1][1]))
        else:
            ranges.append((start, end))
    return ranges


def render_soundtrack(path, duration, boundaries=(), words=()):
    """Write a mono, 16-bit WAV matching the video, with times in seconds."""
    frames = max(0, round(duration * RATE))
    cuts = sorted(round(t * RATE) for t in boundaries if 0 < t < duration)
    speech = _speech_ranges(words)
    transition = _transition()
    cut_index, word_index = -1, 0
    duck = 1.0
    attack, release = 1 - math.exp(-1 / (0.008 * RATE)), 1 - math.exp(-1 / (0.095 * RATE))
    block_size = 8192
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, RATE, frames, "NONE", "not compressed"))
        for block_start in range(0, frames, block_size):
            block = bytearray(min(block_size, frames - block_start) * 2)
            for i in range(len(block) // 2):
                frame = block_start + i
                t = frame / RATE
                while word_index < len(speech) and frame >= speech[word_index][1]:
                    word_index += 1
                active = word_index < len(speech) and frame >= speech[word_index][0]
                duck += (0.24 - duck) * attack if active else (1.0 - duck) * release
                pulse = 0.42 + 0.58 * (0.5 + 0.5 * math.cos(math.tau * 0.62 * t)) ** 2
                tone = 0.78 * math.sin(math.tau * 65.406 * t) + 0.22 * math.sin(math.tau * 98 * t)
                sample = BED_GAIN * tone * pulse * duck
                while cut_index + 1 < len(cuts) and frame >= cuts[cut_index + 1]:
                    cut_index += 1
                if cut_index >= 0:
                    elapsed = frame - cuts[cut_index]
                    if elapsed < len(transition):
                        sample += transition[elapsed]
                fade = min(1.0, frame / (0.15 * RATE), (frames - 1 - frame) / (0.22 * RATE))
                struct.pack_into("<h", block, i * 2, round(sample * fade * 32767))
            out.writeframesraw(block)
