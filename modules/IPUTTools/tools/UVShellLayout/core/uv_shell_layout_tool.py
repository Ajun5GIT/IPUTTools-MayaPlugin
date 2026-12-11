"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

from typing import ClassVar

from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.numeric_input import DragLabel, SelectAllDoubleSpinBox

from .models import AxisName, DirectionSign, LayoutOptions, ToolSettings
from .processor import UVShellLayoutProcessor
from PySide6 import QtCore, QtWidgets
from .runtime import MayaQt


class UVShellLayoutTool(QtWidgets.QDialog, ToolBase):

    settings: ToolSettings
    view_axis_combo: QtWidgets.QComboBox
    view_sign_combo: QtWidgets.QComboBox
    world_order_check: QtWidgets.QCheckBox
    world_order_content: QtWidgets.QWidget
    orient_check: QtWidgets.QCheckBox
    orient_content: QtWidgets.QWidget
    padding_spin: SelectAllDoubleSpinBox
    layout_button: QtWidgets.QPushButton
    label: ClassVar[str] = 'UV Shell Layout'
    category: ClassVar[str] = 'UV'
    description: ClassVar[str] = 'Lay Out UV Shells'
    icon_name: ClassVar[str] = 'icon.png'
    shelf_label: ClassVar[str] = 'UV Layout'
    shelf_order: ClassVar[int] = 20

    """Maya dialog for fast UV shell layout."""

    axis_options: ClassVar[tuple[str, ...]] = ('X', 'Y', 'Z')
    sign_options: ClassVar[tuple[str, ...]] = ('+', '-')
    label_width: ClassVar[int] = 120

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """配置条件を保持し、Mayaに従属する操作画面を初期化する。

        Args:
            parent: ツールを従属させる親ウィジェット。
        """

        self.settings = ToolSettings()
        super().__init__(parent or MayaQt.main_window())
        self.setWindowTitle(self.label)
        self.setObjectName(self.settings.window_object_name)
        self.setWindowFlags(QtCore.Qt.Window)
        self.setMinimumWidth(380)
        self._build_ui()

    def _build_ui(self) -> None:
        """配置順・向き・間隔を指定して一括実行できる入力画面を構築する。
        """

        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)

        self.world_order_check = QtWidgets.QCheckBox("World Order")
        main_layout.addWidget(self.world_order_check)

        self.world_order_content = QtWidgets.QWidget()
        world_order_layout = QtWidgets.QVBoxLayout(self.world_order_content)
        world_order_layout.setContentsMargins(20, 0, 0, 0)
        world_order_layout.setSpacing(4)
        sort_row, self.view_axis_combo, self.view_sign_combo = self._axis_row("View Direction:", "Z", "-")
        world_order_layout.addLayout(sort_row)
        self.world_order_content.setVisible(False)
        main_layout.addWidget(self.world_order_content)
        self.world_order_check.toggled.connect(self.world_order_content.setVisible)

        self.orient_check = QtWidgets.QCheckBox("Orient")
        main_layout.addWidget(self.orient_check)

        self.orient_content = QtWidgets.QWidget()
        orient_layout = QtWidgets.QVBoxLayout(self.orient_content)
        orient_layout.setContentsMargins(20, 0, 0, 0)
        orient_layout.setSpacing(4)
        orient_note = QtWidgets.QLabel("Fast UV-only PCA orient")
        orient_note.setWordWrap(True)
        orient_layout.addWidget(orient_note)
        self.orient_content.setVisible(False)
        main_layout.addWidget(self.orient_content)
        self.orient_check.toggled.connect(self.orient_content.setVisible)

        padding_row = QtWidgets.QHBoxLayout()
        padding_row.setSpacing(6)
        self.padding_spin = SelectAllDoubleSpinBox()
        self.padding_spin.setDecimals(6)
        self.padding_spin.setRange(0.0, 100.0)
        self.padding_spin.setSingleStep(0.001)
        self.padding_spin.setValue(0.005)
        padding_label = DragLabel("Padding:", self.padding_spin)
        padding_label.setFixedWidth(self.label_width)
        padding_label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        padding_row.addWidget(padding_label)
        padding_row.addWidget(self.padding_spin, 1)
        main_layout.addLayout(padding_row)

        self.layout_button = QtWidgets.QPushButton("Layout")
        self.layout_button.clicked.connect(self._execute_from_ui)
        main_layout.addWidget(self.layout_button)

    def _axis_row(self, label_text: str, default_axis: str, default_sign: str) -> tuple[QtWidgets.QHBoxLayout, QtWidgets.QComboBox, QtWidgets.QComboBox]:
        """軸と符号を一組の入力にまとめ、視線方向を一貫して指定できるようにする。

        Args:
            label_text: 方向入力に表示するラベル。
            default_axis: 初期選択のワールド軸。
            default_sign: 初期選択の正負方向。

        Returns:
            tuple[QtWidgets.QHBoxLayout, QtWidgets.QComboBox, QtWidgets.QComboBox]: 方向の入力行と、軸・符号の各コンボボックス。
        """

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)

        label = QtWidgets.QLabel(label_text)
        label.setFixedWidth(self.label_width)
        label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)

        axis_combo = QtWidgets.QComboBox()
        axis_combo.addItems(self.axis_options)
        axis_combo.setCurrentText(default_axis)

        sign_combo = QtWidgets.QComboBox()
        sign_combo.addItems(self.sign_options)
        sign_combo.setCurrentText(default_sign)
        sign_combo.setFixedWidth(54)

        row.addWidget(label)
        row.addWidget(axis_combo, 1)
        row.addWidget(sign_combo)
        return row, axis_combo, sign_combo

    def _execute_from_ui(self) -> None:
        """画面の設定を配置処理へ渡し、失敗した場合も実行ボタンを利用可能に戻す。
        """

        self.layout_button.setEnabled(False)
        self.layout_button.setText("Processing...")
        QtWidgets.QApplication.processEvents()

        try:
            options = LayoutOptions(
                world_order=self.world_order_check.isChecked(),
                view_axis=self.view_axis_combo.currentText(),
                view_sign=self.view_sign_combo.currentText(),
                orient=self.orient_check.isChecked(),
                padding=float(self.padding_spin.value()),
            )
            UVShellLayoutProcessor(self.settings).execute(options)
        finally:
            self.layout_button.setEnabled(True)
            self.layout_button.setText("Layout")

    @classmethod
    def before_open(cls) -> None:
        """古い画面を閉じ、複数の入力画面が同じ選択へ操作しないようにする。
        """
        main_window = MayaQt.main_window()
        if main_window is None:
            return
        for widget in main_window.findChildren(QtWidgets.QDialog, ToolSettings.window_object_name):
            widget.close()
            widget.deleteLater()

    @classmethod
    def create_widget(cls) -> "UVShellLayoutTool":
        """共通の起動手順へ、Mayaを親に持つ配置画面を渡す。

        Returns:
            UVShellLayoutTool: 作成した配置画面。
        """
        return cls(MayaQt.main_window())


