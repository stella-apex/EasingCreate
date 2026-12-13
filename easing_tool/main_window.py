from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFont, QKeySequence
from PySide6.QtWidgets import (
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
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .accel_generator import AccelMode, compute_accel_curve
from .cpp_exporter import ExportMode, export_curves_to_hpp, import_project_from_hpp
from .curve_model import CurveProject, EasingCurve, TangentType
from .graph_editor import GraphEditorWidget
from .presets import create_preset, get_preset_names
from .preview_widget import PreviewWidget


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


class MainWindow(QMainWindow):
    """Main window for EasingCreate."""

    MAX_UNDO = 80

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("EasingCreate — イージングカーブ作成・C++ (.hpp) 出力ツール")
        self.resize(1380, 820)

        self.project: CurveProject = CurveProject([create_preset("EaseInOut (Auto)")])
        self.active_curve_idx: int = 0
        self.current_project_path: Optional[Path] = None

        self._undo_stack: List[Dict[str, Any]] = []
        self._redo_stack: List[Dict[str, Any]] = []
        self._syncing_inspector: bool = False

        self._build_menu()
        self._build_toolbar()
        self._build_central_ui()

        self._refresh_curve_list()
        self._select_curve(0, frame=True)
        self.statusBar().showMessage(
            "中ドラッグ / Alt+左ドラッグ: 移動  |  ホイール / Alt+右ドラッグ: 拡大縮小  |  ダブルクリック / Shift+クリック: キー追加  |  F: 全体表示  |  Delete: キー削除"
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

        act_export_hpp = QAction("C++ (.hpp) を出力(&E)...", self)
        act_export_hpp.setShortcut(QKeySequence("Ctrl+E"))
        act_export_hpp.triggered.connect(self._on_export_hpp)
        file_menu.addAction(act_export_hpp)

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
        act_sel_all = QAction("すべてのキーを選択(&A)", self)
        act_sel_all.setShortcut(QKeySequence.StandardKey.SelectAll)
        act_sel_all.triggered.connect(self._on_select_all_keys)
        edit_menu.addAction(act_sel_all)

        act_del = QAction("選択キーを削除(&D)", self)
        act_del.triggered.connect(self._on_delete_selected_keys)
        edit_menu.addAction(act_del)

        # View
        view_menu = mb.addMenu("表示(&V)")
        act_frame = QAction("全体を表示(&F)", self)
        act_frame.setShortcut(QKeySequence("F"))
        act_frame.triggered.connect(lambda: self.graph.frame_all(False))
        view_menu.addAction(act_frame)

    def _build_toolbar(self) -> None:
        tb = QToolBar("グラフエディタツール", self)
        tb.setMovable(False)
        self.addToolBar(tb)

        # Undo / Redo
        tb.addAction(self.act_undo)
        tb.addAction(self.act_redo)
        tb.addSeparator()

        # Maya Tangent Types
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
            act.setToolTip(tip)
            act.triggered.connect(lambda _checked=False, tt=ttype: self._apply_tangent_type(tt))
            tb.addAction(act)

        tb.addSeparator()

        # Break / Unify / Weighted
        act_break = QAction("分割", self)
        act_break.setToolTip("接線を分割 (Break): 左右のハンドルを独立して編集")
        act_break.triggered.connect(lambda: self._set_broken(True))
        tb.addAction(act_break)

        act_unify = QAction("統合", self)
        act_unify.setToolTip("接線を統合 (Unify): 左右のハンドル角度を連動させる")
        act_unify.triggered.connect(lambda: self._set_broken(False))
        tb.addAction(act_unify)

        act_weighted = QAction("ウェイト有", self)
        act_weighted.setToolTip("ウェイト付き接線 (Weighted): ハンドルの長さを自由に伸縮")
        act_weighted.triggered.connect(lambda: self._set_weighted(True))
        tb.addAction(act_weighted)

        act_non_weighted = QAction("ウェイト無", self)
        act_non_weighted.setToolTip("非ウェイト接線 (Non-Weighted): 角度のみ編集")
        act_non_weighted.triggered.connect(lambda: self._set_weighted(False))
        tb.addAction(act_non_weighted)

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

        # Toggles
        self.act_snap = QAction("スナップ", self)
        self.act_snap.setCheckable(True)
        self.act_snap.setToolTip("グリッドスナップ切替 (0.05刻み)")
        self.act_snap.toggled.connect(self._on_toggle_snap)
        tb.addAction(self.act_snap)

        self.act_all_handles = QAction("全ハンドル表示", self)
        self.act_all_handles.setCheckable(True)
        self.act_all_handles.setToolTip("すべてのキーフレームの接線ハンドルを常時表示")
        self.act_all_handles.toggled.connect(self._on_toggle_all_handles)
        tb.addAction(self.act_all_handles)

        self.act_velocity = QAction("速度グラフ", self)
        self.act_velocity.setCheckable(True)
        self.act_velocity.setToolTip("微分（変化速度）カーブを重ねて表示")
        self.act_velocity.toggled.connect(self._on_toggle_velocity)
        tb.addAction(self.act_velocity)

        act_frame = QAction("全体表示 (F)", self)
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

        self.list_presets = QListWidget()
        for name in get_preset_names():
            self.list_presets.addItem(QListWidgetItem(name))
        self.list_presets.itemDoubleClicked.connect(self._on_apply_preset)
        vp.addWidget(self.list_presets)

        p_btns = QHBoxLayout()
        btn_apply = QPushButton("適用")
        btn_apply.setToolTip("現在のカーブを選択プリセットで置き換える")
        btn_apply.clicked.connect(self._on_apply_preset)
        btn_new_preset = QPushButton("新規追加")
        btn_new_preset.setToolTip("選択プリセットを新しいカーブとして追加")
        btn_new_preset.clicked.connect(self._on_add_preset_as_new)
        p_btns.addWidget(btn_apply)
        p_btns.addWidget(btn_new_preset)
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

        # Tabs: Keyframe Inspector / Accel Calculator / C++ (.hpp) Export
        tabs = QTabWidget(panel)
        tabs.addTab(self._build_inspector_tab(), "キーフレーム設定")
        tabs.addTab(self._build_accel_tab(), "加減速計算")
        tabs.addTab(self._build_export_tab(), "C++ (.hpp) 出力")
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
        layout.addStretch()

        self._set_inspector_enabled(False)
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
        self.spin_accel_total_frames.valueChanged.connect(self._on_accel_param_changed)
        form.addRow("全体フレーム数:", self.spin_accel_total_frames)

        self.spin_accel_interval = QSpinBox()
        self.spin_accel_interval.setRange(1, 10000)
        self.spin_accel_interval.setValue(10)
        self.spin_accel_interval.setSuffix(" Fごと")
        self.spin_accel_interval.valueChanged.connect(self._on_accel_param_changed)
        form.addRow("加減速タイミング:", self.spin_accel_interval)

        self.spin_accel_percent = QDoubleSpinBox()
        self.spin_accel_percent.setRange(-95.0, 500.0)
        self.spin_accel_percent.setDecimals(1)
        self.spin_accel_percent.setSingleStep(5.0)
        self.spin_accel_percent.setValue(50.0)
        self.spin_accel_percent.setSuffix(" %")
        self.spin_accel_percent.setToolTip("正の値(+)で加速、負の値(-)で減速します")
        self.spin_accel_percent.valueChanged.connect(self._on_accel_param_changed)
        form.addRow("加減速量 (+加速 / -減速):", self.spin_accel_percent)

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

        self.edit_namespace = QLineEdit("Easing")
        self.edit_namespace.textChanged.connect(self._refresh_cpp_preview)
        form.addRow("名前空間:", self.edit_namespace)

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

        self.spin_lut_samples = QSpinBox()
        self.spin_lut_samples.setRange(4, 1024)
        self.spin_lut_samples.setValue(64)
        self.spin_lut_samples.setSingleStep(16)
        self.spin_lut_samples.valueChanged.connect(self._refresh_cpp_preview)
        form.addRow("LUT分割数:", self.spin_lut_samples)

        layout.addLayout(form)

        self.chk_embed_meta = QCheckBox(".hpp に再編集用JSONメタデータを埋め込む")
        self.chk_embed_meta.setChecked(True)
        self.chk_embed_meta.toggled.connect(self._refresh_cpp_preview)
        layout.addWidget(self.chk_embed_meta)

        self.txt_cpp_preview = QPlainTextEdit()
        self.txt_cpp_preview.setReadOnly(True)
        self.txt_cpp_preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.txt_cpp_preview.setFont(QFont("Consolas", 8))
        layout.addWidget(self.txt_cpp_preview, stretch=1)

        btn_row = QHBoxLayout()
        btn_copy = QPushButton("クリップボードにコピー")
        btn_copy.clicked.connect(self._on_copy_hpp)
        btn_export = QPushButton(".hpp を出力...")
        btn_export.setObjectName("primaryBtn")
        btn_export.clicked.connect(self._on_export_hpp)
        btn_row.addWidget(btn_copy)
        btn_row.addWidget(btn_export)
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
            self.list_curves.addItem(QListWidgetItem(c.name))
        if 0 <= self.active_curve_idx < self.list_curves.count():
            self.list_curves.setCurrentRow(self.active_curve_idx)
        self.list_curves.blockSignals(False)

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
        self._sync_inspector()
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

    def _on_apply_preset(self) -> None:
        item = self.list_presets.currentItem()
        if item is None:
            return
        self._push_undo()
        preset_curve = create_preset(item.text())
        preset_curve.name = self.active_curve.name
        self.project.curves[self.active_curve_idx] = preset_curve
        self._select_curve(self.active_curve_idx, frame=True)

    def _on_add_preset_as_new(self) -> None:
        item = self.list_presets.currentItem()
        if item is None:
            return
        self._push_undo()
        preset_curve = create_preset(item.text())
        self.project.curves.append(preset_curve)
        self._refresh_curve_list()
        self._select_curve(len(self.project.curves) - 1, frame=True)

    # ------------------------------------------------------------------
    # Acceleration / Deceleration Calculator
    # ------------------------------------------------------------------
    def _build_accel_result(self, name: str):
        mode = self.combo_accel_mode.currentData()
        if not isinstance(mode, AccelMode):
            mode = AccelMode.MULTIPLY
        tt = self.combo_accel_tangent.currentData()
        if not isinstance(tt, TangentType):
            tt = TangentType.LINEAR
        return compute_accel_curve(
            total_frames=self.spin_accel_total_frames.value(),
            interval_frames=self.spin_accel_interval.value(),
            accel_percent=self.spin_accel_percent.value(),
            mode=mode,
            tangent_type=tt,
            normalize_time=self.chk_accel_norm_time.isChecked(),
            curve_name=name,
        )

    def _refresh_accel_summary(self) -> None:
        curve, segments = self._build_accel_result("Preview")
        pct = self.spin_accel_percent.value()
        kind = "加速" if pct > 0 else ("減速" if pct < 0 else "等速")
        lines = [
            f"キー数: {len(curve.keyframes)}  |  区間数: {len(segments)}  |  種別: {kind} ({pct:+.1f}%)",
            f"{'区間':<6} {'フレーム':<13} {'速度倍率':>10} {'開始値':>9} {'終了値':>9}",
            "-" * 54,
        ]
        for seg in segments:
            fr_str = f"{seg.start_frame}F-{seg.end_frame}F"
            lines.append(
                f"#{seg.index:<5} {fr_str:<13} {seg.speed_multiplier:>9.3f}x "
                f"{seg.start_value:>9.4f} {seg.end_value:>9.4f}"
            )
        self.txt_accel_summary.setPlainText("\n".join(lines))

    def _on_accel_param_changed(self) -> None:
        self._refresh_accel_summary()
        if getattr(self, "chk_accel_auto_apply", None) is not None and self.chk_accel_auto_apply.isChecked():
            self._apply_accel_to_active(frame=False)

    def _on_accel_auto_apply_toggled(self, checked: bool) -> None:
        if checked:
            self._apply_accel_to_active(frame=True)

    def _apply_accel_to_active(self, frame: bool = True) -> None:
        self._push_undo()
        curve, _ = self._build_accel_result(self.active_curve.name)
        self.project.curves[self.active_curve_idx] = curve
        self._select_curve(self.active_curve_idx, frame=frame)
        self.statusBar().showMessage("加減速計算カーブを現在のカーブに適用しました", 2000)

    def _on_apply_accel(self) -> None:
        self._apply_accel_to_active(frame=True)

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

    def _on_curve_changed(self) -> None:
        self.preview.refresh_at(self.graph.playhead_t)
        self._sync_inspector()
        self._refresh_cpp_preview()

    def _on_selection_changed(self, _indices: List[int]) -> None:
        self._sync_inspector()

    # ------------------------------------------------------------------
    # C++ (.hpp) Export & JSON Save / Load
    # ------------------------------------------------------------------
    def _generate_hpp_code(self) -> str:
        scope = self.combo_scope.currentData()
        curves = self.project.curves if scope == "all" else [self.active_curve]
        mode = self.combo_mode.currentData()
        if not isinstance(mode, ExportMode):
            mode = ExportMode.BOTH
        return export_curves_to_hpp(
            curves=curves,
            namespace=self.edit_namespace.text() or "Easing",
            mode=mode,
            lut_samples=self.spin_lut_samples.value(),
            embed_metadata=self.chk_embed_meta.isChecked(),
        )

    def _refresh_cpp_preview(self) -> None:
        code = self._generate_hpp_code()
        scroll = self.txt_cpp_preview.verticalScrollBar().value()
        self.txt_cpp_preview.setPlainText(code)
        self.txt_cpp_preview.verticalScrollBar().setValue(scroll)

    def _on_copy_hpp(self) -> None:
        QApplication.clipboard().setText(self._generate_hpp_code())
        self.statusBar().showMessage("C++ (.hpp) コードをクリップボードにコピーしました", 2500)

    def _on_export_hpp(self) -> None:
        default_name = f"{self.active_curve.name}.hpp" if self.combo_scope.currentData() == "active" else "EasingCurves.hpp"
        path, _ = QFileDialog.getSaveFileName(self, "C++ ヘッダを出力", default_name, "C++ ヘッダ (*.hpp *.h)")
        if not path:
            return
        try:
            Path(path).write_text(self._generate_hpp_code(), encoding="utf-8")
            self.statusBar().showMessage(f"出力しました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "出力エラー", str(exc))

    def _on_import_hpp(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "C++ ヘッダ (.hpp) から読み込み", "", "C++ ヘッダ (*.hpp *.h)")
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8")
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
            self._refresh_curve_list()
            self._select_curve(0, frame=True)
            self.statusBar().showMessage(f"読み込みました: {path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "読み込みエラー", str(exc))

    def _on_new_project(self) -> None:
        self._push_undo()
        self.project = CurveProject([create_preset("EaseInOut (Auto)")])
        self.current_project_path = None
        self._refresh_curve_list()
        self._select_curve(0, frame=True)

    def _on_open_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "プロジェクト JSON を開く", "", "JSON ファイル (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self._push_undo()
            self.project = CurveProject.from_dict(data)
            self.current_project_path = Path(path)
            self._refresh_curve_list()
            self._select_curve(0, frame=True)
            self.statusBar().showMessage(f"開きました: {path}", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "読み込みエラー", str(exc))

    def _on_save_json(self) -> None:
        default = str(self.current_project_path) if self.current_project_path else "easing_project.json"
        path, _ = QFileDialog.getSaveFileName(self, "プロジェクト JSON を保存", default, "JSON ファイル (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(
                json.dumps(self.project.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.current_project_path = Path(path)
            self.statusBar().showMessage(f"保存しました: {path}", 3000)
        except Exception as exc:
            QMessageBox.critical(self, "保存エラー", str(exc))
