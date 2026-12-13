from __future__ import annotations

import math
import re
from typing import List, Optional, Tuple

from .curve_model import EasingCurve, Keyframe, TangentType


def _eval_spring(t: float, stiffness: float, damping: float, mass: float, v0: float) -> float:
    """Analytical solution of m*x'' + c*x' + k*(x - 1) = 0 with x(0)=0, x'(0)=v0."""
    if t <= 0.0:
        return 0.0
    m = max(0.05, mass)
    k = max(1.0, stiffness)
    c = max(0.0, damping)

    omega0 = math.sqrt(k / m)
    zeta = c / (2.0 * math.sqrt(k * m))
    x0 = -1.0  # y = x - 1 -> y(0) = -1, y'(0) = v0

    if zeta < 1.0 - 1e-5:
        # Underdamped (oscillating overshoot)
        omega_d = omega0 * math.sqrt(1.0 - zeta * zeta)
        decay = math.exp(-zeta * omega0 * t)
        a = x0
        b = (v0 + zeta * omega0 * x0) / omega_d
        y = decay * (a * math.cos(omega_d * t) + b * math.sin(omega_d * t))
    elif zeta > 1.0 + 1e-5:
        # Overdamped
        s = math.sqrt(zeta * zeta - 1.0)
        r1 = -omega0 * (zeta - s)
        r2 = -omega0 * (zeta + s)
        c1 = (v0 - r2 * x0) / (r1 - r2)
        c2 = x0 - c1
        y = c1 * math.exp(r1 * t) + c2 * math.exp(r2 * t)
    else:
        # Critically damped
        y = (x0 + (v0 + omega0 * x0) * t) * math.exp(-omega0 * t)

    return 1.0 + y


def compute_spring_curve(
    stiffness: float = 180.0,
    damping: float = 12.0,
    mass: float = 1.0,
    initial_velocity: float = 0.0,
    duration: float = 1.2,
    max_keys: int = 10,
    curve_name: str = "EaseSpring",
) -> Tuple[EasingCurve, float]:
    """Generate a smooth Bezier curve approximating a physical damped spring.

    Places keyframes at exact local extrema (overshoot peaks/valleys) plus evenly
    spaced guide points so the Bezier curve faithfully captures the oscillation.

    Returns:
        (EasingCurve, damping_ratio_zeta)
    """
    m = max(0.05, float(mass))
    k = max(1.0, float(stiffness))
    c = max(0.0, float(damping))
    dur = max(0.1, float(duration))
    zeta = c / (2.0 * math.sqrt(k * m))

    # Sample densely to find exact extrema
    n_samples = 300
    ts = [dur * (i / n_samples) for i in range(n_samples + 1)]
    vs = [_eval_spring(t, k, c, m, initial_velocity) for t in ts]

    key_times: List[float] = [0.0, dur]
    for i in range(1, n_samples):
        if (vs[i] >= vs[i - 1] and vs[i] > vs[i + 1]) or (vs[i] <= vs[i - 1] and vs[i] < vs[i + 1]):
            if abs(vs[i] - 1.0) > 0.004:
                key_times.append(ts[i])

    # If few extrema (overdamped / critically damped), add intermediate guide points
    target_keys = max(3, min(24, int(max_keys)))
    if len(key_times) < min(target_keys, 5):
        for frac in (0.15, 0.35, 0.60, 0.82):
            key_times.append(dur * frac)

    # Sort and deduplicate close times
    key_times.sort()
    filtered: List[float] = [key_times[0]]
    min_gap = dur * 0.03
    for t in key_times[1:-1]:
        if t - filtered[-1] >= min_gap and (dur - t) >= min_gap:
            filtered.append(t)
    filtered.append(dur)

    # Cap to target_keys while keeping start, end, and earliest largest oscillations
    if len(filtered) > target_keys:
        filtered = filtered[: target_keys - 1] + [dur]

    kfs: List[Keyframe] = []
    for i, t in enumerate(filtered):
        nt = t / dur
        val = 0.0 if i == 0 else (1.0 if i == len(filtered) - 1 else _eval_spring(t, k, c, m, initial_velocity))
        tt = TangentType.FLAT if i == len(filtered) - 1 else TangentType.AUTO
        kfs.append(Keyframe(time=nt, value=val, tangent_type=tt))

    curve = EasingCurve(name=curve_name, keyframes=kfs)
    return curve, zeta


_CUBIC_BEZIER_RE = re.compile(
    r"cubic-bezier\s*\(\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*,\s*([-+]?\d*\.?\d+)\s*\)",
    re.IGNORECASE,
)


def parse_css_cubic_bezier(text: str, curve_name: str = "EaseCSS") -> Optional[EasingCurve]:
    """Parse a CSS cubic-bezier(x1, y1, x2, y2) string (or 4 comma-separated numbers)."""
    m = _CUBIC_BEZIER_RE.search(text)
    if m:
        x1, y1, x2, y2 = (float(m.group(i)) for i in range(1, 5))
    else:
        nums = re.findall(r"[-+]?\d*\.?\d+", text)
        if len(nums) != 4:
            return None
        x1, y1, x2, y2 = (float(n) for n in nums)

    x1 = max(0.0, min(1.0, x1))
    x2 = max(0.0, min(1.0, x2))
    k0 = Keyframe(
        time=0.0,
        value=0.0,
        in_x=-0.2,
        in_y=0.0,
        out_x=x1,
        out_y=y1,
        tangent_type=TangentType.FREE,
        broken=True,
        weighted=True,
    )
    k1 = Keyframe(
        time=1.0,
        value=1.0,
        in_x=x2 - 1.0,
        in_y=y2 - 1.0,
        out_x=0.2,
        out_y=0.0,
        tangent_type=TangentType.FREE,
        broken=True,
        weighted=True,
    )
    return EasingCurve(name=curve_name, keyframes=[k0, k1])


def curve_to_css_string(curve: EasingCurve) -> str:
    """Export a 2-key curve as CSS cubic-bezier(...), or multi-key curve as CSS linear(...)."""
    if len(curve.keyframes) == 2:
        k0, k1 = curve.keyframes[0], curve.keyframes[1]
        dt = max(k1.time - k0.time, 1e-5)
        dv = k1.value - k0.value
        if abs(dv) > 1e-5:
            x1 = max(0.0, min(1.0, k0.out_x / dt))
            y1 = k0.out_y / dv
            x2 = max(0.0, min(1.0, 1.0 + k1.in_x / dt))
            y2 = 1.0 + k1.in_y / dv
            return f"cubic-bezier({x1:.4f}, {y1:.4f}, {x2:.4f}, {y2:.4f})"
    # Fallback for multi-point curves: CSS linear()
    samples = curve.sample_lut(25)
    vals = ", ".join(f"{v:.4f}" for v in samples)
    return f"linear({vals})"
