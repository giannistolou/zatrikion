"""Writes the move sounds. They are synthesized here, so they are free to share.

Run from this folder: python3 generate.py
"""

import math
import random
import struct
import wave

RATE = 44100


def knock(pitch, length, noise, loudness, seed):
    """A short wooden tap: a few decaying tones with a click of noise."""
    rng = random.Random(seed)
    samples = []
    for i in range(int(RATE * length)):
        t = i / RATE
        tone = (math.sin(2 * math.pi * pitch * t) * math.exp(-t * 55)
                + 0.5 * math.sin(2 * math.pi * pitch * 2.7 * t) * math.exp(-t * 90))
        click = (rng.random() * 2 - 1) * math.exp(-t * 400) * noise
        samples.append((tone + click) * loudness * min(1.0, t * 2000))
    return samples


def bell(pitch, length, loudness):
    return [loudness * math.exp(-i / RATE * 18) * min(1.0, i / 80)
            * math.sin(2 * math.pi * pitch * i / RATE)
            for i in range(int(RATE * length))]


def mix(first, second, delay):
    offset = int(RATE * delay)
    out = first + [0.0] * max(0, offset + len(second) - len(first))
    for i, value in enumerate(second):
        out[offset + i] += value
    return out


def save(name, samples):
    with wave.open(f"{name}.wav", "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples))


save("move", knock(330, 0.09, 0.5, 0.45, 1))
save("capture", mix(knock(240, 0.09, 1.0, 0.55, 2), knock(420, 0.08, 0.8, 0.4, 3), 0.035))
save("check", mix(knock(330, 0.09, 0.5, 0.4, 4), bell(880, 0.22, 0.28), 0.02))
save("start", mix(bell(523, 0.25, 0.35), bell(784, 0.35, 0.35), 0.12))
save("end", mix(bell(659, 0.25, 0.35), bell(440, 0.45, 0.35), 0.16))
