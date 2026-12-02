"""Synthesise Form Studio's six interface sounds into form/app/assets/sounds/ (AGPL-3.0-or-later, like the rest of the repo).

Each sound has one meaning, tied to a colour the interface already uses (docs/plans/2026-11-30-horizonx-ideas.md,
idea 32): tick (a detent or a pick landing), done (pass: two rising notes), look (datum: the agent waits for you),
review (amber: one low note), fail (signal: two falling notes), released (a release approved: three notes).
Sine partials and a little filtered noise under short envelopes; nothing sampled. Two levels are written per sound:
`<kind>.wav` (Full) and `<kind>-subtle.wav` (Subtle, about 10 dB quieter).

    python scripts/make_sounds.py            # deterministic: the files only change when this script does
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

RATE = 44100
OUT = Path(__file__).resolve().parent.parent / "form" / "app" / "assets" / "sounds"


def env(t: float, attack: float, length: float) -> float:
    """A soft attack, then an exponential decay that reaches silence at `length`."""
    if t < 0 or t > length:
        return 0.0
    a = min(1.0, t / attack) if attack > 0 else 1.0
    return a * math.exp(-5.0 * t / length) * (1 - t / length)


def note(buf: list[float], start: float, freq: float, length: float, gain: float, attack: float = 0.004,
         partials: tuple[tuple[float, float], ...] = ((1.0, 1.0), (2.0, 0.18), (3.0, 0.05))) -> None:
    s0 = int(start * RATE)
    for i in range(int(length * RATE)):
        t = i / RATE
        v = sum(g * math.sin(2 * math.pi * freq * m * t) for m, g in partials)
        j = s0 + i
        if j < len(buf):
            buf[j] += gain * env(t, attack, length) * v


def click(buf: list[float], start: float, length: float, gain: float, seed: int = 7) -> None:
    """A short burst of low-passed noise: the body of a detent."""
    x, lp = seed, 0.0
    s0 = int(start * RATE)
    for i in range(int(length * RATE)):
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        lp += 0.35 * ((x / 0x3FFFFFFF - 1.0) - lp)
        j = s0 + i
        if j < len(buf):
            buf[j] += gain * env(i / RATE, 0.0005, length) * lp


def tick() -> list[float]:
    b = [0.0] * int(0.06 * RATE)
    click(b, 0, 0.03, 0.5)
    note(b, 0, 2200, 0.035, 0.18, attack=0.0008, partials=((1.0, 1.0),))
    return b


def done() -> list[float]:
    b = [0.0] * int(0.42 * RATE)
    note(b, 0.0, 659.25, 0.22, 0.32)       # E5
    note(b, 0.11, 987.77, 0.30, 0.30)      # B5
    return b


def look() -> list[float]:
    b = [0.0] * int(0.5 * RATE)
    note(b, 0.0, 1318.5, 0.45, 0.26, attack=0.002, partials=((1.0, 1.0), (2.76, 0.12), (5.4, 0.04)))   # glass-like
    return b


def review() -> list[float]:
    b = [0.0] * int(0.34 * RATE)
    note(b, 0.0, 392.0, 0.30, 0.34, attack=0.008)     # G4
    return b


def fail() -> list[float]:
    b = [0.0] * int(0.44 * RATE)
    note(b, 0.0, 523.25, 0.2, 0.32)        # C5
    note(b, 0.12, 349.23, 0.3, 0.34)       # F4
    return b


def released() -> list[float]:
    b = [0.0] * int(0.6 * RATE)
    for k, f in enumerate((523.25, 659.25, 783.99)):
        note(b, 0.09 * k, f, 0.36, 0.24)
    return b


SOUNDS = {"tick": tick, "done": done, "look": look, "review": review, "fail": fail, "released": released}


def write(path: Path, samples: list[float], gain: float) -> None:
    peak = max(1e-9, max(abs(v) for v in samples))
    k = gain / peak
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v * k)) * 32767)) for v in samples))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in SOUNDS.items():
        s = fn()
        write(OUT / f"{name}.wav", s, 0.5)            # about -6 dBFS at the peak
        write(OUT / f"{name}-subtle.wav", s, 0.16)    # about -16 dBFS
    print(f"wrote {len(SOUNDS) * 2} files to {OUT}")


if __name__ == "__main__":
    main()
