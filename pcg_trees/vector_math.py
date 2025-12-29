from __future__ import annotations

import math
from typing import Tuple

Vec3 = Tuple[float, float, float]


def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def v_norm(a: Vec3) -> Vec3:
    l = v_len(a)
    if l <= 1e-12:
        return (0.0, 0.0, 0.0)
    return (a[0] / l, a[1] / l, a[2] / l)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def dir_from_angles(azimuth: float, angle_from_vertical: float) -> Vec3:
    """Richtung aus Azimut + Winkel zur Vertikalen.

    angle_from_vertical: 0 = gerade nach oben, pi/2 = horizontal
    """

    sin_t = math.sin(angle_from_vertical)
    cos_t = math.cos(angle_from_vertical)
    return (math.cos(azimuth) * sin_t, math.sin(azimuth) * sin_t, cos_t)


def orthonormal_basis(axis: Vec3) -> Tuple[Vec3, Vec3]:
    """Erzeugt zwei orthonormale Seitenvektoren zu `axis` (annähernd)."""

    up = (0.0, 0.0, 1.0)
    side = v_norm(
        (
            axis[1] * up[2] - axis[2] * up[1],
            axis[2] * up[0] - axis[0] * up[2],
            axis[0] * up[1] - axis[1] * up[0],
        )
    )
    if v_len(side) < 1e-6:
        side = (1.0, 0.0, 0.0)
    side2 = v_norm(
        (
            axis[1] * side[2] - axis[2] * side[1],
            axis[2] * side[0] - axis[0] * side[2],
            axis[0] * side[1] - axis[1] * side[0],
        )
    )
    return side, side2
