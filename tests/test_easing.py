from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from easing_tool.accel_generator import AccelMode, AccelPhaseMode, compute_accel_curve
from easing_tool.cpp_exporter import (
    ExportMode,
    export_curve_to_csv,
    export_curve_to_unity_cs,
    export_curve_to_unreal_json,
    export_curves_to_hpp,
    import_project_from_hpp,
)
from easing_tool.curve_model import EasingCurve, TangentType
from easing_tool.curve_tools import (
    blend_curves,
    distribute_keyframes_evenly,
    evaluate_expression_curve,
    simplify_curve,
    smooth_keyframes_values,
)
from easing_tool.lua_exporter import export_curves_to_lua, import_project_from_lua
from easing_tool.presets import create_preset, get_preset_names
from easing_tool.spring_generator import compute_spring_curve, curve_to_css_string, parse_css_cubic_bezier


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

    # Sub-range + S-curve mode (0..10 constant, 10..30 accel, 30..50 decel, 50..60 constant)
    c_s, segs_s = compute_accel_curve(
        total_frames=60,
        interval_frames=10,
        accel_percent=50.0,
        mode=AccelMode.MULTIPLY,
        start_frame=10,
        end_frame=50,
        phase_mode=AccelPhaseMode.S_CURVE,
        switch_frame=30,
        second_accel_percent=-40.0,
    )
    assert segs_s[0].phase_label == "等速(前)"
    assert segs_s[-1].phase_label == "等速(後)"
    assert abs(c_s.evaluate(0.0) - 0.0) < 1e-6
    assert abs(c_s.evaluate(1.0) - 1.0) < 1e-6

    # Regression: deep deceleration (133F, 1F step, -36%) must not clamp at 0.01 into a linear ramp
    c_deep, segs_deep = compute_accel_curve(
        total_frames=133,
        interval_frames=1,
        accel_percent=-36.0,
        mode=AccelMode.MULTIPLY,
    )
    assert segs_deep[15].speed_multiplier < 0.002
    assert c_deep.evaluate(0.25) > 0.99  # smoothly converges instead of climbing linearly to 1.0


def test_curve_transforms_and_exports() -> None:
    c = create_preset("EaseInCubic")
    v_orig = c.evaluate(0.25)
    c.reverse_horizontal()
    # Reversing EaseInCubic produces EaseOutCubic: f_rev(0.75) == 1 - f_orig(0.25)
    assert abs(c.evaluate(0.75) - (1.0 - v_orig)) < 1e-3

    c.invert_vertical()
    assert abs(c.evaluate(0.0) - 1.0) < 1e-5
    assert abs(c.evaluate(1.0) - 0.0) < 1e-5

    c.normalize_values()
    c.scale_keyframes([0, 1], 0.8, 0.9)

    hpp_dbl = export_curves_to_hpp([c], namespace="MyEase", scalar_type="double", emit_enum_dispatch=True)
    assert "double Evaluate(CurveId id, double t)" in hpp_dbl
    assert "enum class CurveId" in hpp_dbl

    csv_txt = export_curve_to_csv(c, samples=11, total_frames=60)
    assert csv_txt.startswith("index,frame,time,value\n")
    assert len(csv_txt.strip().splitlines()) == 12

    # Spring physics generator
    sp, zeta = compute_spring_curve(stiffness=180.0, damping=12.0, mass=1.0)
    assert len(sp.keyframes) >= 4
    assert zeta < 1.0  # underdamped
    assert abs(sp.evaluate(0.0) - 0.0) < 1e-5
    assert abs(sp.evaluate(1.0) - 1.0) < 1e-5

    # CSS cubic-bezier roundtrip
    css_c = parse_css_cubic_bezier("cubic-bezier(0.22, 1.0, 0.36, 1.0)")
    assert css_c is not None
    css_out = curve_to_css_string(css_c)
    assert css_out.startswith("cubic-bezier(")

    # Repeat & batch offset/align
    rep = create_preset("EaseInOutCubic")
    rep.repeat_curve(3, pingpong=True)
    assert len(rep.keyframes) >= 4
    rep.offset_keyframes([1, 2], 0.02, 0.05)
    rep.align_keyframes_value([1, 2], 0.5)
    assert abs(rep.keyframes[1].value - 0.5) < 1e-6

    # Simplify dense 134-key accel curve down to <=10 keys within tolerance
    dense, _ = compute_accel_curve(total_frames=133, interval_frames=1, accel_percent=-20.0)
    assert len(dense.keyframes) == 134
    simp = simplify_curve(dense, tolerance=0.006, max_keys=10)
    assert len(simp.keyframes) <= 10
    assert abs(simp.evaluate(0.5) - dense.evaluate(0.5)) < 0.02

    # Expression curve generator
    expr_c, err = evaluate_expression_curve("1 - pow(1 - t, 3)")
    assert err < 0.01
    assert abs(expr_c.evaluate(0.5) - 0.875) < 0.02

    # Blend two curves
    b_c = blend_curves(create_preset("Linear"), create_preset("EaseOutBounce"), mode="mix", weight=0.5)
    assert abs(b_c.evaluate(0.0) - 0.0) < 1e-3
    assert abs(b_c.evaluate(1.0) - 1.0) < 1e-3

    # Distribute & smooth
    distribute_keyframes_evenly(rep, list(range(len(rep.keyframes))))
    smooth_keyframes_values(rep, list(range(len(rep.keyframes))), strength=0.5)

    # C++20 constexpr, Unity C#, Unreal JSON exports
    hpp20 = export_curves_to_hpp([expr_c], cpp20_constexpr=True)
    assert "constexpr float EvaluateBezier" in hpp20
    assert "constexpr float Evaluate(CurveId id, float t)" in hpp20
    cs = export_curve_to_unity_cs(expr_c)
    assert "AnimationCurve" in cs and "new Keyframe(" in cs
    ue = export_curve_to_unreal_json(expr_c)
    assert '"FloatCurve"' in ue and '"ArriveTangent"' in ue

    # Lua (.lua) export & metadata roundtrip re-import
    lua_code = export_curves_to_lua([expr_c, b_c], module_name="GameEase", mode=ExportMode.BOTH, lut_samples=32, embed_metadata=True)
    assert "local GameEase = {}" in lua_code
    assert "function GameEase.Evaluate(name, t)" in lua_code
    assert "evaluate_bezier" in lua_code and "evaluate_lut" in lua_code
    assert "return GameEase" in lua_code
    lua_proj = import_project_from_lua(lua_code)
    assert lua_proj is not None and len(lua_proj.curves) == 2
    assert abs(lua_proj.curves[0].evaluate(0.5) - expr_c.evaluate(0.5)) < 1e-4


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
    assert not win._dirty
    assert win.list_presets.count() >= 10
    assert not win.list_presets.item(0).icon().isNull()

    win._on_add_curve()
    assert win._dirty and "*" in win.windowTitle()

    win._on_add_key_button()
    win._apply_tangent_type(TangentType.FLAT)
    assert win._tangent_actions[TangentType.FLAT].isChecked()

    win._set_broken(True)
    assert win.act_break.isChecked()
    win._set_broken(False)
    assert win.act_unify.isChecked()

    # Space playback toggle & frame stepping
    win._on_space_play_toggle()
    assert win.preview._playing
    win._on_space_play_toggle()
    assert not win.preview._playing
    win.preview.step_frame(1)
    assert win.graph.playhead_t > 0.0

    # Ghost curve, transforms, endpoint lock, frame ruler, 2-curve compare
    win._on_save_ghost()
    assert win.graph.ghost_curve is not None
    win.preview.combo_compare.setCurrentIndex(2)  # ghost
    win._on_reverse_horizontal()
    win._on_invert_vertical()
    win._on_normalize_values()
    win._on_restore_ghost()
    win._on_clear_ghost()
    assert win.graph.ghost_curve is None
    win.act_lock_endpoints.setChecked(True)
    win.act_frame_ruler.setChecked(True)
    win.act_overlay.setChecked(True)
    win.act_accel_curve.setChecked(True)
    win.act_overshoot.setChecked(True)
    win.graph.repaint()

    # Expression, Blend, Simplify, Distribute, Smooth, Themes, C++20
    win._on_apply_expression()
    win._on_add_expression_as_new()
    win._on_create_blended_curve()
    win._on_simplify_curve_now()
    win.chk_cpp20_constexpr.setChecked(True)
    assert "constexpr" in win._generate_hpp_code()
    win.combo_export_lang.setCurrentIndex(1)  # Lua
    assert "return " in win.txt_cpp_preview.toPlainText()
    assert win.btn_export_code.text() == ".lua 出力..."
    win.combo_export_lang.setCurrentIndex(0)  # back to C++
    win._apply_theme("light", 10)
    win._apply_theme("high_contrast", 9)
    win._apply_theme("dark", 9)

    # Spring tab, preset search, copy/paste keys, batch ops, 2D & CompareAll dialogs
    win._on_apply_spring()
    win._on_add_spring_as_new()
    win.edit_preset_filter.setText("Bounce")
    assert win.list_presets.count() >= 1
    win.edit_preset_filter.clear()
    win.graph.set_selected_indices([0, 1])
    win._on_copy_keys()
    win._on_paste_keys()
    win._on_batch_offset_keys()
    win._on_batch_align_value()

    from easing_tool.motion_dialogs import CompareAllDialog, Motion2DDialog
    d2 = Motion2DDialog(win.project.curves, win)
    d2.canvas.repaint()
    d2.close()
    dc = CompareAllDialog(win.project.curves, win)
    dc.canvas.repaint()
    dc.close()

    # Verify horizontal mouse-drag scrubbing on QSpinBox & QDoubleSpinBox
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QAbstractSpinBox

    all_spins = win.findChildren(QAbstractSpinBox)
    assert len(all_spins) >= 15
    assert all(sb.property("_drag_scrub_installed") for sb in all_spins)

    sb = win.spin_accel_percent
    sb.setValue(50.0)
    le = sb.lineEdit()
    e_press = QMouseEvent(
        QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(100, 100),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    e_move1 = QMouseEvent(
        QEvent.Type.MouseMove, QPointF(20, 10), QPointF(110, 100),
        Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    e_move2 = QMouseEvent(
        QEvent.Type.MouseMove, QPointF(40, 10), QPointF(130, 100),
        Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    e_rel = QMouseEvent(
        QEvent.Type.MouseButtonRelease, QPointF(40, 10), QPointF(130, 100),
        Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
    )
    app.sendEvent(le, e_press)
    app.sendEvent(le, e_move1)
    app.sendEvent(le, e_move2)
    app.sendEvent(le, e_rel)
    assert sb.value() > 50.0, f"Expected value to increase on right drag, got {sb.value()}"

    win._on_undo()
    win._on_redo()
    win.spin_accel_total_frames.setValue(60)
    win.spin_accel_interval.setValue(15)
    win.spin_accel_percent.setValue(-30.0)
    win._on_apply_accel()
    win.chk_accel_auto_apply.setChecked(True)
    # Non-linear low-frame-biased interval slider check
    assert win._slider_to_interval(50) <= 15
    win.slider_accel_interval.setValue(win._interval_to_slider(10))
    assert win.spin_accel_interval.value() == 10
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
    win._set_dirty(False)
    win.close()


if __name__ == "__main__":
    test_presets_and_evaluation()
    test_tangent_operations()
    test_hpp_export_and_reimport()
    test_accel_generator()
    test_curve_transforms_and_exports()
    test_gui_offscreen_smoke()
    print("ALL TESTS PASSED!")
