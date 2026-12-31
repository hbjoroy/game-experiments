#!/usr/bin/env python3
"""Synthesises every sound of the game (own work, CC0): nothing here is a recording.

    python3 assets/scripts/make_sounds.py      # needs numpy and ffmpeg; writes godot/sounds/*.ogg

Loops are made in the frequency domain, so their ends meet by themselves.
"""

import subprocess
import wave
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / "godot/sounds"
RATE = 44100
rng = np.random.default_rng(20)


def noise(seconds, shape):
    """Noise whose loudness at each frequency (Hz) is `shape(f)`; it loops."""
    n = int(seconds * RATE)
    f = np.fft.rfftfreq(n, 1 / RATE)
    s = shape(np.maximum(f, 1.0)) * np.exp(2j * np.pi * rng.random(len(f)))
    s[0] = 0
    x = np.fft.irfft(s, n)
    return x / np.abs(x).std()


def band(low, high, soft=0.35):
    return lambda f: np.exp(-(np.maximum(np.log(low / f), 0) / soft) ** 2 - (np.maximum(np.log(f / high), 0) / soft) ** 2)


def slow(seconds, period, power=1.0):
    """A looping swell between 0 and 1, about one every `period` seconds."""
    n = int(seconds * RATE)
    t = np.arange(n) / n
    k = max(1, round(seconds / period))
    x = sum(np.cos(2 * np.pi * (t * q + rng.random())) * a for q, a in ((k, 1.0), (k + 1, 0.8), (max(1, k - 1), 0.7), (2 * k + 1, 0.35)))
    x = (x - x.min()) / (x.max() - x.min())
    return x**power


def put(x, at, piece):
    """Add a piece to a loop, wrapping round its end."""
    i = (int(at * RATE) + np.arange(len(piece))) % len(x)
    x[i] += piece


def fade(n, attack, decay):
    t = np.arange(n) / RATE
    return np.minimum(t / attack, 1) * np.exp(-np.maximum(t - attack, 0) / decay)


def sea():
    s = 26.0
    x = noise(s, lambda f: band(90, 900, 0.8)(f) / f**0.5) * (0.25 + 0.75 * slow(s, 5.2, 1.6)) * 0.5
    x += noise(s, lambda f: band(900, 5000, 0.6)(f) / f**0.3) * slow(s, 5.2, 3.0) * 0.16
    for _ in range(46):  # water slapping the stones of the quay
        n = int(rng.uniform(0.12, 0.4) * RATE)
        f0 = rng.uniform(180, 520)
        t = np.arange(n) / RATE
        gulp = np.sin(2 * np.pi * (f0 * t + f0 * rng.uniform(0.6, 1.6) * t * t)) * fade(n, 0.012, rng.uniform(0.03, 0.09))
        put(x, rng.uniform(0, s), gulp * rng.uniform(0.15, 0.7))
    return x


def cicadas():
    s = 19.0
    n = int(s * RATE)
    t = np.arange(n) / RATE
    x = np.zeros(n)
    for _ in range(6):
        rate, centre = round(rng.uniform(9, 14) * s) / s, rng.uniform(4300, 7200)
        click = np.maximum(np.sin(2 * np.pi * rate * t + rng.uniform(0, 6)), 0) ** 0.6 * (0.55 + 0.45 * np.sin(2 * np.pi * round(118 * s) / s * t))
        x += noise(s, band(centre * 0.93, centre * 1.07, 0.09)) * click * (0.2 + 0.8 * slow(s, rng.uniform(5, 9), 1.5)) * rng.uniform(0.4, 1.0)
    return x


def air():
    s = 21.0
    return noise(s, lambda f: band(60, 420, 0.9)(f) / f**0.8) * (0.35 + 0.65 * slow(s, 7.0, 1.4))


def sparrows():
    s = 23.0
    x = np.zeros(int(s * RATE))
    at = 0.4
    while at < s - 0.5:
        base = rng.uniform(3100, 4600)
        for _ in range(rng.integers(1, 5)):
            n = int(rng.uniform(0.05, 0.11) * RATE)
            t = np.arange(n) / n
            f = base * (1 + rng.uniform(0.10, 0.35) * np.sin(np.pi * t * rng.uniform(0.7, 1.4)) - rng.uniform(0, 0.2) * t)
            chirp = np.sin(2 * np.pi * np.cumsum(f) / RATE)
            chirp += 0.3 * np.sin(4 * np.pi * np.cumsum(f) / RATE)
            put(x, at, chirp * np.sin(np.pi * t) ** 1.3 * rng.uniform(0.25, 1.0))
            at += rng.uniform(0.09, 0.22)
        at += rng.exponential(1.3) + 0.15
    return x


def rigging():
    """Halyards against the masts."""
    s = 17.0
    x = np.zeros(int(s * RATE))
    for _ in range(4):
        tone, at, gap = rng.uniform(1500, 2900), rng.uniform(0, 2), rng.uniform(0.7, 2.3)
        while at < s:
            n = int(0.7 * RATE)
            t = np.arange(n) / RATE
            ping = sum(np.sin(2 * np.pi * tone * m * t + rng.uniform(0, 6)) * np.exp(-t / d) * a for m, d, a in ((1, 0.16, 1), (2.71, 0.07, 0.6), (5.2, 0.03, 0.4)))
            put(x, at, ping * rng.uniform(0.1, 0.8))
            at += gap * rng.uniform(0.75, 1.35)
    return x


def step(k):
    n = int(0.26 * RATE)
    grit = noise(0.26, band(500 + 90 * k, 3600 + 300 * k, 0.7)) * (fade(n, 0.002, 0.018) + 0.55 * np.roll(fade(n, 0.008, 0.035), int(0.055 * RATE)))
    t = np.arange(n) / RATE
    heel = np.sin(2 * np.pi * (95 + 6 * k) * t) * fade(n, 0.002, 0.022)
    return grit * 0.5 + heel * 1.1


def landing():
    n = int(0.4 * RATE)
    t = np.arange(n) / RATE
    return noise(0.4, band(150, 1900, 0.8)) * fade(n, 0.002, 0.05) * 0.6 + np.sin(2 * np.pi * (70 - 40 * t) * t) * fade(n, 0.002, 0.08) * 1.4


def splash():
    s = 1.6
    n = int(s * RATE)
    x = noise(s, lambda f: band(300, 5200, 0.8)(f) / f**0.3) * (fade(n, 0.02, 0.22) + 0.4 * np.roll(fade(n, 0.1, 0.35), int(0.22 * RATE)))
    for _ in range(30):
        m = int(0.08 * RATE)
        f0 = rng.uniform(400, 1500)
        t = np.arange(m) / RATE
        put(x, rng.uniform(0.15, 1.3), np.sin(2 * np.pi * (f0 * t + 3 * f0 * t * t)) * fade(m, 0.004, 0.02) * rng.uniform(0.1, 0.6))
    return x


def bottles():
    s = 0.9
    x = np.zeros(int(s * RATE))
    for at in (0.02, 0.13, 0.19, 0.34):
        n = int(0.5 * RATE)
        t = np.arange(n) / RATE
        f0 = rng.uniform(1900, 3300)
        put(x, at, sum(np.sin(2 * np.pi * f0 * m * t) * np.exp(-t / d) * a for m, d, a in ((1, 0.09, 1), (2.3, 0.05, 0.5), (3.9, 0.03, 0.3))) * np.minimum(t / 0.001, 1) * rng.uniform(0.4, 1))
    return x


def paper():
    n = int(0.45 * RATE)
    return noise(0.45, band(1800, 9000, 0.7)) * (fade(n, 0.09, 0.06) + 0.7 * np.roll(fade(n, 0.03, 0.05), int(0.2 * RATE)))


def save(name, x, peak, loop):
    x = x / np.abs(x).max() * peak
    if not loop:
        m = int(0.004 * RATE)
        x[-m:] *= np.linspace(1, 0, m)
    raw = OUT / f"{name}.wav"
    with wave.open(str(raw), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((x * 32767).astype("<i2").tobytes())
    if loop:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-c:a", "libvorbis", "-q:a", "3", str(raw.with_suffix(".ogg"))], check=True)
        raw.unlink()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in (("sea", sea), ("cicadas", cicadas), ("air", air), ("sparrows", sparrows), ("rigging", rigging)):
        save(name, make(), 0.7, True)
    for k in range(6):
        save(f"step_{k}", step(k), 0.6, False)
    for name, make in (("landing", landing), ("splash", splash), ("bottles", bottles), ("paper", paper)):
        save(name, make(), 0.7, False)


main()
