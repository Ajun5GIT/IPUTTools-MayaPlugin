"""Wave ToolのToolBase対応UIを定義する。"""

from __future__ import annotations

from typing import ClassVar

from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.numeric_input import DragLabel, SelectAllDoubleSpinBox, SelectAllSpinBox
from IPUTToolsManager.numeric_input.preferences import DragPreferences
from PySide6 import QtCore, QtGui, QtWidgets

from .rect_wave import RectWave
from .base_shape import WaveShape
from .runtime import MayaQt
from . import presenter as presenter_module
from .saw_wave import SawWave
from .sin_wave import SinWave
from .ui.preview.preview_widget import WavePreview
from .ui.tabs import rect_tab as rect_tab_module
from .ui.tabs import saw_tab as saw_tab_module
from .ui.tabs import sin_tab as sin_tab_module
from .ui.widgets import FormWidgets


class WaveTool(QtWidgets.QDialog, ToolBase):
    """矩形波、のこぎり波、サイン風波形のメッシュを作成するダイアログ。"""

    label: ClassVar[str] = 'Wave Tool'
    category: ClassVar[str] = 'Modeling'
    description: ClassVar[str] = 'Create Wave-Shaped Meshes'
    icon_name: ClassVar[str] = 'icon.png'
    shelf_label: ClassVar[str] = 'Wave Tool'
    shelf_order: ClassVar[int] = 10
    field_width: ClassVar[int] = 80

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """シーンにメッシュを作成せず、入力画面と一周期のプレビューを準備する。

        Args:
            parent: Mayaメインウィンドウなどの親ウィジェット。
        """
        super().__init__(parent)
        self.setWindowTitle(self.label)
        self.setObjectName("WaveToolDialog")
        self.resize(620, 520)
        self._shape: WaveShape | None = None
        self._drag_preferences: DragPreferences = DragPreferences("WaveTool")
        self.preview: WavePreview
        self.units_spin: QtWidgets.QSpinBox
        self.depth_spin: QtWidgets.QDoubleSpinBox
        self.tabs: QtWidgets.QTabWidget
        self.rect_tab: rect_tab_module.RectTab
        self.saw_tab: saw_tab_module.SawTab
        self.sin_tab: sin_tab_module.SinTab
        self.create_button: QtWidgets.QPushButton
        self.name_label: QtWidgets.QLabel
        self._build_ui()
        self.presenter: presenter_module.WavePresenter = presenter_module.WavePresenter(self)
        self._connect_signals()
        self.update_preview()

    def _build_ui(self) -> None:
        """共通寸法から波形固有の調整、作成へ進む順序で入力欄を配置する。"""
        main_layout = QtWidgets.QVBoxLayout(self)
        self.preview = WavePreview()
        main_layout.addWidget(self.preview)

        top_wrap = QtWidgets.QHBoxLayout()
        top_wrap.addStretch()
        top_form_host = QtWidgets.QWidget()
        top_form = QtWidgets.QFormLayout(top_form_host)
        top_form.setRowWrapPolicy(QtWidgets.QFormLayout.DontWrapRows)
        top_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        top_form.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)

        self.units_spin = SelectAllSpinBox()
        self.units_spin.setRange(1, 100)
        self.units_spin.setValue(3)

        self.depth_spin = SelectAllDoubleSpinBox()
        self.depth_spin.setRange(0.1, 100.0)
        self.depth_spin.setDecimals(2)
        self.depth_spin.setSingleStep(0.1)
        self.depth_spin.setValue(1.0)

        FormWidgets.add_drag_spin_row(top_form, "ユニット数", self.units_spin, self.field_width)
        FormWidgets.add_drag_spin_row(top_form, "奥行き", self.depth_spin, self.field_width)
        top_wrap.addWidget(top_form_host, 0, QtCore.Qt.AlignTop)
        top_wrap.addStretch()
        main_layout.addLayout(top_wrap)

        self.tabs = QtWidgets.QTabWidget()
        self.rect_tab = rect_tab_module.RectTab(field_width=self.field_width)
        self.saw_tab = saw_tab_module.SawTab(field_width=self.field_width)
        self.sin_tab = sin_tab_module.SinTab(field_width=self.field_width)
        self.tabs.addTab(self.rect_tab, "矩形波")
        self.tabs.addTab(self.saw_tab, "のこぎり波")
        self.tabs.addTab(self.sin_tab, "サイン風波形")
        main_layout.addWidget(self.tabs)
        extra = QtWidgets.QCheckBox("Extra Settings")
        self._extra_content: QtWidgets.QWidget = QtWidgets.QWidget()
        extra_form = QtWidgets.QFormLayout(self._extra_content)
        extra_form.setContentsMargins(12, 0, 0, 0)
        self.drag_multiplier: SelectAllDoubleSpinBox = SelectAllDoubleSpinBox()
        self.drag_multiplier.setRange(0.001, 1000000.0)
        self.drag_multiplier.setDecimals(3)
        self.drag_multiplier.setSuffix(" ×")
        self.drag_multiplier.setValue(self._drag_preferences.read())
        extra_form.addRow("Drag Multiplier", self.drag_multiplier)
        self._extra_content.setVisible(False)
        extra.toggled.connect(self._extra_content.setVisible)
        main_layout.addWidget(extra)
        main_layout.addWidget(self._extra_content)

        button_row = QtWidgets.QHBoxLayout()
        button_row.addStretch()
        self.create_button = QtWidgets.QPushButton("作成")
        button_row.addWidget(self.create_button)
        main_layout.addLayout(button_row)

        self.name_label = QtWidgets.QLabel("対象オブジェクト: 未作成")
        main_layout.addWidget(self.name_label)

    def _connect_signals(self) -> None:
        """プレビューとシーンの値を連動させ、連続ドラッグを一つの履歴へまとめる。"""
        self.units_spin.valueChanged.connect(self._on_gui_changed)
        self.depth_spin.valueChanged.connect(self._on_gui_changed)
        self.rect_tab.changed.connect(self._on_gui_changed)
        self.saw_tab.changed.connect(self._on_gui_changed)
        self.sin_tab.changed.connect(self._on_gui_changed)
        self.tabs.currentChanged.connect(self.presenter.tab_changed)
        self.preview.requestParamUpdate.connect(self._apply_param_from_preview)
        self.preview.dragStarted.connect(self.presenter.drag_started)
        self.preview.dragFinished.connect(self.presenter.drag_finished)
        self.create_button.clicked.connect(self._on_create_clicked)
        self.drag_multiplier.valueChanged.connect(self._drag_preferences.save)
        for label in self.findChildren(DragLabel):
            label.dragStarted.connect(self.presenter.drag_started)
            label.dragFinished.connect(self.presenter.drag_finished)

    def current_params(self) -> dict[str, float | int | bool]:
        """選択中タブと共通設定をまとめ、形状計算側からUIを参照せずに再生成できるようにする。

        Returns:
            dict[str, float | int | bool]: 共通設定と現在タブ固有設定をまとめた辞書。
        """
        params: dict[str, float | int | bool] = {"units": self.units_spin.value(), "depth": self.depth_spin.value()}
        tab_index = self.tabs.currentIndex()
        if tab_index == 0:
            params.update(self.rect_tab.params())
        elif tab_index == 1:
            params.update(self.saw_tab.params())
        else:
            params.update(self.sin_tab.params())
        return params

    def _current_shape_class(self) -> type[WaveShape]:
        """タブの選択を計算クラスへ対応付け、UIとは独立した波形実装を選ぶ。

        Returns:
            type[WaveShape]: 現在のタブに対応する共通契約の実装クラス。
        """
        tab_index = self.tabs.currentIndex()
        if tab_index == 0:
            return RectWave
        if tab_index == 1:
            return SawWave
        return SinWave

    def current_shape(self) -> WaveShape:
        """選択中の計算クラスを再利用し、入力のたびに波形インスタンスを増やさない。

        Returns:
            WaveShape: プレビューとメッシュ生成で共有する波形の計算実装。
        """
        shape_class = self._current_shape_class()
        if self._shape is None or not isinstance(self._shape, shape_class):
            self._shape = shape_class()
        return self._shape

    def _on_gui_changed(self) -> None:
        """数値入力と操作点の変更を同じ更新経路へ渡し、表示と生成のずれを防ぐ。"""
        self.presenter.value_changed()

    def update_preview(self) -> None:
        """シーンを変更せず、一周期の輪郭と現在のタブの編集対象名を一致させる。"""
        params = self.current_params()
        shape = self.current_shape()
        self.preview.set_data(shape, params)

        mesh_name = self.presenter.model.target_name(shape.name)
        if mesh_name is not None:
            self.name_label.setText(f"対象オブジェクト: {mesh_name.split('|')[-1]}")
            return

        self.name_label.setText("対象オブジェクト: 未作成")

    def disarm_labels(self) -> None:
        """Undoや画面終了後にラベルとプレビューハンドルの操作を残さない。"""
        for label in self.findChildren(DragLabel):
            label.set_armed(False)
        self.preview.cancel_drag()

    def configure_drag_sensitivity(self) -> None:
        """波形一ユニットの寸法と保存倍率を距離入力だけの感度へ反映する。"""
        params = self.current_params()
        size = max(self.current_shape().unit_length(params), float(params.get("height", 1.0)), float(params["depth"]))
        distance_inputs = (self.depth_spin, self.rect_tab.width_top_spin, self.rect_tab.width_bottom_spin, self.rect_tab.height_spin, self.saw_tab.left_slope_spin, self.saw_tab.right_slope_spin, self.saw_tab.height_spin, self.sin_tab.width_spin, self.sin_tab.height_spin)
        for label in self.findChildren(DragLabel):
            if label.spin_box in distance_inputs:
                label.base_sensitivity = max(0.001, size * 0.005)
                label.drag_scale = self.drag_multiplier.value()

    def restore_inputs(self, payload: dict[str, object]) -> None:
        """形状に保存された入力を再生成せず表示へ復元する。

        Args:
            payload: UndoまたはRedoで復元された波形種別と入力値。
        """
        if payload["kind"] != self.current_shape().name:
            return
        params = payload["params"]
        with QtCore.QSignalBlocker(self.units_spin), QtCore.QSignalBlocker(self.depth_spin), QtCore.QSignalBlocker(self.rect_tab), QtCore.QSignalBlocker(self.saw_tab), QtCore.QSignalBlocker(self.sin_tab):
            self.units_spin.setValue(int(params["units"]))
            self.depth_spin.setValue(float(params["depth"]))
            tab = (self.rect_tab, self.saw_tab, self.sin_tab)[self.tabs.currentIndex()]
            tab.set_params(params)
        self.update_preview()

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        """非表示後に遅延した形状更新が発生しないよう編集を確定する。

        Args:
            event: ウィンドウの非表示通知。
        """
        self.presenter.drag_finished()
        self.disarm_labels()
        super().hideEvent(event)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """リロード時も入力を確定してMayaイベント購読を解除する。

        Args:
            event: ウィンドウの終了通知。
        """
        try:
            self.presenter.close()
        finally:
            super().closeEvent(event)

    def _apply_param_from_preview(self, new_params: dict[str, float]) -> None:
        """操作点からの変更を数値欄へ戻し、通常の入力と同じ更新経路へ接続する。

        Args:
            new_params: プレビュー操作で変更されたパラメータ。
        """
        if "units" in new_params:
            self.units_spin.setValue(int(round(new_params["units"])))

        tab_index = self.tabs.currentIndex()
        if tab_index == 0:
            self.rect_tab.set_params(new_params)
        elif tab_index == 1:
            self.saw_tab.set_params(new_params)
        else:
            self.sin_tab.set_params(new_params)

    def _on_create_clicked(self) -> None:
        """明示的な操作だけで新しい編集対象を用意し、未作成タブの自動生成を防ぐ。"""
        self.presenter.create()

    @classmethod
    def before_open(cls) -> None:
        """既存ウィンドウを閉じて多重起動を防ぐ。"""
        app = QtWidgets.QApplication.instance()
        if app is None:
            return

        for widget in app.allWidgets():
            if widget.objectName() == "WaveToolDialog":
                widget.close()
                widget.deleteLater()

    @classmethod
    def create_widget(cls) -> "WaveTool":
        """Managerの共通起動処理へ、Mayaを親にもつ未表示の画面を渡す。

        Returns:
            WaveTool: Mayaメインウィンドウを親にしたツールUI。
        """
        return cls(parent=MayaQt.main_window())
