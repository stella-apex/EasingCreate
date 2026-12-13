from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple

from .curve_model import EasingCurve, Keyframe, TangentType


class AccelMode(str, Enum):
    MULTIPLY = "multiply"  # v_k = (1 + r)^k
    ADD = "add"            # v_k = max(min_speed, 1 + k * r)


class AccelPhaseMode(str, Enum):
    SINGLE = "single"      # Constant outside [start_frame, end_frame], accel/decel inside
    S_CURVE = "s_curve"    # Phase 1 [start_frame, switch_frame], Phase 2 [switch_frame, end_frame]


@dataclass
class AccelSegmentInfo:
    """Summary of one constant-speed interval produced by the acceleration calculator."""

    index: int
    start_frame: int
    end_frame: int
    speed_multiplier: float
    start_value: float
    end_value: float
    phase_label: str = "加減速"


def compute_accel_curve(
    total_frames: int,
    interval_frames: int,
    accel_percent: float,
    mode: AccelMode = AccelMode.MULTIPLY,
    tangent_type: TangentType = TangentType.LINEAR,
    normalize_time: bool = True,
    curve_name: str = "EaseAccel",
    min_speed: float = 0.0,
    start_frame: int = 0,
    end_frame: Optional[int] = None,
    phase_mode: AccelPhaseMode = AccelPhaseMode.SINGLE,
    switch_frame: Optional[int] = None,
    second_accel_percent: Optional[float] = None,
) -> Tuple[EasingCurve, List[AccelSegmentInfo]]:
    """Generate a multi-keyframe easing curve by applying acceleration/deceleration every X frames.

    Supports:
      - Sub-range application [start_frame, end_frame] (constant speed before/after)
      - S-curve two-phase mode (accelerate until switch_frame, then decelerate until end_frame)
    """
    total_f = max(1, int(total_frames))
    step_f = max(1, int(interval_frames))
    sf = max(0, min(total_f - 1, int(start_frame)))
    ef = total_f if end_frame is None else max(sf + 1, min(total_f, int(end_frame)))

    rate1 = float(accel_percent) / 100.0
    if second_accel_percent is None:
        # Mirror rate cleanly for S-curve deceleration
        if mode == AccelMode.MULTIPLY and (1.0 + rate1) > 1e-4:
            rate2 = (1.0 / (1.0 + rate1)) - 1.0
        else:
            rate2 = -rate1
    else:
        rate2 = float(second_accel_percent) / 100.0

    sw = (sf + ef) // 2 if switch_frame is None else max(sf + 1, min(ef - 1, int(switch_frame)))

    # Build ordered unique frame boundaries
    raw_bounds: List[Tuple[int, str]] = []  # (frame_end, phase_tag)
    boundaries: List[int] = [0]
    seg_phases: List[str] = []

    if sf > 0:
        boundaries.append(sf)
        seg_phases.append("pre")

    if phase_mode == AccelPhaseMode.S_CURVE and ef - sf >= 2:
        # Phase 1: sf -> sw
        f = sf
        while f < sw:
            nxt = min(sw, f + step_f)
            boundaries.append(nxt)
            seg_phases.append("p1")
            f = nxt
        # Phase 2: sw -> ef
        f = sw
        while f < ef:
            nxt = min(ef, f + step_f)
            boundaries.append(nxt)
            seg_phases.append("p2")
            f = nxt
    else:
        f = sf
        while f < ef:
            nxt = min(ef, f + step_f)
            boundaries.append(nxt)
            seg_phases.append("p1")
            f = nxt

    if ef < total_f:
        boundaries.append(total_f)
        seg_phases.append("post")

    # Compute speed per segment continuously across phases
    speeds: List[float] = []
    phase_labels: List[str] = []
    cum_disp: List[float] = [0.0]

    cur_speed = 1.0
    p1_step = 0
    p2_step = 0

    for seg_idx, tag in enumerate(seg_phases):
        f0 = boundaries[seg_idx]
        f1 = boundaries[seg_idx + 1]
        df = float(f1 - f0)

        if tag == "pre":
            speed = 1.0
            label = "等速(前)"
        elif tag == "p1":
            if p1_step == 0:
                speed = cur_speed
            else:
                if mode == AccelMode.MULTIPLY:
                    speed = max(min_speed, cur_speed * max(1e-6, 1.0 + rate1))
                else:
                    speed = max(min_speed, cur_speed + rate1)
            cur_speed = speed
            p1_step += 1
            label = "前半" if phase_mode == AccelPhaseMode.S_CURVE else "加減速"
        elif tag == "p2":
            if mode == AccelMode.MULTIPLY:
                speed = max(min_speed, cur_speed * max(1e-6, 1.0 + rate2))
            else:
                speed = max(min_speed, cur_speed + rate2)
            cur_speed = speed
            p2_step += 1
            label = "後半"
        else:
            speed = cur_speed
            label = "等速(後)"

        speeds.append(speed)
        phase_labels.append(label)
        cum_disp.append(cum_disp[-1] + speed * df)

    total_disp = cum_disp[-1]
    if total_disp <= 1e-9:
        total_disp = 1.0

    norm_vals = [d / total_disp for d in cum_disp]
    norm_vals[0] = 0.0
    norm_vals[-1] = 1.0

    keyframes: List[Keyframe] = []
    for i, frame in enumerate(boundaries):
        t = (frame / float(total_f)) if normalize_time else float(frame)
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
    for seg_idx in range(len(seg_phases)):
        segments.append(
            AccelSegmentInfo(
                index=seg_idx,
                start_frame=boundaries[seg_idx],
                end_frame=boundaries[seg_idx + 1],
                speed_multiplier=speeds[seg_idx],
                start_value=norm_vals[seg_idx],
                end_value=norm_vals[seg_idx + 1],
                phase_label=phase_labels[seg_idx],
            )
        )

    return curve, segments
