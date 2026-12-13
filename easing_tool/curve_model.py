from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class TangentType(str, Enum):
    AUTO = "auto"
    SPLINE = "spline"
    LINEAR = "linear"
    FLAT = "flat"
    STEPPED = "stepped"
    FREE = "free"


@dataclass
class Keyframe:
    """A single keyframe on an easing curve with Maya-style Bezier tangents.

    in_x / in_y: Relative offset from (time, value) to the incoming handle (in_x <= 0).
    out_x / out_y: Relative offset from (time, value) to the outgoing handle (out_x >= 0).
    """

    time: float
    value: float
    in_x: float = -0.1
    in_y: float = 0.0
    out_x: float = 0.1
    out_y: float = 0.0
    tangent_type: TangentType = TangentType.AUTO
    broken: bool = False
    weighted: bool = True

    def clone(self) -> Keyframe:
        return Keyframe(
            time=self.time,
            value=self.value,
            in_x=self.in_x,
            in_y=self.in_y,
            out_x=self.out_x,
            out_y=self.out_y,
            tangent_type=self.tangent_type,
            broken=self.broken,
            weighted=self.weighted,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "time": round(self.time, 6),
            "value": round(self.value, 6),
            "in_x": round(self.in_x, 6),
            "in_y": round(self.in_y, 6),
            "out_x": round(self.out_x, 6),
            "out_y": round(self.out_y, 6),
            "tangent_type": self.tangent_type.value,
            "broken": self.broken,
            "weighted": self.weighted,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Keyframe:
        return cls(
            time=float(data.get("time", 0.0)),
            value=float(data.get("value", 0.0)),
            in_x=float(data.get("in_x", -0.1)),
            in_y=float(data.get("in_y", 0.0)),
            out_x=float(data.get("out_x", 0.1)),
            out_y=float(data.get("out_y", 0.0)),
            tangent_type=TangentType(data.get("tangent_type", "auto")),
            broken=bool(data.get("broken", False)),
            weighted=bool(data.get("weighted", True)),
        )


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _solve_cubic_bezier_u(x: float, c1x: float, c2x: float) -> float:
    """Solve B_x(u) = x for u in [0, 1] where P0x=0, P1x=c1x, P2x=c2x, P3x=1.

    Uses Newton-Raphson with bisection fallback. Mirrors the exported C++ solver.
    """
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0

    # Polynomial coefficients: B(u) = ((ax * u + bx) * u + cx) * u
    cx = 3.0 * c1x
    bx = 3.0 * (c2x - c1x) - cx
    ax = 1.0 - cx - bx

    u = x  # initial guess
    for _ in range(8):
        bx_u = ((ax * u + bx) * u + cx) * u - x
        if abs(bx_u) < 1e-7:
            return _clamp(u, 0.0, 1.0)
        dbx_u = (3.0 * ax * u + 2.0 * bx) * u + cx
        if abs(dbx_u) < 1e-7:
            break
        u -= bx_u / dbx_u
        if u < 0.0 or u > 1.0:
            break

    # Bisection fallback (guaranteed convergence for monotonic c1x, c2x in [0, 1])
    lo = 0.0
    hi = 1.0
    u = x
    for _ in range(32):
        bx_u = ((ax * u + bx) * u + cx) * u
        if abs(bx_u - x) < 1e-7:
            return u
        if bx_u < x:
            lo = u
        else:
            hi = u
        u = 0.5 * (lo + hi)
    return u


class EasingCurve:
    """Multi-point cubic Bezier easing curve with Maya Graph Editor semantics."""

    def __init__(self, name: str = "EaseCustom", keyframes: Optional[List[Keyframe]] = None) -> None:
        self.name: str = name
        if keyframes is not None:
            self.keyframes: List[Keyframe] = keyframes
        else:
            self.keyframes = [
                Keyframe(time=0.0, value=0.0, in_x=-0.3333, in_y=0.0, out_x=0.3333, out_y=0.0, tangent_type=TangentType.AUTO),
                Keyframe(time=1.0, value=1.0, in_x=-0.3333, in_y=0.0, out_x=0.3333, out_y=0.0, tangent_type=TangentType.AUTO),
            ]
        self.sort_keyframes()
        self.recompute_tangents()

    def clone(self) -> EasingCurve:
        c = EasingCurve(self.name, [k.clone() for k in self.keyframes])
        return c

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "keyframes": [k.to_dict() for k in self.keyframes],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> EasingCurve:
        name = str(data.get("name", "EaseCustom"))
        kfs = [Keyframe.from_dict(k) for k in data.get("keyframes", [])]
        if not kfs:
            kfs = [Keyframe(0.0, 0.0), Keyframe(1.0, 1.0)]
        curve = cls(name=name, keyframes=kfs)
        return curve

    def sort_keyframes(self) -> None:
        self.keyframes.sort(key=lambda k: k.time)

    def ensure_min_spacing(self, min_dt: float = 1e-4) -> None:
        self.sort_keyframes()
        for i in range(1, len(self.keyframes)):
            if self.keyframes[i].time <= self.keyframes[i - 1].time + min_dt:
                self.keyframes[i].time = self.keyframes[i - 1].time + min_dt

    def recompute_tangents(self) -> None:
        """Recompute handles for all non-FREE keyframes according to their TangentType."""
        n = len(self.keyframes)
        if n == 0:
            return
        if n == 1:
            k = self.keyframes[0]
            if k.tangent_type != TangentType.FREE:
                k.in_x, k.in_y = -0.1, 0.0
                k.out_x, k.out_y = 0.1, 0.0
            return

        for i, k in enumerate(self.keyframes):
            if k.tangent_type == TangentType.FREE:
                # Enforce handle X directions even in FREE mode
                if k.in_x > 0.0:
                    k.in_x = 0.0
                if k.out_x < 0.0:
                    k.out_x = 0.0
                continue

            prev_k = self.keyframes[i - 1] if i > 0 else None
            next_k = self.keyframes[i + 1] if i < n - 1 else None

            dt_prev = (k.time - prev_k.time) if prev_k is not None else (next_k.time - k.time)
            dt_next = (next_k.time - k.time) if next_k is not None else (k.time - prev_k.time)
            dt_prev = max(dt_prev, 1e-4)
            dt_next = max(dt_next, 1e-4)

            in_dx = dt_prev / 3.0
            out_dx = dt_next / 3.0

            if k.tangent_type == TangentType.FLAT:
                k.in_x, k.in_y = -in_dx, 0.0
                k.out_x, k.out_y = out_dx, 0.0

            elif k.tangent_type == TangentType.STEPPED:
                k.in_x, k.in_y = -in_dx, 0.0
                k.out_x, k.out_y = 0.0, 0.0

            elif k.tangent_type == TangentType.LINEAR:
                if prev_k is not None:
                    slope_in = (k.value - prev_k.value) / dt_prev
                    k.in_x = -in_dx
                    k.in_y = -slope_in * in_dx
                else:
                    k.in_x, k.in_y = -in_dx, 0.0

                if next_k is not None:
                    slope_out = (next_k.value - k.value) / dt_next
                    k.out_x = out_dx
                    k.out_y = slope_out * out_dx
                else:
                    k.out_x, k.out_y = out_dx, 0.0

            elif k.tangent_type == TangentType.SPLINE:
                if prev_k is not None and next_k is not None:
                    slope = (next_k.value - prev_k.value) / max(next_k.time - prev_k.time, 1e-4)
                elif next_k is not None:
                    slope = (next_k.value - k.value) / dt_next
                else:
                    slope = (k.value - prev_k.value) / dt_prev
                k.in_x, k.in_y = -in_dx, -slope * in_dx
                k.out_x, k.out_y = out_dx, slope * out_dx

            elif k.tangent_type == TangentType.AUTO:
                # Maya Auto Tangent: flat at endpoints & extrema, smooth monotonic slope otherwise
                if prev_k is None or next_k is None:
                    slope = 0.0
                else:
                    s_prev = (k.value - prev_k.value) / dt_prev
                    s_next = (next_k.value - k.value) / dt_next
                    if s_prev * s_next <= 0.0:
                        slope = 0.0
                    else:
                        # Fritsch-Carlson harmonic-style clamped slope
                        slope = (2.0 * s_prev * s_next) / (s_prev + s_next)
                        max_s = 2.0 * min(abs(s_prev), abs(s_next))
                        slope = _clamp(slope, -max_s, max_s)
                k.in_x, k.in_y = -in_dx, -slope * in_dx
                k.out_x, k.out_y = out_dx, slope * out_dx

    def set_handle(self, index: int, is_out: bool, rel_x: float, rel_y: float) -> None:
        """Update a keyframe's in or out tangent handle respecting broken & weighted flags."""
        if not (0 <= index < len(self.keyframes)):
            return
        k = self.keyframes[index]
        k.tangent_type = TangentType.FREE

        prev_k = self.keyframes[index - 1] if index > 0 else None
        next_k = self.keyframes[index + 1] if index < len(self.keyframes) - 1 else None

        dt_prev = (k.time - prev_k.time) if prev_k is not None else 0.3
        dt_next = (next_k.time - k.time) if next_k is not None else 0.3
        dt_prev = max(dt_prev, 1e-4)
        dt_next = max(dt_next, 1e-4)

        if is_out:
            dx = max(0.0, rel_x)
            dy = rel_y
            if not k.weighted:
                # Keep standard 1/3 horizontal weight, preserve angle
                target_dx = dt_next / 3.0
                if dx > 1e-6:
                    slope = dy / dx
                    dx = target_dx
                    dy = slope * target_dx
                else:
                    dx = target_dx
                    dy = 0.0
            else:
                dx = min(dx, dt_next)
            k.out_x = dx
            k.out_y = dy

            if not k.broken:
                # Mirror angle to incoming handle
                if dx > 1e-6:
                    slope = dy / dx
                    in_len_x = abs(k.in_x) if k.weighted else (dt_prev / 3.0)
                    in_len_x = _clamp(in_len_x, 1e-4, dt_prev)
                    k.in_x = -in_len_x
                    k.in_y = -slope * in_len_x
                else:
                    k.in_x = -(dt_prev / 3.0) if not k.weighted else min(k.in_x, -1e-4)
                    k.in_y = -dy
        else:
            dx = min(0.0, rel_x)
            dy = rel_y
            if not k.weighted:
                target_dx = dt_prev / 3.0
                if abs(dx) > 1e-6:
                    slope = dy / dx
                    dx = -target_dx
                    dy = -slope * target_dx
                else:
                    dx = -target_dx
                    dy = 0.0
            else:
                dx = max(dx, -dt_prev)
            k.in_x = dx
            k.in_y = dy

            if not k.broken:
                if abs(dx) > 1e-6:
                    slope = dy / dx
                    out_len_x = abs(k.out_x) if k.weighted else (dt_next / 3.0)
                    out_len_x = _clamp(out_len_x, 1e-4, dt_next)
                    k.out_x = out_len_x
                    k.out_y = slope * out_len_x
                else:
                    k.out_x = (dt_next / 3.0) if not k.weighted else max(k.out_x, 1e-4)
                    k.out_y = -dy

    def unify_tangent(self, index: int) -> None:
        if not (0 <= index < len(self.keyframes)):
            return
        k = self.keyframes[index]
        k.broken = False
        # Average the slopes of in and out handles
        slopes: List[float] = []
        if abs(k.in_x) > 1e-5:
            slopes.append(k.in_y / k.in_x)
        if abs(k.out_x) > 1e-5:
            slopes.append(k.out_y / k.out_x)
        if slopes:
            avg_slope = sum(slopes) / len(slopes)
            k.in_y = avg_slope * k.in_x
            k.out_y = avg_slope * k.out_x

    def insert_keyframe(self, time: float, value: Optional[float] = None) -> int:
        """Insert a keyframe at `time`. If `value` is None, evaluates current curve."""
        if value is None:
            value = self.evaluate(time)
        new_kf = Keyframe(time=time, value=value, tangent_type=TangentType.AUTO)
        self.keyframes.append(new_kf)
        self.sort_keyframes()
        self.recompute_tangents()
        return self.keyframes.index(new_kf)

    def delete_keyframes(self, indices: List[int]) -> None:
        """Delete keyframes by indices, always keeping at least 2 keyframes."""
        if len(self.keyframes) <= 2:
            return
        idx_set = set(indices)
        remaining = [k for i, k in enumerate(self.keyframes) if i not in idx_set]
        if len(remaining) < 2:
            # Keep first and last from original
            remaining = [self.keyframes[0], self.keyframes[-1]]
        self.keyframes = remaining
        self.recompute_tangents()

    def reverse_horizontal(self) -> None:
        """Mirror the curve horizontally (e.g. EaseIn <-> EaseOut)."""
        if len(self.keyframes) < 2:
            return
        t0 = self.start_time
        t1 = self.end_time
        v0 = self.keyframes[0].value
        v1 = self.keyframes[-1].value
        new_kfs: List[Keyframe] = []
        for k in reversed(self.keyframes):
            nk = k.clone()
            nk.time = t0 + (t1 - k.time)
            nk.value = v0 + (v1 - k.value)
            # Swap in/out handles and flip both axes
            old_in_x, old_in_y = k.in_x, k.in_y
            old_out_x, old_out_y = k.out_x, k.out_y
            nk.in_x = -old_out_x
            nk.in_y = -old_out_y
            nk.out_x = -old_in_x
            nk.out_y = -old_in_y
            new_kfs.append(nk)
        self.keyframes = new_kfs
        self.sort_keyframes()
        self.recompute_tangents()

    def invert_vertical(self) -> None:
        """Invert curve values vertically around [min, max] (or [0, 1])."""
        if not self.keyframes:
            return
        min_v = min(0.0, min(k.value for k in self.keyframes))
        max_v = max(1.0, max(k.value for k in self.keyframes))
        for k in self.keyframes:
            k.value = min_v + (max_v - k.value)
            k.in_y = -k.in_y
            k.out_y = -k.out_y
        self.recompute_tangents()

    def normalize_values(self) -> None:
        """Normalize curve value range to [0.0, 1.0]."""
        if not self.keyframes:
            return
        _, _, min_v, max_v = self.get_bounds()
        span = max_v - min_v
        if span < 1e-6:
            return
        for k in self.keyframes:
            k.value = (k.value - min_v) / span
            k.in_y /= span
            k.out_y /= span
        self.recompute_tangents()

    def scale_keyframes(
        self,
        indices: List[int],
        scale_t: float,
        scale_v: float,
        pivot_t: Optional[float] = None,
        pivot_v: Optional[float] = None,
    ) -> None:
        """Scale selected keyframes (and their handles) around a pivot."""
        valid = [i for i in indices if 0 <= i < len(self.keyframes)]
        if len(valid) < 2:
            return
        kfs = [self.keyframes[i] for i in valid]
        if pivot_t is None:
            pivot_t = 0.5 * (min(k.time for k in kfs) + max(k.time for k in kfs))
        if pivot_v is None:
            pivot_v = 0.5 * (min(k.value for k in kfs) + max(k.value for k in kfs))
        for k in kfs:
            k.time = pivot_t + (k.time - pivot_t) * scale_t
            k.value = pivot_v + (k.value - pivot_v) * scale_v
            k.in_x *= scale_t
            k.out_x *= scale_t
            k.in_y *= scale_v
            k.out_y *= scale_v
        self.sort_keyframes()
        self.recompute_tangents()

    def repeat_curve(self, count: int = 2, pingpong: bool = False) -> None:
        """Repeat the current curve `count` times within [start_time, end_time]."""
        count = max(2, min(20, int(count)))
        if len(self.keyframes) < 2:
            return
        t0 = self.start_time
        t1 = self.end_time
        span = max(t1 - t0, 1e-4)
        seg_span = span / float(count)
        orig = [k.clone() for k in self.keyframes]

        new_kfs: List[Keyframe] = []
        for rep in range(count):
            rev = pingpong and (rep % 2 == 1)
            src = list(reversed(orig)) if rev else orig
            start_idx = 0 if rep == 0 else 1
            for j in range(start_idx, len(src)):
                k = src[j]
                norm_t = (t1 - k.time) / span if rev else (k.time - t0) / span
                nt = t0 + rep * seg_span + norm_t * seg_span
                nk = k.clone()
                nk.time = nt
                if rev:
                    nk.in_x = -k.out_x / count
                    nk.in_y = k.out_y
                    nk.out_x = -k.in_x / count
                    nk.out_y = k.in_y
                else:
                    nk.in_x = k.in_x / count
                    nk.out_x = k.out_x / count
                if j == 0 and rep > 0:
                    nk.broken = True
                new_kfs.append(nk)

        self.keyframes = new_kfs
        self.sort_keyframes()
        self.recompute_tangents()

    def offset_keyframes(self, indices: List[int], dt: float, dv: float) -> None:
        """Offset time and value of selected keyframes by (dt, dv)."""
        for i in indices:
            if 0 <= i < len(self.keyframes):
                self.keyframes[i].time += dt
                self.keyframes[i].value += dv
        self.sort_keyframes()
        self.recompute_tangents()

    def align_keyframes_value(self, indices: List[int], target_value: float) -> None:
        """Set all selected keyframes to the same value."""
        for i in indices:
            if 0 <= i < len(self.keyframes):
                self.keyframes[i].value = target_value
        self.recompute_tangents()

    def evaluate(self, t: float) -> float:
        """Evaluate the curve at time `t`."""
        n = len(self.keyframes)
        if n == 0:
            return 0.0
        if n == 1:
            return self.keyframes[0].value
        if t <= self.keyframes[0].time:
            return self.keyframes[0].value
        if t >= self.keyframes[-1].time:
            return self.keyframes[-1].value

        # Binary search for segment [k0, k1]
        lo = 0
        hi = n - 1
        while hi - lo > 1:
            mid = (lo + hi) >> 1
            if self.keyframes[mid].time <= t:
                lo = mid
            else:
                hi = mid

        k0 = self.keyframes[lo]
        k1 = self.keyframes[hi]

        if k0.tangent_type == TangentType.STEPPED:
            return k0.value

        dt = k1.time - k0.time
        if dt <= 1e-7:
            return k0.value

        # Clamp handle X into [0, dt] so B_x(u) is monotonic
        c1x = _clamp(k0.out_x / dt, 0.0, 1.0)
        c2x = 1.0 + _clamp(k1.in_x / dt, -1.0, 0.0)
        x = (t - k0.time) / dt

        u = _solve_cubic_bezier_u(x, c1x, c2x)
        inv = 1.0 - u

        p0y = k0.value
        p1y = k0.value + k0.out_y
        p2y = k1.value + k1.in_y
        p3y = k1.value

        return (
            inv * inv * inv * p0y
            + 3.0 * inv * inv * u * p1y
            + 3.0 * inv * u * u * p2y
            + u * u * u * p3y
        )

    def evaluate_derivative(self, t: float, eps: float = 1e-4) -> float:
        t0 = max(self.start_time, t - eps)
        t1 = min(self.end_time, t + eps)
        if t1 - t0 < 1e-7:
            return 0.0
        return (self.evaluate(t1) - self.evaluate(t0)) / (t1 - t0)

    def sample_lut(self, count: int) -> List[float]:
        """Sample `count` evenly spaced points across [start_time, end_time]."""
        if count < 2:
            count = 2
        t0 = self.start_time
        t1 = self.end_time
        span = t1 - t0
        return [self.evaluate(t0 + span * (i / (count - 1))) for i in range(count)]

    @property
    def start_time(self) -> float:
        return self.keyframes[0].time if self.keyframes else 0.0

    @property
    def end_time(self) -> float:
        return self.keyframes[-1].time if self.keyframes else 1.0

    def get_bounds(self) -> Tuple[float, float, float, float]:
        """Return (min_t, max_t, min_v, max_v) including curve samples & handles."""
        if not self.keyframes:
            return (0.0, 1.0, 0.0, 1.0)
        min_t = self.keyframes[0].time
        max_t = self.keyframes[-1].time
        min_v = min(k.value for k in self.keyframes)
        max_v = max(k.value for k in self.keyframes)
        for v in self.sample_lut(64):
            min_v = min(min_v, v)
            max_v = max(max_v, v)
        if max_t - min_t < 1e-3:
            max_t = min_t + 1.0
        if max_v - min_v < 1e-3:
            min_v -= 0.5
            max_v += 0.5
        return (min_t, max_t, min_v, max_v)


class CurveProject:
    """Container for multiple named easing curves."""

    def __init__(self, curves: Optional[List[EasingCurve]] = None) -> None:
        self.curves: List[EasingCurve] = curves if curves else [EasingCurve("EaseInOut")]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": 1,
            "curves": [c.to_dict() for c in self.curves],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CurveProject:
        curves_raw = data.get("curves", [])
        curves = [EasingCurve.from_dict(c) for c in curves_raw]
        if not curves:
            curves = [EasingCurve("EaseInOut")]
        return cls(curves=curves)
