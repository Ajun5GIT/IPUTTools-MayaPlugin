"""方向を選べる Planar Projection ツールの UI を提供する。"""

from __future__ import annotations

from typing import ClassVar

import maya.OpenMayaUI as omui
from PySide6 import QtCore, QtWidgets
from shiboken6 import wrapInstance

from IPUTToolsManager.tool_base import ToolBase

from .projection_service import PlanarProjectionService


class PlanarProjectionTool(QtWidgets.QDialog, ToolBase):
    """選択 UV shell へ任意軸方向から Planar Projection を実行するツール。"""

    axis_combo: QtWidgets.QComboBox
    direction_combo: QtWidgets.QComboBox
    apply_button: QtWidgets.QPushButton

    label: ClassVar[str] = "Planar Projection"
    category: ClassVar[str] = "UV"
    description: ClassVar[str] = "Project UVs from Any Axis Direction"
    icon_name: ClassVar[str] = "icon.png"
    shelf_label: ClassVar[str] = "Planar"
    shelf_order: ClassVar[int] = 5
    window_object_name: ClassVar[str] = "IPUT_PlanarProjection"

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """ツール UI を初期化し、投影方向の選択と実行操作をまとめる。

        Args:
            parent: 親にする Qt ウィジェット。
        """
        super().__init__(parent or self._maya_main_window())
        self.setWindowTitle(self.label)
        self.setObjectName(self.window_object_name)
        self.setWindowFlags(QtCore.Qt.Window)
        self.resize(380, 104)
        self.setMinimumWidth(360)
        self.axis_combo = QtWidgets.QComboBox()
        self.direction_combo = QtWidgets.QComboBox()
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        """方向選択と実行ボタンを、他ツールと近い余白と高さで構築する。"""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)
        root.addLayout(self._create_direction_row())
        self.apply_button = QtWidgets.QPushButton("Apply")
        self.apply_button.setMinimumHeight(34)
        self.apply_button.setDefault(False)
        self.apply_button.setAutoDefault(False)
        self.apply_button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        root.addWidget(self.apply_button)

    def _create_direction_row(self) -> QtWidgets.QHBoxLayout:
        """投影軸と符号をコンボボックスで選べる一行 UI を作成する。

        Returns:
            QtWidgets.QHBoxLayout: 投影方向選択行。
        """
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        label = QtWidgets.QLabel("Direction:")
        label.setFixedWidth(84)
        label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.axis_combo.setMinimumHeight(28)
        self.axis_combo.addItems(["X", "Y", "Z"])
        self.axis_combo.setCurrentText("X")
        self.direction_combo.setMinimumHeight(28)
        self.direction_combo.addItems(["+", "-"])
        self.direction_combo.setCurrentText("-")
        self.direction_combo.setFixedWidth(54)
        layout.addWidget(label)
        layout.addWidget(self.axis_combo, 1)
        layout.addWidget(self.direction_combo)
        return layout

    def _connect_signals(self) -> None:
        """UI 操作を投影実行へ接続する。"""
        self.apply_button.clicked.connect(self._execute_projection)

    def _selected_axis(self) -> str:
        """現在選択されている投影軸を返し、未選択時は既定の X を使う。

        Returns:
            str: X、Y、Z のいずれか。
        """
        return self.axis_combo.currentText()

    def _selected_direction(self) -> str:
        """現在選択されている投影方向を返し、未選択時は既定の - を使う。

        Returns:
            str: + または -。
        """
        return self.direction_combo.currentText()

    def _execute_projection(self) -> None:
        """UI で選ばれた方向を使い、現在選択 UV shell へ Planar Projection を適用する。"""
        PlanarProjectionService.execute(self._selected_axis(), self._selected_direction())

    @staticmethod
    def _maya_main_window() -> QtWidgets.QWidget | None:
        """Maya のメインウィンドウを取得し、ツールを Maya と同じ親子関係で表示する。

        Returns:
            QtWidgets.QWidget | None: Maya メインウィンドウ。取得できない場合は None。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @classmethod
    def create_widget(cls) -> "PlanarProjectionTool":
        """Manager から開かれる QDialog インスタンスを作成する。

        Returns:
            PlanarProjectionTool: 作成したツール UI。
        """
        return cls(parent=cls._maya_main_window())
