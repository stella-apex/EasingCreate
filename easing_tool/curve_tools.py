from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .curve_model import EasingCurve, Keyframe, TangentType


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 == edge0:
        return 0.0
    t = _clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


_SAFE_MATH_ENV: Dict[str, object] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "atan2": math.atan2,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "sqrt": math.sqrt,
    "pow": pow,
    "abs": abs,
    "min": min,
    "max": max,
    "floor": math.floor,
    "ceil": math.ceil,
    "clamp": _clamp,
    "lerp": _lerp,
    "smoothstep": _smoothstep,
    "pi": math.pi,
    "tau": math.tau,
    "e": math.e,
}


def _fit_curve_from_samples(
    ts: List[float],
    vs: List[float],
    tolerance: float = 0.005,
    max_keys: int = 12,
    curve_name: str = "EaseFitted",
) -> EasingCurve:
    """Greedy error-driven Bezier key reduction fitting (ts, vs) within `tolerance`."""
    n = len(ts)
    if n < 2:
        return EasingCurve(curve_name)

    tol = max(1e-4, float(tolerance))
    cap = max(2, min(64, int(max_keys)))

    # Compute numerical slopes at all sample points for Hermite-style handles
    slopes: List[float] = [0.0] * n
    for i in range(n):
        if i == 0:
            dt = max(ts[1] - ts[0], 1e-6)
            slopes[i] = (vs[1] - vs[0]) / dt
        elif i == n - 1:
            dt = max(ts[-1] - ts[-2], 1e-6)
            slopes[i] = (vs[-1] - vs[-2]) / dt
        else:
            dt = max(ts[i + 1] - ts[i - 1], 1e-6)
            slopes[i] = (vs[i + 1] - vs[i - 1]) / dt

    selected = [0, n - 1]

    def build_candidate(indices: List[int]) -> EasingCurve:
        kfs: List[Keyframe] = []
        m = len(indices)
        for pos, idx in enumerate(indices):
            t_cur = ts[idx]
            v_cur = vs[idx]
            dt_prev = (t_cur - ts[indices[pos - 1]]) if pos > 0 else (ts[indices[pos + 1]] - t_cur)
            dt_next = (ts[indices[pos + 1]] - t_cur) if pos < m - 1 else (t_cur - ts[indices[pos - 1]])
            in_dx = max(dt_prev, 1e-4) / 3.0
            out_dx = max(dt_next, 1e-4) / 3.0
            sl = slopes[idx]
            kfs.append(
                Keyframe(
                    time=t_cur,
                    value=v_cur,
                    in_x=-in_dx,
                    in_y=-sl * in_dx,
                    out_x=out_dx,
                    out_y=sl * out_dx,
                    tangent_type=TangentType.FREE,
                    broken=False,
                    weighted=True,
                )
            )
        return EasingCurve(name=curve_name, keyframes=kfs)

    candidate = build_candidate(selected)
    while len(selected) < cap:
        worst_err = 0.0
        worst_idx = -1
        sel_set = set(selected)
        for i in range(1, n - 1):
            if i in sel_set:
                continue
            err = abs(candidate.evaluate(ts[i]) - vs[i])
            if err > worst_err:
                worst_err = err
                worst_idx = i
        if worst_err <= tol or worst_idx < 0:
            break
        selected.append(worst_idx)
        selected.sort()
        candidate = build_candidate(selected)

    return candidate


def simplify_curve(
    curve: EasingCurve,
    tolerance: float = 0.005,
    max_keys: int = 12,
) -> EasingCurve:
    """Reduce keyframe count of `curve` while preserving shape within `tolerance`."""
    if len(curve.keyframes) <= 2:
        return curve.clone()
    t0 = curve.start_time
    t1 = curve.end_time
    span = max(t1 - t0, 1e-5)
    n_samples = max(120, min(400, len(curve.keyframes) * 3))
    ts = [t0 + span * (i / n_samples) for i in range(n_samples + 1)]
    vs = [curve.evaluate(t) for t in ts]
    return _fit_curve_from_samples(ts, vs, tolerance=tolerance, max_keys=max_keys, curve_name=curve.name)


def evaluate_expression_curve(
    expression: str,
    tolerance: float = 0.004,
    max_keys: int = 14,
    curve_name: str = "EaseExpr",
) -> Tuple[EasingCurve, float]:
    """Generate a Bezier curve from a mathematical expression of `t` in [0, 1].

    Returns:
        (EasingCurve, max_fit_error)
    """
    expr = expression.strip()
    if not expr:
        raise ValueError("数式が空です。")
    if "__" in expr:
        raise ValueError("使用できないトークンが含まれています。")

    code = compile(expr, "<expression>", "eval")
    n_samples = 200
    ts = [i / n_samples for i in range(n_samples + 1)]
    vs: List[float] = []
    env = dict(_SAFE_MATH_ENV)
    for t in ts:
        env["t"] = t
        val = eval(code, {"__builtins__": {}}, env)
        if not isinstance(val, (int, float)) or math.isnan(val) or math.isinf(val):
            raise ValueError(f"t={t:.3f} で無効な数値になりました: {val}")
        vs.append(float(val))

    curve = _fit_curve_from_samples(ts, vs, tolerance=tolerance, max_keys=max_keys, curve_name=curve_name)
    max_err = max(abs(curve.evaluate(t) - v) for t, v in zip(ts, vs))
    return curve, max_err


def blend_curves(
    curve_a: EasingCurve,
    curve_b: EasingCurve,
    mode: str = "mix",
    weight: float = 0.5,
    tolerance: float = 0.004,
    max_keys: int = 14,
    curve_name: str = "EaseBlend",
) -> EasingCurve:
    """Combine two curves via mix / multiply / add / max / min and fit into a clean Bezier curve."""
    n_samples = 200
    ts = [i / n_samples for i in range(n_samples + 1)]
    vs: List[float] = []

    ta0, ta1 = curve_a.start_time, curve_a.end_time
    tb0, tb1 = curve_b.start_time, curve_b.end_time
    w = float(weight)

    for r in ts:
        va = curve_a.evaluate(ta0 + (ta1 - ta0) * r)
        vb = curve_b.evaluate(tb0 + (tb1 - tb0) * r)
        if mode == "multiply":
            v = va * vb
        elif mode == "add":
            v = va + w * vb
        elif mode == "max":
            v = max(va, vb)
        elif mode == "min":
            v = min(va, vb)
        else:  # mix
            v = (1.0 - w) * va + w * vb
        vs.append(v)

    return _fit_curve_from_samples(ts, vs, tolerance=tolerance, max_keys=max_keys, curve_name=curve_name)


def distribute_keyframes_evenly(curve: EasingCurve, indices: List[int]) -> None:
    """Space selected keyframes evenly in time between the earliest and latest selected key."""
    valid = sorted(i for i in set(indices) if 0 <= i < len(curve.keyframes))
    if len(valid) < 3:
        return
    t0 = curve.keyframes[valid[0]].time
    t1 = curve.keyframes[valid[-1]].time
    span = t1 - t0
    count = len(valid) - 1
    for step, idx in enumerate(valid):
        curve.keyframes[idx].time = t0 + span * (step / count)
    curve.sort_keyframes()
    curve.recompute_tangents()


def smooth_keyframes_values(curve: EasingCurve, indices: List[int], strength: float = 0.5) -> None:
    """Smooth values of interior selected keyframes using weighted neighbor averaging."""
    valid = sorted(i for i in set(indices) if 0 <= i < len(curve.keyframes))
    if len(valid) < 3:
        return
    s = _clamp(float(strength), 0.0, 1.0)
    orig_vals = [curve.keyframes[i].value for i in valid]
    for pos in range(1, len(valid) - 1):
        avg = 0.25 * orig_vals[pos - 1] + 0.5 * orig_vals[pos] + 0.25 * orig_vals[pos + 1]
        curve.keyframes[valid[pos]].value = orig_vals[pos] * (1.0 - s) + avg * s
    curve.recompute_tangents()
