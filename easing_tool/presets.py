from __future__ import annotations

from typing import Callable, Dict, List

from .curve_model import EasingCurve, Keyframe, TangentType


def _cubic_bezier_preset(name: str, x1: float, y1: float, x2: float, y2: float) -> EasingCurve:
    """Create a 2-keyframe curve matching CSS cubic-bezier(x1, y1, x2, y2)."""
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
    return EasingCurve(name=name, keyframes=[k0, k1])


def make_linear() -> EasingCurve:
    k0 = Keyframe(0.0, 0.0, tangent_type=TangentType.LINEAR)
    k1 = Keyframe(1.0, 1.0, tangent_type=TangentType.LINEAR)
    return EasingCurve("Linear", [k0, k1])


def make_ease_in_out_auto() -> EasingCurve:
    k0 = Keyframe(0.0, 0.0, tangent_type=TangentType.AUTO)
    k1 = Keyframe(1.0, 1.0, tangent_type=TangentType.AUTO)
    return EasingCurve("EaseInOut", [k0, k1])


def make_ease_out_bounce() -> EasingCurve:
    """Multi-keyframe bounce curve with broken sharp V-tangents at impacts."""
    kfs = [
        Keyframe(0.0, 0.0, in_x=-0.1, in_y=0.0, out_x=0.18, out_y=0.0, tangent_type=TangentType.FREE, broken=True, weighted=True),
        Keyframe(0.3636, 1.0, in_x=-0.12, in_y=-0.75, out_x=0.09, out_y=-0.55, tangent_type=TangentType.FREE, broken=True, weighted=True),
        Keyframe(0.5455, 0.75, in_x=-0.06, in_y=0.0, out_x=0.06, out_y=0.0, tangent_type=TangentType.FLAT, broken=False, weighted=True),
        Keyframe(0.7273, 1.0, in_x=-0.07, in_y=-0.38, out_x=0.05, out_y=-0.22, tangent_type=TangentType.FREE, broken=True, weighted=True),
        Keyframe(0.8182, 0.9375, in_x=-0.03, in_y=0.0, out_x=0.03, out_y=0.0, tangent_type=TangentType.FLAT, broken=False, weighted=True),
        Keyframe(0.9091, 1.0, in_x=-0.03, in_y=-0.11, out_x=0.025, out_y=-0.05, tangent_type=TangentType.FREE, broken=True, weighted=True),
        Keyframe(0.9545, 0.9844, in_x=-0.015, in_y=0.0, out_x=0.015, out_y=0.0, tangent_type=TangentType.FLAT, broken=False, weighted=True),
        Keyframe(1.0, 1.0, in_x=-0.02, in_y=-0.03, out_x=0.05, out_y=0.0, tangent_type=TangentType.FREE, broken=True, weighted=True),
    ]
    return EasingCurve("EaseOutBounce", kfs)


def make_ease_out_elastic() -> EasingCurve:
    """Multi-keyframe damped oscillation (elastic) curve."""
    kfs = [
        Keyframe(0.0, 0.0, in_x=-0.05, in_y=0.0, out_x=0.04, out_y=0.0, tangent_type=TangentType.FREE, broken=True, weighted=True),
        Keyframe(0.22, 1.28, tangent_type=TangentType.AUTO),
        Keyframe(0.45, 0.88, tangent_type=TangentType.AUTO),
        Keyframe(0.68, 1.05, tangent_type=TangentType.AUTO),
        Keyframe(0.86, 0.98, tangent_type=TangentType.AUTO),
        Keyframe(1.0, 1.0, tangent_type=TangentType.FLAT),
    ]
    return EasingCurve("EaseOutElastic", kfs)


def make_anticipation_overshoot() -> EasingCurve:
    """Maya-style animation curve with anticipation dip and settle overshoot."""
    kfs = [
        Keyframe(0.0, 0.0, tangent_type=TangentType.FLAT),
        Keyframe(0.18, -0.14, tangent_type=TangentType.AUTO),
        Keyframe(0.74, 1.12, tangent_type=TangentType.AUTO),
        Keyframe(1.0, 1.0, tangent_type=TangentType.FLAT),
    ]
    return EasingCurve("AnticipationOvershoot", kfs)


def make_pulse() -> EasingCurve:
    """Smooth 0 -> 1 -> 0 bell pulse."""
    kfs = [
        Keyframe(0.0, 0.0, tangent_type=TangentType.FLAT),
        Keyframe(0.5, 1.0, tangent_type=TangentType.FLAT),
        Keyframe(1.0, 0.0, tangent_type=TangentType.FLAT),
    ]
    return EasingCurve("Pulse", kfs)


def make_stepped_4() -> EasingCurve:
    """4-step quantized curve."""
    kfs = [
        Keyframe(0.0, 0.0, tangent_type=TangentType.STEPPED),
        Keyframe(0.25, 0.25, tangent_type=TangentType.STEPPED),
        Keyframe(0.5, 0.5, tangent_type=TangentType.STEPPED),
        Keyframe(0.75, 0.75, tangent_type=TangentType.STEPPED),
        Keyframe(1.0, 1.0, tangent_type=TangentType.FLAT),
    ]
    return EasingCurve("Stepped4", kfs)


PRESETS: Dict[str, Callable[[], EasingCurve]] = {
    "Linear": make_linear,
    "EaseInOut (Auto)": make_ease_in_out_auto,
    "EaseInQuad": lambda: _cubic_bezier_preset("EaseInQuad", 0.55, 0.085, 0.68, 0.53),
    "EaseOutQuad": lambda: _cubic_bezier_preset("EaseOutQuad", 0.25, 0.46, 0.45, 0.94),
    "EaseInOutQuad": lambda: _cubic_bezier_preset("EaseInOutQuad", 0.455, 0.03, 0.515, 0.955),
    "EaseInCubic": lambda: _cubic_bezier_preset("EaseInCubic", 0.55, 0.055, 0.675, 0.19),
    "EaseOutCubic": lambda: _cubic_bezier_preset("EaseOutCubic", 0.215, 0.61, 0.355, 1.0),
    "EaseInOutCubic": lambda: _cubic_bezier_preset("EaseInOutCubic", 0.645, 0.045, 0.355, 1.0),
    "EaseInExpo": lambda: _cubic_bezier_preset("EaseInExpo", 0.95, 0.05, 0.795, 0.035),
    "EaseOutExpo": lambda: _cubic_bezier_preset("EaseOutExpo", 0.19, 1.0, 0.22, 1.0),
    "EaseInOutExpo": lambda: _cubic_bezier_preset("EaseInOutExpo", 1.0, 0.0, 0.0, 1.0),
    "EaseInBack": lambda: _cubic_bezier_preset("EaseInBack", 0.6, -0.28, 0.735, 0.045),
    "EaseOutBack": lambda: _cubic_bezier_preset("EaseOutBack", 0.175, 0.885, 0.32, 1.275),
    "EaseInOutBack": lambda: _cubic_bezier_preset("EaseInOutBack", 0.68, -0.55, 0.265, 1.55),
    "EaseOutBounce": make_ease_out_bounce,
    "EaseOutElastic": make_ease_out_elastic,
    "Anticipation & Overshoot": make_anticipation_overshoot,
    "Pulse (0 -> 1 -> 0)": make_pulse,
    "Stepped (4 Steps)": make_stepped_4,
}


def get_preset_names() -> List[str]:
    return list(PRESETS.keys())


def create_preset(name: str) -> EasingCurve:
    factory = PRESETS.get(name)
    if factory is None:
        return make_ease_in_out_auto()
    return factory()
