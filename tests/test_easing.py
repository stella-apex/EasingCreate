from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from easing_tool.accel_generator import AccelMode, compute_accel_curve
from easing_tool.cpp_exporter import ExportMode, export_curves_to_hpp, import_project_from_hpp
from easing_tool.curve_model import EasingCurve, TangentType
from easing_tool.presets import create_preset, get_preset_names


def test_presets_and_evaluation() -> None:
    names = get_preset_names()
    assert len(names) >= 10
    for name in names:
        c = create_preset(name)
        v0 = c.evaluate(c.start_time)
        v1 = c.evaluate(c.end_time)
        assert abs(v0 - c.keyframes[0].value) < 1e-5, f"{name} start mismatch"
        assert abs(v1 - c.keyframes[-1].value) < 1e-5, f"{name} end mismatch"
        lut = c.sample_lut(64)
        assert len(lut) == 64


def test_tangent_operations() -> None:
    c = EasingCurve("TestCurve")
    idx = c.insert_keyframe(0.5, 0.8)
    assert len(c.keyframes) == 3
    for tt in TangentType:
        c.keyframes[idx].tangent_type = tt
        c.recompute_tangents()
        _ = c.evaluate(0.25)
        _ = c.evaluate(0.75)

    # Test weighted handle drag + unify
    c.keyframes[idx].broken = True
    c.set_handle(idx, True, 0.2, 0.3)
    assert c.keyframes[idx].tangent_type == TangentType.FREE
    c.unify_tangent(idx)
    assert not c.keyframes[idx].broken


def test_hpp_export_and_reimport() -> None:
    curves = [
        create_preset("EaseInOutCubic"),
        create_preset("EaseOutBounce"),
        create_preset("Anticipation & Overshoot"),
        create_preset("Stepped (4 Steps)"),
    ]
    hpp = export_curves_to_hpp(curves, namespace="GameEasing", mode=ExportMode.BOTH, lut_samples=64, embed_metadata=True)
    assert "#pragma once" in hpp
    assert "namespace GameEasing" in hpp
    assert "EvaluateBezier" in hpp
    assert "EvaluateLUT" in hpp
    assert "EaseOutBounceLUT" in hpp

    reimported = import_project_from_hpp(hpp)
    assert reimported is not None
    assert len(reimported.curves) == len(curves)
    for orig, loaded in zip(curves, reimported.curves):
        for i in range(21):
            t = i / 20.0
            assert abs(orig.evaluate(t) - loaded.evaluate(t)) < 1e-4


def test_accel_generator() -> None:
    # 60F total, every 20F, +100% multiply -> speeds 1x, 2x, 4x -> disp 20, 40, 80 (total 140)
    curve, segs = compute_accel_curve(
        total_frames=60,
        interval_frames=20,
        accel_percent=100.0,
        mode=AccelMode.MULTIPLY,
        tangent_type=TangentType.LINEAR,
        normalize_time=True,
    )
    assert len(segs) == 3
    assert len(curve.keyframes) == 4
    assert abs(segs[0].speed_multiplier - 1.0) < 1e-6
    assert abs(segs[1].speed_multiplier - 2.0) < 1e-6
    assert abs(segs[2].speed_multiplier - 4.0) < 1e-6
    assert abs(curve.keyframes[1].value - (20.0 / 140.0)) < 1e-5
    assert abs(curve.keyframes[2].value - (60.0 / 140.0)) < 1e-5
    assert abs(curve.keyframes[3].value - 1.0) < 1e-6

    # Deceleration (-50% every 15F over 40F, non-divisible total frames)
    curve_d, segs_d = compute_accel_curve(
        total_frames=40,
        interval_frames=15,
        accel_percent=-50.0,
        mode=AccelMode.MULTIPLY,
        tangent_type=TangentType.AUTO,
        normalize_time=False,
    )
    assert len(segs_d) == 3  # 0-15, 15-30, 30-40
    assert segs_d[-1].end_frame == 40
    assert abs(curve_d.start_time - 0.0) < 1e-6
    assert abs(curve_d.end_time - 40.0) < 1e-6
    assert segs_d[0].speed_multiplier > segs_d[1].speed_multiplier > segs_d[2].speed_multiplier

    # Additive mode (+50% every 10F -> 1.0, 1.5, 2.0)
    _, segs_add = compute_accel_curve(
        total_frames=30,
        interval_frames=10,
        accel_percent=50.0,
        mode=AccelMode.ADD,
    )
    assert abs(segs_add[0].speed_multiplier - 1.0) < 1e-6
    assert abs(segs_add[1].speed_multiplier - 1.5) < 1e-6
    assert abs(segs_add[2].speed_multiplier - 2.0) < 1e-6


def test_gui_offscreen_smoke() -> None:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from easing_tool.main_window import DARK_STYLESHEET, MainWindow

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(DARK_STYLESHEET)
    win = MainWindow()
    win.show()
    app.processEvents()

    # Exercise core UI actions
    win._on_add_curve()
    win._on_add_key_button()
    win._apply_tangent_type(TangentType.FLAT)
    win._set_broken(True)
    win._set_broken(False)
    win._on_undo()
    win._on_redo()
    win.spin_accel_total_frames.setValue(60)
    win.spin_accel_interval.setValue(15)
    win.spin_accel_percent.setValue(-30.0)
    win._on_apply_accel()
    win.chk_accel_auto_apply.setChecked(True)
    win.spin_accel_interval.setValue(10)
    assert len(win.active_curve.keyframes) == 7  # 0,10,20,30,40,50,60
    win._on_add_accel_as_new()
    widths = {}
    for sz in ("小", "中", "大", "小"):
        win.preview.set_preview_size(sz)
        app.processEvents()
        win.preview.canvas.set_state(0.5, 1.8)
        win.preview.canvas.repaint()
        widths[sz] = win.preview.canvas.width()
    assert widths["小"] < widths["中"] < widths["大"], f"Expected increasing widths, got {widths}"
    code = win._generate_hpp_code()
    assert "#pragma once" in code
    win.close()


if __name__ == "__main__":
    test_presets_and_evaluation()
    test_tangent_operations()
    test_hpp_export_and_reimport()
    test_accel_generator()
    test_gui_offscreen_smoke()
    print("ALL TESTS PASSED!")
