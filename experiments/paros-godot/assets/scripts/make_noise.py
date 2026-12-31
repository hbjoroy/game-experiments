#!/usr/bin/env python3
"""Two textures made from nothing: tileable noise for wear and colour (r coarse clouds, g fine clouds,
b streaks that run down, a grain) and the waves of a sheltered bay as height and slope.

    python3 assets/scripts/make_noise.py
"""

from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[2] / "godot/textures"


def spectrum(n, seed, weight):
    """A real field whose Fourier amplitudes are weight(kx, ky), so it tiles."""
    rng = np.random.default_rng(seed)
    kx, ky = np.meshgrid(np.fft.fftfreq(n) * n, np.fft.fftfreq(n) * n)
    w = weight(kx, ky)
    w[0, 0] = 0
    return np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) * w).real


def even(a):
    """Spread the values evenly over 0..255 (rank order), so thresholds mean area."""
    order = np.argsort(a, axis=None)
    out = np.empty(a.size)
    out[order] = np.arange(a.size) / a.size
    return (out.reshape(a.shape) * 255).astype(np.uint8)


def main():
    n = 512
    r = lambda x, y: np.maximum(np.hypot(x, y), 1e-6)
    band = lambda lo, slope: lambda x, y: np.where(r(x, y) >= lo, r(x, y) ** -slope, 0)
    streak = lambda x, y: np.exp(-((np.abs(y) / 4) ** 2)) * np.where(np.abs(x) > 3, np.abs(x) + 1.0, np.inf) ** -0.55
    channels = [spectrum(n, 1, band(2, 1.9)), spectrum(n, 2, band(9, 1.6)), spectrum(n, 3, streak), spectrum(n, 4, band(40, 0.8))]
    Image.fromarray(np.stack([even(c) for c in channels], 2), "RGBA").save(OUT / "noise.png")

    # Waves: wind from the north-west, tile 1 = 12 m, crests a metre or two apart.
    wind = np.array([0.8, -0.6])

    def waves(x, y):
        k = r(x, y)
        along = (x * wind[0] + y * wind[1]) / k
        return np.exp(-((4.5 / k) ** 2)) * k**-2.0 * (0.25 + 0.75 * along**2)

    h = spectrum(n, 7, waves)
    h /= h.std()
    gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2
    s = 3.2 * max(gx.std(), gy.std())
    pack = lambda a, k: np.clip(a / k * 127 + 128, 0, 255).astype(np.uint8)
    Image.fromarray(np.stack([pack(gx, s), pack(gy, s), pack(h, 3.2)], 2), "RGB").save(OUT / "waves.png")


main()
