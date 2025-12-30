from __future__ import annotations

import argparse
import binascii
import math
import os
import random
import struct
import zlib
from typing import Iterable


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _smoothstep(t: float) -> float:
    t = _clamp01(t)
    return t * t * (3.0 - 2.0 * t)


def _hash2(i: int, j: int, seed: int) -> float:
    # Deterministic 2D hash -> [0,1)
    x = (i * 374761393 + j * 668265263 + seed * 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
    x ^= (x >> 33)
    x *= 0xFF51AFD7ED558CCD
    x &= 0xFFFFFFFFFFFFFFFF
    x ^= (x >> 33)
    x *= 0xC4CEB9FE1A85EC53
    x &= 0xFFFFFFFFFFFFFFFF
    x ^= (x >> 33)
    return (x & 0xFFFFFFFF) / 2**32


def _value_noise_periodic(u: float, v: float, *, seed: int, period: int) -> float:
    """Tileable value noise in [0,1]."""

    x = u * period
    y = v * period
    x0 = int(math.floor(x)) % period
    y0 = int(math.floor(y)) % period
    x1 = (x0 + 1) % period
    y1 = (y0 + 1) % period

    tx = x - math.floor(x)
    ty = y - math.floor(y)
    sx = _smoothstep(tx)
    sy = _smoothstep(ty)

    n00 = _hash2(x0, y0, seed)
    n10 = _hash2(x1, y0, seed)
    n01 = _hash2(x0, y1, seed)
    n11 = _hash2(x1, y1, seed)

    ix0 = _lerp(n00, n10, sx)
    ix1 = _lerp(n01, n11, sx)
    return _lerp(ix0, ix1, sy)


def _fbm_periodic(u: float, v: float, *, seed: int, base_period: int, octaves: int = 5) -> float:
    amp = 0.5
    freq = 1
    total = 0.0
    norm = 0.0
    for o in range(max(1, int(octaves))):
        p = max(1, int(base_period * freq))
        total += amp * _value_noise_periodic(u, v, seed=seed + 1013 * o, period=p)
        norm += amp
        amp *= 0.5
        freq *= 2
    return total / max(1e-9, norm)


def generate_young_apple_bark_rgb(
    *,
    width: int,
    height: int,
    seed: int = 0,
    tileable: bool = True,
    detail_scale: float = 1.0,
) -> bytes:
    """Procedural bark texture for a *young apple tree* (diffuse RGB8).

    Visual goal: smooth grey-brown bark with subtle vertical streaks and
    horizontal lenticels (small dashes), NOT a wood cross-section.

    Output is tileable when tileable=True.
    """

    width = int(width)
    height = int(height)
    if width <= 0 or height <= 0:
        raise ValueError("width/height must be positive")

    rng = random.Random(seed)

    # Palette tuned for young apple bark (darker grey/olive, like the reference photo)
    light = (0.42, 0.43, 0.41)
    dark = (0.18, 0.19, 0.18)

    ds = max(0.25, float(detail_scale))

    streak_strength = rng.uniform(0.22, 0.34)
    # Higher frequency => looks like it repeats more often without any MTL scale flags.
    streak_scale = rng.uniform(18.0, 28.0) * ds
    blotch_strength = rng.uniform(0.08, 0.16)

    # Lenticels: small horizontal dashes
    dash_count = int(rng.uniform(2600, 5200) * (ds**2) * (width * height) / (1024 * 1024))
    dash_len_px = (rng.uniform(5.0, 11.0) * (width / 1024)) / ds
    dash_thick_px = (rng.uniform(0.9, 1.8) * (height / 1024)) / ds

    def wrap01(x: float) -> float:
        return x - math.floor(x)

    out = bytearray(width * height * 3)

    # Precompute a lenticel mask in a tileable way by stamping dashes into a float grid
    lent = [0.0] * (width * height)

    for _ in range(max(1, dash_count)):
        # random center in [0,1)
        u0 = rng.random()
        v0 = rng.random()

        # slight tilt but mostly horizontal
        ang = rng.uniform(-0.25, 0.25)
        ca = math.cos(ang)
        sa = math.sin(ang)

        # dash intensity varies
        inten = rng.uniform(0.35, 1.0)

        cx = int(u0 * width)
        cy = int(v0 * height)

        # stamp in a bounding box, with wrap to keep tileable
        rx = int(max(2.0, dash_len_px * 0.75))
        ry = int(max(2.0, dash_thick_px * 3.0))

        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                x = (cx + dx) % width
                y = (cy + dy) % height

                # local coords in pixels
                px = dx
                py = dy

                # rotate into dash frame
                qx = px * ca + py * sa
                qy = -px * sa + py * ca

                # signed distance to a thin capsule-like dash
                # length in x, thickness in y
                hx = dash_len_px * 0.5
                hy = dash_thick_px * 0.5
                ax = abs(qx) - hx
                ay = abs(qy) - hy

                # smooth falloff
                d = max(ax, ay)
                if d <= 0:
                    w = 1.0
                else:
                    # softer edge
                    w = math.exp(- (d * d) / max(1e-6, (dash_thick_px * 1.25) ** 2))

                idx = y * width + x
                lent[idx] = min(1.0, lent[idx] + inten * w)

    for y in range(height):
        v = (y + 0.5) / height
        for x in range(width):
            u = (x + 0.5) / width
            uu = wrap01(u) if tileable else u
            vv = wrap01(v) if tileable else v

            # Vertical streaks: sample noise but bias along v (vertical)
            n1 = _fbm_periodic(uu * streak_scale, vv * 1.0, seed=seed + 11, base_period=6, octaves=5)
            n2 = _fbm_periodic(uu * (streak_scale * 0.5) + 0.13, vv * 1.0, seed=seed + 23, base_period=4, octaves=4)
            streak = (0.65 * n1 + 0.35 * n2)
            streak = (streak - 0.5) * 2.0  # -1..1

            # Large blotches (subtle)
            blot = _fbm_periodic(uu, vv, seed=seed + 101, base_period=3, octaves=4)
            blot = (blot - 0.5) * 2.0

            # Lenticel mask at this pixel
            lm = lent[y * width + x]
            lm = _clamp01(lm)

            # Combine into base tone
            t = 0.5
            t += streak_strength * 0.50 * streak
            t += blotch_strength * blot
            # subtle extra contrast
            t = _clamp01(0.5 + (t - 0.5) * 1.15)

            r = _lerp(dark[0], light[0], t)
            g = _lerp(dark[1], light[1], t)
            b = _lerp(dark[2], light[2], t)

            # Apply lenticels as slightly lighter, slightly warmer dashes
            if lm > 0.001:
                warm = (0.52, 0.50, 0.44)
                k = _clamp01(lm * 0.80)
                r = _lerp(r, warm[0], k)
                g = _lerp(g, warm[1], k)
                b = _lerp(b, warm[2], k)

            # Small micro noise to avoid plastic look
            micro = _value_noise_periodic(uu, vv, seed=seed + 7, period=24)
            micro = (micro - 0.5) * 0.09
            # a touch more greenish variation like in the photo
            g_tint = (_value_noise_periodic(uu, vv, seed=seed + 97, period=6) - 0.5) * 0.04
            r = _clamp01(r + micro - g_tint * 0.15)
            g = _clamp01(g + micro + g_tint)
            b = _clamp01(b + micro - g_tint * 0.05)

            i = (y * width + x) * 3
            out[i + 0] = int(r * 255.0)
            out[i + 1] = int(g * 255.0)
            out[i + 2] = int(b * 255.0)

    return bytes(out)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    length = struct.pack(">I", len(data))
    crc = binascii.crc32(chunk_type)
    crc = binascii.crc32(data, crc)
    crc_bytes = struct.pack(">I", crc & 0xFFFFFFFF)
    return length + chunk_type + data + crc_bytes


def write_png_rgb(path: str, *, width: int, height: int, rgb: bytes) -> None:
    width = int(width)
    height = int(height)
    if len(rgb) != width * height * 3:
        raise ValueError("rgb buffer size mismatch")

    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)

    stride = width * 3
    raw = bytearray((stride + 1) * height)
    for y in range(height):
        raw[y * (stride + 1)] = 0
        start = y * stride
        raw[y * (stride + 1) + 1 : y * (stride + 1) + 1 + stride] = rgb[start : start + stride]

    comp = zlib.compress(bytes(raw), level=6)

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = signature
    data += _png_chunk(b"IHDR", ihdr)
    data += _png_chunk(b"IDAT", comp)
    data += _png_chunk(b"IEND", b"")

    with open(path, "wb") as f:
        f.write(data)


def _parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate a young apple tree bark texture (PNG).")
    p.add_argument("--out", type=str, default="out/bark.png")
    p.add_argument("--size", type=int, default=1024, help="Texture size in pixels (square)")
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--no-tile", action="store_true", help="Disable tileable generation")
    p.add_argument("--detail-scale", type=float, default=1.0, help=">1.0 => finer / more frequent bark details")
    return p.parse_args(list(argv) if argv is not None else None)


def main(argv: Iterable[str] | None = None) -> None:
    args = _parse_args(argv)
    w = args.width if args.width is not None else args.size
    h = args.height if args.height is not None else args.size

    rgb = generate_young_apple_bark_rgb(
        width=w,
        height=h,
        seed=args.seed,
        tileable=not args.no_tile,
        detail_scale=float(args.detail_scale),
    )
    write_png_rgb(args.out, width=w, height=h, rgb=rgb)
    print(f"Wrote {args.out} ({w}x{h})")


if __name__ == "__main__":
    main()
