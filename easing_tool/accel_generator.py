from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Tuple

from .curve_model import EasingCurve, Keyframe, TangentType


class AccelMode(str, Enum):
    MULTIPLY = "multiply"  # v_k = (1 + r)^k
    ADD = "add"            # v_k = max(min_speed, 1 + k * r)


@dataclass
class AccelSegmentInfo:
    """Summary of one constant-speed interval produced by the acceleration calculator."""

    index: int
    start_frame: int
    end_frame: int
    speed_multiplier: float
    start_value: float
    end_value: float


def compute_accel_curve(
    total_frames: int,
    interval_frames: int,
    accel_percent: float,
    mode: AccelMode = AccelMode.MULTIPLY,
    tangent_type: TangentType = TangentType.LINEAR,
    normalize_time: bool = True,
    curve_name: str = "EaseAccel",
    min_speed: float = 0.01,
) -> Tuple[EasingCurve, List[AccelSegmentInfo]]:
    """Generate a multi-keyframe easing curve by applying acceleration/deceleration every X frames.

    Args:
        total_frames: Total duration in frames (>= 1).
        interval_frames: Step interval X in frames where speed changes (>= 1).
        accel_percent: Positive for acceleration (+50 -> +50%), negative for deceleration (-30 -> -30%).
        mode: MULTIPLY (compound factor each interval) or ADD (linear increment each interval).
        tangent_type: Tangent interpolation style for generated keyframes.
        normalize_time: If True, time is mapped to [0.0, 1.0]; otherwise [0.0, total_frames].
        curve_name: Name assigned to the generated EasingCurve.
        min_speed: Floor for speed multiplier to keep progress strictly positive.

    Returns:
        (EasingCurve, List[AccelSegmentInfo])
    """
    total_f = max(1, int(total_frames))
    step_f = max(1, int(interval_frames))
    rate = float(accel_percent) / 100.0

    # Build frame boundaries: 0, X, 2X, ..., total_f
    boundaries: List[int] = list(range(0, total_f, step_f))
    if not boundaries or boundaries[-1] != total_f:
        boundaries.append(total_f)

    # Calculate speed and displacement for each segment
    speeds: List[float] = []
    cum_disp: List[float] = [0.0]

    for seg_idx in range(len(boundaries) - 1):
        f0 = boundaries[seg_idx]
        f1 = boundaries[seg_idx + 1]
        df = float(f1 - f0)

        if mode == AccelMode.MULTIPLY:
            factor = max(min_speed, 1.0 + rate)
            speed = max(min_speed, factor ** seg_idx)
        else:
            speed = max(min_speed, 1.0 + seg_idx * rate)

        speeds.append(speed)
        cum_disp.append(cum_disp[-1] + speed * df)

    total_disp = cum_disp[-1]
    if total_disp <= 1e-9:
        total_disp = 1.0

    # Normalize values to [0.0, 1.0]
    norm_vals = [d / total_disp for d in cum_disp]
    norm_vals[0] = 0.0
    norm_vals[-1] = 1.0

    keyframes: List[Keyframe] = []
    for i, frame in enumerate(boundaries):
        t = (frame / float(total_f)) if normalize_time else float(frame)
        # Last keyframe uses FLAT when stepped so final value holds cleanly
        tt = TangentType.FLAT if (tangent_type == TangentType.STEPPED and i == len(boundaries) - 1) else tangent_type
        keyframes.append(
            Keyframe(
                time=t,
                value=norm_vals[i],
                tangent_type=tt,
                broken=(tt == TangentType.LINEAR),
                weighted=True,
            )
        )

    curve = EasingCurve(name=curve_name, keyframes=keyframes)

    segments: List[AccelSegmentInfo] = []
    for seg_idx in range(len(boundaries) - 1):
        segments.append(
            AccelSegmentInfo(
                index=seg_idx,
                start_frame=boundaries[seg_idx],
                end_frame=boundaries[seg_idx + 1],
                speed_multiplier=speeds[seg_idx],
                start_value=norm_vals[seg_idx],
                end_value=norm_vals[seg_idx + 1],
            )
        )

    return curve, segments
