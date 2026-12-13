from __future__ import annotations

import os
import struct
import sys
from pathlib import Path
from typing import List, Tuple

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication


def render_icon(size: int) -> QImage:
    """Render a crisp, Maya-inspired Bezier easing curve icon at the given square size."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    s = float(size)
    margin = s * 0.05
    rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
    radius = s * 0.22

    # 1. Rounded square dark background with subtle gradient
    bg_grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    bg_grad.setColorAt(0.0, QColor("#2a313c"))
    bg_grad.setColorAt(0.55, QColor("#1c2128"))
    bg_grad.setColorAt(1.0, QColor("#12151b"))
    p.setBrush(bg_grad)
    p.setPen(QPen(QColor("#455061"), max(1.0, s * 0.025)))
    p.drawRoundedRect(rect, radius, radius)

    # Clip inner content to rounded rect
    clip_path = QPainterPath()
    clip_path.addRoundedRect(rect.adjusted(s * 0.02, s * 0.02, -s * 0.02, -s * 0.02), radius * 0.92, radius * 0.92)
    p.setClipPath(clip_path)

    # 2. Subtle radial glow behind curve
    glow = QRadialGradient(QPointF(s * 0.5, s * 0.52), s * 0.45)
    glow.setColorAt(0.0, QColor(76, 217, 100, 52))
    glow.setColorAt(0.6, QColor(86, 200, 255, 20))
    glow.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.fillRect(rect, glow)

    # 3. Subtle Graph Editor grid lines (only visible clearly at >= 24px)
    if size >= 24:
        grid_pen = QPen(QColor(255, 255, 255, 18), max(1.0, s * 0.008))
        p.setPen(grid_pen)
        for frac in (0.28, 0.50, 0.72):
            gx = s * frac
            gy = s * frac
            p.drawLine(QPointF(gx, rect.top()), QPointF(gx, rect.bottom()))
            p.drawLine(QPointF(rect.left(), gy), QPointF(rect.right(), gy))

    # Keyframe & Bezier control points (S-curve easing)
    p0 = QPointF(s * 0.20, s * 0.76)
    c1 = QPointF(s * 0.54, s * 0.76)
    c2 = QPointF(s * 0.46, s * 0.24)
    p3 = QPointF(s * 0.80, s * 0.24)

    # 4. Tangent handle lines (cyan)
    handle_pen = QPen(QColor("#56c8ff"), max(1.2, s * 0.032), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(handle_pen)
    p.drawLine(p0, c1)
    p.drawLine(p3, c2)

    # 5. Main Bezier curve with glow + bright gradient stroke
    curve_path = QPainterPath()
    curve_path.moveTo(p0)
    curve_path.cubicTo(c1, c2, p3)

    # Soft outer glow
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(76, 217, 100, 75), max(3.0, s * 0.125), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(curve_path)

    # Crisp main curve
    curve_grad = QLinearGradient(p0, p3)
    curve_grad.setColorAt(0.0, QColor("#38d39f"))
    curve_grad.setColorAt(0.5, QColor("#4cd964"))
    curve_grad.setColorAt(1.0, QColor("#7cf58b"))
    p.setPen(QPen(curve_grad, max(1.8, s * 0.068), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(curve_path)

    # 6. Tangent handle knobs (cyan circles)
    knob_r = max(1.6, s * 0.048)
    p.setBrush(QColor("#56c8ff"))
    p.setPen(QPen(QColor("#10151c"), max(0.8, s * 0.018)))
    p.drawEllipse(c1, knob_r, knob_r)
    p.drawEllipse(c2, knob_r, knob_r)

    # 7. Keyframe diamond markers (Maya gold diamonds)
    def draw_diamond(pt: QPointF, r: float) -> None:
        d = QPainterPath()
        d.moveTo(pt.x(), pt.y() - r)
        d.lineTo(pt.x() + r, pt.y())
        d.lineTo(pt.x(), pt.y() + r)
        d.lineTo(pt.x() - r, pt.y())
        d.closeSubpath()
        p.setBrush(QColor("#ffd54f"))
        p.setPen(QPen(QColor("#ffffff"), max(1.0, s * 0.022)))
        p.drawPath(d)

    key_r = max(2.4, s * 0.072)
    draw_diamond(p0, key_r)
    draw_diamond(p3, key_r)

    p.end()
    return img


def image_to_png_bytes(img: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def write_multi_size_ico(path: Path, sizes: List[int]) -> None:
    """Pack multiple PNG-compressed frames into a standard Windows .ico file."""
    entries: List[Tuple[int, bytes]] = []
    for sz in sizes:
        png = image_to_png_bytes(render_icon(sz))
        entries.append((sz, png))

    # ICONDIR header: reserved(2), type=1(2), count(2)
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    dir_bytes = bytearray()
    img_bytes = bytearray()

    for sz, png in entries:
        dim = 0 if sz >= 256 else sz
        dir_bytes.extend(
            struct.pack(
                "<BBBBHHII",
                dim,      # width (0 means 256)
                dim,      # height (0 means 256)
                0,        # color palette
                0,        # reserved
                1,        # color planes
                32,       # bits per pixel
                len(png), # image data size
                offset,   # offset to PNG data
            )
        )
        img_bytes.extend(png)
        offset += len(png)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + bytes(dir_bytes) + bytes(img_bytes))


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    root = Path(__file__).resolve().parent.parent
    assets_dir = root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    ico_path = assets_dir / "app_icon.ico"
    png_path = assets_dir / "app_icon.png"

    sizes = [16, 24, 32, 48, 64, 128, 256]
    write_multi_size_ico(ico_path, sizes)
    render_icon(256).save(str(png_path), "PNG")

    print(f"Generated: {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Generated: {png_path} ({png_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
