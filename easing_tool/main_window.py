from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .accel_generator import AccelMode, AccelPhaseMode, compute_accel_curve
from .cpp_exporter import (
    ExportMode,
    export_curve_to_csv,
    export_curve_to_unity_cs,
    export_curve_to_unreal_json,
    export_curves_to_hpp,
    import_project_from_hpp,
)
from .cpp_highlighter import CppSyntaxHighlighter
from .curve_model import CurveProject, EasingCurve, Keyframe, TangentType
from .curve_tools import (
    blend_curves,
    distribute_keyframes_evenly,
    evaluate_expression_curve,
    simplify_curve,
    smooth_keyframes_values,
)
from .drag_spinbox import install_drag_scrubbing_recursive
from .graph_editor import GraphEditorWidget
from .lua_exporter import export_curves_to_lua, import_project_from_lua
from .motion_dialogs import CompareAllDialog, Motion2DDialog
from .presets import create_preset, get_preset_names
from .preview_widget import PreviewWidget
from .spring_generator import compute_spring_curve, curve_to_css_string, parse_css_cubic_bezier
from .themes import THEME_NAMES, get_stylesheet
from .user_storage import (
    load_favorite_presets,
    load_user_settings,
    save_favorite_presets,
    save_user_settings,
)


DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #25282c;
    color: #d8dee9;
    font-family: "Yu Gothic UI", "Meiryo", "Segoe UI", sans-serif;
    font-size: 9pt;
}
QMenuBar {
    background-color: #1e2125;
    color: #d8dee9;
    border-bottom: 1px solid #353941;
}
QMenuBar::item:selected {
    background-color: #353b45;
}
QMenu {
    background-color: #25282c;
    border: 1px solid #3c414a;
}
QMenu::item:selected {
    background-color: #3a6ea5;
}
QToolBar {
    background-color: #2b2f35;
    border-bottom: 1px solid #3b4048;
    spacing: 4px;
    padding: 3px 6px;
}
QToolButton {
    background-color: #333840;
    color: #dce2ec;
    border: 1px solid #434954;
    border-radius: 3px;
    padding: 4px 8px;
}
QToolButton:hover {
    background-color: #404752;
    border-color: #5a6474;
}
QToolButton:checked {
    background-color: #2f659c;
    border-color: #58a6ff;
    color: #ffffff;
}
QPushButton {
    background-color: #353a42;
    color: #e2e8f0;
    border: 1px solid #474e59;
    border-radius: 3px;
    padding: 4px 10px;
}
QPushButton:hover {
    background-color: #434a54;
}
QPushButton:pressed {
    background-color: #2d5a88;
}
QPushButton#primaryBtn {
    background-color: #2f6ca8;
    border-color: #4a90d9;
    font-weight: bold;
}
QPushButton#primaryBtn:hover {
    background-color: #3a7ec2;
}
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QListWidget, QPlainTextEdit {
    background-color: #1c1f23;
    color: #e2e8f0;
    border: 1px solid #3b414b;
    border-radius: 3px;
    padding: 2px 5px;
}
QListWidget::item:selected {
    background-color: #2f659c;
    color: #ffffff;
}
QGroupBox {
    border: 1px solid #383e47;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    color: #9fb0c7;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 8px;
    padding: 0 4px;
}
QTabWidget::pane {
    border: 1px solid #383e47;
    background-color: #25282c;
}
QTabBar::tab {
    background-color: #1e2125;
    color: #9aa3b2;
    padding: 5px 12px;
    border: 1px solid #353941;
    border-bottom: none;
}
QTabBar::tab:selected {
    background-color: #2e333a;
    color: #ffffff;
    border-top: 2px solid #4cd964;
}
QSplitter::handle {
    background-color: #1a1c20;
}
QStatusBar {
    background-color: #1c1f23;
    color: #8f9aa8;
    border-top: 1px solid #333840;
}
"""


def _render_curve_thumbnail(curve: EasingCurve, width: int = 44, height: int = 24) -> QIcon:
    """Render a small crisp waveform preview icon for preset lists."""
    pm = QPixmap(width, height)
    pm.fill(QColor("#181b1f"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pad_x = 4.0
    pad_y = 4.0
    pw = width - 2.0 * pad_x
    ph = height - 2.0 * pad_y

    t0 = curve.start_time
    t1 = curve.end_time
    dt = max(t1 - t0, 1e-4)
    samples = [curve.evaluate(t0 + dt * (i / 28.0)) for i in range(29)]
    min_v = min(0.0, min(samples))
    max_v = max(1.0, max(samples))
    dv = max(max_v - min_v, 1e-4)

    # Subtle 0..1 baseline
    p.setPen(QPen(QColor("#2c323b"), 1.0))
    y0 = pad_y + (1.0 - (0.0 - min_v) / dv) * ph
    y1 = pad_y + (1.0 - (1.0 - min_v) / dv) * ph
    p.drawLine(QPointF(pad_x, y0), QPointF(width - pad_x, y0))
    p.drawLine(QPointF(pad_x, y1), QPointF(width - pad_x, y1))

    path = QPainterPath()
    for i, val in enumerate(samples):
        x = pad_x + (i / 28.0) * pw
        y = pad_y + (1.0 - (val - min_v) / dv) * ph
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)

    p.setPen(QPen(QColor("#4cd964"), 1.5))
    p.drawPath(path)

    p.setPen(QPen(QColor("#39404b"), 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(QRectF(0.5, 0.5, width - 1.0, height - 1.0))
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    """Main window for EasingCreate."""

    BASE_TITLE = "EasingCreate — イージングカーブ作成・C++ (.hpp) 出力ツール"
    MAX_UNDO = 80

    def __init__(self) -> None:
        super().__init__()
        self.resize(1380, 820)
        self.setAcceptDrops(True)

        self.project: CurveProject = CurveProject([create_preset("EaseInOut (Auto)")])
        self.active_curve_idx: int = 0
        self.current_project_path: Optional[Path] = None
        self.linked_hpp_path: Optional[Path] = None
        self.recent_files: List[str] = []
        self._copied_keyframes: List[Keyframe] = []
        self.favorite_presets: List[EasingCurve] = load_favorite_presets()
        self._current_theme: str = "dark"
        self._current_font_size: int = 9
        self._dirty: bool = False

        self._undo_stack: List[Dict[str, Any]] = []
        self._redo_stack: List[Dict[str, Any]] = []
        self._syncing_inspector: bool = False
        self._syncing_accel_widgets: bool = False
        self._accel_slider_dragging: bool = False

        self._tangent_actions: Dict[TangentType, QAction] = {}

        self._build_menu()
        self._build_toolbar()
        self._build_central_ui()
        install_drag_scrubbing_recursive(self)

        # Global Space / Left / Right shortcuts (ignored when typing in text/spin boxes)
        self._space_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._space_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._space_shortcut.activated.connect(self._on_space_play_toggle)

        self._left_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Left), self)
        self._left_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._left_shortcut.activated.connect(lambda: self._on_step_frame_shortcut(-1))

        self._right_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Right), self)
        self._right_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._right_shortcut.activated.connect(lambda: self._on_step_frame_shortcut(1))

        self._restore_user_settings()
        self._refresh_curve_list()
        self._select_curve(0, frame=True)
        self._set_dirty(False)
        self.statusBar().showMessage(
            "右クリック: メニュー  |  Space: 再生/停止  |  ←/→: 1Fコマ送り  |  中/Alt+左ドラッグ: 移動  |  ホイール/Alt+右ドラッグ: 拡大縮小  |  F: 全体表示  |  F1: ヘルプ"
        )

    @property
    def active_curve(self) -> EasingCurve:
        if not self.project.curves:
            self.project.curves.append(EasingCurve("EaseCustom"))
        self.active_curve_idx = max(0, min(self.active_curve_idx, len(self.project.curves) - 1))
        return self.project.curves[self.active_curve_idx]

    # ------------------------------------------------------------------
    # Menu & Toolbar
    # ------------------------------------------------------------------
    def _build_menu(self) -> None:
        mb = self.menuBar()

        # File
        file_menu = mb.addMenu("ファイル(&F)")
        act_new = QAction("新規プロジェクト(&N)", self)
        act_new.setShortcut(QKeySequence.StandardKey.New)
        act_new.triggered.connect(self._on_new_project)
        file_menu.addAction(act_new)

        act_open = QAction("JSONを開く(&O)...", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self._on_open_json)
        file_menu.addAction(act_open)

        act_save = QAction("JSONを保存(&S)...", self)
        act_save.setShortcut(QKeySequence.StandardKey.Save)
        act_save.triggered.connect(self._on_save_json)
        file_menu.addAction(act_save)

        file_menu.addSeparator()

        act_import_hpp = QAction(".hpp から読み込み(&I)...", self)
        act_import_hpp.triggered.connect(self._on_import_hpp)
        file_menu.addAction(act_import_hpp)

        act_import_lua = QAction(".lua から読み込み...", self)
        act_import_lua.triggered.connect(self._on_import_lua)
        file_menu.addAction(act_import_lua)

        act_import_css = QAction("CSS cubic-bezier(...) を取り込み...", self)
        act_import_css.triggered.connect(self._on_import_css)
        file_menu.addAction(act_import_css)

        self.menu_recent = file_menu.addMenu("最近開いたファイル")

        file_menu.addSeparator()

        act_export_hpp = QAction("C++ (.hpp) を出力(&E)...", self)
        act_export_hpp.setShortcut(QKeySequence("Ctrl+E"))
        act_export_hpp.triggered.connect(self._on_export_hpp)
        file_menu.addAction(act_export_hpp)

        act_export_lua = QAction("Lua (.lua) を出力...", self)
        act_export_lua.triggered.connect(self._on_export_lua)
        file_menu.addAction(act_export_lua)

        act_export_csv = QAction("CSV 数値テーブルを出力...", self)
        act_export_csv.triggered.connect(self._on_export_csv)
        file_menu.addAction(act_export_csv)

        act_export_png = QAction("カーブ画像を保存 (.png)...", self)
        act_export_png.triggered.connect(self._on_export_png)
        file_menu.addAction(act_export_png)

        act_export_unity = QAction("Unity AnimationCurve (.cs) を出力...", self)
        act_export_unity.triggered.connect(self._on_export_unity_cs)
        file_menu.addAction(act_export_unity)

        act_export_ue = QAction("Unreal Engine UCurveFloat (.json) を出力...", self)
        act_export_ue.triggered.connect(self._on_export_unreal_json)
        file_menu.addAction(act_export_ue)

        file_menu.addSeparator()
        act_quit = QAction("終了(&X)", self)
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        # Edit
        edit_menu = mb.addMenu("編集(&E)")
        self.act_undo = QAction("元に戻す(&U)", self)
        self.act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.act_undo.triggered.connect(self._on_undo)
        edit_menu.addAction(self.act_undo)

        self.act_redo = QAction("やり直し(&R)", self)
        self.act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self.act_redo.triggered.connect(self._on_redo)
        edit_menu.addAction(self.act_redo)

        edit_menu.addSeparator()
        act_copy_keys = QAction("選択キーをコピー(&C)", self)
        act_copy_keys.setShortcut(QKeySequence.StandardKey.Copy)
        act_copy_keys.triggered.connect(self._on_copy_keys)
        edit_menu.addAction(act_copy_keys)

        act_paste_keys = QAction("キーを貼り付け(&V)", self)
        act_paste_keys.setShortcut(QKeySequence.StandardKey.Paste)
        act_paste_keys.triggered.connect(self._on_paste_keys)
        edit_menu.addAction(act_paste_keys)

        act_repeat = QAction("カーブを繰り返し複製...", self)
        act_repeat.triggered.connect(self._on_repeat_curve)
        edit_menu.addAction(act_repeat)

        edit_menu.addSeparator()
        act_sel_all = QAction("すべてのキーを選択(&A)", self)
        act_sel_all.setShortcut(QKeySequence.StandardKey.SelectAll)
        act_sel_all.triggered.connect(self._on_select_all_keys)
        edit_menu.addAction(act_sel_all)

        act_del = QAction("選択キーを削除(&D)", self)
        act_del.triggered.connect(self._on_delete_selected_keys)
        edit_menu.addAction(act_del)

        edit_menu.addSeparator()
        act_rev_h = QAction("左右反転（EaseIn ⇔ EaseOut）", self)
        act_rev_h.triggered.connect(self._on_reverse_horizontal)
        edit_menu.addAction(act_rev_h)

        act_inv_v = QAction("上下反転（値を反転）", self)
        act_inv_v.triggered.connect(self._on_invert_vertical)
        edit_menu.addAction(act_inv_v)

        act_norm_v = QAction("値域を 0.0〜1.0 に正規化", self)
        act_norm_v.triggered.connect(self._on_normalize_values)
        edit_menu.addAction(act_norm_v)

        act_simplify = QAction("カーブ自動簡略化（キー削減）...", self)
        act_simplify.triggered.connect(self._on_simplify_curve_dialog)
        edit_menu.addAction(act_simplify)

        act_dist = QAction("選択キーを均等配置", self)
        act_dist.triggered.connect(self._on_distribute_keys)
        edit_menu.addAction(act_dist)

        act_smooth = QAction("選択キーをスムージング（平滑化）", self)
        act_smooth.triggered.connect(self._on_smooth_keys)
        edit_menu.addAction(act_smooth)

        edit_menu.addSeparator()
        act_ghost_save = QAction("ゴースト比較: 現在カーブを保存", self)
        act_ghost_save.triggered.connect(self._on_save_ghost)
        edit_menu.addAction(act_ghost_save)

        act_ghost_restore = QAction("ゴースト比較: 保存カーブに戻す", self)
        act_ghost_restore.triggered.connect(self._on_restore_ghost)
        edit_menu.addAction(act_ghost_restore)

        act_ghost_clear = QAction("ゴースト比較: 消去", self)
        act_ghost_clear.triggered.connect(self._on_clear_ghost)
        edit_menu.addAction(act_ghost_clear)

        # View
        view_menu = mb.addMenu("表示(&V)")
        act_frame = QAction("全体を表示(&F)", self)
        act_frame.setShortcut(QKeySequence("F"))
        act_frame.triggered.connect(lambda: self.graph.frame_all(False))
        view_menu.addAction(act_frame)

        view_menu.addSeparator()
        act_2d_motion = QAction("2D 軌道プレビュー（X × Y）...", self)
        act_2d_motion.triggered.connect(self._on_open_2d_motion)
        view_menu.addAction(act_2d_motion)

        act_cmp_all = QAction("全カーブ一斉比較再生...", self)
        act_cmp_all.triggered.connect(self._on_open_compare_all)
        view_menu.addAction(act_cmp_all)

        view_menu.addSeparator()
        self.act_accel_curve = QAction("加速度（2階微分）グラフを表示", self)
        self.act_accel_curve.setCheckable(True)
        self.act_accel_curve.toggled.connect(self._on_toggle_acceleration)
        view_menu.addAction(self.act_accel_curve)

        self.act_overshoot = QAction("オーバーシュート領域（0〜1外）を強調表示", self)
        self.act_overshoot.setCheckable(True)
        self.act_overshoot.setChecked(True)
        self.act_overshoot.toggled.connect(self._on_toggle_overshoot)
        view_menu.addAction(self.act_overshoot)

        view_menu.addSeparator()
        theme_menu = view_menu.addMenu("テーマ")
        for key, label in THEME_NAMES.items():
            a = theme_menu.addAction(label)
            a.triggered.connect(lambda _c=False, k=key: self._apply_theme(k, self._current_font_size))

        font_menu = view_menu.addMenu("文字サイズ")
        for sz in (8, 9, 10, 11, 12):
            a = font_menu.addAction(f"{sz} pt" + ("（標準）" if sz == 9 else ""))
            a.triggered.connect(lambda _c=False, s=sz: self._apply_theme(self._current_theme, s))

        # Help
        help_menu = mb.addMenu("ヘルプ(&H)")
        act_help = QAction("操作ガイド・ショートカット(&H)", self)
        act_help.setShortcut(QKeySequence("F1"))
        act_help.triggered.connect(self._on_show_help_dialog)
        help_menu.addAction(act_help)

    def _build_toolbar(self) -> None:
        tb = QToolBar("グラフエディタツール", self)
        tb.setMovable(False)
        self.addToolBar(tb)

        # Undo / Redo
        tb.addAction(self.act_undo)
        tb.addAction(self.act_redo)
        tb.addSeparator()

        # Maya Tangent Types (checkable to reflect current selection)
        tb.addWidget(QLabel(" 接線: "))
        for label, ttype, tip in [
            ("自動", TangentType.AUTO, "自動接線 (Auto): オーバーシュートを抑えて滑らかに補間"),
            ("スプライン", TangentType.SPLINE, "スプライン接線 (Spline): 滑らかな連続カーブ"),
            ("リニア", TangentType.LINEAR, "リニア接線 (Linear): 隣接キーと直線で結ぶ"),
            ("フラット", TangentType.FLAT, "フラット接線 (Flat): 水平の接線にする"),
            ("ステップ", TangentType.STEPPED, "ステップ補間 (Stepped): 次のキーまで値を維持"),
            ("自由", TangentType.FREE, "自由編集 (Free): ハンドルを手動調整"),
        ]:
            act = QAction(label, self)
            act.setCheckable(True)
            act.setToolTip(tip)
            act.triggered.connect(lambda _checked=False, tt=ttype: self._apply_tangent_type(tt))
            self._tangent_actions[ttype] = act
            tb.addAction(act)

        tb.addSeparator()

        # Break / Unify / Weighted (checkable to reflect current selection)
        self.act_break = QAction("分割", self)
        self.act_break.setCheckable(True)
        self.act_break.setToolTip("接線を分割 (Break): 左右のハンドルを独立して編集")
        self.act_break.triggered.connect(lambda: self._set_broken(True))
        tb.addAction(self.act_break)

        self.act_unify = QAction("統合", self)
        self.act_unify.setCheckable(True)
        self.act_unify.setToolTip("接線を統合 (Unify): 左右のハンドル角度を連動させる")
        self.act_unify.triggered.connect(lambda: self._set_broken(False))
        tb.addAction(self.act_unify)

        self.act_weighted = QAction("ウェイト有", self)
        self.act_weighted.setCheckable(True)
        self.act_weighted.setToolTip("ウェイト付き接線 (Weighted): ハンドルの長さを自由に伸縮")
        self.act_weighted.triggered.connect(lambda: self._set_weighted(True))
        tb.addAction(self.act_weighted)

        self.act_non_weighted = QAction("ウェイト無", self)
        self.act_non_weighted.setCheckable(True)
        self.act_non_weighted.setToolTip("非ウェイト接線 (Non-Weighted): 角度のみ編集")
        self.act_non_weighted.triggered.connect(lambda: self._set_weighted(False))
        tb.addAction(self.act_non_weighted)

        tb.addSeparator()

        # Key Add / Delete
        act_add_key = QAction("+ キー追加", self)
        act_add_key.setToolTip("再生位置（または中央）にキーフレームを追加")
        act_add_key.triggered.connect(self._on_add_key_button)
        tb.addAction(act_add_key)

        act_del_key = QAction("- キー削除", self)
        act_del_key.setToolTip("選択中のキーフレームを削除")
        act_del_key.triggered.connect(self._on_delete_selected_keys)
        tb.addAction(act_del_key)

        tb.addSeparator()

        # Toggles & Tools
        self.act_snap = QAction("スナップ", self)
        self.act_snap.setCheckable(True)
        self.act_snap.setToolTip("グリッドスナップ切替")
        self.act_snap.toggled.connect(self._on_toggle_snap)
        tb.addAction(self.act_snap)

        self.combo_snap_step = QComboBox()
        self.combo_snap_step.addItem("0.01", 0.01)
        self.combo_snap_step.addItem("0.05", 0.05)
        self.combo_snap_step.addItem("0.10", 0.10)
        self.combo_snap_step.addItem("1F", -1.0)
        self.combo_snap_step.setCurrentIndex(1)
        self.combo_snap_step.setFixedWidth(56)
        self.combo_snap_step.setToolTip("スナップ刻み幅")
        self.combo_snap_step.currentIndexChanged.connect(self._on_snap_step_changed)
        tb.addWidget(self.combo_snap_step)

        self.act_lock_endpoints = QAction("端点ロック", self)
        self.act_lock_endpoints.setCheckable(True)
        self.act_lock_endpoints.setToolTip("始点・終点キーの移動と削除をロック（ハンドルは編集可）")
        self.act_lock_endpoints.toggled.connect(self._on_toggle_lock_endpoints)
        tb.addAction(self.act_lock_endpoints)

        self.act_frame_ruler = QAction("F表示", self)
        self.act_frame_ruler.setCheckable(True)
        self.act_frame_ruler.setToolTip("上部時間ルーラーをフレーム表示 (0F〜) に切替")
        self.act_frame_ruler.toggled.connect(self._on_toggle_frame_ruler)
        tb.addAction(self.act_frame_ruler)

        act_ghost = QAction("ゴースト", self)
        act_ghost.setToolTip("現在のカーブを比較用ゴーストとして背面に固定表示")
        act_ghost.triggered.connect(self._on_save_ghost)
        tb.addAction(act_ghost)

        self.act_overlay = QAction("他カーブ", self)
        self.act_overlay.setCheckable(True)
        self.act_overlay.setToolTip("プロジェクト内の他カーブを色違いで重ね表示")
        self.act_overlay.toggled.connect(self._on_toggle_overlay)
        tb.addAction(self.act_overlay)

        self.act_all_handles = QAction("全ハンドル", self)
        self.act_all_handles.setCheckable(True)
        self.act_all_handles.setToolTip("すべてのキーフレームの接線ハンドルを常時表示")
        self.act_all_handles.toggled.connect(self._on_toggle_all_handles)
        tb.addAction(self.act_all_handles)

        self.act_velocity = QAction("速度", self)
        self.act_velocity.setCheckable(True)
        self.act_velocity.setToolTip("微分（変化速度）カーブを重ねて表示")
        self.act_velocity.toggled.connect(self._on_toggle_velocity)
        tb.addAction(self.act_velocity)

        act_frame = QAction("全体(F)", self)
        act_frame.triggered.connect(lambda: self.graph.frame_all(False))
        tb.addAction(act_frame)

    # ------------------------------------------------------------------
    # Central Layout
    # ------------------------------------------------------------------
    def _build_central_ui(self) -> None:
        self.root_v_splitter = QSplitter(Qt.Orientation.Vertical, self)
        self.setCentralWidget(self.root_v_splitter)

        self.main_h_splitter = QSplitter(Qt.Orientation.Horizontal, self.root_v_splitter)
        self.root_v_splitter.addWidget(self.main_h_splitter)

        # Left Panel: Curves & Presets
        left_panel = self._build_left_panel()
        self.main_h_splitter.addWidget(left_panel)

        # Center Panel: Vertical splitter (GraphEditor + optional Medium Preview)
        self.center_v_splitter = QSplitter(Qt.Orientation.Vertical, self.main_h_splitter)
        self.graph = GraphEditorWidget(self)
        self.graph.aboutToModify.connect(self._push_undo)
        self.graph.curveChanged.connect(self._on_curve_changed)
        self.graph.selectionChanged.connect(self._on_selection_changed)
        self.graph.contextMenuRequested.connect(self._on_graph_context_menu)
        self.center_v_splitter.addWidget(self.graph)
        self.main_h_splitter.addWidget(self.center_v_splitter)

        # Right Panel: Inspector + Accel + C++ Export (+ optional Small Preview)
        right_panel = self._build_right_panel()
        self.main_h_splitter.addWidget(right_panel)

        self.main_h_splitter.setStretchFactor(0, 0)
        self.main_h_splitter.setStretchFactor(1, 1)
        self.main_h_splitter.setStretchFactor(2, 0)
        self.main_h_splitter.setSizes([225, 760, 395])

        # Synchronize graph playhead & preview
        self.preview.playheadChanged.connect(self.graph.set_playhead)
        self.graph.playheadScrubbed.connect(self.preview.set_playhead_from_graph)
        self.preview.sizePresetChanged.connect(self._relocate_preview)

        # Place preview in initial Small slot
        self._relocate_preview("小")

    def _build_left_panel(self) -> QWidget:
        panel = QWidget(self)
        panel.setMinimumWidth(200)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 6, 4, 6)
        layout.setSpacing(8)

        # Curves Group
        grp_curves = QGroupBox("カーブ一覧", panel)
        vc = QVBoxLayout(grp_curves)
        vc.setSpacing(5)

        self.list_curves = QListWidget()
        self.list_curves.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list_curves.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list_curves.model().rowsMoved.connect(self._on_curves_reordered)
        self.list_curves.currentRowChanged.connect(self._on_curve_row_changed)
        self.list_curves.itemDoubleClicked.connect(self._on_rename_curve)
        vc.addWidget(self.list_curves)

        btn_row = QHBoxLayout()
        btn_add = QPushButton("+ 追加")
        btn_add.clicked.connect(self._on_add_curve)
        btn_dup = QPushButton("複製")
        btn_dup.clicked.connect(self._on_duplicate_curve)
        btn_ren = QPushButton("名称変更")
        btn_ren.clicked.connect(self._on_rename_curve)
        btn_rem = QPushButton("-")
        btn_rem.setFixedWidth(28)
        btn_rem.setToolTip("カーブを削除")
        btn_rem.clicked.connect(self._on_remove_curve)
        btn_row.addWidget(btn_add)
        btn_row.addWidget(btn_dup)
        btn_row.addWidget(btn_ren)
        btn_row.addWidget(btn_rem)
        vc.addLayout(btn_row)
        layout.addWidget(grp_curves, stretch=2)

        # Presets Group
        grp_presets = QGroupBox("プリセット", panel)
        vp = QVBoxLayout(grp_presets)
        vp.setSpacing(5)

        self.edit_preset_filter = QLineEdit()
        self.edit_preset_filter.setPlaceholderText("プリセット検索...")
        self.edit_preset_filter.setClearButtonEnabled(True)
        self.edit_preset_filter.textChanged.connect(self._refresh_preset_list)
        vp.addWidget(self.edit_preset_filter)

        self.list_presets = QListWidget()
        self.list_presets.setIconSize(QSize(44, 24))
        self.list_presets.itemDoubleClicked.connect(self._on_apply_preset)
        vp.addWidget(self.list_presets)
        self._refresh_preset_list()

        p_btns = QHBoxLayout()
        btn_apply = QPushButton("適用")
        btn_apply.setToolTip("現在のカーブを選択プリセットで置き換える")
        btn_apply.clicked.connect(self._on_apply_preset)
        btn_new_preset = QPushButton("新規")
        btn_new_preset.setToolTip("選択プリセットを新しいカーブとして追加")
        btn_new_preset.clicked.connect(self._on_add_preset_as_new)
        btn_fav_add = QPushButton("★登録")
        btn_fav_add.setToolTip("現在のカーブをお気に入りプリセットとして保存")
        btn_fav_add.clicked.connect(self._on_save_favorite_preset)
        btn_fav_del = QPushButton("★削除")
        btn_fav_del.setToolTip("選択中のお気に入りプリセットを削除")
        btn_fav_del.clicked.connect(self._on_delete_favorite_preset)
        p_btns.addWidget(btn_apply)
        p_btns.addWidget(btn_new_preset)
        p_btns.addWidget(btn_fav_add)
        p_btns.addWidget(btn_fav_del)
        vp.addLayout(p_btns)
        layout.addWidget(grp_presets, stretch=3)

        return panel

    def _build_right_panel(self) -> QWidget:
        panel = QWidget(self)
        panel.setMinimumWidth(340)
        self.right_layout = QVBoxLayout(panel)
        self.right_layout.setContentsMargins(4, 6, 6, 6)
        self.right_layout.setSpacing(8)

        # Preview GroupBox (relocated dynamically between Right / Center-Bottom / Full-Bottom)
        self.grp_prev = QGroupBox("リアルタイムプレビュー", panel)
        vp = QVBoxLayout(self.grp_prev)
        vp.setContentsMargins(4, 6, 4, 4)
        self.preview = PreviewWidget(self)
        vp.addWidget(self.preview)
        self.right_layout.addWidget(self.grp_prev)

        # Tabs: Keyframe Inspector / Accel / Spring / Expr&Blend / C++ (.hpp) Export
        tabs = QTabWidget(panel)
        tabs.addTab(self._build_inspector_tab(), "キー")
        tabs.addTab(self._build_accel_tab(), "加減速")
        tabs.addTab(self._build_spring_tab(), "バネ")
        tabs.addTab(self._build_tools_tab(), "数式・合成")
        tabs.addTab(self._build_export_tab(), "出力")
        self.right_layout.addWidget(tabs, stretch=1)

        return panel

    def _relocate_preview(self, size_key: str) -> None:
        """Relocate preview panel so Medium & Large expand horizontally as well as vertically."""
        # Detach from current parent layout/splitter safely
        self.grp_prev.setParent(None)

        if size_key == "小":
            # Compact: top of right panel
            self.right_layout.insertWidget(0, self.grp_prev)
            self.grp_prev.show()
        elif size_key == "中":
            # Wide: below the graph editor (matches graph width)
            self.center_v_splitter.addWidget(self.grp_prev)
            self.grp_prev.show()
            total_h = max(480, self.center_v_splitter.height())
            prev_h = 260
            self.center_v_splitter.setSizes([max(220, total_h - prev_h), prev_h])
        else:
            # Extra-wide (Large): full window width at the bottom
            self.root_v_splitter.addWidget(self.grp_prev)
            self.grp_prev.show()
            total_h = max(600, self.root_v_splitter.height())
            prev_h = 330
            self.root_v_splitter.setSizes([max(260, total_h - prev_h), prev_h])

    def _build_inspector_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        self.lbl_sel_info = QLabel("キーフレーム未選択")
        self.lbl_sel_info.setStyleSheet("color: #9aa3b2;")
        layout.addWidget(self.lbl_sel_info)

        form = QFormLayout()
        form.setSpacing(6)

        def _make_spin(lo: float, hi: float, step: float = 0.01) -> QDoubleSpinBox:
            sb = QDoubleSpinBox()
            sb.setRange(lo, hi)
            sb.setDecimals(4)
            sb.setSingleStep(step)
            sb.valueChanged.connect(self._on_inspector_edited)
            return sb

        self.spin_time = _make_spin(-100.0, 100.0, 0.02)
        self.spin_val = _make_spin(-100.0, 100.0, 0.02)
        self.spin_in_x = _make_spin(-100.0, 0.0, 0.02)
        self.spin_in_y = _make_spin(-100.0, 100.0, 0.02)
        self.spin_out_x = _make_spin(0.0, 100.0, 0.02)
        self.spin_out_y = _make_spin(-100.0, 100.0, 0.02)

        tangent_labels = {
            TangentType.AUTO: "自動 (Auto)",
            TangentType.SPLINE: "スプライン (Spline)",
            TangentType.LINEAR: "リニア (Linear)",
            TangentType.FLAT: "フラット (Flat)",
            TangentType.STEPPED: "ステップ (Stepped)",
            TangentType.FREE: "自由 (Free)",
        }
        self.combo_tangent = QComboBox()
        for tt in TangentType:
            self.combo_tangent.addItem(tangent_labels[tt], tt)
        self.combo_tangent.currentIndexChanged.connect(self._on_inspector_tangent_changed)

        self.chk_broken = QCheckBox("接線を分割（左右ハンドルを独立編集）")
        self.chk_broken.toggled.connect(self._on_inspector_flags_changed)

        self.chk_weighted = QCheckBox("ウェイト付き接線（ハンドル長さを自由編集）")
        self.chk_weighted.toggled.connect(self._on_inspector_flags_changed)

        form.addRow("時間 (X):", self.spin_time)
        form.addRow("値 (Y):", self.spin_val)
        form.addRow("接線タイプ:", self.combo_tangent)
        form.addRow("入力ハンドル X:", self.spin_in_x)
        form.addRow("入力ハンドル Y:", self.spin_in_y)
        form.addRow("出力ハンドル X:", self.spin_out_x)
        form.addRow("出力ハンドル Y:", self.spin_out_y)
        layout.addLayout(form)
        layout.addWidget(self.chk_broken)
        layout.addWidget(self.chk_weighted)

        # Multi-key batch offset & align group (Maya Channel Box += style)
        self.grp_batch_keys = QGroupBox("複数キー一括操作（2個以上選択時）", w)
        bf = QFormLayout(self.grp_batch_keys)
        bf.setSpacing(5)

        off_row = QHBoxLayout()
        self.spin_batch_dt = QDoubleSpinBox()
        self.spin_batch_dt.setRange(-100.0, 100.0)
        self.spin_batch_dt.setDecimals(3)
        self.spin_batch_dt.setSingleStep(0.05)
        self.spin_batch_dt.setPrefix("ΔT ")
        self.spin_batch_dv = QDoubleSpinBox()
        self.spin_batch_dv.setRange(-100.0, 100.0)
        self.spin_batch_dv.setDecimals(3)
        self.spin_batch_dv.setSingleStep(0.05)
        self.spin_batch_dv.setPrefix("ΔV ")
        btn_off = QPushButton("適用")
        btn_off.setFixedWidth(48)
        btn_off.clicked.connect(self._on_batch_offset_keys)
        off_row.addWidget(self.spin_batch_dt)
        off_row.addWidget(self.spin_batch_dv)
        off_row.addWidget(btn_off)
        bf.addRow("相対オフセット:", off_row)

        align_row = QHBoxLayout()
        self.spin_batch_align_v = QDoubleSpinBox()
        self.spin_batch_align_v.setRange(-100.0, 100.0)
        self.spin_batch_align_v.setDecimals(3)
        self.spin_batch_align_v.setSingleStep(0.05)
        self.spin_batch_align_v.setValue(0.5)
        btn_align = QPushButton("値を揃える")
        btn_align.clicked.connect(self._on_batch_align_value)
        align_row.addWidget(self.spin_batch_align_v)
        align_row.addWidget(btn_align)
        bf.addRow("一括整列:", align_row)

        self.grp_batch_keys.setEnabled(False)
        layout.addWidget(self.grp_batch_keys)
        layout.addStretch()

        self._set_inspector_enabled(False)
        return w

    def _build_spring_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        desc = QLabel("剛性・減衰・質量から物理バネ減衰カーブを解析計算してベジェ化します。")
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #9aa3b2;")
        layout.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(6)

        self.spin_sp_stiff = QDoubleSpinBox()
        self.spin_sp_stiff.setRange(10.0, 2000.0)
        self.spin_sp_stiff.setValue(180.0)
        self.spin_sp_stiff.setSingleStep(10.0)
        self.spin_sp_stiff.valueChanged.connect(self._on_spring_param_changed)
        form.addRow("剛性 (Stiffness):", self.spin_sp_stiff)

        self.spin_sp_damp = QDoubleSpinBox()
        self.spin_sp_damp.setRange(1.0, 200.0)
        self.spin_sp_damp.setValue(12.0)
        self.spin_sp_damp.setSingleStep(1.0)
        self.spin_sp_damp.valueChanged.connect(self._on_spring_param_changed)
        form.addRow("減衰 (Damping):", self.spin_sp_damp)

        self.spin_sp_mass = QDoubleSpinBox()
        self.spin_sp_mass.setRange(0.1, 20.0)
        self.spin_sp_mass.setValue(1.0)
        self.spin_sp_mass.setSingleStep(0.1)
        self.spin_sp_mass.valueChanged.connect(self._on_spring_param_changed)
        form.addRow("質量 (Mass):", self.spin_sp_mass)

        self.spin_sp_vel = QDoubleSpinBox()
        self.spin_sp_vel.setRange(-20.0, 20.0)
        self.spin_sp_vel.setValue(0.0)
        self.spin_sp_vel.setSingleStep(0.5)
        self.spin_sp_vel.valueChanged.connect(self._on_spring_param_changed)
        form.addRow("初速 (Velocity):", self.spin_sp_vel)

        self.spin_sp_dur = QDoubleSpinBox()
        self.spin_sp_dur.setRange(0.2, 5.0)
        self.spin_sp_dur.setValue(1.2)
        self.spin_sp_dur.setSingleStep(0.1)
        self.spin_sp_dur.setSuffix(" 秒")
        self.spin_sp_dur.valueChanged.connect(self._on_spring_param_changed)
        form.addRow("シミュレーション長:", self.spin_sp_dur)

        self.spin_sp_keys = QSpinBox()
        self.spin_sp_keys.setRange(3, 20)
        self.spin_sp_keys.setValue(10)
        self.spin_sp_keys.valueChanged.connect(self._on_spring_param_changed)
        form.addRow("最大キー数:", self.spin_sp_keys)

        layout.addLayout(form)

        self.lbl_spring_info = QLabel("")
        self.lbl_spring_info.setStyleSheet("color: #7cf58b;")
        layout.addWidget(self.lbl_spring_info)

        self.chk_spring_auto = QCheckBox("常に現在のカーブに適用（リアルタイム反映）")
        self.chk_spring_auto.setChecked(False)
        self.chk_spring_auto.toggled.connect(self._on_spring_auto_toggled)
        layout.addWidget(self.chk_spring_auto)

        btn_row = QHBoxLayout()
        btn_sp_apply = QPushButton("現在のカーブに適用")
        btn_sp_apply.setObjectName("primaryBtn")
        btn_sp_apply.clicked.connect(self._on_apply_spring)
        btn_sp_new = QPushButton("新規カーブとして追加")
        btn_sp_new.clicked.connect(self._on_add_spring_as_new)
        btn_row.addWidget(btn_sp_apply)
        btn_row.addWidget(btn_sp_new)
        layout.addLayout(btn_row)
        layout.addStretch()

        self._refresh_spring_info()
        return w

    def _build_tools_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # 1. Expression Generator
        grp_expr = QGroupBox("数式からカーブ生成 (t ∈ [0, 1])", w)
        ve = QVBoxLayout(grp_expr)
        ve.setSpacing(5)
        self.edit_expr = QLineEdit("1 - pow(1 - t, 3)")
        self.edit_expr.setPlaceholderText("例: sin(t * pi * 0.5) / 1 - exp(-6*t)*cos(12*t)")
        ve.addWidget(self.edit_expr)

        ex_preset = QHBoxLayout()
        for label, expr in [
            ("SinOut", "sin(t * pi * 0.5)"),
            ("Expo減衰", "1 - exp(-6 * t) * cos(12 * t)"),
            ("S字", "smoothstep(0, 1, t)"),
        ]:
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, ex=expr: self.edit_expr.setText(ex))
            ex_preset.addWidget(b)
        ve.addLayout(ex_preset)

        ex_btns = QHBoxLayout()
        b_ex_apply = QPushButton("現在カーブへ適用")
        b_ex_apply.setObjectName("primaryBtn")
        b_ex_apply.clicked.connect(self._on_apply_expression)
        b_ex_new = QPushButton("新規追加")
        b_ex_new.clicked.connect(self._on_add_expression_as_new)
        ex_btns.addWidget(b_ex_apply)
        ex_btns.addWidget(b_ex_new)
        ve.addLayout(ex_btns)
        layout.addWidget(grp_expr)

        # 2. Curve Blend / Combine
        grp_blend = QGroupBox("2カーブ合成（ブレンド / 乗算 / 加算）", w)
        fb = QFormLayout(grp_blend)
        fb.setSpacing(5)
        self.combo_blend_a = QComboBox()
        self.combo_blend_b = QComboBox()
        fb.addRow("カーブ A:", self.combo_blend_a)
        fb.addRow("カーブ B:", self.combo_blend_b)

        self.combo_blend_mode = QComboBox()
        self.combo_blend_mode.addItem("ブレンド (Mix)", "mix")
        self.combo_blend_mode.addItem("乗算 (A × B)", "multiply")
        self.combo_blend_mode.addItem("加算 (A + w·B)", "add")
        self.combo_blend_mode.addItem("最大 (Max)", "max")
        self.combo_blend_mode.addItem("最小 (Min)", "min")
        fb.addRow("合成方式:", self.combo_blend_mode)

        self.spin_blend_weight = QDoubleSpinBox()
        self.spin_blend_weight.setRange(0.0, 2.0)
        self.spin_blend_weight.setSingleStep(0.05)
        self.spin_blend_weight.setValue(0.5)
        fb.addRow("比率 (Weight):", self.spin_blend_weight)

        btn_blend = QPushButton("合成カーブを新規作成")
        btn_blend.clicked.connect(self._on_create_blended_curve)
        fb.addRow(btn_blend)
        layout.addWidget(grp_blend)

        # 3. Auto Simplification (Key Reduction)
        grp_simp = QGroupBox("カーブ自動簡略化（キー削減・ベジェ最適化）", w)
        fs = QFormLayout(grp_simp)
        fs.setSpacing(5)
        self.spin_simp_tol = QDoubleSpinBox()
        self.spin_simp_tol.setRange(0.0005, 0.1)
        self.spin_simp_tol.setDecimals(4)
        self.spin_simp_tol.setSingleStep(0.001)
        self.spin_simp_tol.setValue(0.005)
        fs.addRow("許容誤差:", self.spin_simp_tol)

        self.spin_simp_max = QSpinBox()
        self.spin_simp_max.setRange(2, 32)
        self.spin_simp_max.setValue(8)
        fs.addRow("最大キー数:", self.spin_simp_max)

        btn_simp = QPushButton("現在のカーブを簡略化")
        btn_simp.clicked.connect(self._on_simplify_curve_now)
        fs.addRow(btn_simp)
        layout.addWidget(grp_simp)

        layout.addStretch()
        return w

    def _build_accel_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        desc = QLabel("指定フレームごとに速度を％で増減させ、全体フレーム数からカーブを自動計算します。")
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #9aa3b2;")
        layout.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(6)

        self.spin_accel_total_frames = QSpinBox()
        self.spin_accel_total_frames.setRange(2, 10000)
        self.spin_accel_total_frames.setValue(60)
        self.spin_accel_total_frames.setSuffix(" F")
        self.spin_accel_total_frames.setFixedWidth(82)
        self.slider_accel_total = QSlider(Qt.Orientation.Horizontal)
        self.slider_accel_total.setRange(2, 300)
        self.slider_accel_total.setValue(60)
        self.spin_accel_total_frames.valueChanged.connect(self._on_accel_spin_changed)
        self.slider_accel_total.valueChanged.connect(self._on_accel_slider_changed)
        self.slider_accel_total.sliderPressed.connect(self._on_accel_slider_pressed)
        self.slider_accel_total.sliderReleased.connect(self._on_accel_slider_released)
        row_total = QHBoxLayout()
        row_total.setContentsMargins(0, 0, 0, 0)
        row_total.addWidget(self.slider_accel_total, stretch=1)
        row_total.addWidget(self.spin_accel_total_frames)
        form.addRow("全体フレーム数:", row_total)

        self.spin_accel_interval = QSpinBox()
        self.spin_accel_interval.setRange(1, 10000)
        self.spin_accel_interval.setValue(5)
        self.spin_accel_interval.setSingleStep(1)
        self.spin_accel_interval.setSuffix(" Fごと")
        self.spin_accel_interval.setFixedWidth(82)
        self.slider_accel_interval = QSlider(Qt.Orientation.Horizontal)
        self.slider_accel_interval.setRange(0, 100)
        self.slider_accel_interval.setValue(self._interval_to_slider(5))
        self.slider_accel_interval.setToolTip("低フレーム帯 (1F〜15F) を細かく調整しやすい非線形スライダー")
        self.spin_accel_interval.valueChanged.connect(self._on_accel_spin_changed)
        self.slider_accel_interval.valueChanged.connect(self._on_accel_slider_changed)
        self.slider_accel_interval.sliderPressed.connect(self._on_accel_slider_pressed)
        self.slider_accel_interval.sliderReleased.connect(self._on_accel_slider_released)
        row_int = QHBoxLayout()
        row_int.setContentsMargins(0, 0, 0, 0)
        row_int.addWidget(self.slider_accel_interval, stretch=1)
        row_int.addWidget(self.spin_accel_interval)
        form.addRow("加減速タイミング:", row_int)

        self.spin_accel_percent = QDoubleSpinBox()
        self.spin_accel_percent.setRange(-95.0, 500.0)
        self.spin_accel_percent.setDecimals(1)
        self.spin_accel_percent.setSingleStep(1.0)
        self.spin_accel_percent.setValue(10.0)
        self.spin_accel_percent.setSuffix(" %")
        self.spin_accel_percent.setFixedWidth(82)
        self.spin_accel_percent.setToolTip("正の値(+)で加速、負の値(-)で減速（基準 10%）")
        self.slider_accel_percent = QSlider(Qt.Orientation.Horizontal)
        self.slider_accel_percent.setRange(-100, 100)
        self.slider_accel_percent.setValue(self._percent_to_slider(10.0))
        self.slider_accel_percent.setToolTip("±10% 付近を細かく調整しやすい非線形スライダー")
        self.spin_accel_percent.valueChanged.connect(self._on_accel_spin_changed)
        self.slider_accel_percent.valueChanged.connect(self._on_accel_slider_changed)
        self.slider_accel_percent.sliderPressed.connect(self._on_accel_slider_pressed)
        self.slider_accel_percent.sliderReleased.connect(self._on_accel_slider_released)
        row_pct = QHBoxLayout()
        row_pct.setContentsMargins(0, 0, 0, 0)
        row_pct.addWidget(self.slider_accel_percent, stretch=1)
        row_pct.addWidget(self.spin_accel_percent)
        form.addRow("加減速量 (+加速/-減速):", row_pct)

        self.combo_accel_phase = QComboBox()
        self.combo_accel_phase.addItem("単一区間（開始F〜終了F）", AccelPhaseMode.SINGLE)
        self.combo_accel_phase.addItem("S字加減速（前半→後半）", AccelPhaseMode.S_CURVE)
        self.combo_accel_phase.currentIndexChanged.connect(self._on_accel_phase_changed)
        form.addRow("フェーズ構成:", self.combo_accel_phase)

        range_row = QHBoxLayout()
        range_row.setContentsMargins(0, 0, 0, 0)
        self.spin_accel_start_f = QSpinBox()
        self.spin_accel_start_f.setRange(0, 10000)
        self.spin_accel_start_f.setValue(0)
        self.spin_accel_start_f.setSuffix(" F")
        self.spin_accel_start_f.valueChanged.connect(self._on_accel_param_changed)
        self.spin_accel_end_f = QSpinBox()
        self.spin_accel_end_f.setRange(1, 10000)
        self.spin_accel_end_f.setValue(60)
        self.spin_accel_end_f.setSuffix(" F")
        self.spin_accel_end_f.valueChanged.connect(self._on_accel_param_changed)
        range_row.addWidget(self.spin_accel_start_f)
        range_row.addWidget(QLabel("〜"))
        range_row.addWidget(self.spin_accel_end_f)
        form.addRow("適用区間:", range_row)

        scurve_row = QHBoxLayout()
        scurve_row.setContentsMargins(0, 0, 0, 0)
        self.spin_accel_switch_f = QSpinBox()
        self.spin_accel_switch_f.setRange(1, 10000)
        self.spin_accel_switch_f.setValue(30)
        self.spin_accel_switch_f.setSuffix(" F")
        self.spin_accel_switch_f.valueChanged.connect(self._on_accel_param_changed)
        self.spin_accel_percent2 = QDoubleSpinBox()
        self.spin_accel_percent2.setRange(-95.0, 500.0)
        self.spin_accel_percent2.setDecimals(1)
        self.spin_accel_percent2.setSingleStep(1.0)
        self.spin_accel_percent2.setValue(-10.0)
        self.spin_accel_percent2.setSuffix(" %")
        self.spin_accel_percent2.valueChanged.connect(self._on_accel_param_changed)
        scurve_row.addWidget(QLabel("切替:"))
        scurve_row.addWidget(self.spin_accel_switch_f)
        scurve_row.addWidget(QLabel("後半:"))
        scurve_row.addWidget(self.spin_accel_percent2)
        self._scurve_widgets = (self.spin_accel_switch_f, self.spin_accel_percent2)
        for sw in self._scurve_widgets:
            sw.setEnabled(False)
        form.addRow("S字設定:", scurve_row)

        self.combo_accel_mode = QComboBox()
        self.combo_accel_mode.addItem("乗算（毎回倍率で変化）", AccelMode.MULTIPLY)
        self.combo_accel_mode.addItem("加算（毎回一定量で変化）", AccelMode.ADD)
        self.combo_accel_mode.currentIndexChanged.connect(self._on_accel_param_changed)
        form.addRow("計算方式:", self.combo_accel_mode)

        self.combo_accel_tangent = QComboBox()
        self.combo_accel_tangent.addItem("リニア（区間内等速）", TangentType.LINEAR)
        self.combo_accel_tangent.addItem("自動（滑らか）", TangentType.AUTO)
        self.combo_accel_tangent.addItem("スプライン（連続曲線）", TangentType.SPLINE)
        self.combo_accel_tangent.addItem("ステップ（段階変化）", TangentType.STEPPED)
        self.combo_accel_tangent.currentIndexChanged.connect(self._on_accel_param_changed)
        form.addRow("補間タイプ:", self.combo_accel_tangent)

        layout.addLayout(form)

        self.chk_accel_norm_time = QCheckBox("時間軸を 0.0〜1.0 に正規化する")
        self.chk_accel_norm_time.setChecked(True)
        self.chk_accel_norm_time.toggled.connect(self._on_accel_param_changed)
        layout.addWidget(self.chk_accel_norm_time)

        self.chk_accel_auto_apply = QCheckBox("常に現在のカーブに適用（リアルタイム反映）")
        self.chk_accel_auto_apply.setChecked(False)
        self.chk_accel_auto_apply.toggled.connect(self._on_accel_auto_apply_toggled)
        layout.addWidget(self.chk_accel_auto_apply)

        lbl_tbl = QLabel("計算結果プレビュー（区間ごとの速度倍率と到達値）:")
        lbl_tbl.setStyleSheet("color: #9aa3b2; margin-top: 2px;")
        layout.addWidget(lbl_tbl)

        self.txt_accel_summary = QPlainTextEdit()
        self.txt_accel_summary.setReadOnly(True)
        self.txt_accel_summary.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.txt_accel_summary.setFont(QFont("Consolas", 8))
        layout.addWidget(self.txt_accel_summary, stretch=1)

        btn_row = QHBoxLayout()
        btn_apply = QPushButton("現在のカーブに適用")
        btn_apply.setObjectName("primaryBtn")
        btn_apply.clicked.connect(self._on_apply_accel)
        btn_new = QPushButton("新規カーブとして追加")
        btn_new.clicked.connect(self._on_add_accel_as_new)
        btn_row.addWidget(btn_apply)
        btn_row.addWidget(btn_new)
        layout.addLayout(btn_row)

        self._refresh_accel_summary()
        return w

    def _build_export_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        form = QFormLayout()
        form.setSpacing(5)

        self.combo_export_lang = QComboBox()
        self.combo_export_lang.addItem("C++ (.hpp)", "cpp")
        self.combo_export_lang.addItem("Lua (.lua)", "lua")
        self.combo_export_lang.currentIndexChanged.connect(self._on_export_lang_changed)
        form.addRow("出力言語:", self.combo_export_lang)

        self.edit_namespace = QLineEdit("Easing")
        self.edit_namespace.textChanged.connect(self._refresh_cpp_preview)
        form.addRow("名前空間 / モジュール:", self.edit_namespace)

        self.combo_scope = QComboBox()
        self.combo_scope.addItem("プロジェクト内の全カーブ", "all")
        self.combo_scope.addItem("選択中のカーブのみ", "active")
        self.combo_scope.currentIndexChanged.connect(self._refresh_cpp_preview)
        form.addRow("出力対象:", self.combo_scope)

        self.combo_mode = QComboBox()
        self.combo_mode.addItem("ベジェ厳密評価 + LUT配列", ExportMode.BOTH)
        self.combo_mode.addItem("ベジェ厳密評価のみ", ExportMode.EXACT)
        self.combo_mode.addItem("LUT配列のみ（高速参照）", ExportMode.LUT)
        self.combo_mode.currentIndexChanged.connect(self._refresh_cpp_preview)
        form.addRow("出力形式:", self.combo_mode)

        self.combo_scalar = QComboBox()
        self.combo_scalar.addItem("float (単精度・ゲーム向け)", "float")
        self.combo_scalar.addItem("double (倍精度)", "double")
        self.combo_scalar.currentIndexChanged.connect(self._refresh_cpp_preview)
        form.addRow("数値型:", self.combo_scalar)

        self.spin_lut_samples = QSpinBox()
        self.spin_lut_samples.setRange(4, 1024)
        self.spin_lut_samples.setValue(64)
        self.spin_lut_samples.setSingleStep(16)
        self.spin_lut_samples.valueChanged.connect(self._refresh_cpp_preview)
        form.addRow("LUT分割数:", self.spin_lut_samples)

        layout.addLayout(form)

        self.chk_enum_dispatch = QCheckBox("enum class CurveId + Evaluate(id, t) を出力")
        self.chk_enum_dispatch.setChecked(True)
        self.chk_enum_dispatch.toggled.connect(self._refresh_cpp_preview)
        layout.addWidget(self.chk_enum_dispatch)

        self.chk_cpp20_constexpr = QCheckBox("C++20 constexpr 評価対応で出力")
        self.chk_cpp20_constexpr.setChecked(False)
        self.chk_cpp20_constexpr.toggled.connect(self._refresh_cpp_preview)
        layout.addWidget(self.chk_cpp20_constexpr)

        self.chk_embed_meta = QCheckBox("再編集用JSONメタデータを埋め込む (.hpp / .lua)")
        self.chk_embed_meta.setChecked(True)
        self.chk_embed_meta.toggled.connect(self._refresh_cpp_preview)
        layout.addWidget(self.chk_embed_meta)

        # Linked auto-export .hpp / .lua row
        link_row = QHBoxLayout()
        self.chk_link_hpp = QCheckBox("自動リンク出力:")
        self.chk_link_hpp.setToolTip("指定先の .hpp / .lua を編集・保存時に自動で上書き更新します")
        self.lbl_link_hpp = QLabel("(未設定)")
        self.lbl_link_hpp.setStyleSheet("color: #8f9aa8;")
        btn_set_link = QPushButton("出力先...")
        btn_set_link.setFixedWidth(64)
        btn_set_link.clicked.connect(self._on_choose_linked_hpp)
        link_row.addWidget(self.chk_link_hpp)
        link_row.addWidget(self.lbl_link_hpp, stretch=1)
        link_row.addWidget(btn_set_link)
        layout.addLayout(link_row)

        self.txt_cpp_preview = QPlainTextEdit()
        self.txt_cpp_preview.setReadOnly(True)
        self.txt_cpp_preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.txt_cpp_preview.setFont(QFont("Consolas", 8))
        self._cpp_highlighter = CppSyntaxHighlighter(self.txt_cpp_preview.document())
        layout.addWidget(self.txt_cpp_preview, stretch=1)

        btn_row = QHBoxLayout()
        btn_copy = QPushButton("コピー")
        btn_copy.clicked.connect(self._on_copy_hpp)
        self.btn_export_code = QPushButton(".hpp 出力...")
        self.btn_export_code.setObjectName("primaryBtn")
        self.btn_export_code.clicked.connect(self._on_export_active_lang)
        btn_css = QPushButton("CSS")
        btn_css.setToolTip("CSS cubic-bezier(...) / linear(...) をクリップボードにコピー")
        btn_css.clicked.connect(self._on_copy_css)
        btn_csv = QPushButton("CSV...")
        btn_csv.setToolTip("現在のカーブを CSV 数値テーブルで出力")
        btn_csv.clicked.connect(self._on_export_csv)
        btn_png = QPushButton("PNG...")
        btn_png.setToolTip("グラフ画像を PNG として保存")
        btn_png.clicked.connect(self._on_export_png)
        btn_row.addWidget(btn_copy)
        btn_row.addWidget(self.btn_export_code)
        btn_row.addWidget(btn_css)
        btn_row.addWidget(btn_csv)
        btn_row.addWidget(btn_png)
        layout.addLayout(btn_row)

        return w

    # ------------------------------------------------------------------
    # Undo / Redo
    # ------------------------------------------------------------------
    def _snapshot(self) -> Dict[str, Any]:
        return {
            "active_idx": self.active_curve_idx,
            "project": self.project.to_dict(),
        }

    def _restore_snapshot(self, snap: Dict[str, Any]) -> None:
        self.project = CurveProject.from_dict(snap["project"])
        idx = int(snap.get("active_idx", 0))
        self._refresh_curve_list()
        self._select_curve(idx, frame=False)

    def _push_undo(self) -> None:
        self._undo_stack.append(self._snapshot())
        if len(self._undo_stack) > self.MAX_UNDO:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self._set_dirty(True)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        name = self.current_project_path.name if self.current_project_path else "無題"
        mark = " *" if self._dirty else ""
        self.setWindowTitle(f"{self.BASE_TITLE} — [{name}{mark}]")

    def _confirm_discard_unsaved(self) -> bool:
        """Return True if it is safe to discard/replace current project."""
        if not self._dirty:
            return True
        ret = QMessageBox.question(
            self,
            "未保存の変更",
            "現在のプロジェクトに未保存の変更があります。保存しますか？",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if ret == QMessageBox.StandardButton.Save:
            return self._on_save_json()
        if ret == QMessageBox.StandardButton.Discard:
            return True
        return False

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._confirm_discard_unsaved():
            self._save_user_settings()
            event.accept()
        else:
            event.ignore()

    def _save_user_settings(self) -> None:
        save_user_settings(
            {
                "width": self.width(),
                "height": self.height(),
                "preview_size": self.preview.combo_size.currentText(),
                "preview_fps": self.preview.combo_fps.currentData(),
                "namespace": self.edit_namespace.text(),
                "lut_samples": self.spin_lut_samples.value(),
                "scalar_type": self.combo_scalar.currentData(),
                "emit_enum": self.chk_enum_dispatch.isChecked(),
                "snap_step_idx": self.combo_snap_step.currentIndex(),
                "frame_ruler": self.act_frame_ruler.isChecked(),
                "recent_files": self.recent_files[:10],
                "theme": self._current_theme,
                "font_size": self._current_font_size,
                "cpp20_constexpr": self.chk_cpp20_constexpr.isChecked(),
                "export_lang": self.combo_export_lang.currentData(),
            }
        )

    def _restore_user_settings(self) -> None:
        s = load_user_settings()
        if not s:
            self._refresh_recent_menu()
            return
        if isinstance(s.get("recent_files"), list):
            self.recent_files = [str(p) for p in s["recent_files"] if isinstance(p, str)][:10]
        self._refresh_recent_menu()
        if isinstance(s.get("theme"), str) and s["theme"] in THEME_NAMES:
            self._current_theme = s["theme"]
        if isinstance(s.get("font_size"), int) and 8 <= s["font_size"] <= 14:
            self._current_font_size = s["font_size"]
        self._apply_theme(self._current_theme, self._current_font_size)
        if isinstance(s.get("cpp20_constexpr"), bool):
            self.chk_cpp20_constexpr.setChecked(s["cpp20_constexpr"])
        if s.get("export_lang") in ("cpp", "lua"):
            l_idx = self.combo_export_lang.findData(s["export_lang"])
            if l_idx >= 0:
                self.combo_export_lang.setCurrentIndex(l_idx)
        w = s.get("width")
        h = s.get("height")
        if isinstance(w, int) and isinstance(h, int) and w >= 700 and h >= 500:
            self.resize(w, h)
        if isinstance(s.get("namespace"), str) and s["namespace"].strip():
            self.edit_namespace.setText(s["namespace"])
        if isinstance(s.get("lut_samples"), int):
            self.spin_lut_samples.setValue(max(4, min(1024, s["lut_samples"])))
        if s.get("scalar_type") in ("float", "double"):
            idx = self.combo_scalar.findData(s["scalar_type"])
            if idx >= 0:
                self.combo_scalar.setCurrentIndex(idx)
        if isinstance(s.get("emit_enum"), bool):
            self.chk_enum_dispatch.setChecked(s["emit_enum"])
        if isinstance(s.get("snap_step_idx"), int) and 0 <= s["snap_step_idx"] < self.combo_snap_step.count():
            self.combo_snap_step.setCurrentIndex(s["snap_step_idx"])
        if isinstance(s.get("frame_ruler"), bool):
            self.act_frame_ruler.setChecked(s["frame_ruler"])
        if isinstance(s.get("preview_fps"), int):
            f_idx = self.preview.combo_fps.findData(s["preview_fps"])
            if f_idx >= 0:
                self.preview.combo_fps.setCurrentIndex(f_idx)
        if isinstance(s.get("preview_size"), str):
            self.preview.set_preview_size(s["preview_size"])

    def _on_step_frame_shortcut(self, delta: int) -> None:
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit, QAbstractSpinBox)):
            return
        self.preview.step_frame(delta)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in (".json", ".hpp", ".h", ".lua"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            ext = path.suffix.lower()
            if ext == ".json":
                if self._confirm_discard_unsaved():
                    self._load_json_file(path)
                return
            if ext in (".hpp", ".h"):
                if self._confirm_discard_unsaved():
                    self._load_hpp_file(path)
                return
            if ext == ".lua":
                if self._confirm_discard_unsaved():
                    self._load_lua_file(path)
                return

    def _on_space_play_toggle(self) -> None:
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit, QAbstractSpinBox)):
            return
        self.preview.toggle_play()

    def _on_graph_context_menu(self, global_pos: QPoint, wt: float, wv: float) -> None:
        menu = QMenu(self)

        act_ins_curve = menu.addAction("ここにキーフレームを追加（カーブ上）")
        act_ins_curve.triggered.connect(lambda: self._insert_key_at(wt, None))

        act_ins_exact = menu.addAction("カーソル位置にキーフレームを追加")
        act_ins_exact.triggered.connect(lambda: self._insert_key_at(wt, wv))

        act_del = menu.addAction("選択キーを削除")
        act_del.setEnabled(bool(self.graph.selected_indices) and len(self.active_curve.keyframes) > 2)
        act_del.triggered.connect(self._on_delete_selected_keys)

        menu.addSeparator()
        sub_tan = menu.addMenu("接線タイプ")
        for label, ttype in [
            ("自動 (Auto)", TangentType.AUTO),
            ("スプライン (Spline)", TangentType.SPLINE),
            ("リニア (Linear)", TangentType.LINEAR),
            ("フラット (Flat)", TangentType.FLAT),
            ("ステップ (Stepped)", TangentType.STEPPED),
            ("自由 (Free)", TangentType.FREE),
        ]:
            a = sub_tan.addAction(label)
            a.triggered.connect(lambda _c=False, tt=ttype: self._apply_tangent_type(tt))

        menu.addAction("接線を分割 (Break)", lambda: self._set_broken(True))
        menu.addAction("接線を統合 (Unify)", lambda: self._set_broken(False))
        menu.addAction("ウェイト有 (Weighted)", lambda: self._set_weighted(True))
        menu.addAction("ウェイト無 (Non-Weighted)", lambda: self._set_weighted(False))

        menu.addSeparator()
        menu.addAction("左右反転 (EaseIn ⇔ EaseOut)", self._on_reverse_horizontal)
        menu.addAction("上下反転", self._on_invert_vertical)
        menu.addAction("ゴースト比較: 現在カーブを保存", self._on_save_ghost)
        if self.graph.ghost_curve is not None:
            menu.addAction("ゴースト比較: 保存カーブに戻す", self._on_restore_ghost)
            menu.addAction("ゴースト比較: 消去", self._on_clear_ghost)
        menu.addSeparator()
        menu.addAction("すべてのキーを選択", self._on_select_all_keys)
        menu.addAction("全体表示 (F)", lambda: self.graph.frame_all(False))

        menu.exec(global_pos)

    def _insert_key_at(self, t: float, v: Optional[float]) -> None:
        if self.graph.grid_snap:
            step = self.graph.snap_step
            t = round(t / step) * step
            if v is not None:
                v = round(v / step) * step
        self._push_undo()
        idx = self.active_curve.insert_keyframe(t, value=v)
        self.graph.set_selected_indices([idx])
        self._on_curve_changed()
        self.graph.update()

    def _on_show_help_dialog(self) -> None:
        html = """
        <h3>EasingCreate 操作ガイド</h3>
        <b>■ グラフエディタのマウス操作</b>
        <ul>
          <li><b>中ドラッグ / Alt + 左ドラッグ</b>：ビュー移動（パン）</li>
          <li><b>マウスホイール / Alt + 右ドラッグ</b>：拡大縮小（Shift+ホイールで縦のみ、Ctrl+ホイールで横のみ）</li>
          <li><b>ダブルクリック / Shift + 左クリック</b>：キーフレームを追加</li>
          <li><b>右クリック</b>：コンテキストメニュー（キー追加・削除・接線設定）</li>
          <li><b>Shift + キー移動</b>：水平または垂直方向に軸ロック移動</li>
          <li><b>空白ドラッグ</b>：矩形（マーキー）で複数キーを選択</li>
          <li><b>上部ルーラードラッグ</b>：再生ヘッドのスクラブ</li>
          <li><b>数値入力欄を左右ドラッグ</b>：数値をマウスで増減（Shift: 微調整 / Ctrl: 高速 / クリックで直接入力）</li>
        </ul>
        <b>■ ショートカットキー</b>
        <ul>
          <li><b>Space</b>：アニメーション再生 / 一時停止</li>
          <li><b>← / →</b>：1フレームずつコマ送り</li>
          <li><b>複数キー選択時の青い四角グリップ</b>：ドラッグで時間・値を一括スケール</li>
          <li><b>F / A</b>：全体表示（フレーミング）</li>
          <li><b>Delete / Backspace</b>：選択キーを削除</li>
          <li><b>Ctrl + Z / Ctrl + Y</b>：元に戻す / やり直し</li>
          <li><b>Ctrl + E</b>：C++ (.hpp) を出力</li>
          <li><b>ドラッグ＆ドロップ</b>：<code>.json</code> / <code>.hpp</code> をウィンドウに落として読み込み</li>
        </ul>
        <b>■ 接線ハンドルの色・形の意味</b>
        <ul>
          <li><span style="color:#56c8ff;"><b>水色</b></span>：統合（Unify）— 左右のハンドル角度が連動</li>
          <li><span style="color:#e06c9f;"><b>ピンク（左）</b></span> / <span style="color:#ff9f43;"><b>オレンジ（右）</b></span>：分割（Break）— 左右独立</li>
          <li><b>丸ノブ（実線）</b>：ウェイト有 — ハンドル長さを自由に伸縮可能</li>
          <li><b>四角ノブ（破線）</b>：ウェイト無 — 角度のみ変更</li>
        </ul>
        """
        msg = QMessageBox(self)
        msg.setWindowTitle("操作ガイド・ショートカット")
        msg.setTextFormat(Qt.TextFormat.RichText)
        msg.setText(html)
        msg.exec()

    def _on_undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(self._snapshot())
        snap = self._undo_stack.pop()
        self._restore_snapshot(snap)
        self.statusBar().showMessage("元に戻しました", 1500)

    def _on_redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(self._snapshot())
        snap = self._redo_stack.pop()
        self._restore_snapshot(snap)
        self.statusBar().showMessage("やり直しました", 1500)

    # ------------------------------------------------------------------
    # Curve list & selection
    # ------------------------------------------------------------------
    def _refresh_curve_list(self) -> None:
        self.list_curves.blockSignals(True)
        self.list_curves.clear()
        for c in self.project.curves:
            it = QListWidgetItem(c.name)
            it.setData(Qt.ItemDataRole.UserRole, id(c))
            self.list_curves.addItem(it)
        if 0 <= self.active_curve_idx < self.list_curves.count():
            self.list_curves.setCurrentRow(self.active_curve_idx)
        self.list_curves.blockSignals(False)
        self._refresh_overlay_curves()
        self._refresh_blend_combos()

    def _on_curves_reordered(self, *_args) -> None:
        """Sync self.project.curves order after user drags items in list_curves."""
        if self.list_curves.count() != len(self.project.curves):
            return
        by_id = {id(c): c for c in self.project.curves}
        new_order: List[EasingCurve] = []
        for row in range(self.list_curves.count()):
            item = self.list_curves.item(row)
            cid = item.data(Qt.ItemDataRole.UserRole)
            if cid in by_id:
                new_order.append(by_id[cid])
        if len(new_order) == len(self.project.curves):
            self._push_undo()
            self.project.curves = new_order
            self.active_curve_idx = max(0, self.list_curves.currentRow())
            self._refresh_overlay_curves()
            self._refresh_cpp_preview()

    def _refresh_overlay_curves(self) -> None:
        if getattr(self, "graph", None) is None:
            return
        overlays = [
            (c.name, c) for idx, c in enumerate(self.project.curves) if idx != self.active_curve_idx
        ]
        self.graph.set_overlay_curves(overlays)

    def _on_toggle_overlay(self, checked: bool) -> None:
        self.graph.show_overlays = checked
        self._refresh_overlay_curves()
        self.graph.update()

    def _select_curve(self, idx: int, frame: bool = False) -> None:
        if not self.project.curves:
            return
        self.active_curve_idx = max(0, min(idx, len(self.project.curves) - 1))
        self.list_curves.blockSignals(True)
        self.list_curves.setCurrentRow(self.active_curve_idx)
        self.list_curves.blockSignals(False)

        curve = self.active_curve
        self.graph.set_curve(curve, frame=frame)
        self.preview.set_curve(curve)
        self._refresh_overlay_curves()
        self._sync_inspector()
        self._sync_toolbar_state()
        self._refresh_cpp_preview()

    def _on_curve_row_changed(self, row: int) -> None:
        if 0 <= row < len(self.project.curves):
            self._select_curve(row, frame=True)

    def _on_add_curve(self) -> None:
        self._push_undo()
        base = f"EaseCustom{len(self.project.curves) + 1}"
        self.project.curves.append(EasingCurve(base))
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)

    def _on_duplicate_curve(self) -> None:
        self._push_undo()
        clone = self.active_curve.clone()
        clone.name = f"{clone.name}_Copy"
        self.project.curves.append(clone)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)

    def _on_rename_curve(self) -> None:
        cur = self.active_curve
        new_name, ok = QInputDialog.getText(self, "カーブ名の変更", "カーブ名（C++の関数名になります）:", text=cur.name)
        if ok and new_name.strip():
            self._push_undo()
            cur.name = new_name.strip()
            self._refresh_curve_list()
            self._refresh_cpp_preview()

    def _on_remove_curve(self) -> None:
        if len(self.project.curves) <= 1:
            return
        self._push_undo()
        self.project.curves.pop(self.active_curve_idx)
        self.active_curve_idx = max(0, self.active_curve_idx - 1)
        self._refresh_curve_list()
        self._select_curve(self.active_curve_idx, frame=True)

    def _refresh_preset_list(self) -> None:
        q = self.edit_preset_filter.text().strip().lower() if hasattr(self, "edit_preset_filter") else ""
        self.list_presets.clear()
        for idx, fav in enumerate(self.favorite_presets):
            label = f"★ {fav.name}"
            if q and q not in label.lower():
                continue
            item = QListWidgetItem(_render_curve_thumbnail(fav), label)
            item.setData(Qt.ItemDataRole.UserRole, ("fav", idx))
            self.list_presets.addItem(item)
        for name in get_preset_names():
            if q and q not in name.lower():
                continue
            item = QListWidgetItem(_render_curve_thumbnail(create_preset(name)), name)
            item.setData(Qt.ItemDataRole.UserRole, ("builtin", name))
            self.list_presets.addItem(item)

    def _curve_from_preset_item(self, item: QListWidgetItem) -> EasingCurve:
        meta = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(meta, tuple) and len(meta) == 2:
            kind, key = meta
            if kind == "fav" and isinstance(key, int) and 0 <= key < len(self.favorite_presets):
                return self.favorite_presets[key].clone()
            if kind == "builtin" and isinstance(key, str):
                return create_preset(key)
        return create_preset(item.text())

    def _on_apply_preset(self) -> None:
        item = self.list_presets.currentItem()
        if item is None:
            return
        self._push_undo()
        preset_curve = self._curve_from_preset_item(item)
        preset_curve.name = self.active_curve.name
        self.project.curves[self.active_curve_idx] = preset_curve
        self._select_curve(self.active_curve_idx, frame=True)

    def _on_add_preset_as_new(self) -> None:
        item = self.list_presets.currentItem()
        if item is None:
            return
        self._push_undo()
        preset_curve = self._curve_from_preset_item(item)
        self.project.curves.append(preset_curve)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)

    def _on_save_favorite_preset(self) -> None:
        cur = self.active_curve
        name, ok = QInputDialog.getText(self, "お気に入りプリセット登録", "プリセット名:", text=cur.name)
        if not ok or not name.strip():
            return
        fav = cur.clone()
        fav.name = name.strip()
        # Replace existing favorite with same name, or append
        self.favorite_presets = [c for c in self.favorite_presets if c.name != fav.name]
        self.favorite_presets.insert(0, fav)
        save_favorite_presets(self.favorite_presets)
        self._refresh_preset_list()
        self.statusBar().showMessage(f"お気に入りプリセット '★ {fav.name}' を保存しました", 3000)

    def _on_delete_favorite_preset(self) -> None:
        item = self.list_presets.currentItem()
        if item is None:
            return
        meta = item.data(Qt.ItemDataRole.UserRole)
        if not (isinstance(meta, tuple) and meta[0] == "fav"):
            self.statusBar().showMessage("標準プリセットは削除できません（★付きのみ削除可能）", 2500)
            return
        idx = meta[1]
        if 0 <= idx < len(self.favorite_presets):
            removed = self.favorite_presets.pop(idx)
            save_favorite_presets(self.favorite_presets)
            self._refresh_preset_list()
            self.statusBar().showMessage(f"お気に入り '★ {removed.name}' を削除しました", 2500)

    # ------------------------------------------------------------------
    # Acceleration / Deceleration Calculator
    # ------------------------------------------------------------------
    def _on_accel_phase_changed(self) -> None:
        is_scurve = self.combo_accel_phase.currentData() == AccelPhaseMode.S_CURVE
        for sw in self._scurve_widgets:
            sw.setEnabled(is_scurve)
        self._on_accel_param_changed()

    def _build_accel_result(self, name: str):
        mode = self.combo_accel_mode.currentData()
        if not isinstance(mode, AccelMode):
            mode = AccelMode.MULTIPLY
        tt = self.combo_accel_tangent.currentData()
        if not isinstance(tt, TangentType):
            tt = TangentType.LINEAR
        phase = self.combo_accel_phase.currentData()
        if not isinstance(phase, AccelPhaseMode):
            phase = AccelPhaseMode.SINGLE
        total_f = self.spin_accel_total_frames.value()
        return compute_accel_curve(
            total_frames=total_f,
            interval_frames=self.spin_accel_interval.value(),
            accel_percent=self.spin_accel_percent.value(),
            mode=mode,
            tangent_type=tt,
            normalize_time=self.chk_accel_norm_time.isChecked(),
            curve_name=name,
            start_frame=self.spin_accel_start_f.value(),
            end_frame=min(total_f, self.spin_accel_end_f.value()),
            phase_mode=phase,
            switch_frame=self.spin_accel_switch_f.value(),
            second_accel_percent=self.spin_accel_percent2.value() if phase == AccelPhaseMode.S_CURVE else None,
        )

    def _refresh_accel_summary(self) -> None:
        curve, segments = self._build_accel_result("Preview")
        pct = self.spin_accel_percent.value()
        phase = self.combo_accel_phase.currentData()
        if phase == AccelPhaseMode.S_CURVE:
            kind = f"S字 ({pct:+.1f}% -> {self.spin_accel_percent2.value():+.1f}%)"
        else:
            kind = "加速" if pct > 0 else ("減速" if pct < 0 else "等速")
            kind = f"{kind} ({pct:+.1f}%)"
        lines = [
            f"キー数: {len(curve.keyframes)}  |  区間数: {len(segments)}  |  {kind}",
            f"{'区間':<6} {'区分':<8} {'フレーム':<12} {'速度倍率':>9} {'終了値':>8}",
            "-" * 52,
        ]
        for seg in segments:
            fr_str = f"{seg.start_frame}F-{seg.end_frame}F"
            lines.append(
                f"#{seg.index:<5} {seg.phase_label:<7} {fr_str:<12} {seg.speed_multiplier:>8.3f}x {seg.end_value:>8.4f}"
            )
        self.txt_accel_summary.setPlainText("\n".join(lines))

    @staticmethod
    def _slider_to_interval(s: int) -> int:
        # Non-linear low-frame-biased curve: 0..50 maps to 1F..13F, 50..100 maps to 13F..60F
        norm = max(0.0, min(1.0, s / 100.0))
        return max(1, int(round(1.0 + 59.0 * (norm ** 2.3))))

    @staticmethod
    def _interval_to_slider(frames: int) -> int:
        clamped = max(1.0, min(60.0, float(frames)))
        norm = ((clamped - 1.0) / 59.0) ** (1.0 / 2.3)
        return max(0, min(100, int(round(norm * 100.0))))

    @staticmethod
    def _slider_to_percent(s: int) -> float:
        # Non-linear around 0..±10%..±50% for fine control near 10% baseline
        if s >= 0:
            norm = min(1.0, s / 100.0)
            return round(200.0 * (norm ** 2.0), 1)
        norm = min(1.0, abs(s) / 100.0)
        return round(-90.0 * (norm ** 1.8), 1)

    @staticmethod
    def _percent_to_slider(pct: float) -> int:
        if pct >= 0.0:
            norm = (min(200.0, pct) / 200.0) ** (1.0 / 2.0)
            return max(0, min(100, int(round(norm * 100.0))))
        norm = (min(90.0, abs(pct)) / 90.0) ** (1.0 / 1.8)
        return -max(0, min(100, int(round(norm * 100.0))))

    def _on_accel_spin_changed(self) -> None:
        if self._syncing_accel_widgets:
            return
        self._syncing_accel_widgets = True
        try:
            self.slider_accel_total.setValue(min(self.slider_accel_total.maximum(), max(self.slider_accel_total.minimum(), self.spin_accel_total_frames.value())))
            self.slider_accel_interval.setValue(self._interval_to_slider(self.spin_accel_interval.value()))
            self.slider_accel_percent.setValue(self._percent_to_slider(self.spin_accel_percent.value()))
        finally:
            self._syncing_accel_widgets = False
        self._on_accel_param_changed()

    def _on_accel_slider_pressed(self) -> None:
        self._accel_slider_dragging = True
        if getattr(self, "chk_accel_auto_apply", None) is not None and self.chk_accel_auto_apply.isChecked():
            self._push_undo()

    def _on_accel_slider_released(self) -> None:
        self._accel_slider_dragging = False

    def _on_accel_slider_changed(self) -> None:
        if self._syncing_accel_widgets:
            return
        self._syncing_accel_widgets = True
        try:
            sender = self.sender()
            if sender is self.slider_accel_total:
                self.spin_accel_total_frames.setValue(self.slider_accel_total.value())
            elif sender is self.slider_accel_interval:
                self.spin_accel_interval.setValue(self._slider_to_interval(self.slider_accel_interval.value()))
            elif sender is self.slider_accel_percent:
                self.spin_accel_percent.setValue(self._slider_to_percent(self.slider_accel_percent.value()))
            else:
                self.spin_accel_total_frames.setValue(self.slider_accel_total.value())
                self.spin_accel_interval.setValue(self._slider_to_interval(self.slider_accel_interval.value()))
                self.spin_accel_percent.setValue(self._slider_to_percent(self.slider_accel_percent.value()))
        finally:
            self._syncing_accel_widgets = False
        self._on_accel_param_changed()

    def _on_accel_param_changed(self) -> None:
        self._refresh_accel_summary()
        if getattr(self, "graph", None) is not None:
            self.graph.display_total_frames = max(1, self.spin_accel_total_frames.value())
            if getattr(self, "combo_snap_step", None) is not None and self.combo_snap_step.currentData() == -1.0:
                self.graph.snap_step = 1.0 / float(self.graph.display_total_frames)
            if self.graph.display_as_frames:
                self.graph.update()
        if getattr(self, "chk_accel_auto_apply", None) is not None and self.chk_accel_auto_apply.isChecked():
            self._apply_accel_to_active(frame=False, push_undo=not self._accel_slider_dragging)

    def _on_accel_auto_apply_toggled(self, checked: bool) -> None:
        if checked:
            self._apply_accel_to_active(frame=True, push_undo=True)

    def _apply_accel_to_active(self, frame: bool = True, push_undo: bool = True) -> None:
        if push_undo:
            self._push_undo()
        curve, _ = self._build_accel_result(self.active_curve.name)
        self.project.curves[self.active_curve_idx] = curve
        self._select_curve(self.active_curve_idx, frame=frame)
        self.statusBar().showMessage("加減速計算カーブを現在のカーブに適用しました", 2000)

    def _on_apply_accel(self) -> None:
        self._apply_accel_to_active(frame=True, push_undo=True)

    def _on_add_accel_as_new(self) -> None:
        self._push_undo()
        pct = int(round(self.spin_accel_percent.value()))
        tag = f"Accel{pct}" if pct >= 0 else f"Decel{abs(pct)}"
        name = f"Ease_{tag}_{self.spin_accel_interval.value()}F_{self.spin_accel_total_frames.value()}F"
        curve, _ = self._build_accel_result(name)
        self.project.curves.append(curve)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)
        self.statusBar().showMessage(f"加減速計算カーブ '{name}' を追加しました", 3000)

    # ------------------------------------------------------------------
    # Tangent & Key Toolbar Actions
    # ------------------------------------------------------------------
    def _target_key_indices(self) -> List[int]:
        if self.graph.selected_indices:
            return sorted(self.graph.selected_indices)
        return list(range(len(self.active_curve.keyframes)))

    def _apply_tangent_type(self, ttype: TangentType) -> None:
        indices = self._target_key_indices()
        if not indices:
            return
        self._push_undo()
        for i in indices:
            if 0 <= i < len(self.active_curve.keyframes):
                self.active_curve.keyframes[i].tangent_type = ttype
                if ttype != TangentType.FREE:
                    self.active_curve.keyframes[i].broken = False
        self.active_curve.recompute_tangents()
        self._on_curve_changed()
        self.graph.update()

    def _set_broken(self, broken: bool) -> None:
        indices = self._target_key_indices()
        if not indices:
            return
        self._push_undo()
        for i in indices:
            if 0 <= i < len(self.active_curve.keyframes):
                if broken:
                    self.active_curve.keyframes[i].broken = True
                    self.active_curve.keyframes[i].tangent_type = TangentType.FREE
                else:
                    self.active_curve.unify_tangent(i)
        self._on_curve_changed()
        self.graph.update()

    def _set_weighted(self, weighted: bool) -> None:
        indices = self._target_key_indices()
        if not indices:
            return
        self._push_undo()
        for i in indices:
            if 0 <= i < len(self.active_curve.keyframes):
                self.active_curve.keyframes[i].weighted = weighted
        if not weighted:
            self.active_curve.recompute_tangents()
        self._on_curve_changed()
        self.graph.update()

    def _on_add_key_button(self) -> None:
        c = self.active_curve
        t = self.graph.playhead_t
        if t <= c.start_time + 1e-3 or t >= c.end_time - 1e-3:
            t = 0.5 * (c.start_time + c.end_time)
        self._push_undo()
        idx = c.insert_keyframe(t, value=None)
        self.graph.set_selected_indices([idx])
        self._on_curve_changed()

    def _on_select_all_keys(self) -> None:
        self.graph.set_selected_indices(list(range(len(self.active_curve.keyframes))))

    def _on_delete_selected_keys(self) -> None:
        if not self.graph.selected_indices or len(self.active_curve.keyframes) <= 2:
            return
        self._push_undo()
        self.active_curve.delete_keyframes(sorted(self.graph.selected_indices))
        self.graph.set_selected_indices([])
        self._on_curve_changed()

    def _on_toggle_snap(self, checked: bool) -> None:
        self.graph.grid_snap = checked
        self.graph.update()

    def _on_snap_step_changed(self) -> None:
        val = self.combo_snap_step.currentData()
        if isinstance(val, (int, float)):
            if val < 0:
                total_f = max(1, self.spin_accel_total_frames.value())
                self.graph.snap_step = 1.0 / float(total_f)
            else:
                self.graph.snap_step = float(val)
            self.graph.update()

    def _on_toggle_lock_endpoints(self, checked: bool) -> None:
        self.graph.lock_endpoints = checked
        self.graph.update()

    def _on_toggle_frame_ruler(self, checked: bool) -> None:
        self.graph.display_as_frames = checked
        self.graph.display_total_frames = max(1, self.spin_accel_total_frames.value())
        self.graph.update()

    def _on_reverse_horizontal(self) -> None:
        self._push_undo()
        self.active_curve.reverse_horizontal()
        self._on_curve_changed()
        self.graph.update()
        self.statusBar().showMessage("カーブを左右反転しました", 2000)

    def _on_invert_vertical(self) -> None:
        self._push_undo()
        self.active_curve.invert_vertical()
        self._on_curve_changed()
        self.graph.update()
        self.statusBar().showMessage("カーブを上下反転しました", 2000)

    def _on_normalize_values(self) -> None:
        self._push_undo()
        self.active_curve.normalize_values()
        self._on_curve_changed()
        self.graph.frame_all(False)
        self.statusBar().showMessage("値域を 0.0〜1.0 に正規化しました", 2000)

    def _on_save_ghost(self) -> None:
        self.graph.set_ghost_curve(self.active_curve)
        self.preview.set_ghost_curve(self.active_curve)
        self.statusBar().showMessage("現在のカーブを比較用ゴーストとして保存しました", 2500)

    def _on_restore_ghost(self) -> None:
        if self.graph.ghost_curve is None:
            return
        self._push_undo()
        restored = self.graph.ghost_curve.clone()
        restored.name = self.active_curve.name
        self.project.curves[self.active_curve_idx] = restored
        self._select_curve(self.active_curve_idx, frame=False)
        self.statusBar().showMessage("ゴーストカーブの状態に戻しました", 2500)

    def _on_clear_ghost(self) -> None:
        self.graph.set_ghost_curve(None)
        self.preview.set_ghost_curve(None)
        self.statusBar().showMessage("ゴーストカーブを消去しました", 2000)

    def _on_toggle_all_handles(self, checked: bool) -> None:
        self.graph.show_all_handles = checked
        self.graph.update()

    def _on_toggle_velocity(self, checked: bool) -> None:
        self.graph.show_velocity = checked
        self.graph.update()

    # ------------------------------------------------------------------
    # Inspector Synchronization
    # ------------------------------------------------------------------
    def _set_inspector_enabled(self, enabled: bool) -> None:
        for w in (
            self.spin_time,
            self.spin_val,
            self.spin_in_x,
            self.spin_in_y,
            self.spin_out_x,
            self.spin_out_y,
            self.combo_tangent,
            self.chk_broken,
            self.chk_weighted,
        ):
            w.setEnabled(enabled)

    def _sync_inspector(self) -> None:
        sel = sorted(self.graph.selected_indices)
        self._syncing_inspector = True
        try:
            self.grp_batch_keys.setEnabled(len(sel) >= 2)
            if len(sel) != 1 or not (0 <= sel[0] < len(self.active_curve.keyframes)):
                self._set_inspector_enabled(False)
                if not sel:
                    self.lbl_sel_info.setText("キーフレーム未選択（クリックして選択）")
                else:
                    self.lbl_sel_info.setText(f"{len(sel)} 個のキーフレームを選択中（ツールバーで一括変更可能）")
                return

            idx = sel[0]
            k = self.active_curve.keyframes[idx]
            self._set_inspector_enabled(True)
            self.lbl_sel_info.setText(f"キーフレーム #{idx}  （全 {len(self.active_curve.keyframes)} 個）")
            self.spin_time.setValue(k.time)
            self.spin_val.setValue(k.value)
            self.spin_in_x.setValue(k.in_x)
            self.spin_in_y.setValue(k.in_y)
            self.spin_out_x.setValue(k.out_x)
            self.spin_out_y.setValue(k.out_y)
            t_idx = self.combo_tangent.findData(k.tangent_type)
            if t_idx >= 0:
                self.combo_tangent.setCurrentIndex(t_idx)
            self.chk_broken.setChecked(k.broken)
            self.chk_weighted.setChecked(k.weighted)
        finally:
            self._syncing_inspector = False

    def _on_inspector_edited(self) -> None:
        if self._syncing_inspector:
            return
        sel = sorted(self.graph.selected_indices)
        if len(sel) != 1:
            return
        idx = sel[0]
        if not (0 <= idx < len(self.active_curve.keyframes)):
            return

        self._push_undo()
        k = self.active_curve.keyframes[idx]
        old_in = (k.in_x, k.in_y)
        old_out = (k.out_x, k.out_y)

        k.time = self.spin_time.value()
        k.value = self.spin_val.value()
        new_in = (self.spin_in_x.value(), self.spin_in_y.value())
        new_out = (self.spin_out_x.value(), self.spin_out_y.value())

        if new_in != old_in or new_out != old_out:
            k.in_x, k.in_y = new_in
            k.out_x, k.out_y = new_out
            k.tangent_type = TangentType.FREE

        self.active_curve.sort_keyframes()
        self.active_curve.recompute_tangents()
        new_idx = self.active_curve.keyframes.index(k)
        self.graph.selected_indices = {new_idx}
        self._on_curve_changed()
        self.graph.update()

    def _on_inspector_tangent_changed(self) -> None:
        if self._syncing_inspector:
            return
        tt = self.combo_tangent.currentData()
        if isinstance(tt, TangentType):
            self._apply_tangent_type(tt)

    def _on_inspector_flags_changed(self) -> None:
        if self._syncing_inspector:
            return
        sel = sorted(self.graph.selected_indices)
        if len(sel) != 1:
            return
        idx = sel[0]
        if not (0 <= idx < len(self.active_curve.keyframes)):
            return
        self._push_undo()
        k = self.active_curve.keyframes[idx]
        k.weighted = self.chk_weighted.isChecked()
        if self.chk_broken.isChecked():
            k.broken = True
        else:
            self.active_curve.unify_tangent(idx)
        self._on_curve_changed()
        self.graph.update()

    def _sync_toolbar_state(self) -> None:
        """Reflect the tangent type / broken / weighted state of selected keyframes on toolbar buttons."""
        sel = [i for i in self.graph.selected_indices if 0 <= i < len(self.active_curve.keyframes)]
        kfs = [self.active_curve.keyframes[i] for i in sel]

        types = {k.tangent_type for k in kfs}
        brokens = {k.broken for k in kfs}
        weighteds = {k.weighted for k in kfs}

        for tt, act in self._tangent_actions.items():
            act.blockSignals(True)
            act.setChecked(len(types) == 1 and tt in types)
            act.blockSignals(False)

        for act, state in (
            (self.act_break, len(brokens) == 1 and True in brokens),
            (self.act_unify, len(brokens) == 1 and False in brokens),
            (self.act_weighted, len(weighteds) == 1 and True in weighteds),
            (self.act_non_weighted, len(weighteds) == 1 and False in weighteds),
        ):
            act.blockSignals(True)
            act.setChecked(state)
            act.blockSignals(False)

    def _on_curve_changed(self) -> None:
        self.preview.refresh_at(self.graph.playhead_t)
        self._sync_inspector()
        self._sync_toolbar_state()
        self._refresh_cpp_preview()
        self._maybe_auto_export_linked_hpp()

    # ------------------------------------------------------------------
    # Spring Generator, Copy/Paste/Repeat, Batch Ops, Dialogs, CSS & Linked HPP
    # ------------------------------------------------------------------
    def _build_spring_result(self, name: str):
        return compute_spring_curve(
            stiffness=self.spin_sp_stiff.value(),
            damping=self.spin_sp_damp.value(),
            mass=self.spin_sp_mass.value(),
            initial_velocity=self.spin_sp_vel.value(),
            duration=self.spin_sp_dur.value(),
            max_keys=self.spin_sp_keys.value(),
            curve_name=name,
        )

    def _refresh_spring_info(self) -> None:
        curve, zeta = self._build_spring_result("Preview")
        regime = "振動あり（不足減衰）" if zeta < 0.99 else ("臨界減衰" if zeta <= 1.01 else "振動なし（過減衰）")
        self.lbl_spring_info.setText(f"減衰比 ζ = {zeta:.2f}（{regime}） / 生成キー数: {len(curve.keyframes)}")

    def _on_spring_param_changed(self) -> None:
        self._refresh_spring_info()
        if getattr(self, "chk_spring_auto", None) is not None and self.chk_spring_auto.isChecked():
            self._apply_spring_to_active(frame=False)

    def _on_spring_auto_toggled(self, checked: bool) -> None:
        if checked:
            self._apply_spring_to_active(frame=True)

    def _apply_spring_to_active(self, frame: bool = True) -> None:
        self._push_undo()
        curve, _ = self._build_spring_result(self.active_curve.name)
        self.project.curves[self.active_curve_idx] = curve
        self._select_curve(self.active_curve_idx, frame=frame)
        self.statusBar().showMessage("物理スプリングカーブを適用しました", 2000)

    def _on_apply_spring(self) -> None:
        self._apply_spring_to_active(frame=True)

    def _on_add_spring_as_new(self) -> None:
        self._push_undo()
        name = f"EaseSpring_{int(self.spin_sp_stiff.value())}_{int(self.spin_sp_damp.value())}"
        curve, _ = self._build_spring_result(name)
        self.project.curves.append(curve)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)

    def _on_copy_keys(self) -> None:
        sel = sorted(i for i in self.graph.selected_indices if 0 <= i < len(self.active_curve.keyframes))
        if not sel:
            return
        self._copied_keyframes = [self.active_curve.keyframes[i].clone() for i in sel]
        self.statusBar().showMessage(f"{len(self._copied_keyframes)} 個のキーフレームをコピーしました", 2000)

    def _on_paste_keys(self) -> None:
        if not self._copied_keyframes:
            return
        self._push_undo()
        base_t = min(k.time for k in self._copied_keyframes)
        target_t = self.graph.playhead_t
        if abs(target_t - base_t) < 1e-3:
            target_t = base_t + 0.05
        pasted: List[Keyframe] = []
        for k in self._copied_keyframes:
            nk = k.clone()
            nk.time = target_t + (k.time - base_t)
            self.active_curve.keyframes.append(nk)
            pasted.append(nk)
        self.active_curve.sort_keyframes()
        self.active_curve.recompute_tangents()
        new_sel = [self.active_curve.keyframes.index(nk) for nk in pasted if nk in self.active_curve.keyframes]
        self.graph.set_selected_indices(new_sel)
        self._on_curve_changed()
        self.statusBar().showMessage(f"{len(pasted)} 個のキーフレームを貼り付けました", 2000)

    def _on_repeat_curve(self) -> None:
        count, ok = QInputDialog.getInt(self, "カーブの繰り返し複製", "繰り返し回数 (2〜20):", 2, 2, 20, 1)
        if not ok:
            return
        ret = QMessageBox.question(
            self,
            "繰り返し方式",
            "往復（ピンポン）で繰り返しますか？\n「いいえ」を選ぶと通常リピートになります。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        pingpong = ret == QMessageBox.StandardButton.Yes
        self._push_undo()
        self.active_curve.repeat_curve(count=count, pingpong=pingpong)
        self._on_curve_changed()
        self.graph.frame_all(False)
        self.statusBar().showMessage(f"カーブを {count} 回{'往復' if pingpong else ''}複製しました", 2500)

    def _on_batch_offset_keys(self) -> None:
        sel = sorted(i for i in self.graph.selected_indices if 0 <= i < len(self.active_curve.keyframes))
        if len(sel) < 2:
            return
        self._push_undo()
        self.active_curve.offset_keyframes(sel, self.spin_batch_dt.value(), self.spin_batch_dv.value())
        self._on_curve_changed()
        self.graph.update()

    def _on_batch_align_value(self) -> None:
        sel = sorted(i for i in self.graph.selected_indices if 0 <= i < len(self.active_curve.keyframes))
        if len(sel) < 2:
            return
        self._push_undo()
        self.active_curve.align_keyframes_value(sel, self.spin_batch_align_v.value())
        self._on_curve_changed()
        self.graph.update()

    def _on_import_css(self) -> None:
        text, ok = QInputDialog.getText(
            self,
            "CSS cubic-bezier 取り込み",
            "CSS cubic-bezier(x1, y1, x2, y2) を貼り付けてください:",
            text="cubic-bezier(0.22, 1.0, 0.36, 1.0)",
        )
        if not ok or not text.strip():
            return
        c = parse_css_cubic_bezier(text, curve_name=self.active_curve.name)
        if c is None:
            QMessageBox.warning(self, "解析エラー", "有効な cubic-bezier(x1, y1, x2, y2) を認識できませんでした。")
            return
        self._push_undo()
        self.project.curves[self.active_curve_idx] = c
        self._select_curve(self.active_curve_idx, frame=True)
        self.statusBar().showMessage("CSS cubic-bezier を取り込みました", 2500)

    def _on_copy_css(self) -> None:
        css = curve_to_css_string(self.active_curve)
        QApplication.clipboard().setText(css)
        self.statusBar().showMessage(f"CSS をコピーしました: {css[:60]}", 3000)

    def _on_open_2d_motion(self) -> None:
        dlg = Motion2DDialog(self.project.curves, self)
        dlg.exec()

    def _on_open_compare_all(self) -> None:
        dlg = CompareAllDialog(self.project.curves, self)
        dlg.curveSelected.connect(lambda idx: self._select_curve(idx, frame=True))
        dlg.exec()

    def _on_choose_linked_hpp(self) -> None:
        is_lua = self.combo_export_lang.currentData() == "lua"
        default_name = str(self.linked_hpp_path) if self.linked_hpp_path else ("EasingCurves.lua" if is_lua else "EasingCurves.hpp")
        filt = "Lua スクリプト (*.lua);;C++ ヘッダ (*.hpp *.h)" if is_lua else "C++ ヘッダ (*.hpp *.h);;Lua スクリプト (*.lua)"
        path, _ = QFileDialog.getSaveFileName(self, "自動リンク出力先 (.hpp / .lua)", default_name, filt)
        if not path:
            return
        self.linked_hpp_path = Path(path)
        self.lbl_link_hpp.setText(self.linked_hpp_path.name)
        self.lbl_link_hpp.setToolTip(str(self.linked_hpp_path))
        self.chk_link_hpp.setChecked(True)
        self._maybe_auto_export_linked_hpp()

    def _maybe_auto_export_linked_hpp(self) -> None:
        if (
            self.linked_hpp_path is not None
            and getattr(self, "chk_link_hpp", None) is not None
            and self.chk_link_hpp.isChecked()
        ):
            try:
                if self.linked_hpp_path.suffix.lower() == ".lua":
                    code = self._generate_lua_code()
                else:
                    code = self._generate_hpp_code()
                self.linked_hpp_path.write_text(code, encoding="utf-8")
            except Exception:
                pass

    def _add_recent_file(self, path: Path) -> None:
        sp = str(path)
        self.recent_files = [p for p in self.recent_files if p != sp]
        self.recent_files.insert(0, sp)
        self.recent_files = self.recent_files[:10]
        self._refresh_recent_menu()

    def _refresh_recent_menu(self) -> None:
        if not hasattr(self, "menu_recent"):
            return
        self.menu_recent.clear()
        if not self.recent_files:
            act = self.menu_recent.addAction("(履歴なし)")
            act.setEnabled(False)
            return
        for sp in self.recent_files:
            p = Path(sp)
            act = self.menu_recent.addAction(p.name)
            act.setToolTip(sp)
            act.triggered.connect(lambda _c=False, path_obj=p: self._open_recent_path(path_obj))

    def _open_recent_path(self, path: Path) -> None:
        if not path.exists():
            QMessageBox.warning(self, "ファイルが見つかりません", f"ファイルが存在しません:\n{path}")
            self.recent_files = [p for p in self.recent_files if p != str(path)]
            self._refresh_recent_menu()
            return
        if not self._confirm_discard_unsaved():
            return
        ext = path.suffix.lower()
        if ext == ".json":
            self._load_json_file(path)
        elif ext == ".lua":
            self._load_lua_file(path)
        else:
            self._load_hpp_file(path)

    def _on_selection_changed(self, _indices: List[int]) -> None:
        self._sync_inspector()
        self._sync_toolbar_state()

    # ------------------------------------------------------------------
    # C++ (.hpp) Export & JSON Save / Load
    # ------------------------------------------------------------------
    def _generate_hpp_code(self) -> str:
        scope = self.combo_scope.currentData()
        curves = self.project.curves if scope == "all" else [self.active_curve]
        mode = self.combo_mode.currentData()
        if not isinstance(mode, ExportMode):
            mode = ExportMode.BOTH
        scalar = self.combo_scalar.currentData()
        if scalar not in ("float", "double"):
            scalar = "float"
        return export_curves_to_hpp(
            curves=curves,
            namespace=self.edit_namespace.text() or "Easing",
            mode=mode,
            lut_samples=self.spin_lut_samples.value(),
            embed_metadata=self.chk_embed_meta.isChecked(),
            scalar_type=scalar,
            emit_enum_dispatch=self.chk_enum_dispatch.isChecked(),
            cpp20_constexpr=self.chk_cpp20_constexpr.isChecked(),
        )

    def _apply_theme(self, theme: str, font_size: int) -> None:
        self._current_theme = theme if theme in THEME_NAMES else "dark"
        self._current_font_size = max(8, min(14, int(font_size)))
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_stylesheet(self._current_theme, self._current_font_size))

    def _on_toggle_acceleration(self, checked: bool) -> None:
        self.graph.show_acceleration = checked
        self.graph.update()

    def _on_toggle_overshoot(self, checked: bool) -> None:
        self.graph.show_overshoot = checked
        self.graph.update()

    def _refresh_blend_combos(self) -> None:
        if not hasattr(self, "combo_blend_a"):
            return
        cur_a = self.combo_blend_a.currentIndex()
        cur_b = self.combo_blend_b.currentIndex()
        self.combo_blend_a.clear()
        self.combo_blend_b.clear()
        for c in self.project.curves:
            self.combo_blend_a.addItem(c.name)
            self.combo_blend_b.addItem(c.name)
        if self.project.curves:
            self.combo_blend_a.setCurrentIndex(max(0, min(cur_a, len(self.project.curves) - 1)))
            default_b = 1 if len(self.project.curves) >= 2 else 0
            self.combo_blend_b.setCurrentIndex(max(0, min(cur_b if cur_b >= 0 else default_b, len(self.project.curves) - 1)))

    def _on_apply_expression(self) -> None:
        try:
            c, err = evaluate_expression_curve(self.edit_expr.text(), curve_name=self.active_curve.name)
        except Exception as exc:
            QMessageBox.warning(self, "数式エラー", str(exc))
            return
        self._push_undo()
        self.project.curves[self.active_curve_idx] = c
        self._select_curve(self.active_curve_idx, frame=True)
        self.statusBar().showMessage(f"数式からカーブを生成しました（キー数: {len(c.keyframes)}, 最大誤差: {err:.4f}）", 3500)

    def _on_add_expression_as_new(self) -> None:
        try:
            name = f"EaseExpr{len(self.project.curves) + 1}"
            c, err = evaluate_expression_curve(self.edit_expr.text(), curve_name=name)
        except Exception as exc:
            QMessageBox.warning(self, "数式エラー", str(exc))
            return
        self._push_undo()
        self.project.curves.append(c)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)
        self.statusBar().showMessage(f"数式カーブ '{name}' を追加しました（最大誤差: {err:.4f}）", 3500)

    def _on_create_blended_curve(self) -> None:
        if not self.project.curves:
            return
        ia = max(0, min(self.combo_blend_a.currentIndex(), len(self.project.curves) - 1))
        ib = max(0, min(self.combo_blend_b.currentIndex(), len(self.project.curves) - 1))
        ca = self.project.curves[ia]
        cb = self.project.curves[ib]
        mode = str(self.combo_blend_mode.currentData() or "mix")
        w = self.spin_blend_weight.value()
        name = f"Blend_{ca.name}_{cb.name}"
        self._push_undo()
        blended = blend_curves(ca, cb, mode=mode, weight=w, curve_name=name)
        self.project.curves.append(blended)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)
        self.statusBar().showMessage(f"合成カーブ '{name}' を作成しました", 3000)

    def _on_simplify_curve_now(self) -> None:
        before = len(self.active_curve.keyframes)
        if before <= 2:
            self.statusBar().showMessage("キー数が2以下のため簡略化できません", 2000)
            return
        self._push_undo()
        simplified = simplify_curve(
            self.active_curve,
            tolerance=self.spin_simp_tol.value(),
            max_keys=self.spin_simp_max.value(),
        )
        self.project.curves[self.active_curve_idx] = simplified
        self._select_curve(self.active_curve_idx, frame=False)
        self.statusBar().showMessage(f"カーブを簡略化しました: {before}キー → {len(simplified.keyframes)}キー", 3500)

    def _on_simplify_curve_dialog(self) -> None:
        tol, ok = QInputDialog.getDouble(self, "カーブ自動簡略化", "許容誤差 (小さいほど高精度):", self.spin_simp_tol.value(), 0.0005, 0.1, 4)
        if not ok:
            return
        self.spin_simp_tol.setValue(tol)
        self._on_simplify_curve_now()

    def _on_distribute_keys(self) -> None:
        sel = sorted(i for i in self.graph.selected_indices if 0 <= i < len(self.active_curve.keyframes))
        if len(sel) < 3:
            self.statusBar().showMessage("均等配置には3個以上のキーを選択してください", 2500)
            return
        self._push_undo()
        distribute_keyframes_evenly(self.active_curve, sel)
        self._on_curve_changed()
        self.graph.update()
        self.statusBar().showMessage(f"{len(sel)} 個のキーを均等配置しました", 2500)

    def _on_smooth_keys(self) -> None:
        sel = sorted(i for i in self.graph.selected_indices if 0 <= i < len(self.active_curve.keyframes))
        if len(sel) < 3:
            self.statusBar().showMessage("スムージングには3個以上のキーを選択してください", 2500)
            return
        self._push_undo()
        smooth_keyframes_values(self.active_curve, sel, strength=0.5)
        self._on_curve_changed()
        self.graph.update()
        self.statusBar().showMessage(f"{len(sel)} 個のキーをスムージングしました", 2500)

    def _on_export_unity_cs(self) -> None:
        default_name = f"{self.active_curve.name}Curve.cs"
        path, _ = QFileDialog.getSaveFileName(self, "Unity AnimationCurve (.cs) を出力", default_name, "C# ファイル (*.cs)")
        if not path:
            return
        try:
            Path(path).write_text(export_curve_to_unity_cs(self.active_curve), encoding="utf-8")
            self.statusBar().showMessage(f"Unity C# を出力しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "出力エラー", str(exc))

    def _on_export_unreal_json(self) -> None:
        default_name = f"{self.active_curve.name}_UCurveFloat.json"
        path, _ = QFileDialog.getSaveFileName(self, "Unreal UCurveFloat (.json) を出力", default_name, "JSON ファイル (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(export_curve_to_unreal_json(self.active_curve), encoding="utf-8")
            self.statusBar().showMessage(f"Unreal JSON を出力しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "出力エラー", str(exc))

    def _on_export_csv(self) -> None:
        default_name = f"{self.active_curve.name}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "CSV 数値テーブルを出力", default_name, "CSV ファイル (*.csv)")
        if not path:
            return
        try:
            total_f = max(1, self.spin_accel_total_frames.value())
            csv_text = export_curve_to_csv(self.active_curve, samples=total_f + 1, total_frames=total_f)
            Path(path).write_text(csv_text, encoding="utf-8")
            self.statusBar().showMessage(f"CSV を出力しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "CSV出力エラー", str(exc))

    def _on_export_png(self) -> None:
        default_name = f"{self.active_curve.name}.png"
        path, _ = QFileDialog.getSaveFileName(self, "カーブ画像を保存", default_name, "PNG 画像 (*.png)")
        if not path:
            return
        try:
            pixmap = self.graph.grab()
            if not pixmap.save(path, "PNG"):
                raise RuntimeError("PNG ファイルの保存に失敗しました。")
            self.statusBar().showMessage(f"画像を保存しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "画像保存エラー", str(exc))

    def _on_export_lang_changed(self) -> None:
        is_cpp = self.combo_export_lang.currentData() != "lua"
        self.combo_scalar.setEnabled(is_cpp)
        self.chk_enum_dispatch.setEnabled(is_cpp)
        self.chk_cpp20_constexpr.setEnabled(is_cpp)
        self.btn_export_code.setText(".hpp 出力..." if is_cpp else ".lua 出力...")
        self._refresh_cpp_preview()

    def _generate_lua_code(self) -> str:
        scope = self.combo_scope.currentData()
        curves = self.project.curves if scope == "all" else [self.active_curve]
        mode = self.combo_mode.currentData()
        if not isinstance(mode, ExportMode):
            mode = ExportMode.BOTH
        return export_curves_to_lua(
            curves=curves,
            module_name=self.edit_namespace.text() or "Easing",
            mode=mode,
            lut_samples=self.spin_lut_samples.value(),
            embed_metadata=self.chk_embed_meta.isChecked(),
        )

    def _generate_active_lang_code(self) -> str:
        if getattr(self, "combo_export_lang", None) is not None and self.combo_export_lang.currentData() == "lua":
            return self._generate_lua_code()
        return self._generate_hpp_code()

    def _refresh_cpp_preview(self) -> None:
        code = self._generate_active_lang_code()
        scroll = self.txt_cpp_preview.verticalScrollBar().value()
        self.txt_cpp_preview.setPlainText(code)
        self.txt_cpp_preview.verticalScrollBar().setValue(scroll)

    def _on_copy_hpp(self) -> None:
        is_lua = self.combo_export_lang.currentData() == "lua"
        QApplication.clipboard().setText(self._generate_active_lang_code())
        label = "Lua (.lua)" if is_lua else "C++ (.hpp)"
        self.statusBar().showMessage(f"{label} コードをクリップボードにコピーしました", 2500)

    def _on_export_active_lang(self) -> None:
        if self.combo_export_lang.currentData() == "lua":
            self._on_export_lua()
        else:
            self._on_export_hpp()

    def _on_export_lua(self) -> None:
        default_name = f"{self.active_curve.name}.lua" if self.combo_scope.currentData() == "active" else "EasingCurves.lua"
        path, _ = QFileDialog.getSaveFileName(self, "Lua スクリプトを出力", default_name, "Lua スクリプト (*.lua)")
        if not path:
            return
        try:
            Path(path).write_text(self._generate_lua_code(), encoding="utf-8")
            if self.chk_embed_meta.isChecked() and self.combo_scope.currentData() == "all":
                self._set_dirty(False)
            self.statusBar().showMessage(f"出力しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "出力エラー", str(exc))

    def _load_lua_file(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
            proj = import_project_from_lua(text)
            if proj is None:
                QMessageBox.warning(
                    self,
                    "読み込み失敗",
                    "この .lua ファイルには EasingCreate のメタデータが含まれていません。\n出力時に「再編集用JSONメタデータを埋め込む」が有効になっている必要があります。",
                )
                return
            self._push_undo()
            self.project = proj
            self.current_project_path = None
            self._refresh_curve_list()
            self._select_curve(0, frame=True)
            self._set_dirty(False)
            self._add_recent_file(path)
            self.statusBar().showMessage(f"読み込みました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "読み込みエラー", str(exc))

    def _on_import_lua(self) -> None:
        if not self._confirm_discard_unsaved():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Lua スクリプト (.lua) から読み込み", "", "Lua スクリプト (*.lua)")
        if not path:
            return
        self._load_lua_file(Path(path))

    def _on_export_hpp(self) -> None:
        default_name = f"{self.active_curve.name}.hpp" if self.combo_scope.currentData() == "active" else "EasingCurves.hpp"
        path, _ = QFileDialog.getSaveFileName(self, "C++ ヘッダを出力", default_name, "C++ ヘッダ (*.hpp *.h)")
        if not path:
            return
        try:
            Path(path).write_text(self._generate_hpp_code(), encoding="utf-8")
            if self.chk_embed_meta.isChecked() and self.combo_scope.currentData() == "all":
                self._set_dirty(False)
            self.statusBar().showMessage(f"出力しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "出力エラー", str(exc))

    def _load_hpp_file(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
            proj = import_project_from_hpp(text)
            if proj is None:
                QMessageBox.warning(
                    self,
                    "読み込み失敗",
                    "この .hpp ファイルには EasingCreate のメタデータが含まれていません。\n出力時に「再編集用JSONメタデータを埋め込む」が有効になっている必要があります。",
                )
                return
            self._push_undo()
            self.project = proj
            self.current_project_path = None
            self._refresh_curve_list()
            self._select_curve(0, frame=True)
            self._set_dirty(False)
            self._add_recent_file(path)
            self.statusBar().showMessage(f"読み込みました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "読み込みエラー", str(exc))

    def _on_import_hpp(self) -> None:
        if not self._confirm_discard_unsaved():
            return
        path, _ = QFileDialog.getOpenFileName(self, "C++ ヘッダ (.hpp) から読み込み", "", "C++ ヘッダ (*.hpp *.h)")
        if not path:
            return
        self._load_hpp_file(Path(path))

    def _on_new_project(self) -> None:
        if not self._confirm_discard_unsaved():
            return
        self._push_undo()
        self.project = CurveProject([create_preset("EaseInOut (Auto)")])
        self.current_project_path = None
        self._refresh_curve_list()
        self._select_curve(0, frame=True)
        self._set_dirty(False)

    def _load_json_file(self, path: Path) -> None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self._push_undo()
            self.project = CurveProject.from_dict(data)
            self.current_project_path = path
            self._refresh_curve_list()
            self._select_curve(0, frame=True)
            self._set_dirty(False)
            self._add_recent_file(path)
            self.statusBar().showMessage(f"開きました: {path}", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "読み込みエラー", str(exc))

    def _on_open_json(self) -> None:
        if not self._confirm_discard_unsaved():
            return
        path, _ = QFileDialog.getOpenFileName(self, "プロジェクト JSON を開く", "", "JSON ファイル (*.json)")
        if not path:
            return
        self._load_json_file(Path(path))

    def _on_save_json(self) -> bool:
        default = str(self.current_project_path) if self.current_project_path else "easing_project.json"
        path, _ = QFileDialog.getSaveFileName(self, "プロジェクト JSON を保存", default, "JSON ファイル (*.json)")
        if not path:
            return False
        try:
            Path(path).write_text(
                json.dumps(self.project.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.current_project_path = Path(path)
            self._set_dirty(False)
            self._add_recent_file(self.current_project_path)
            self._maybe_auto_export_linked_hpp()
            self.statusBar().showMessage(f"保存しました: {path}", 3000)
            return True
        except Exception as exc:
            QMessageBox.critical(self, "保存エラー", str(exc))
            return False
