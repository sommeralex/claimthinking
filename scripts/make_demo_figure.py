"""Draw the synthetic demo figure examples/exoplanet_vault/papers/_files/s42_lightcurve.png.

The demo vault needs one image to show notes on image regions (CT-052). It must be free of
copyright and clearly fictional, so it is drawn here from made-up numbers with the standard
library only: a light curve with one transit-like dip and fixed pseudo-random noise. Running the
script again gives the same bytes.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

W, H = 720, 400
LEFT, RIGHT, TOP, BOTTOM = 60, 700, 30, 360
OUT = Path(__file__).resolve().parents[1] / "examples" / "exoplanet_vault" / "papers" / "_files" / "s42_lightcurve.png"


def flux_at(t: float) -> float:
    """Relative brightness at time t (hours): a 0.8 % dip from 4.2 h to 5.8 h, 0.3 h ingress."""
    depth, start, end, ramp = 0.008, 4.2, 5.8, 0.3
    if t <= start or t >= end:
        return 1.0
    edge = min(t - start, end - t)
    return 1.0 - depth * min(1.0, edge / ramp)


def main() -> None:
    px = [[(255, 255, 255)] * W for _ in range(H)]

    def put(x: int, y: int, c) -> None:
        if 0 <= x < W and 0 <= y < H:
            px[y][x] = c

    axis = (71, 85, 105)
    for x in range(LEFT, RIGHT + 1):
        put(x, BOTTOM, axis)
        put(x, BOTTOM + 1, axis)
    for y in range(TOP, BOTTOM + 1):
        put(LEFT, y, axis)
        put(LEFT - 1, y, axis)
    for i in range(11):  # tick marks every hour
        x = LEFT + round(i * (RIGHT - LEFT) / 10)
        for y in range(BOTTOM, BOTTOM + 7):
            put(x, y, axis)

    seed = 42
    lo, hi = 0.988, 1.004
    for i in range(400):
        t = 10 * i / 399
        seed = (1103515245 * seed + 12345) % 2**31
        noise = ((seed / 2**31) - 0.5) * 0.0024
        f = flux_at(t) + noise
        x = LEFT + round(t / 10 * (RIGHT - LEFT))
        y = BOTTOM - round((f - lo) / (hi - lo) * (BOTTOM - TOP))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                put(x + dx, y + dy, (37, 99, 235))

    raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in px)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(png)
    print(f"Wrote {OUT} ({len(png)} bytes)")


if __name__ == "__main__":
    main()
