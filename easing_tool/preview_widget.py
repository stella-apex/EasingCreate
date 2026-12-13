from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .curve_model import EasingCurve


PREVIEW_SIZE_PRESETS: Dict[str, Tuple[int, float]] = {
    "小": (146, 1.0),
    "中": (192, 1.25),
    "大": (260, 1.55),
}


class _PreviewCanvas(QWidget):
    """Visualizes easing across Translation (+ optional comparison ball), Scale, Rotation, Alpha, Jump, and UI Popup."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size_key: str = "小"
        self._ui_scale: float = 1.0
        self.setMinimumHeight(118)

        self.t: float = 0.0
        self.value: float = 0.0
        self.compare_value: Optional[float] = None
        self.trail: List[float] = []
        self.range_min: float = 0.0
        self.range_max: float = 1.0
        self.custom_sprite: Optional[QPixmap] = None

    def set_custom_sprite(self, pixmap: Optional[QPixmap]) -> None:
        self.custom_sprite = pixmap if (pixmap is not None and not pixmap.isNull()) else None
        self.update()

    def set_size_preset(self, key: str) -> None:
        height, scale = PREVIEW_SIZE_PRESETS.get(key, PREVIEW_SIZE_PRESETS["小"])
        self._size_key = key
        self._ui_scale = scale
        self.setMinimumHeight(min(height, 146) if key == "小" else height)
        self.updateGeometry()
        self.update()

    def set_value_range(self, min_v: float, max_v: float) -> None:
        self.range_min = min(0.0, min_v)
        self.range_max = max(1.0, max_v)
        if self.range_max - self.range_min < 1e-4:
            self.range_max = self.range_min + 1.0
        self.update()

    def set_state(
        self,
        t: float,
        value: float,
        append_trail: bool = True,
        compare_value: Optional[float] = None,
    ) -> None:
        self.t = t
        self.value = value
        self.compare_value = compare_value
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
        sc = max(0.85, min(2.0, min(h / 146.0, w / 310.0)))

        # Include live value, trail, and comparison value in horizontal bounds
        vals = [self.value] + self.trail
        if self.compare_value is not None:
            vals.append(self.compare_value)
        r_min = min(self.range_min, min(vals))
        r_max = max(self.range_max, max(vals))
        r_span = max(r_max - r_min, 1e-4)

        hud_h = 20.0
        track_band_h = max(36.0, h * 0.28)
        track_y = hud_h + track_band_h * 0.52
        label_h = 18.0
        boxes_top = hud_h + track_band_h
        boxes_bottom = max(boxes_top + 24.0, h - label_h - 4.0)
        box_y = 0.5 * (boxes_top + boxes_bottom)

        # --- Track 1: Translation (+ optional 2nd comparison ball) ---
        ball_r = min(13.5, 7.8 * sc)
        trail_r = max(3.2, ball_r * 0.56)
        pad_x = ball_r + 12.0
        usable_w = max(20.0, w - 2.0 * pad_x)

        def val_to_x(v: float) -> float:
            nx = (v - r_min) / r_span
            nx = 0.0 if nx < 0.0 else (1.0 if nx > 1.0 else nx)
            return pad_x + nx * usable_w

        x_zero = val_to_x(0.0)
        x_one = val_to_x(1.0)

        painter.setPen(QPen(QColor("#2c3138"), 1.5))
        painter.drawLine(QPointF(pad_x, track_y), QPointF(pad_x + usable_w, track_y))

        painter.setPen(QPen(QColor("#47505c"), 2.2))
        painter.drawLine(QPointF(x_zero, track_y), QPointF(x_one, track_y))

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

        # Optional comparison ball (orange ring behind main ball)
        if self.compare_value is not None:
            cx_cmp = val_to_x(self.compare_value)
            painter.setBrush(QColor(255, 171, 64, 155))
            painter.setPen(QPen(QColor("#ffd180"), 1.3))
            painter.drawEllipse(QPointF(cx_cmp, track_y), ball_r * 0.88, ball_r * 0.88)

        # Main active ball
        ball_x = val_to_x(self.value)
        painter.setBrush(QColor("#4cd964"))
        painter.setPen(QPen(QColor("#ffffff"), 1.5))
        painter.drawEllipse(QPointF(ball_x, track_y), ball_r, ball_r)

        # --- Track 2: 5 Visualizations (Scale / Rotation / Alpha / Vertical Jump / UI Popup) ---
        cols = 5
        col_w = w / float(cols)
        avail_h = max(16.0, boxes_bottom - boxes_top - 8.0)
        avail_w = max(16.0, col_w - 10.0)
        max_box = min(avail_w, avail_h)

        norm_v = (self.value - r_min) / r_span
        norm_v = 0.0 if norm_v < 0.0 else (1.0 if norm_v > 1.0 else norm_v)

        font = QFont("Yu Gothic UI", 7 if col_w < 68 else (8 if sc < 1.35 else 9))
        painter.setFont(font)

        # 1) Scale
        cx1 = col_w * 0.5
        sz_scale = max(7.0, min(max_box, max_box * (0.24 + 0.72 * norm_v)))
        r_scale = QRectF(cx1 - sz_scale / 2, box_y - sz_scale / 2, sz_scale, sz_scale)
        if self.custom_sprite is not None:
            painter.drawPixmap(r_scale, self.custom_sprite, QRectF(self.custom_sprite.rect()))
        else:
            painter.setBrush(QColor("#56c8ff"))
            painter.setPen(QPen(QColor("#ffffff"), 1.2))
            painter.drawRoundedRect(r_scale, 4, 4)
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(0, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "拡大縮小")

        # 2) Rotation
        cx2 = col_w * 1.5
        rot_sz = max(10.0, min(max_box / 1.44, 32.0 * sc))
        half_r = rot_sz * 0.5
        painter.save()
        painter.translate(cx2, box_y)
        painter.rotate(self.value * 180.0)
        if self.custom_sprite is not None:
            painter.drawPixmap(QRectF(-half_r, -half_r, rot_sz, rot_sz), self.custom_sprite, QRectF(self.custom_sprite.rect()))
        else:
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
        alpha_sz = max(10.0, min(max_box * 0.9, 34.0 * sc))
        half_a = alpha_sz * 0.5
        alpha = max(0, min(255, int(self.value * 255)))
        if self.custom_sprite is not None:
            painter.save()
            painter.setOpacity(alpha / 255.0)
            painter.drawPixmap(QRectF(cx3 - half_a, box_y - half_a, alpha_sz, alpha_sz), self.custom_sprite, QRectF(self.custom_sprite.rect()))
            painter.restore()
        else:
            painter.setBrush(QColor(224, 108, 159, alpha))
            painter.setPen(QPen(QColor("#e06c9f"), 1.3))
            painter.drawRoundedRect(QRectF(cx3 - half_a, box_y - half_a, alpha_sz, alpha_sz), 4, 4)
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(col_w * 2, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "不透明度")

        # 4) Vertical Jump (ground to top)
        cx4 = col_w * 3.5
        jr = max(4.5, min(9.5, max_box * 0.22))
        j_top = boxes_top + jr + 3.0
        j_bot = boxes_bottom - jr - 3.0
        painter.setPen(QPen(QColor("#434b56"), 1.5))
        painter.drawLine(QPointF(cx4 - max_box * 0.35, j_bot + jr), QPointF(cx4 + max_box * 0.35, j_bot + jr))
        jy = j_bot - norm_v * max(4.0, j_bot - j_top)
        painter.setBrush(QColor("#a29bfe"))
        painter.setPen(QPen(QColor("#ffffff"), 1.2))
        painter.drawEllipse(QPointF(cx4, jy), jr, jr)
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(col_w * 3, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "縦移動")

        # 5) UI Card Popup (slide + scale + fade combined)
        cx5 = col_w * 4.5
        card_max_w = min(avail_w * 0.92, max_box * 1.15)
        card_max_h = max(12.0, min(avail_h * 0.72, card_max_w * 0.68))
        ui_s = 0.55 + 0.45 * norm_v
        cw = max(10.0, card_max_w * ui_s)
        ch = max(8.0, card_max_h * ui_s)
        cy_off = (1.0 - norm_v) * (avail_h * 0.16)
        ui_alpha = max(35, min(255, int(40 + 215 * norm_v)))
        card_rect = QRectF(cx5 - cw / 2, box_y + cy_off - ch / 2, cw, ch)
        painter.setBrush(QColor(72, 219, 251, ui_alpha))
        painter.setPen(QPen(QColor(255, 255, 255, ui_alpha), 1.2))
        painter.drawRoundedRect(card_rect, 4, 4)
        painter.setPen(QColor("#9aa3b2"))
        painter.drawText(QRectF(col_w * 4, h - label_h - 2, col_w, label_h), Qt.AlignmentFlag.AlignCenter, "UI出現")

        # Value HUD
        painter.setPen(QColor("#cfd7e3"))
        painter.setFont(QFont("Consolas", 8))
        hud_txt = f"時間 = {self.t:.3f}   値 = {self.value:.3f}"
        if self.compare_value is not None:
            hud_txt += f"   比較 = {self.compare_value:.3f}"
        painter.drawText(QRectF(8, 3, w - 16, 16), Qt.AlignmentFlag.AlignLeft, hud_txt)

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
        self.ghost_curve: Optional[EasingCurve] = None
        self._playing: bool = False
        self._elapsed: float = 0.0
        self._last_tick: float = 0.0
        self._direction: int = 1

        self._timer = QTimer(self)
        self._timer.setInterval(16)  # default 60fps
        self._timer.timeout.connect(self._on_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self.canvas = _PreviewCanvas(self)
        layout.addWidget(self.canvas, stretch=1)

        # Row 1: Play / Reset / Step -1F / +1F / Duration / Size
        ctrl1 = QHBoxLayout()
        ctrl1.setSpacing(4)

        self.btn_play = QPushButton("▶ 再生")
        self.btn_play.setFixedWidth(74)
        self.btn_play.clicked.connect(self.toggle_play)
        ctrl1.addWidget(self.btn_play)

        self.btn_reset = QPushButton("⏮")
        self.btn_reset.setFixedWidth(26)
        self.btn_reset.setToolTip("再生位置を先頭に戻す")
        self.btn_reset.clicked.connect(self.reset)
        ctrl1.addWidget(self.btn_reset)

        self.btn_step_back = QPushButton("◀")
        self.btn_step_back.setFixedWidth(24)
        self.btn_step_back.setToolTip("1フレーム戻る (←キー)")
        self.btn_step_back.clicked.connect(lambda: self.step_frame(-1))
        ctrl1.addWidget(self.btn_step_back)

        self.btn_step_fwd = QPushButton("▶")
        self.btn_step_fwd.setFixedWidth(24)
        self.btn_step_fwd.setToolTip("1フレーム進む (→キー)")
        self.btn_step_fwd.clicked.connect(lambda: self.step_frame(1))
        ctrl1.addWidget(self.btn_step_fwd)

        ctrl1.addWidget(QLabel("秒:"))
        self.spin_duration = QDoubleSpinBox()
        self.spin_duration.setRange(0.1, 10.0)
        self.spin_duration.setSingleStep(0.1)
        self.spin_duration.setValue(1.2)
        self.spin_duration.setFixedWidth(54)
        ctrl1.addWidget(self.spin_duration)

        ctrl1.addStretch()

        ctrl1.addWidget(QLabel("サイズ:"))
        self.combo_size = QComboBox()
        for key in PREVIEW_SIZE_PRESETS.keys():
            self.combo_size.addItem(key, key)
        self.combo_size.setCurrentText("小")
        self.combo_size.setFixedWidth(48)
        self.combo_size.currentIndexChanged.connect(self._on_size_changed)
        ctrl1.addWidget(self.combo_size)

        layout.addLayout(ctrl1)

        # Row 2: Loop / PingPong / FPS / Compare
        ctrl2 = QHBoxLayout()
        ctrl2.setSpacing(6)

        self.chk_loop = QCheckBox("ループ")
        self.chk_loop.setChecked(True)
        ctrl2.addWidget(self.chk_loop)

        self.chk_pingpong = QCheckBox("往復")
        self.chk_pingpong.setChecked(False)
        ctrl2.addWidget(self.chk_pingpong)

        ctrl2.addWidget(QLabel("FPS:"))
        self.combo_fps = QComboBox()
        self.combo_fps.addItem("60", 60)
        self.combo_fps.addItem("30", 30)
        self.combo_fps.addItem("24", 24)
        self.combo_fps.addItem("無制限", 0)
        self.combo_fps.setFixedWidth(60)
        self.combo_fps.currentIndexChanged.connect(self._on_fps_changed)
        ctrl2.addWidget(self.combo_fps)

        ctrl2.addWidget(QLabel("比較:"))
        self.combo_compare = QComboBox()
        self.combo_compare.addItem("なし", "none")
        self.combo_compare.addItem("リニア", "linear")
        self.combo_compare.addItem("ゴースト", "ghost")
        self.combo_compare.setFixedWidth(74)
        self.combo_compare.currentIndexChanged.connect(lambda: self.refresh_at(self.canvas.t))
        ctrl2.addWidget(self.combo_compare)

        self.btn_sprite = QPushButton("画像")
        self.btn_sprite.setFixedWidth(44)
        self.btn_sprite.setToolTip("任意の画像 (PNG/JPG) をプレビュー素材として読み込む（再クリックで解除可能）")
        self.btn_sprite.clicked.connect(self._on_pick_sprite)
        ctrl2.addWidget(self.btn_sprite)

        ctrl2.addStretch()
        layout.addLayout(ctrl2)

    def _on_pick_sprite(self) -> None:
        if self.canvas.custom_sprite is not None:
            self.canvas.set_custom_sprite(None)
            self.btn_sprite.setText("画像")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "プレビュー用画像を選択", "", "画像ファイル (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if not path:
            return
        pm = QPixmap(path)
        if not pm.isNull():
            self.canvas.set_custom_sprite(pm)
            self.btn_sprite.setText("解除")

    def _on_size_changed(self) -> None:
        key = self.combo_size.currentData()
        if isinstance(key, str):
            self.canvas.set_size_preset(key)
            self.sizePresetChanged.emit(key)

    def _on_fps_changed(self) -> None:
        fps = self.combo_fps.currentData()
        if isinstance(fps, int) and fps > 0:
            self._timer.setInterval(max(8, int(round(1000.0 / fps))))
        else:
            self._timer.setInterval(8)

    def get_effective_fps(self) -> int:
        fps = self.combo_fps.currentData()
        return fps if isinstance(fps, int) and fps > 0 else 60

    def set_preview_size(self, key: str) -> None:
        idx = self.combo_size.findData(key)
        if idx >= 0:
            self.combo_size.setCurrentIndex(idx)

    def set_ghost_curve(self, curve: Optional[EasingCurve]) -> None:
        self.ghost_curve = curve.clone() if curve is not None else None
        self.refresh_at(self.canvas.t)

    def _eval_compare(self, t: float) -> Optional[float]:
        mode = self.combo_compare.currentData()
        if mode == "linear":
            t0 = self.curve.start_time
            t1 = self.curve.end_time
            span = max(t1 - t0, 1e-4)
            return max(0.0, min(1.0, (t - t0) / span))
        if mode == "ghost" and self.ghost_curve is not None:
            return self.ghost_curve.evaluate(t)
        return None

    def _sync_curve_bounds(self) -> None:
        _, _, min_v, max_v = self.curve.get_bounds()
        if self.ghost_curve is not None and self.combo_compare.currentData() == "ghost":
            _, _, gmin, gmax = self.ghost_curve.get_bounds()
            min_v = min(min_v, gmin)
            max_v = max(max_v, gmax)
        self.canvas.set_value_range(min_v, max_v)

    def set_curve(self, curve: EasingCurve) -> None:
        self.curve = curve
        self._sync_curve_bounds()
        self.refresh_at(self.canvas.t)

    def refresh_at(self, t: float) -> None:
        self._sync_curve_bounds()
        val = self.curve.evaluate(t)
        self.canvas.set_state(t, val, append_trail=False, compare_value=self._eval_compare(t))

    def set_playhead_from_graph(self, t: float) -> None:
        dur = self.spin_duration.value()
        t0 = self.curve.start_time
        t1 = self.curve.end_time
        span = max(t1 - t0, 1e-4)
        norm = max(0.0, min(1.0, (t - t0) / span))
        self._elapsed = norm * dur
        self.canvas.set_state(t, self.curve.evaluate(t), append_trail=False, compare_value=self._eval_compare(t))

    def step_frame(self, delta: int) -> None:
        """Advance or rewind playback by `delta` frames at the selected FPS."""
        self.pause()
        fps = self.get_effective_fps()
        dur = max(0.05, self.spin_duration.value())
        step_sec = 1.0 / float(fps)
        self._elapsed = max(0.0, min(dur, self._elapsed + delta * step_sec))
        norm = self._elapsed / dur
        t0 = self.curve.start_time
        t1 = self.curve.end_time
        t = t0 + (t1 - t0) * norm
        self.canvas.set_state(t, self.curve.evaluate(t), append_trail=False, compare_value=self._eval_compare(t))
        self.playheadChanged.emit(t)

    def toggle_play(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def play(self) -> None:
        self._playing = True
        self._last_tick = time.perf_counter()
        self.btn_play.setText("⏸ 停止")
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
        self.canvas.set_state(t0, self.curve.evaluate(t0), append_trail=False, compare_value=self._eval_compare(t0))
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
        self.canvas.set_state(t, val, append_trail=True, compare_value=self._eval_compare(t))
        self.playheadChanged.emit(t)
