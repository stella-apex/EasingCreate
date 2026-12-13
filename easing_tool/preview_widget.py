from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .curve_model import EasingCurve


PREVIEW_SIZE_PRESETS: Dict[str, Tuple[int, float]] = {
    "小": (138, 1.0),
    "中": (185, 1.25),
    "大": (250, 1.55),
}


class _PreviewCanvas(QWidget):
    """Visualizes the easing value across Position, Scale, Rotation, and Alpha without clipping outside bounds."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size_key: str = "小"
        self._ui_scale: float = 1.0
        self.setMinimumHeight(110)

        self.t: float = 0.0
        self.value: float = 0.0
        self.trail: List[float] = []
        self.range_min: float = 0.0
        self.range_max: float = 1.0

    def set_size_preset(self, key: str) -> None:
        height, scale = PREVIEW_SIZE_PRESETS.get(key, PREVIEW_SIZE_PRESETS["小"])
        self._size_key = key
        self._ui_scale = scale
        self.setMinimumHeight(min(height, 140) if key == "小" else height)
        self.updateGeometry()
        self.update()

    def set_value_range(self, min_v: float, max_v: float) -> None:
        self.range_min = min(0.0, min_v)
        self.range_max = max(1.0, max_v)
        if self.range_max - self.range_min < 1e-4:
            self.range_max = self.range_min + 1.0
        self.update()

    def set_state(self, t: float, value: float, append_trail: bool = True) -> None:
        self.t = t
        self.value = value
        if append_trail:
            self.trail.append(value)
            if len(self.trail) > 18:
                self.trail.pop(0)
        self.update()

    def clear_trail(self) -> None:
        self.trail.clear()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setClipRect(self.rect())
        painter.fillRect(self.rect(), QColor("#1b1e22"))

        w = float(self.width())
        h = float(self.height())
        sc = max(0.85, min(2.0, min(h / 138.0, w / 300.0)))

        # Ensure live value and trail never escape horizontal bounds even during overshoot
        r_min = min(self.range_min, self.value, *(self.trail or [self.value]))
        r_max = max(self.range_max, self.value, *(self.trail or [self.value]))
        r_span = max(r_max - r_min, 1e-4)

        # Layout vertical bands cleanly within [0, h]
        hud_h = 20.0
        track_band_h = max(36.0, h * 0.28)
        track_y = hud_h + track_band_h * 0.52
        label_h = 18.0
        boxes_top = hud_h + track_band_h
        boxes_bottom = max(boxes_top + 24.0, h - label_h - 4.0)
        box_y = 0.5 * (boxes_top + boxes_bottom)

        # --- Track 1: Translation ---
        ball_r = min(14.0, 8.0 * sc)
        trail_r = max(3.5, ball_r * 0.58)
        pad_x = ball_r + 12.0
        usable_w = max(20.0, w - 2.0 * pad_x)

        def val_to_x(v: float) -> float:
            nx = (v - r_min) / r_span
            nx = 0.0 if nx < 0.0 else (1.0 if nx > 1.0 else nx)
            return pad_x + nx * usable_w

        x_full_l = pad_x
        x_full_r = pad_x + usable_w
        x_zero = val_to_x(0.0)
        x_one = val_to_x(1.0)

        # Full range guide rail (for overshoot)
        painter.setPen(QPen(QColor("#2c3138"), 1.5))
        painter.drawLine(QPointF(x_full_l, track_y), QPointF(x_full_r, track_y))

        # Standard [0..1] active rail
        painter.setPen(QPen(QColor("#47505c"), 2.2))
        painter.drawLine(QPointF(x_zero, track_y), QPointF(x_one, track_y))

        # 0 and 1 markers
        tick = max(6.0, ball_r * 0.8)
        painter.setPen(QPen(QColor("#6d7888"), 1.5))
        painter.drawLine(QPointF(x_zero, track_y - tick), QPointF(x_zero, track_y + tick))
        painter.drawLine(QPointF(x_one, track_y - tick), QPointF(x_one, track_y + tick))

        # Motion trail
        for idx, tv in enumerate(self.trail):
            alpha = int(20 + 95 * (idx / max(len(self.trail), 1)))
            tx = val_to_x(tv)
            painter.setBrush(QColor(76, 217, 100, alpha))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(tx, track_y), trail_r, trail_r)

        # Active ball
        ball_x = val_to_x(self.value)
        painter.setBrush(QColor("#4cd964"))
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.drawEllipse(QPointF(ball_x, track_y), ball_r, ball_r)

        # --- Track 2: Scale / Rotation / Opacity boxes ---
        col_w = w / 3.0
        avail_h = max(16.0, boxes_bottom - boxes_top - 8.0)
        avail_w = max(16.0, col_w - 16.0)
        max_box = min(avail_w, avail_h)

        norm_v = (self.value - r_min) / r_span
        norm_v = 0.0 if norm_v < 0.0 else (1.0 if norm_v > 1.0 else norm_v)

        font = QFont("Yu Gothic UI", 8 if sc < 1.35 else 9)
        painter.setFont(font)

        # 1) Scale (strictly bounded within max_box)
        cx1 = col_w * 0.5
        sz_scale = max(8.0, min(max_box, max_box * (0.24 + 0.72 * norm_v)))
        painter.setBrush(QColor("#56c8ff"))
        painter.setPen(QPen(QColor("#ffffff"), 1.2))
        painter.drawRoundedRect(QRectF(cx1 - sz_scale / 2, box_y - sz_scale / 2, sz_scale, sz_scale), 4, 4)
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(0, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "拡大縮小")

        # 2) Rotation (account for sqrt(2) diagonal so corners never clip)
        cx2 = col_w * 1.5
        rot_sz = max(12.0, min(max_box / 1.44, 34.0 * sc))
        half_r = rot_sz * 0.5
        painter.save()
        painter.translate(cx2, box_y)
        painter.rotate(self.value * 180.0)
        painter.setBrush(QColor("#ff9f43"))
        painter.setPen(QPen(QColor("#ffffff"), 1.2))
        painter.drawRoundedRect(QRectF(-half_r, -half_r, rot_sz, rot_sz), 4, 4)
        painter.setPen(QPen(QColor("#1b1e22"), 2.0))
        painter.drawLine(QPointF(0, 0), QPointF(half_r * 0.85, 0))
        painter.restore()
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(col_w, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "回転")

        # 3) Opacity
        cx3 = col_w * 2.5
        alpha_sz = max(12.0, min(max_box * 0.92, 36.0 * sc))
        half_a = alpha_sz * 0.5
        alpha = max(0, min(255, int(self.value * 255)))
        painter.setBrush(QColor(224, 108, 159, alpha))
        painter.setPen(QPen(QColor("#e06c9f"), 1.3))
        painter.drawRoundedRect(QRectF(cx3 - half_a, box_y - half_a, alpha_sz, alpha_sz), 4, 4)
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(col_w * 2, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "不透明度")

        # Value HUD
        painter.setPen(QColor("#cfd7e3"))
        painter.setFont(QFont("Consolas", 8))
        painter.drawText(QRectF(8, 3, w - 16, 16), Qt.AlignmentFlag.AlignLeft, f"時間 = {self.t:.3f}   値 = {self.value:.3f}")

        # Subtle inner border
        painter.setPen(QPen(QColor("#343942"), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0))


class PreviewWidget(QWidget):
    """Playback controller + visual easing preview synchronized with the graph playhead."""

    playheadChanged = Signal(float)
    sizePresetChanged = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.curve: EasingCurve = EasingCurve()
        self._playing: bool = False
        self._elapsed: float = 0.0
        self._last_tick: float = 0.0
        self._direction: int = 1

        self._timer = QTimer(self)
        self._timer.setInterval(16)  # ~60fps
        self._timer.timeout.connect(self._on_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(5)

        self.canvas = _PreviewCanvas(self)
        layout.addWidget(self.canvas, stretch=1)

        # Row 1: Play / Reset / Duration / Size
        ctrl1 = QHBoxLayout()
        ctrl1.setSpacing(6)

        self.btn_play = QPushButton("▶ 再生")
        self.btn_play.setFixedWidth(84)
        self.btn_play.clicked.connect(self.toggle_play)
        ctrl1.addWidget(self.btn_play)

        self.btn_reset = QPushButton("⏮")
        self.btn_reset.setFixedWidth(30)
        self.btn_reset.setToolTip("再生位置を先頭に戻す")
        self.btn_reset.clicked.connect(self.reset)
        ctrl1.addWidget(self.btn_reset)

        ctrl1.addWidget(QLabel("秒数:"))
        self.spin_duration = QDoubleSpinBox()
        self.spin_duration.setRange(0.1, 10.0)
        self.spin_duration.setSingleStep(0.1)
        self.spin_duration.setValue(1.2)
        self.spin_duration.setFixedWidth(60)
        ctrl1.addWidget(self.spin_duration)

        ctrl1.addStretch()

        ctrl1.addWidget(QLabel("サイズ:"))
        self.combo_size = QComboBox()
        for key in PREVIEW_SIZE_PRESETS.keys():
            self.combo_size.addItem(key, key)
        self.combo_size.setCurrentText("小")
        self.combo_size.setFixedWidth(56)
        self.combo_size.currentIndexChanged.connect(self._on_size_changed)
        ctrl1.addWidget(self.combo_size)

        layout.addLayout(ctrl1)

        # Row 2: Loop / PingPong
        ctrl2 = QHBoxLayout()
        ctrl2.setSpacing(10)

        self.chk_loop = QCheckBox("ループ")
        self.chk_loop.setChecked(True)
        ctrl2.addWidget(self.chk_loop)

        self.chk_pingpong = QCheckBox("往復")
        self.chk_pingpong.setChecked(False)
        ctrl2.addWidget(self.chk_pingpong)

        ctrl2.addStretch()
        layout.addLayout(ctrl2)

    def _on_size_changed(self) -> None:
        key = self.combo_size.currentData()
        if isinstance(key, str):
            self.canvas.set_size_preset(key)
            self.sizePresetChanged.emit(key)

    def set_preview_size(self, key: str) -> None:
        idx = self.combo_size.findData(key)
        if idx >= 0:
            self.combo_size.setCurrentIndex(idx)

    def _sync_curve_bounds(self) -> None:
        _, _, min_v, max_v = self.curve.get_bounds()
        self.canvas.set_value_range(min_v, max_v)

    def set_curve(self, curve: EasingCurve) -> None:
        self.curve = curve
        self._sync_curve_bounds()
        self.refresh_at(self.canvas.t)

    def refresh_at(self, t: float) -> None:
        self._sync_curve_bounds()
        val = self.curve.evaluate(t)
        self.canvas.set_state(t, val, append_trail=False)

    def set_playhead_from_graph(self, t: float) -> None:
        dur = self.spin_duration.value()
        t0 = self.curve.start_time
        t1 = self.curve.end_time
        span = max(t1 - t0, 1e-4)
        norm = max(0.0, min(1.0, (t - t0) / span))
        self._elapsed = norm * dur
        self.canvas.set_state(t, self.curve.evaluate(t), append_trail=False)

    def toggle_play(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def play(self) -> None:
        self._playing = True
        self._last_tick = time.perf_counter()
        self.btn_play.setText("⏸ 一時停止")
        self._timer.start()

    def pause(self) -> None:
        self._playing = False
        self.btn_play.setText("▶ 再生")
        self._timer.stop()

    def reset(self) -> None:
        self._elapsed = 0.0
        self._direction = 1
        self.canvas.clear_trail()
        t0 = self.curve.start_time
        self.canvas.set_state(t0, self.curve.evaluate(t0), append_trail=False)
        self.playheadChanged.emit(t0)

    def _on_tick(self) -> None:
        now = time.perf_counter()
        dt = now - self._last_tick
        self._last_tick = now
        dur = max(0.05, self.spin_duration.value())

        self._elapsed += dt * self._direction
        if self._elapsed >= dur:
            if self.chk_pingpong.isChecked():
                self._elapsed = dur
                self._direction = -1
            elif self.chk_loop.isChecked():
                self._elapsed = 0.0
                self.canvas.clear_trail()
            else:
                self._elapsed = dur
                self.pause()
        elif self._elapsed <= 0.0:
            if self.chk_pingpong.isChecked() and self.chk_loop.isChecked():
                self._elapsed = 0.0
                self._direction = 1
            else:
                self._elapsed = 0.0
                self._direction = 1
                if not self.chk_loop.isChecked():
                    self.pause()

        norm = max(0.0, min(1.0, self._elapsed / dur))
        t0 = self.curve.start_time
        t1 = self.curve.end_time
        t = t0 + (t1 - t0) * norm
        val = self.curve.evaluate(t)
        self.canvas.set_state(t, val, append_trail=True)
        self.playheadChanged.emit(t)
