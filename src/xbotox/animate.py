"""The "animation key": SVG-frame interpolation ported from the browser client.

The header does not contain a signature of the animation itself - it contains a
SHA-256 digest, and the ``animation_key`` is simply a salt derived from one row of one
of the four ``loading-x-anim-N`` SVG paths, sampled at a time that is itself derived
from the site-verification key. Reproducing it means reproducing the client's
cubic-bezier / colour / rotation maths exactly, including its rounding quirks.
"""
from __future__ import annotations

import math
import re
from typing import List, Sequence, Union

from .constants import TOTAL_TIME, _NUMBERS
from .indices import DEFAULT_INDICES, Indices


def js_round(num: float) -> float:
    """``Math.round``: half-way values go *up* (towards +infinity), not away from zero."""
    return math.floor(num + 0.5)


def solve(value: float, min_val: float, max_val: float, rounding: bool) -> Union[float, int]:
    """Map a 0..255 byte onto ``min_val.max_val``."""
    result = value * (max_val - min_val) / 255 + min_val
    return math.floor(result) if rounding else round(result, 2)


def is_odd(num: int) -> float:
    """Cubic-bezier control-point folding: even indices positive, odd indices negative."""
    return -1.0 if num % 2 else 0.0


def float_to_hex(x: float) -> str:
    """Port of the client's float->hex helper (integer part, ``.``, fraction digits)."""
    result: List[str] = []
    quotient = int(x)
    fraction = x - quotient
    while quotient > 0:
        quotient = int(x / 16)
        remainder = int(x - (float(quotient) * 16))
        result.insert(0, chr(remainder + 55) if remainder > 9 else str(remainder))
        x = float(quotient)
    if fraction == 0:
        return "".join(result)
    result.append(".")
    while fraction > 0:
        fraction *= 16
        integer = int(fraction)
        fraction -= float(integer)
        result.append(chr(integer + 55) if integer > 9 else str(integer))
    return "".join(result)


def interpolate(start: Sequence[float], end: Sequence[float], factor: float) -> List[float]:
    return [a * (1 - factor) + b * factor for a, b in zip(start, end)]


def rotation_matrix(degrees: float) -> List[float]:
    rad = math.radians(degrees)
    return [math.cos(rad), -math.sin(rad), math.sin(rad), math.cos(rad)]


class CubicBezier:
    """CSS ``cubic-bezier(x1, y1, x2, y2)`` evaluation by bisection (1e-5 tolerance)."""

    def __init__(self, curves: Sequence[float]):
        self.curves = list(curves)

    @staticmethod
    def _calc(a: float, b: float, m: float) -> float:
        return 3.0 * a * (1 - m) ** 2 * m + 3.0 * b * (1 - m) * m * m + m ** 3

    def value(self, t: float) -> float:
        if t <= 0.0:
            if self.curves[0] > 0.0:
                return (self.curves[1] / self.curves[0]) * t
            if self.curves[1] == 0.0 and self.curves[2] > 0.0:
                return (self.curves[3] / self.curves[2]) * t
            return 0.0
        if t >= 1.0:
            if self.curves[2] < 1.0:
                g = (self.curves[3] - 1.0) / (self.curves[2] - 1.0)
            elif self.curves[2] == 1.0 and self.curves[0] < 1.0:
                g = (self.curves[1] - 1.0) / (self.curves[0] - 1.0)
            else:
                g = 0.0
            return 1.0 + g * (t - 1.0)

        start, mid, end = 0.0, 0.0, 1.0
        while start < end:
            mid = (start + end) / 2
            x_est = self._calc(self.curves[0], self.curves[2], mid)
            if abs(t - x_est) < 0.00001:
                return self._calc(self.curves[1], self.curves[3], mid)
            if x_est < t:
                start = mid
            else:
                end = mid
        return self._calc(self.curves[1], self.curves[3], mid)

def path_rows(d_attr: str) -> List[List[int]]:
    """Split an SVG ``d`` attribute into numeric rows, exactly like the client."""
    return [
        [int(x) for x in _NUMBERS.sub(" ", part).strip().split()]
        for part in d_attr[9:].split("C")
    ]


def animate(frames: Sequence[int], target_time: float) -> str:
    """Sample one row of an SVG frame at ``target_time`` (0..1) and hex-encode it."""
    if len(frames) < 11:
        raise ValueError(f"animation row needs 11 numbers, got {len(frames)}")

    from_color = [float(v) for v in (*frames[:3], 1)]
    to_color = [float(v) for v in (*frames[3:6], 1)]
    from_rotation = [0.0]
    to_rotation = [float(solve(float(frames[6]), 60.0, 360.0, True))]

    curves = [solve(float(v), is_odd(i), 1.0, False) for i, v in enumerate(frames[7:])]
    factor = CubicBezier(curves).value(target_time)

    color = [max(0, min(255, v)) for v in interpolate(from_color, to_color, factor)]
    rotation = interpolate(from_rotation, to_rotation, factor)

    parts = [format(round(v), "x") for v in color[:-1]]
    for value in rotation_matrix(rotation[0]):
        rounded = abs(round(value, 2))
        hx = float_to_hex(rounded).lower()
        parts.append(f"0{hx}" if hx.startswith(".") else (hx or "0"))
    parts.extend(["0", "0"])
    return re.sub(r"[.-]", "", "".join(parts))


def animation_key(
    key_bytes: Sequence[int],
    frames: Sequence[str],
    indices: Indices = DEFAULT_INDICES,
) -> str:
    """Derive the ``animation_key`` salt from the site key, the four frames and
    the (dynamically recovered) build indices."""
    need = max(indices.row, indices.frame, *indices.frame_time) + 1
    if len(key_bytes) < need:
        raise ValueError(f"site key must be at least {need} bytes, got {len(key_bytes)}")
    if len(frames) != 4:
        raise ValueError(f"expected 4 animation frames, got {len(frames)}")

    row_index = key_bytes[indices.row] % 16
    frame_time = 1
    for i in indices.frame_time:
        frame_time *= key_bytes[i] % 16
    frame_time = js_round(frame_time / 10) * 10

    rows = path_rows(frames[key_bytes[indices.frame] % 4])
    return animate(rows[row_index], frame_time / TOTAL_TIME)