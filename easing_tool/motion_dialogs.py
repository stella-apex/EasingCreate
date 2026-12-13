from __future__ import annotations

import time
from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .curve_model import EasingCurve
from .drag_spinbox import install_drag_scrubbing_recursive


class _Motion2DCanvas(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(380, 340)
        self.curve_x: Optional[EasingCurve] = None
        self.curve_y: Optional[EasingCurve] = None
        self.t: float = 0.0
        self.trail: List[Tuple[float, float]] = []

    def set_curves(self, cx: EasingCurve, cy: EasingCurve) -> None:
        self.curve_x = cx
        self.curve_y = cy
        self.trail.clear()
        self.update()

    def set_t(self, norm_t: float, append_trail: bool = True) -> None:
        self.t = norm_t
        if self.curve_x and self.curve_y:
            tx = self.curve_x.start_time + (self.curve_x.end_time - self.curve_x.start_time) * norm_t
            ty = self.curve_y.start_time + (self.curve_y.end_time - self.curve_y.start_time) * norm_t
            vx = self.curve_x.evaluate(tx)
            vy = self.curve_y.evaluate(ty)
            if append_trail:
                self.trail.append((vx, vy))
                if len(self.trail) > 30:
                    self.trail.pop(0)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#1b1e22"))
        if not self.curve_x or not self.curve_y:
            return

        w, h = float(self.width()), float(self.height())
        pad = 36.0
        side = max(40.0, min(w - 2 * pad, h - 2 * pad))
        ox = (w - side) * 0.5
        oy = (h - side) * 0.5

        _, _, min_x, max_x = self.curve_x.get_bounds()
        _, _, min_y, max_y = self.curve_y.get_bounds()
        min_x, max_x = min(0.0, min_x), max(1.0, max_x)
        min_y, max_y = min(0.0, min_y), max(1.0, max_y)
        sx = max(max_x - min_x, 1e-4)
        sy = max(max_y - min_y, 1e-4)

        def to_pt(vx: float, vy: float) -> QPointF:
            px = ox + ((vx - min_x) / sx) * side
            py = oy + side - ((vy - min_y) / sy) * side
            return QPointF(px, py)

        # Unit [0..1] box
        p00 = to_pt(0.0, 1.0)
        p11 = to_pt(1.0, 0.0)
        p.setPen(QPen(QColor("#3c434e"), 1.0, Qt.PenStyle.DashLine))
        p.drawRect(QRectF(p00, p11).normalized())

        # Full 2D trajectory path
        path = QPainterPath()
        steps = 120
        for i in range(steps + 1):
            r = i / steps
            tx = self.curve_x.start_time + (self.curve_x.end_time - self.curve_x.start_time) * r
            ty = self.curve_y.start_time + (self.curve_y.end_time - self.curve_y.start_time) * r
            pt = to_pt(self.curve_x.evaluate(tx), self.curve_y.evaluate(ty))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        p.setPen(QPen(QColor("#56c8ff"), 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        # Trail
        for idx, (vx, vy) in enumerate(self.trail):
            alpha = int(20 + 110 * (idx / max(len(self.trail), 1)))
            p.setBrush(QColor(76, 217, 100, alpha))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(to_pt(vx, vy), 5.0, 5.0)

        # Active dot
        tx = self.curve_x.start_time + (self.curve_x.end_time - self.curve_x.start_time) * self.t
        ty = self.curve_y.start_time + (self.curve_y.end_time - self.curve_y.start_time) * self.t
        cur_pt = to_pt(self.curve_x.evaluate(tx), self.curve_y.evaluate(ty))
        p.setBrush(QColor("#4cd964"))
        p.setPen(QPen(QColor("#ffffff"), 1.6))
        p.drawEllipse(cur_pt, 8.5, 8.5)

        p.setPen(QColor("#9aa3b2"))
        p.setFont(QFont("Consolas", 8))
        p.drawText(QRectF(10, 6, w - 20, 18), Qt.AlignmentFlag.AlignLeft, f"X: {self.curve_x.name}   Y: {self.curve_y.name}   t = {self.t:.3f}")


class Motion2DDialog(QDialog):
    """2D Trajectory preview combining two project curves as X and Y axes."""

    def __init__(self, curves: List[EasingCurve], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("2D 軌道プレビュー（Xカーブ × Yカーブ）")
        self.resize(480, 460)
        self._curves = curves
        self._playing = True
        self._elapsed = 0.0
        self._last_tick = time.perf_counter()

        layout = QVBoxLayout(self)

        row_sel = QHBoxLayout()
        row_sel.addWidget(QLabel("X軸:"))
        self.combo_x = QComboBox()
        row_sel.addWidget(self.combo_x, stretch=1)
        row_sel.addWidget(QLabel("Y軸:"))
        self.combo_y = QComboBox()
        row_sel.addWidget(self.combo_y, stretch=1)
        for c in curves:
            self.combo_x.addItem(c.name)
            self.combo_y.addItem(c.name)
        if len(curves) >= 2:
            self.combo_y.setCurrentIndex(1)
        self.combo_x.currentIndexChanged.connect(self._sync_curves)
        self.combo_y.currentIndexChanged.connect(self._sync_curves)
        layout.addLayout(row_sel)

        self.canvas = _Motion2DCanvas(self)
        layout.addWidget(self.canvas, stretch=1)

        ctrl = QHBoxLayout()
        self.btn_play = QPushButton("⏸ 停止")
        self.btn_play.clicked.connect(self._toggle)
        ctrl.addWidget(self.btn_play)
        ctrl.addWidget(QLabel("秒数:"))
        self.spin_dur = QDoubleSpinBox()
        self.spin_dur.setRange(0.2, 10.0)
        self.spin_dur.setValue(1.4)
        self.spin_dur.setSingleStep(0.1)
        ctrl.addWidget(self.spin_dur)
        ctrl.addStretch()
        layout.addLayout(ctrl)

        self._sync_curves()
        install_drag_scrubbing_recursive(self)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def closeEvent(self, event) -> None:
        self._timer.stop()
        super().closeEvent(event)

    def _sync_curves(self) -> None:
        if not self._curves:
            return
        ix = max(0, min(self.combo_x.currentIndex(), len(self._curves) - 1))
        iy = max(0, min(self.combo_y.currentIndex(), len(self._curves) - 1))
        self.canvas.set_curves(self._curves[ix], self._curves[iy])

    def _toggle(self) -> None:
        self._playing = not self._playing
        self._last_tick = time.perf_counter()
        self.btn_play.setText("⏸ 停止" if self._playing else "▶ 再生")

    def _tick(self) -> None:
        if not self._playing:
            return
        now = time.perf_counter()
        dt = now - self._last_tick
        self._last_tick = now
        dur = max(0.1, self.spin_dur.value())
        self._elapsed = (self._elapsed + dt) % dur
        if self._elapsed < dt:
            self.canvas.trail.clear()
        self.canvas.set_t(self._elapsed / dur, append_trail=True)


class _CompareAllCanvas(QWidget):
    curveClicked = Signal(int)

    def __init__(self, curves: List[EasingCurve], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.curves = curves
        self.norm_t: float = 0.0
        self.setMinimumSize(520, max(160, len(curves) * 44 + 20))

    def set_norm_t(self, norm_t: float) -> None:
        self.norm_t = norm_t
        self.update()

    def mousePressEvent(self, event) -> None:
        row = int((event.position().y() - 10) // 44)
        if 0 <= row < len(self.curves):
            self.curveClicked.emit(row)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#1b1e22"))
        w = float(self.width())
        label_w = 145.0
        pad_r = 28.0
        track_l = label_w + 16.0
        track_w = max(60.0, w - track_l - pad_r)

        p.setFont(QFont("Yu Gothic UI", 9))
        for idx, c in enumerate(self.curves):
            y = 10.0 + idx * 44.0 + 22.0
            # Row divider
            p.setPen(QPen(QColor("#2a2e35"), 1.0))
            p.drawLine(QPointF(8, y + 20), QPointF(w - 8, y + 20))
            # Curve name
            p.setPen(QColor("#dce2ec"))
            p.drawText(QRectF(10, y - 12, label_w, 24), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, c.name)

            _, _, min_v, max_v = c.get_bounds()
            min_v, max_v = min(0.0, min_v), max(1.0, max_v)
            span = max(max_v - min_v, 1e-4)

            def vx(val: float) -> float:
                nx = max(0.0, min(1.0, (val - min_v) / span))
                return track_l + nx * track_w

            p.setPen(QPen(QColor("#3c434e"), 2.0))
            p.drawLine(QPointF(vx(0.0), y), QPointF(vx(1.0), y))

            t = c.start_time + (c.end_time - c.start_time) * self.norm_t
            val = c.evaluate(t)
            bx = vx(val)
            p.setBrush(QColor("#4cd964"))
            p.setPen(QPen(QColor("#ffffff"), 1.4))
            p.drawEllipse(QPointF(bx, y), 8.0, 8.0)


class CompareAllDialog(QDialog):
    """Side-by-side simultaneous playback comparison of all curves in the project."""

    curveSelected = Signal(int)

    def __init__(self, curves: List[EasingCurve], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("全カーブ一斉比較再生（行クリックで選択）")
        self.resize(620, min(640, max(260, len(curves) * 44 + 100)))
        self._playing = True
        self._elapsed = 0.0
        self._last_tick = time.perf_counter()

        layout = QVBoxLayout(self)
        self.canvas = _CompareAllCanvas(curves, self)
        self.canvas.curveClicked.connect(self.curveSelected.emit)
        layout.addWidget(self.canvas, stretch=1)

        ctrl = QHBoxLayout()
        self.btn_play = QPushButton("⏸ 停止")
        self.btn_play.clicked.connect(self._toggle)
        ctrl.addWidget(self.btn_play)
        ctrl.addWidget(QLabel("秒数:"))
        self.spin_dur = QDoubleSpinBox()
        self.spin_dur.setRange(0.2, 10.0)
        self.spin_dur.setValue(1.4)
        self.spin_dur.setSingleStep(0.1)
        ctrl.addWidget(self.spin_dur)
        self.chk_pingpong = QCheckBox("往復")
        ctrl.addWidget(self.chk_pingpong)
        ctrl.addStretch()
        layout.addLayout(ctrl)

        self._dir = 1
        install_drag_scrubbing_recursive(self)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def closeEvent(self, event) -> None:
        self._timer.stop()
        super().closeEvent(event)

    def _toggle(self) -> None:
        self._playing = not self._playing
        self._last_tick = time.perf_counter()
        self.btn_play.setText("⏸ 停止" if self._playing else "▶ 再生")

    def _tick(self) -> None:
        if not self._playing:
            return
        now = time.perf_counter()
        dt = now - self._last_tick
        self._last_tick = now
        dur = max(0.1, self.spin_dur.value())
        self._elapsed += dt * self._dir
        if self._elapsed >= dur:
            if self.chk_pingpong.isChecked():
                self._elapsed = dur
                self._dir = -1
            else:
                self._elapsed = 0.0
        elif self._elapsed <= 0.0:
            self._elapsed = 0.0
            self._dir = 1
        self.canvas.set_norm_t(max(0.0, min(1.0, self._elapsed / dur)))
