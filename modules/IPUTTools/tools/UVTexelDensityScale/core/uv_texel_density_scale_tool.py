"""共通の起動契約に従い、UV配置の関係を保った密度調整画面を提供する。"""

from __future__ import annotations

from typing import ClassVar

from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.numeric_input import DragLabel, SelectAllDoubleSpinBox, SelectAllSpinBox

from .models import ToolSettings
from PySide6 import QtCore, QtWidgets
from .runtime import MayaQt
from .scaler import UVTexelDensityScaler


class UVTexelDensityScaleTool(QtWidgets.QDialog, ToolBase):
    """選択UVシェルを指定Texel Densityへスケールするダイアログ。"""

    settings: ToolSettings
    scaler: UVTexelDensityScaler

    label: ClassVar[str] = 'UV Texel Density Scale'
    category: ClassVar[str] = 'UV'
    description: ClassVar[str] = 'Scale UV Texel Density While Preserving Layout'
    icon_name: ClassVar[str] = 'icon.png'
    shelf_label: ClassVar[str] = 'Texel'
    shelf_order: ClassVar[int] = 10

    def __init__(self, parent: QtWidgets.QWidget | None = None, settings: ToolSettings | None = None) -> None:
        """UIと実行サービスを初期化する。

        Args:
            parent: Mayaメインウィンドウなどの親ウィジェット。
            settings: UI初期値と実行設定。Noneなら標準設定を使う。
        """
        super().__init__(parent)
        self.settings = settings or ToolSettings()
        self.scaler = UVTexelDensityScaler(self.settings)
        self.target_density_spin: QtWidgets.QDoubleSpinBox
        self.map_size_spin: QtWidgets.QSpinBox
        self.apply_button: QtWidgets.QPushButton

        self.setObjectName(self.settings.window_object_name)
        self.setWindowTitle(self.label)
        self.setMinimumWidth(330)
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowMinMaxButtonsHint)
        self._build_ui()

    def _build_ui(self) -> None:
        """Texel Densityとマップサイズを入力するUIを組み立てる。"""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        form = QtWidgets.QFormLayout()
        form.setLabelAlignment(QtCore.Qt.AlignLeft)
        form.setFormAlignment(QtCore.Qt.AlignTop)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.ExpandingFieldsGrow)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)

        self.target_density_spin = SelectAllDoubleSpinBox()
        self.target_density_spin.setDecimals(4)
        self.target_density_spin.setRange(0.0001, 999999.0)
        self.target_density_spin.setSingleStep(0.1)
        self.target_density_spin.setValue(float(self.settings.default_target_density))
        self.target_density_spin.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        self.map_size_spin = SelectAllSpinBox()
        self.map_size_spin.setRange(1, 65536)
        self.map_size_spin.setSingleStep(128)
        self.map_size_spin.setValue(int(self.settings.default_map_size))
        self.map_size_spin.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        density_label = DragLabel("Target Texel Density", self.target_density_spin)
        map_label = DragLabel("Map Size", self.map_size_spin)
        map_label.base_sensitivity = 1.0
        form.addRow(density_label, self.target_density_spin)
        form.addRow(map_label, self.map_size_spin)
        root.addLayout(form)

        self.apply_button = QtWidgets.QPushButton("Apply Texel Density Scale")
        self.apply_button.clicked.connect(self.on_apply)
        root.addWidget(self.apply_button)

    def on_apply(self) -> None:
        """UIの入力値でTexel Density調整を実行する。"""
        self.scaler.apply(target_density=float(self.target_density_spin.value()), map_size=int(self.map_size_spin.value()))

    @classmethod
    def before_open(cls) -> None:
        """既存ウィンドウを閉じて多重起動を防ぐ。"""
        active_settings = ToolSettings()
        app = QtWidgets.QApplication.instance()

        if app is not None:
            for widget in app.allWidgets():
                if widget.objectName() == active_settings.window_object_name:
                    widget.close()
                    widget.deleteLater()

    @classmethod
    def create_widget(cls) -> "UVTexelDensityScaleTool":
        """ToolBaseから呼び出されるウィジェット生成処理を提供する。

        Returns:
            UVTexelDensityScaleTool : Mayaメインウィンドウを親にしたツールUI。
        """
        return cls(parent=MayaQt.main_window(), settings=ToolSettings())
