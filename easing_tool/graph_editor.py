from __future__ import annotations

import math
from typing import List, Optional, Set, Tuple

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from .curve_model import EasingCurve, Keyframe, TangentType


def _nice_step(span: float, target_ticks: int = 8) -> float:
    if span <= 0:
        return 0.1
    raw = span / max(target_ticks, 1)
    exp = math.floor(math.log10(raw))
    base = 10.0 ** exp
    frac = raw / base
    if frac <= 1.5:
        nice = 1.0
    elif frac <= 3.0:
        nice = 2.0
    elif frac <= 7.0:
        nice = 5.0
    else:
        nice = 10.0
    return nice * base


class GraphEditorWidget(QWidget):
    """Maya Graph Editor style multi-point Bezier curve editor."""

    curveChanged = Signal()
    selectionChanged = Signal(list)  # list of selected keyframe indices
    aboutToModify = Signal()         # emitted once before a drag / edit for Undo
    playheadScrubbed = Signal(float) # emitted when user scrubs the top ruler
    contextMenuRequested = Signal(QPoint, float, float)  # (global_pos, world_t, world_v)

    MARGIN_LEFT = 52
    MARGIN_TOP = 28
    MARGIN_RIGHT = 14
    MARGIN_BOTTOM = 16

    KEY_HIT_RADIUS = 9.0
    HANDLE_HIT_RADIUS = 8.0

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(460, 320)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.curve: EasingCurve = EasingCurve()
        self.ghost_curve: Optional[EasingCurve] = None
        self.overlay_curves: List[Tuple[str, EasingCurve, QColor]] = []
        self.show_overlays: bool = False
        self.selected_indices: Set[int] = set()

        # Viewport bounds in world space (Time, Value)
        self.view_min_t: float = -0.15
        self.view_max_t: float = 1.15
        self.view_min_v: float = -0.20
        self.view_max_v: float = 1.25

        # Options
        self.grid_snap: bool = False
        self.snap_step: float = 0.05
        self.lock_endpoints: bool = False
        self.display_as_frames: bool = False
        self.display_total_frames: int = 60
        self.show_velocity: bool = False
        self.show_acceleration: bool = False
        self.show_overshoot: bool = True
        self.show_all_handles: bool = False
        self.playhead_t: float = 0.0
        self.show_playhead: bool = True

        # Interaction state
        self._mode: str = "none"  # none | pan | zoom | drag_key | drag_handle | scale_region | marquee | scrub
        self._last_mouse: QPointF = QPointF()
        self._drag_start_mouse: QPointF = QPointF()
        self._drag_start_world: QPointF = QPointF()
        self._drag_orig_keys: List[Tuple[int, float, float]] = []
        self._drag_scale_orig: List[Tuple[int, Keyframe]] = []
        self._active_scale_grip: Optional[str] = None  # 'left' | 'right' | 'top' | 'bottom'
        self._scale_bounds: Optional[Tuple[float, float, float, float]] = None
        self._active_handle: Optional[Tuple[int, bool]] = None  # (kf_index, is_out)
        self._marquee_rect: Optional[QRectF] = None
        self._hover_key: Optional[int] = None
        self._hover_handle: Optional[Tuple[int, bool]] = None
        self._hover_grip: Optional[str] = None
        self._cursor_world: Optional[Tuple[float, float]] = None
        self._cursor_screen: Optional[QPointF] = None
        self._drag_tooltip: Optional[str] = None
        self._modified_in_drag: bool = False
        self._axis_lock: Optional[str] = None  # None | 'x' | 'y'

    def set_ghost_curve(self, curve: Optional[EasingCurve]) -> None:
        self.ghost_curve = curve.clone() if curve is not None else None
        self.update()

    def set_overlay_curves(self, curves: List[Tuple[str, EasingCurve]]) -> None:
        palette = [
            QColor(86, 200, 255, 130),
            QColor(224, 108, 159, 130),
            QColor(162, 155, 254, 130),
            QColor(255, 213, 79, 130),
            QColor(255, 138, 101, 130),
        ]
        self.overlay_curves = [
            (name, c, palette[i % len(palette)]) for i, (name, c) in enumerate(curves)
        ]
        self.update()

    def _is_endpoint_locked(self, idx: int) -> bool:
        if not self.lock_endpoints:
            return False
        return idx == 0 or idx == len(self.curve.keyframes) - 1

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_curve(self, curve: EasingCurve, frame: bool = False) -> None:
        self.curve = curve
        self.selected_indices = {i for i in self.selected_indices if 0 <= i < len(self.curve.keyframes)}
        if frame:
            self.frame_all()
        self.selectionChanged.emit(sorted(self.selected_indices))
        self.update()

    def set_playhead(self, t: float) -> None:
        self.playhead_t = t
        self.update()

    def set_selected_indices(self, indices: List[int]) -> None:
        self.selected_indices = {i for i in indices if 0 <= i < len(self.curve.keyframes)}
        self.selectionChanged.emit(sorted(self.selected_indices))
        self.update()

    def frame_all(self, selected_only: bool = False) -> None:
        if selected_only and len(self.selected_indices) >= 2:
            kfs = [self.curve.keyframes[i] for i in self.selected_indices if 0 <= i < len(self.curve.keyframes)]
            min_t = min(k.time for k in kfs)
            max_t = max(k.time for k in kfs)
            min_v = min(k.value for k in kfs)
            max_v = max(k.value for k in kfs)
        else:
            min_t, max_t, min_v, max_v = self.curve.get_bounds()
            min_t = min(min_t, 0.0)
            max_t = max(max_t, 1.0)
            min_v = min(min_v, 0.0)
            max_v = max(max_v, 1.0)

        dt = max(max_t - min_t, 0.2)
        dv = max(max_v - min_v, 0.2)
        pad_t = dt * 0.14
        pad_v = dv * 0.18
        self.view_min_t = min_t - pad_t
        self.view_max_t = max_t + pad_t
        self.view_min_v = min_v - pad_v
        self.view_max_v = max_v + pad_v
        self.update()

    # ------------------------------------------------------------------
    # Coordinate mapping
    # ------------------------------------------------------------------
    def _plot_rect(self) -> QRectF:
        return QRectF(
            self.MARGIN_LEFT,
            self.MARGIN_TOP,
            max(10.0, self.width() - self.MARGIN_LEFT - self.MARGIN_RIGHT),
            max(10.0, self.height() - self.MARGIN_TOP - self.MARGIN_BOTTOM),
        )

    def world_to_screen(self, t: float, v: float) -> QPointF:
        r = self._plot_rect()
        nx = (t - self.view_min_t) / max(self.view_max_t - self.view_min_t, 1e-6)
        ny = (v - self.view_min_v) / max(self.view_max_v - self.view_min_v, 1e-6)
        sx = r.left() + nx * r.width()
        sy = r.bottom() - ny * r.height()
        return QPointF(sx, sy)

    def screen_to_world(self, pos: QPointF) -> Tuple[float, float]:
        r = self._plot_rect()
        nx = (pos.x() - r.left()) / max(r.width(), 1.0)
        ny = (r.bottom() - pos.y()) / max(r.height(), 1.0)
        t = self.view_min_t + nx * (self.view_max_t - self.view_min_t)
        v = self.view_min_v + ny * (self.view_max_v - self.view_min_v)
        return (t, v)

    # ------------------------------------------------------------------
    # Hit testing
    # ------------------------------------------------------------------
    def _hit_test_handle(self, pos: QPointF) -> Optional[Tuple[int, bool]]:
        indices = range(len(self.curve.keyframes)) if self.show_all_handles else sorted(self.selected_indices)
        best: Optional[Tuple[int, bool]] = None
        best_dist = self.HANDLE_HIT_RADIUS
        for idx in indices:
            if not (0 <= idx < len(self.curve.keyframes)):
                continue
            k = self.curve.keyframes[idx]
            if k.tangent_type == TangentType.STEPPED:
                continue
            # In handle (only if not first key or user wants it)
            if idx > 0:
                p_in = self.world_to_screen(k.time + k.in_x, k.value + k.in_y)
                d = math.hypot(pos.x() - p_in.x(), pos.y() - p_in.y())
                if d <= best_dist:
                    best_dist = d
                    best = (idx, False)
            # Out handle
            if idx < len(self.curve.keyframes) - 1:
                p_out = self.world_to_screen(k.time + k.out_x, k.value + k.out_y)
                d = math.hypot(pos.x() - p_out.x(), pos.y() - p_out.y())
                if d <= best_dist:
                    best_dist = d
                    best = (idx, True)
        return best

    def _hit_test_key(self, pos: QPointF) -> Optional[int]:
        best: Optional[int] = None
        best_dist = self.KEY_HIT_RADIUS
        for idx, k in enumerate(self.curve.keyframes):
            p = self.world_to_screen(k.time, k.value)
            d = math.hypot(pos.x() - p.x(), pos.y() - p.y())
            if d <= best_dist:
                best_dist = d
                best = idx
        return best

    def _selection_region_grips(self) -> Optional[Tuple[QRectF, dict]]:
        """Return screen bounding rect and 4 scale grip points when >=2 keyframes are selected."""
        valid = [i for i in self.selected_indices if 0 <= i < len(self.curve.keyframes)]
        if len(valid) < 2:
            return None
        kfs = [self.curve.keyframes[i] for i in valid]
        min_t = min(k.time for k in kfs)
        max_t = max(k.time for k in kfs)
        min_v = min(k.value for k in kfs)
        max_v = max(k.value for k in kfs)
        p_tl = self.world_to_screen(min_t, max_v)
        p_br = self.world_to_screen(max_t, min_v)
        rect = QRectF(p_tl, p_br).normalized().adjusted(-12, -12, 12, 12)
        grips = {
            "left": QPointF(rect.left(), rect.center().y()),
            "right": QPointF(rect.right(), rect.center().y()),
            "top": QPointF(rect.center().x(), rect.top()),
            "bottom": QPointF(rect.center().x(), rect.bottom()),
        }
        return rect, grips

    def _hit_test_scale_grip(self, pos: QPointF) -> Optional[str]:
        res = self._selection_region_grips()
        if res is None:
            return None
        _, grips = res
        for name, gp in grips.items():
            if math.hypot(pos.x() - gp.x(), pos.y() - gp.y()) <= 8.0:
                return name
        return None

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        plot = self._plot_rect()

        # 1. Background
        painter.fillRect(self.rect(), QColor("#1b1d20"))
        painter.fillRect(plot, QColor("#232629"))

        # 2. Grid & Unit Box [0..1, 0..1]
        painter.save()
        painter.setClipRect(plot)
        self._draw_grid(painter, plot)
        self._draw_unit_box(painter)

        # 2.4 Optional Multi-Curve Overlays
        if self.show_overlays and self.overlay_curves:
            self._draw_overlay_curves(painter)

        # 2.5 Ghost comparison curve (Maya Buffer Curve)
        if self.ghost_curve is not None:
            self._draw_ghost_curve(painter)

        # 3. Optional Velocity & Acceleration Curves
        if self.show_velocity:
            self._draw_velocity_curve(painter, plot)
        if self.show_acceleration:
            self._draw_acceleration_curve(painter, plot)

        # 4. Main Easing Curve (+ optional overshoot highlight)
        self._draw_curve(painter, plot)

        # 5. Playhead line
        if self.show_playhead:
            self._draw_playhead(painter, plot)

        # 6. Region scale box, Tangent Handles & Keyframes
        self._draw_region_scale_box(painter)
        self._draw_handles(painter)
        self._draw_keyframes(painter)

        # 7. Marquee selection box
        if self._marquee_rect is not None:
            painter.setPen(QPen(QColor("#52a8ff"), 1.0, Qt.PenStyle.DashLine))
            painter.setBrush(QColor(82, 168, 255, 40))
            painter.drawRect(self._marquee_rect)

        # 7.5 Floating drag tooltip
        if self._drag_tooltip and self._cursor_screen is not None:
            self._draw_drag_tooltip(painter, plot, self._cursor_screen, self._drag_tooltip)

        painter.restore()

        # 8. Rulers & Border
        self._draw_rulers(painter, plot)
        painter.setPen(QPen(QColor("#3c4047"), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(plot)

        # 9. HUD coordinate readout
        self._draw_hud(painter, plot)

    def _draw_grid(self, painter: QPainter, plot: QRectF) -> None:
        t_span = self.view_max_t - self.view_min_t
        v_span = self.view_max_v - self.view_min_v
        step_t = _nice_step(t_span, max(4, int(plot.width() / 85)))
        step_v = _nice_step(v_span, max(4, int(plot.height() / 65)))

        # Sub-grid
        sub_pen = QPen(QColor("#2a2e33"), 1.0)
        painter.setPen(sub_pen)
        sub_t = step_t / 4.0
        t0 = math.floor(self.view_min_t / sub_t) * sub_t
        t = t0
        while t <= self.view_max_t + sub_t:
            x = self.world_to_screen(t, 0.0).x()
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            t += sub_t

        sub_v = step_v / 4.0
        v0 = math.floor(self.view_min_v / sub_v) * sub_v
        v = v0
        while v <= self.view_max_v + sub_v:
            y = self.world_to_screen(0.0, v).y()
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            v += sub_v

        # Major grid
        major_pen = QPen(QColor("#343940"), 1.0)
        painter.setPen(major_pen)
        t = math.floor(self.view_min_t / step_t) * step_t
        while t <= self.view_max_t + step_t:
            x = self.world_to_screen(t, 0.0).x()
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            t += step_t

        v = math.floor(self.view_min_v / step_v) * step_v
        while v <= self.view_max_v + step_v:
            y = self.world_to_screen(0.0, v).y()
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            v += step_v

        # Origin axes (T=0, V=0)
        axis_pen = QPen(QColor("#525964"), 1.5)
        painter.setPen(axis_pen)
        x0 = self.world_to_screen(0.0, 0.0).x()
        y0 = self.world_to_screen(0.0, 0.0).y()
        painter.drawLine(QPointF(x0, plot.top()), QPointF(x0, plot.bottom()))
        painter.drawLine(QPointF(plot.left(), y0), QPointF(plot.right(), y0))

    def _draw_unit_box(self, painter: QPainter) -> None:
        p00 = self.world_to_screen(0.0, 1.0)
        p11 = self.world_to_screen(1.0, 0.0)
        rect = QRectF(p00, p11).normalized()
        painter.fillRect(rect, QColor(255, 255, 255, 8))
        pen = QPen(QColor("#4f5866"), 1.0, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawRect(rect)

        # Subtle diagonal linear reference line (0,0) -> (1,1)
        p_start = self.world_to_screen(0.0, 0.0)
        p_end = self.world_to_screen(1.0, 1.0)
        ref_pen = QPen(QColor(255, 255, 255, 22), 1.0, Qt.PenStyle.DotLine)
        painter.setPen(ref_pen)
        painter.drawLine(p_start, p_end)

    def _draw_velocity_curve(self, painter: QPainter, plot: QRectF) -> None:
        if len(self.curve.keyframes) < 2:
            return
        t0 = self.curve.start_time
        t1 = self.curve.end_time
        steps = 200
        # Scale velocity so peak roughly fits in [0, 1]
        vals = [self.curve.evaluate_derivative(t0 + (t1 - t0) * (i / steps)) for i in range(steps + 1)]
        max_abs = max((abs(v) for v in vals), default=1.0)
        scale = 0.5 / max(max_abs, 1.0)

        path = QPainterPath()
        for i, dv in enumerate(vals):
            t = t0 + (t1 - t0) * (i / steps)
            pt = self.world_to_screen(t, dv * scale)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        pen = QPen(QColor(255, 183, 77, 130), 1.4, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawPath(path)

    def _draw_acceleration_curve(self, painter: QPainter, plot: QRectF) -> None:
        if len(self.curve.keyframes) < 2:
            return
        t0 = self.curve.start_time
        t1 = self.curve.end_time
        span = max(t1 - t0, 1e-4)
        steps = 180
        eps = span / 400.0
        vals: List[float] = []
        for i in range(steps + 1):
            t = t0 + span * (i / steps)
            d1 = self.curve.evaluate_derivative(max(t0, t - eps))
            d2 = self.curve.evaluate_derivative(min(t1, t + eps))
            vals.append((d2 - d1) / max(2.0 * eps, 1e-5))
        max_abs = max((abs(a) for a in vals), default=1.0)
        scale = 0.45 / max(max_abs, 1.0)
        path = QPainterPath()
        for i, acc in enumerate(vals):
            t = t0 + span * (i / steps)
            pt = self.world_to_screen(t, 0.5 + acc * scale)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        painter.setPen(QPen(QColor(179, 136, 255, 140), 1.3, Qt.PenStyle.DashDotLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def _draw_curve(self, painter: QPainter, plot: QRectF) -> None:
        kfs = self.curve.keyframes
        if len(kfs) < 2:
            return

        # Pre/Post infinity flat extension lines (Maya style subtle gray)
        first_pt = self.world_to_screen(kfs[0].time, kfs[0].value)
        last_pt = self.world_to_screen(kfs[-1].time, kfs[-1].value)
        inf_pen = QPen(QColor("#556677"), 1.2, Qt.PenStyle.DotLine)
        painter.setPen(inf_pen)
        if first_pt.x() > plot.left():
            painter.drawLine(QPointF(plot.left(), first_pt.y()), first_pt)
        if last_pt.x() < plot.right():
            painter.drawLine(last_pt, QPointF(plot.right(), last_pt.y()))

        # Draw each segment
        curve_pen = QPen(QColor("#4cd964"), 2.2)
        step_vert_pen = QPen(QColor("#4cd964"), 1.2, Qt.PenStyle.DashLine)

        for i in range(len(kfs) - 1):
            k0 = kfs[i]
            k1 = kfs[i + 1]
            if k0.tangent_type == TangentType.STEPPED:
                p0 = self.world_to_screen(k0.time, k0.value)
                p_mid = self.world_to_screen(k1.time, k0.value)
                p1 = self.world_to_screen(k1.time, k1.value)
                painter.setPen(curve_pen)
                painter.drawLine(p0, p_mid)
                painter.setPen(step_vert_pen)
                painter.drawLine(p_mid, p1)
                continue

            dt = k1.time - k0.time
            if dt <= 1e-7:
                continue
            # Sample accurately in screen-visible range
            p0s = self.world_to_screen(k0.time, k0.value)
            p1s = self.world_to_screen(k1.time, k1.value)
            seg_px = max(12, int(abs(p1s.x() - p0s.x()) / 3.0))
            samples = min(160, max(24, seg_px))

            path = QPainterPath()
            path.moveTo(p0s)
            over_pen = QPen(QColor("#ff5277"), 2.5)
            prev_pt = p0s
            prev_v = k0.value
            for s in range(1, samples + 1):
                t = k0.time + dt * (s / samples)
                v = self.curve.evaluate(t)
                cur_pt = self.world_to_screen(t, v)
                path.lineTo(cur_pt)
                if self.show_overshoot and (v < -1e-4 or v > 1.0001 or prev_v < -1e-4 or prev_v > 1.0001):
                    painter.setPen(over_pen)
                    painter.drawLine(prev_pt, cur_pt)
                prev_pt = cur_pt
                prev_v = v
            painter.setPen(curve_pen)
            painter.drawPath(path)
            if self.show_overshoot:
                # Re-stroke overshoot segments on top of main green curve
                prev_pt = p0s
                prev_v = k0.value
                painter.setPen(over_pen)
                for s in range(1, samples + 1):
                    t = k0.time + dt * (s / samples)
                    v = self.curve.evaluate(t)
                    cur_pt = self.world_to_screen(t, v)
                    if v < -1e-4 or v > 1.0001 or prev_v < -1e-4 or prev_v > 1.0001:
                        painter.drawLine(prev_pt, cur_pt)
                    prev_pt = cur_pt
                    prev_v = v

    def _draw_playhead(self, painter: QPainter, plot: QRectF) -> None:
        x = self.world_to_screen(self.playhead_t, 0.0).x()
        if plot.left() <= x <= plot.right():
            painter.setPen(QPen(QColor("#ff5252"), 1.5))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            val = self.curve.evaluate(self.playhead_t)
            pt = self.world_to_screen(self.playhead_t, val)
            painter.setBrush(QColor("#ff5252"))
            painter.setPen(QPen(QColor("#ffffff"), 1.2))
            painter.drawEllipse(pt, 4.5, 4.5)

    def _draw_handles(self, painter: QPainter) -> None:
        indices = range(len(self.curve.keyframes)) if self.show_all_handles else sorted(self.selected_indices)
        for idx in indices:
            if not (0 <= idx < len(self.curve.keyframes)):
                continue
            k = self.curve.keyframes[idx]
            if k.tangent_type == TangentType.STEPPED:
                continue

            kp = self.world_to_screen(k.time, k.value)
            # Maya color coding: broken tangents show distinct colors for in/out
            in_color = QColor("#e06c9f") if k.broken else QColor("#56c8ff")
            out_color = QColor("#ff9f43") if k.broken else QColor("#56c8ff")
            if not k.weighted:
                in_color = in_color.darker(115)
                out_color = out_color.darker(115)

            if idx > 0:
                hp = self.world_to_screen(k.time + k.in_x, k.value + k.in_y)
                is_hot = self._hover_handle == (idx, False) or self._active_handle == (idx, False)
                pen_style = Qt.PenStyle.SolidLine if k.weighted else Qt.PenStyle.DashLine
                painter.setPen(QPen(in_color, 1.6 if is_hot else 1.2, pen_style))
                painter.drawLine(kp, hp)
                painter.setBrush(QColor("#ffffff") if is_hot else in_color)
                painter.setPen(QPen(QColor("#111316"), 1.0))
                r = 4.8 if is_hot else 3.8
                if k.weighted:
                    painter.drawEllipse(hp, r, r)
                else:
                    painter.drawRect(QRectF(hp.x() - r, hp.y() - r, r * 2, r * 2))

            if idx < len(self.curve.keyframes) - 1:
                hp = self.world_to_screen(k.time + k.out_x, k.value + k.out_y)
                is_hot = self._hover_handle == (idx, True) or self._active_handle == (idx, True)
                pen_style = Qt.PenStyle.SolidLine if k.weighted else Qt.PenStyle.DashLine
                painter.setPen(QPen(out_color, 1.6 if is_hot else 1.2, pen_style))
                painter.drawLine(kp, hp)
                painter.setBrush(QColor("#ffffff") if is_hot else out_color)
                painter.setPen(QPen(QColor("#111316"), 1.0))
                r = 4.8 if is_hot else 3.8
                if k.weighted:
                    painter.drawEllipse(hp, r, r)
                else:
                    painter.drawRect(QRectF(hp.x() - r, hp.y() - r, r * 2, r * 2))

    def _draw_overlay_curves(self, painter: QPainter) -> None:
        font = QFont("Segoe UI", 8)
        painter.setFont(font)
        for name, c, color in self.overlay_curves:
            if len(c.keyframes) < 2:
                continue
            t0, t1 = c.start_time, c.end_time
            dt = t1 - t0
            if dt <= 1e-7:
                continue
            steps = 140
            path = QPainterPath()
            last_pt = QPointF()
            for i in range(steps + 1):
                t = t0 + dt * (i / steps)
                pt = self.world_to_screen(t, c.evaluate(t))
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
                last_pt = pt
            painter.setPen(QPen(color, 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.setPen(color.lighter(120))
            painter.drawText(QPointF(last_pt.x() + 5, last_pt.y() + 3), name)

    def _draw_ghost_curve(self, painter: QPainter) -> None:
        if self.ghost_curve is None or len(self.ghost_curve.keyframes) < 2:
            return
        t0 = self.ghost_curve.start_time
        t1 = self.ghost_curve.end_time
        dt = t1 - t0
        if dt <= 1e-7:
            return
        steps = 180
        path = QPainterPath()
        for i in range(steps + 1):
            t = t0 + dt * (i / steps)
            pt = self.world_to_screen(t, self.ghost_curve.evaluate(t))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        pen = QPen(QColor(255, 171, 64, 145), 1.8, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def _draw_region_scale_box(self, painter: QPainter) -> None:
        res = self._selection_region_grips()
        if res is None:
            return
        rect, grips = res
        painter.setPen(QPen(QColor(82, 168, 255, 140), 1.0, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        for name, gp in grips.items():
            hot = self._hover_grip == name or self._active_scale_grip == name
            r = 4.5 if hot else 3.5
            painter.setBrush(QColor("#ffffff") if hot else QColor("#52a8ff"))
            painter.setPen(QPen(QColor("#111316"), 1.0))
            painter.drawRect(QRectF(gp.x() - r, gp.y() - r, r * 2, r * 2))

    def _draw_drag_tooltip(self, painter: QPainter, plot: QRectF, pos: QPointF, text: str) -> None:
        font = QFont("Consolas", 8)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(text) + 14
        th = fm.height() + 8
        tx = pos.x() + 14
        ty = pos.y() - th - 10
        if tx + tw > plot.right() - 4:
            tx = pos.x() - tw - 12
        if ty < plot.top() + 4:
            ty = pos.y() + 16
        box = QRectF(tx, ty, tw, th)
        painter.setBrush(QColor(18, 22, 28, 225))
        painter.setPen(QPen(QColor("#58a6ff"), 1.0))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(QColor("#f0f6fc"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_keyframes(self, painter: QPainter) -> None:
        for idx, k in enumerate(self.curve.keyframes):
            p = self.world_to_screen(k.time, k.value)
            selected = idx in self.selected_indices
            hovered = idx == self._hover_key
            locked = self._is_endpoint_locked(idx)

            size = 5.5 if (selected or hovered) else 4.2
            if selected:
                fill = QColor("#ffd54f")
                border = QColor("#ffffff")
            elif hovered:
                fill = QColor("#80e27e")
                border = QColor("#ffffff")
            else:
                fill = QColor("#232629")
                border = QColor("#ff6b6b") if locked else QColor("#4cd964")

            painter.setBrush(fill)
            painter.setPen(QPen(border, 1.6))

            # Maya diamond / square keyframe marker
            if k.tangent_type == TangentType.STEPPED:
                painter.drawRect(QRectF(p.x() - size, p.y() - size, size * 2, size * 2))
            else:
                diamond = QPainterPath()
                diamond.moveTo(p.x(), p.y() - size)
                diamond.lineTo(p.x() + size, p.y())
                diamond.lineTo(p.x(), p.y() + size)
                diamond.lineTo(p.x() - size, p.y())
                diamond.closeSubpath()
                painter.drawPath(diamond)

            if locked:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ff6b6b"), 1.1))
                painter.drawRect(QRectF(p.x() - size - 3, p.y() - size - 3, (size + 3) * 2, (size + 3) * 2))

    def _draw_rulers(self, painter: QPainter, plot: QRectF) -> None:
        font = QFont("Segoe UI", 8)
        painter.setFont(font)

        # Top ruler (Time or Frames)
        top_rect = QRectF(plot.left(), 0, plot.width(), self.MARGIN_TOP)
        painter.fillRect(top_rect, QColor("#1e2125"))

        t_span = self.view_max_t - self.view_min_t
        step_t = _nice_step(t_span, max(4, int(plot.width() / 85)))
        t = math.floor(self.view_min_t / step_t) * step_t
        painter.setPen(QColor("#9aa3b2"))
        while t <= self.view_max_t + step_t:
            x = self.world_to_screen(t, 0.0).x()
            if plot.left() - 2 <= x <= plot.right() + 2:
                painter.drawLine(QPointF(x, self.MARGIN_TOP - 6), QPointF(x, self.MARGIN_TOP))
                if self.display_as_frames:
                    fr = t * self.display_total_frames
                    label = f"{fr:.1f}".rstrip("0").rstrip(".") + "F"
                    if label == "-0F":
                        label = "0F"
                else:
                    label = f"{t:.2f}".rstrip("0").rstrip(".")
                    if label == "-0":
                        label = "0"
                painter.drawText(QRectF(x - 26, 2, 52, 18), Qt.AlignmentFlag.AlignCenter, label)
            t += step_t

        # Playhead marker on top ruler
        if self.show_playhead:
            px = self.world_to_screen(self.playhead_t, 0.0).x()
            if plot.left() <= px <= plot.right():
                tri = QPainterPath()
                tri.moveTo(px - 5, self.MARGIN_TOP - 10)
                tri.lineTo(px + 5, self.MARGIN_TOP - 10)
                tri.lineTo(px, self.MARGIN_TOP)
                tri.closeSubpath()
                painter.fillPath(tri, QColor("#ff5252"))

        # Left ruler (Value)
        left_rect = QRectF(0, plot.top(), self.MARGIN_LEFT, plot.height())
        painter.fillRect(left_rect, QColor("#1e2125"))

        v_span = self.view_max_v - self.view_min_v
        step_v = _nice_step(v_span, max(4, int(plot.height() / 65)))
        v = math.floor(self.view_min_v / step_v) * step_v
        painter.setPen(QColor("#9aa3b2"))
        while v <= self.view_max_v + step_v:
            y = self.world_to_screen(0.0, v).y()
            if plot.top() - 2 <= y <= plot.bottom() + 2:
                painter.drawLine(QPointF(self.MARGIN_LEFT - 6, y), QPointF(self.MARGIN_LEFT, y))
                label = f"{v:.2f}".rstrip("0").rstrip(".")
                if label == "-0":
                    label = "0"
                painter.drawText(
                    QRectF(2, y - 9, self.MARGIN_LEFT - 10, 18),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    label,
                )
            v += step_v

        # Corner label
        painter.fillRect(QRectF(0, 0, self.MARGIN_LEFT, self.MARGIN_TOP), QColor("#181a1d"))
        painter.setPen(QColor("#6c7686"))
        painter.drawText(QRectF(0, 0, self.MARGIN_LEFT, self.MARGIN_TOP), Qt.AlignmentFlag.AlignCenter, "値 / 時間")

    def _draw_hud(self, painter: QPainter, plot: QRectF) -> None:
        if self._cursor_world is None:
            return
        ct, cv = self._cursor_world
        eval_v = self.curve.evaluate(ct)
        if self.display_as_frames:
            fr = ct * self.display_total_frames
            text = f"時間: {ct:.3f} ({fr:.1f}F)   値: {cv:.3f}   カーブ値: {eval_v:.3f}"
        else:
            text = f"時間: {ct:.3f}   値: {cv:.3f}   カーブ値: {eval_v:.3f}"
        if self.grid_snap:
            text += f"   [スナップ {self.snap_step:.4g}]"
        if self.lock_endpoints:
            text += "   [端点ロック]"
        font = QFont("Yu Gothic UI", 8)
        painter.setFont(font)
        hud_rect = QRectF(plot.left() + 8, plot.bottom() - 24, 480, 18)
        painter.fillRect(hud_rect, QColor(20, 22, 26, 175))
        painter.setPen(QColor("#b8c2d0"))
        painter.drawText(hud_rect.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, text)

    # ------------------------------------------------------------------
    # Mouse & Keyboard interaction (Maya style)
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.setFocus()
        pos = event.position()
        mods = event.modifiers()
        btn = event.button()
        plot = self._plot_rect()

        self._last_mouse = pos
        self._drag_start_mouse = pos
        self._modified_in_drag = False
        self._axis_lock = None

        # Maya camera controls: Alt+Middle or Middle = Pan, Alt+Right = Zoom
        if btn == Qt.MouseButton.MiddleButton or (btn == Qt.MouseButton.LeftButton and (mods & Qt.KeyboardModifier.AltModifier)):
            self._mode = "pan"
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if btn == Qt.MouseButton.RightButton and (mods & Qt.KeyboardModifier.AltModifier):
            self._mode = "zoom"
            self._drag_start_world = QPointF(*self.screen_to_world(pos))
            self.setCursor(Qt.CursorShape.SizeAllCursor)
            return

        # Plain right-click -> select hit key (if any) and emit context menu request
        if btn == Qt.MouseButton.RightButton and not (mods & Qt.KeyboardModifier.AltModifier):
            if plot.contains(pos):
                hit_k = self._hit_test_key(pos)
                if hit_k is not None and hit_k not in self.selected_indices:
                    self.selected_indices = {hit_k}
                    self.selectionChanged.emit(sorted(self.selected_indices))
                    self.update()
                wt, wv = self.screen_to_world(pos)
                self.contextMenuRequested.emit(event.globalPosition().toPoint(), wt, wv)
            return

        # Scrub top ruler
        if btn == Qt.MouseButton.LeftButton and pos.y() <= self.MARGIN_TOP and pos.x() >= plot.left():
            self._mode = "scrub"
            t, _ = self.screen_to_world(pos)
            self.playhead_t = max(self.curve.start_time, min(self.curve.end_time, t))
            self.playheadScrubbed.emit(self.playhead_t)
            self.update()
            return

        if btn != Qt.MouseButton.LeftButton:
            return

        # Shift + Left click on empty space -> Insert key on curve
        if (mods & Qt.KeyboardModifier.ShiftModifier) and plot.contains(pos):
            hit_h = self._hit_test_handle(pos)
            hit_k = self._hit_test_key(pos)
            if hit_h is None and hit_k is None:
                t, _ = self.screen_to_world(pos)
                if self.grid_snap:
                    t = round(t / self.snap_step) * self.snap_step
                self.aboutToModify.emit()
                idx = self.curve.insert_keyframe(t, value=None)
                self.selected_indices = {idx}
                self.selectionChanged.emit(sorted(self.selected_indices))
                self.curveChanged.emit()
                self.update()
                return

        # 1. Hit test tangent handles first
        hit_h = self._hit_test_handle(pos)
        if hit_h is not None:
            self._mode = "drag_handle"
            self._active_handle = hit_h
            self.aboutToModify.emit()
            self._modified_in_drag = True
            self.update()
            return

        # 1.5 Hit test region scale grips (when >=2 keys selected)
        hit_g = self._hit_test_scale_grip(pos)
        if hit_g is not None:
            valid = sorted(i for i in self.selected_indices if 0 <= i < len(self.curve.keyframes) and not self._is_endpoint_locked(i))
            if len(valid) >= 2:
                self._mode = "scale_region"
                self._active_scale_grip = hit_g
                self._drag_scale_orig = [(i, self.curve.keyframes[i].clone()) for i in valid]
                min_t = min(k.time for _, k in self._drag_scale_orig)
                max_t = max(k.time for _, k in self._drag_scale_orig)
                min_v = min(k.value for _, k in self._drag_scale_orig)
                max_v = max(k.value for _, k in self._drag_scale_orig)
                self._scale_bounds = (min_t, max_t, min_v, max_v)
                self.aboutToModify.emit()
                self._modified_in_drag = True
                self.update()
                return

        # 2. Hit test keyframes
        hit_k = self._hit_test_key(pos)
        if hit_k is not None:
            if mods & Qt.KeyboardModifier.ControlModifier:
                if hit_k in self.selected_indices:
                    self.selected_indices.remove(hit_k)
                else:
                    self.selected_indices.add(hit_k)
            else:
                if hit_k not in self.selected_indices:
                    self.selected_indices = {hit_k}
            self.selectionChanged.emit(sorted(self.selected_indices))
            self._mode = "drag_key"
            wt, wv = self.screen_to_world(pos)
            self._drag_start_world = QPointF(wt, wv)
            self._drag_orig_keys = [
                (i, self.curve.keyframes[i].time, self.curve.keyframes[i].value)
                for i in sorted(self.selected_indices)
                if not self._is_endpoint_locked(i)
            ]
            self.update()
            return

        # 3. Empty plot -> start marquee selection
        if plot.contains(pos):
            if not (mods & Qt.KeyboardModifier.ControlModifier):
                self.selected_indices.clear()
                self.selectionChanged.emit([])
            self._mode = "marquee"
            self._marquee_rect = QRectF(pos, pos)
            self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        if not self._plot_rect().contains(pos):
            return
        if self._hit_test_key(pos) is not None:
            return

        t, v = self.screen_to_world(pos)
        if self.grid_snap:
            t = round(t / self.snap_step) * self.snap_step
            v = round(v / self.snap_step) * self.snap_step

        # If double-clicked near the curve, snap to curve value; otherwise place at cursor
        curve_y = self.world_to_screen(t, self.curve.evaluate(t)).y()
        use_val = None if abs(pos.y() - curve_y) < 18.0 else v

        self.aboutToModify.emit()
        idx = self.curve.insert_keyframe(t, value=use_val)
        self.selected_indices = {idx}
        self.selectionChanged.emit(sorted(self.selected_indices))
        self.curveChanged.emit()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        mods = event.modifiers()
        plot = self._plot_rect()
        self._cursor_screen = pos

        if plot.contains(pos):
            self._cursor_world = self.screen_to_world(pos)
        else:
            self._cursor_world = None

        if self._mode == "pan":
            dx = pos.x() - self._last_mouse.x()
            dy = pos.y() - self._last_mouse.y()
            dt = -dx / max(plot.width(), 1.0) * (self.view_max_t - self.view_min_t)
            dv = dy / max(plot.height(), 1.0) * (self.view_max_v - self.view_min_v)
            self.view_min_t += dt
            self.view_max_t += dt
            self.view_min_v += dv
            self.view_max_v += dv
            self._last_mouse = pos
            self.update()
            return

        if self._mode == "zoom":
            dx = pos.x() - self._last_mouse.x()
            dy = pos.y() - self._last_mouse.y()
            factor = math.exp(-(dx - dy) * 0.008)
            self._zoom_around(self._drag_start_world.x(), self._drag_start_world.y(), factor, factor)
            self._last_mouse = pos
            self.update()
            return

        if self._mode == "scrub":
            t, _ = self.screen_to_world(pos)
            self.playhead_t = max(self.curve.start_time, min(self.curve.end_time, t))
            self.playheadScrubbed.emit(self.playhead_t)
            self.update()
            return

        if self._mode == "drag_handle" and self._active_handle is not None:
            idx, is_out = self._active_handle
            if 0 <= idx < len(self.curve.keyframes):
                k = self.curve.keyframes[idx]
                wt, wv = self.screen_to_world(pos)
                rel_x = wt - k.time
                rel_y = wv - k.value
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    rel_y = 0.0  # Shift snaps tangent horizontal
                self.curve.set_handle(idx, is_out, rel_x, rel_y)
                hx = k.out_x if is_out else k.in_x
                hy = k.out_y if is_out else k.in_y
                ang = math.degrees(math.atan2(hy, hx))
                hlen = math.hypot(hx, hy)
                self._drag_tooltip = f"角度: {ang:+.1f}°  長さ: {hlen:.3f}"
                self.curveChanged.emit()
                self.update()
            return

        if self._mode == "scale_region" and self._active_scale_grip and self._scale_bounds and self._drag_scale_orig:
            min_t, max_t, min_v, max_v = self._scale_bounds
            wt, wv = self.screen_to_world(pos)
            grip = self._active_scale_grip
            scale_t = 1.0
            scale_v = 1.0
            pivot_t = min_t
            pivot_v = min_v
            if grip == "right" and (max_t - min_t) > 1e-4:
                pivot_t = min_t
                scale_t = max(0.05, (wt - pivot_t) / (max_t - min_t))
            elif grip == "left" and (max_t - min_t) > 1e-4:
                pivot_t = max_t
                scale_t = max(0.05, (pivot_t - wt) / (max_t - min_t))
            elif grip == "top" and (max_v - min_v) > 1e-4:
                pivot_v = min_v
                scale_v = max(0.05, (wv - pivot_v) / (max_v - min_v))
            elif grip == "bottom" and (max_v - min_v) > 1e-4:
                pivot_v = max_v
                scale_v = max(0.05, (pivot_v - wv) / (max_v - min_v))

            for idx, orig_k in self._drag_scale_orig:
                if 0 <= idx < len(self.curve.keyframes):
                    kf = self.curve.keyframes[idx]
                    kf.time = pivot_t + (orig_k.time - pivot_t) * scale_t
                    kf.value = pivot_v + (orig_k.value - pivot_v) * scale_v
                    kf.in_x = orig_k.in_x * scale_t
                    kf.out_x = orig_k.out_x * scale_t
                    kf.in_y = orig_k.in_y * scale_v
                    kf.out_y = orig_k.out_y * scale_v
            self.curve.recompute_tangents()
            self._drag_tooltip = f"スケール  時間: {scale_t:.2f}x  値: {scale_v:.2f}x"
            self.curveChanged.emit()
            self.update()
            return

        if self._mode == "drag_key" and self._drag_orig_keys:
            if not self._modified_in_drag:
                if math.hypot(pos.x() - self._drag_start_mouse.x(), pos.y() - self._drag_start_mouse.y()) > 2.0:
                    self.aboutToModify.emit()
                    self._modified_in_drag = True
                else:
                    return

            wt, wv = self.screen_to_world(pos)
            dt = wt - self._drag_start_world.x()
            dv = wv - self._drag_start_world.y()

            if mods & Qt.KeyboardModifier.ShiftModifier:
                if self._axis_lock is None:
                    sx = abs(pos.x() - self._drag_start_mouse.x())
                    sy = abs(pos.y() - self._drag_start_mouse.y())
                    if max(sx, sy) > 4.0:
                        self._axis_lock = "x" if sx >= sy else "y"
                if self._axis_lock == "x":
                    dv = 0.0
                elif self._axis_lock == "y":
                    dt = 0.0
            else:
                self._axis_lock = None

            # Track moved Keyframe objects across potential re-sorting
            moved_objs: List[Keyframe] = []
            for idx, orig_t, orig_v in self._drag_orig_keys:
                if 0 <= idx < len(self.curve.keyframes):
                    kf = self.curve.keyframes[idx]
                    nt = orig_t + dt
                    nv = orig_v + dv
                    if self.grid_snap:
                        nt = round(nt / self.snap_step) * self.snap_step
                        nv = round(nv / self.snap_step) * self.snap_step
                    kf.time = nt
                    kf.value = nv
                    moved_objs.append(kf)

            self.curve.sort_keyframes()
            self.curve.recompute_tangents()

            # Update selected_indices & drag_orig_keys indices if order changed
            new_sel = {self.curve.keyframes.index(kf) for kf in moved_objs if kf in self.curve.keyframes}
            if new_sel != self.selected_indices:
                self.selected_indices = new_sel
                # Re-anchor drag origins to match new indices
                self._drag_orig_keys = [
                    (self.curve.keyframes.index(kf), kf.time - dt, kf.value - dv)
                    for kf in moved_objs
                    if kf in self.curve.keyframes
                ]
                self.selectionChanged.emit(sorted(self.selected_indices))

            if moved_objs:
                k0 = moved_objs[0]
                if self.display_as_frames:
                    self._drag_tooltip = f"T: {k0.time:.3f} ({k0.time * self.display_total_frames:.1f}F)  V: {k0.value:.3f}"
                else:
                    self._drag_tooltip = f"T: {k0.time:.3f}  V: {k0.value:.3f}"

            self.curveChanged.emit()
            self.update()
            return

        if self._mode == "marquee":
            self._marquee_rect = QRectF(self._drag_start_mouse, pos).normalized()
            self.update()
            return

        # Idle hover feedback
        old_hk = self._hover_key
        old_hh = self._hover_handle
        old_hg = self._hover_grip
        self._hover_handle = self._hit_test_handle(pos)
        self._hover_grip = None if self._hover_handle is not None else self._hit_test_scale_grip(pos)
        self._hover_key = None if (self._hover_handle is not None or self._hover_grip is not None) else self._hit_test_key(pos)
        if self._hover_grip in ("left", "right"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif self._hover_grip in ("top", "bottom"):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif self._hover_handle is not None or self._hover_key is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        if old_hk != self._hover_key or old_hh != self._hover_handle or old_hg != self._hover_grip or self._cursor_world is not None:
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._mode == "marquee" and self._marquee_rect is not None:
            rect = self._marquee_rect
            for idx, k in enumerate(self.curve.keyframes):
                p = self.world_to_screen(k.time, k.value)
                if rect.contains(p):
                    self.selected_indices.add(idx)
            self._marquee_rect = None
            self.selectionChanged.emit(sorted(self.selected_indices))

        if self._mode == "scale_region":
            self.curve.sort_keyframes()
            self.curve.recompute_tangents()

        self._mode = "none"
        self._active_handle = None
        self._active_scale_grip = None
        self._drag_scale_orig = []
        self._scale_bounds = None
        self._drag_orig_keys = []
        self._drag_tooltip = None
        self._axis_lock = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 0.86 if delta > 0 else 1.0 / 0.86
        wt, wv = self.screen_to_world(event.position())
        mods = event.modifiers()
        fx = 1.0 if (mods & Qt.KeyboardModifier.ShiftModifier) else factor
        fy = 1.0 if (mods & Qt.KeyboardModifier.ControlModifier) else factor
        self._zoom_around(wt, wv, fx, fy)
        self.update()

    def _zoom_around(self, pivot_t: float, pivot_v: float, fx: float, fy: float) -> None:
        new_min_t = pivot_t + (self.view_min_t - pivot_t) * fx
        new_max_t = pivot_t + (self.view_max_t - pivot_t) * fx
        new_min_v = pivot_v + (self.view_min_v - pivot_v) * fy
        new_max_v = pivot_v + (self.view_max_v - pivot_v) * fy
        if 0.02 <= (new_max_t - new_min_t) <= 100.0:
            self.view_min_t, self.view_max_t = new_min_t, new_max_t
        if 0.02 <= (new_max_v - new_min_v) <= 100.0:
            self.view_min_v, self.view_max_v = new_min_v, new_max_v

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_F:
            self.frame_all(selected_only=len(self.selected_indices) >= 2)
        elif key == Qt.Key.Key_A:
            self.frame_all(selected_only=False)
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            deletable = [i for i in sorted(self.selected_indices) if not self._is_endpoint_locked(i)]
            if deletable and len(self.curve.keyframes) > 2:
                self.aboutToModify.emit()
                self.curve.delete_keyframes(deletable)
                self.selected_indices.clear()
                self.selectionChanged.emit([])
                self.curveChanged.emit()
                self.update()
        else:
            super().keyPressEvent(event)
