from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QAbstractSpinBox, QDoubleSpinBox, QSpinBox, QWidget


class _SpinBoxDragFilter(QObject):
    """Event filter installed on a QSpinBox/QDoubleSpinBox's lineEdit to enable horizontal drag scrubbing.

    - Click without dragging: normal keyboard text editing.
    - Left-click + drag left/right: smoothly decrease/increase value.
    - Hold Shift while dragging: fine precision (0.1x).
    - Hold Ctrl while dragging: fast speed (5x).
    """

    DRAG_THRESHOLD_PX = 4.0
    PX_PER_STEP = 4.0

    def __init__(self, spinbox: QAbstractSpinBox, parent: QObject) -> None:
        super().__init__(parent)
        self._spin = spinbox
        self._pressed: bool = False
        self._dragging: bool = False
        self._start_x: float = 0.0
        self._last_x: float = 0.0
        self._accum_val: float = 0.0

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not self._spin.isEnabled() or self._spin.isReadOnly():
            return False

        etype = event.type()

        if etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton:
                self._pressed = True
                self._dragging = False
                self._start_x = event.globalPosition().x()
                self._last_x = self._start_x
                self._accum_val = float(self._spin.value())
                return False

        elif etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
            if self._pressed and (event.buttons() & Qt.MouseButton.LeftButton):
                gx = event.globalPosition().x()
                if not self._dragging:
                    if abs(gx - self._start_x) < self.DRAG_THRESHOLD_PX:
                        return False
                    self._dragging = True
                    le = self._spin.lineEdit()
                    if le is not None:
                        le.deselect()
                        le.setCursor(Qt.CursorShape.SizeHorCursor)
                    self._last_x = gx
                    return True

                dx = gx - self._last_x
                self._last_x = gx
                if dx != 0.0:
                    mods = event.modifiers()
                    mult = 1.0
                    if mods & Qt.KeyboardModifier.ShiftModifier:
                        mult = 0.1
                    elif mods & Qt.KeyboardModifier.ControlModifier:
                        mult = 5.0

                    step = float(self._spin.singleStep())
                    delta = (dx / self.PX_PER_STEP) * step * mult
                    self._accum_val += delta

                    if isinstance(self._spin, QDoubleSpinBox):
                        clamped = max(self._spin.minimum(), min(self._spin.maximum(), self._accum_val))
                        self._accum_val = clamped
                        self._spin.setValue(clamped)
                    elif isinstance(self._spin, QSpinBox):
                        clamped = max(float(self._spin.minimum()), min(float(self._spin.maximum()), self._accum_val))
                        self._accum_val = clamped
                        new_int = int(round(clamped))
                        if new_int != self._spin.value():
                            self._spin.setValue(new_int)
                return True

        elif etype == QEvent.Type.MouseButtonRelease and isinstance(event, QMouseEvent):
            if event.button() == Qt.MouseButton.LeftButton and self._pressed:
                was_dragging = self._dragging
                self._pressed = False
                self._dragging = False
                le = self._spin.lineEdit()
                if le is not None:
                    le.setCursor(Qt.CursorShape.SizeHorCursor)
                if was_dragging:
                    if le is not None:
                        le.deselect()
                    return True

        return False


def install_drag_scrubbing(spinbox: QAbstractSpinBox) -> None:
    """Enable horizontal mouse-drag value scrubbing on a single QSpinBox / QDoubleSpinBox."""
    if spinbox.property("_drag_scrub_installed"):
        return
    le = spinbox.lineEdit()
    if le is None:
        return
    flt = _SpinBoxDragFilter(spinbox, le)
    le.installEventFilter(flt)
    le.setCursor(Qt.CursorShape.SizeHorCursor)
    spinbox.setProperty("_drag_scrub_installed", True)

    hint = "左右ドラッグで値変更（Shift: 微調整 / Ctrl: 高速）"
    existing = spinbox.toolTip().strip()
    if hint not in existing:
        spinbox.setToolTip(f"{existing}\n{hint}" if existing else hint)


def install_drag_scrubbing_recursive(root: QWidget) -> int:
    """Install horizontal drag scrubbing on every QSpinBox & QDoubleSpinBox under `root`."""
    count = 0
    for sb in root.findChildren(QAbstractSpinBox):
        if isinstance(sb, (QSpinBox, QDoubleSpinBox)):
            install_drag_scrubbing(sb)
            count += 1
    return count
