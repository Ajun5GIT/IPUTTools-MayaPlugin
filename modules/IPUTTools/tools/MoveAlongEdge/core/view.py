"""Mayaコマンドから独立した、Move Along Edgeの入力画面を構成する。"""

from __future__ import annotations

from typing import ClassVar
from PySide6 import QtCore, QtWidgets

from IPUTToolsManager.numeric_input import LabelValueRow, SelectAllDoubleSpinBox


class MoveAlongEdgeView(QtWidgets.QWidget):
    """共通の数値部品を利用し、参照表示・表示設定・移動入力を並べる。"""

    BUTTON_HEIGHT: ClassVar[int] = 36
    FIELD_HEIGHT: ClassVar[int] = 30
    MAXIMUM_WIDGET_HEIGHT: ClassVar[int] = 16777215

    def __init__(self, parent: QtWidgets.QWidget, multiplier: float) -> None:
        """操作の接続前に、全入力欄と初期状態を用意する。

        Args:
            parent: 画面を所有するツールダイアログ。
            multiplier: 保存済みの移動量ドラッグ感度。
        """
        super().__init__(parent)
        self.edge_value: QtWidgets.QLabel = self._value_label("---")
        self.direction_value: QtWidgets.QLabel = self._value_label("X 0.000   Y 0.000   Z 0.000")
        self.guide_chk: QtWidgets.QCheckBox = QtWidgets.QCheckBox("Viewport Guide")
        self.guide_chk.setChecked(True)
        self.guide_size_spin: SelectAllDoubleSpinBox = self._spin(0.1, 1000.0, 2, 1.0)
        self.guide_size_row: LabelValueRow = LabelValueRow("Guide Size", self.guide_size_spin, label_width=100)
        self.drag_multiplier: SelectAllDoubleSpinBox = self._spin(0.001, 1000000.0, 3, multiplier)
        self.drag_multiplier.setSuffix(" ×")
        self.amount_spin: SelectAllDoubleSpinBox = self._spin(-100000.0, 100000.0, 3, 0.0)
        self.amount_row: LabelValueRow = LabelValueRow("Amount", self.amount_spin, label_width=76)
        self.load_btn: QtWidgets.QPushButton = QtWidgets.QPushButton("Load Reference Edge")
        self.reset_btn: QtWidgets.QPushButton = QtWidgets.QPushButton("Reset")
        self.reset_btn.setToolTip("参照を解除し、移動量の表示を0に戻します。メッシュの移動は戻しません。")
        self.ui_group: QtWidgets.QGroupBox = QtWidgets.QGroupBox("UI")
        self.ui_content: QtWidgets.QWidget = QtWidgets.QWidget()
        self._build_layout()

    def _build_layout(self) -> None:
        """参照の確認から移動へ進む配置を作り、表示設定だけを折りたたむ。"""
        main = QtWidgets.QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(6)
        reference = QtWidgets.QGroupBox("Reference Edge")
        reference_layout = QtWidgets.QVBoxLayout(reference)
        reference_layout.addWidget(LabelValueRow("Edge", self.edge_value, label_width=76))
        reference_layout.addWidget(LabelValueRow("Direction", self.direction_value, label_width=76))
        main.addWidget(reference)
        self.ui_group.setCheckable(True)
        ui_layout = QtWidgets.QVBoxLayout(self.ui_group)
        content_layout = QtWidgets.QVBoxLayout(self.ui_content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addWidget(self.guide_chk)
        content_layout.addWidget(self.guide_size_row)
        content_layout.addWidget(LabelValueRow("Drag Multiplier", self.drag_multiplier, label_width=100))
        ui_layout.addWidget(self.ui_content)
        self.ui_group.toggled.connect(self._toggle_ui)
        self.ui_group.setChecked(False)
        main.addWidget(self.ui_group)
        movement = QtWidgets.QGroupBox("Movement")
        movement_layout = QtWidgets.QVBoxLayout(movement)
        movement_layout.addWidget(self.amount_row)
        main.addWidget(movement)
        buttons = QtWidgets.QHBoxLayout()
        for button in (self.load_btn, self.reset_btn):
            button.setMinimumHeight(self.BUTTON_HEIGHT)
            button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            buttons.addWidget(button, 1)
        main.addLayout(buttons)

    def _toggle_ui(self, checked: bool) -> None:
        """表示設定の余白も取り除き、折りたたんだ高さまでウィンドウを縮める。

        Args:
            checked: 表示設定を展開する場合はTrue。
        """
        self.ui_content.setVisible(checked)
        self.ui_group.setMaximumHeight(self.MAXIMUM_WIDGET_HEIGHT if checked else self.ui_group.fontMetrics().height() + 16)
        self.ui_group.updateGeometry()
        self.layout().activate()
        parent = self.parentWidget()
        if parent is not None and parent.layout() is not None:
            parent.layout().activate()
            parent.resize(parent.width(), parent.sizeHint().height())

    @classmethod
    def _value_label(cls, text: str) -> QtWidgets.QLabel:
        """入力欄と区別できる状態表示を作り、長い名前も選択・確認できるようにする。

        Args:
            text: 初期表示。

        Returns:
            QtWidgets.QLabel: 高さを統一した参照情報の表示欄。
        """
        label = QtWidgets.QLabel(text)
        label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        label.setMinimumHeight(cls.FIELD_HEIGHT)
        label.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        label.setStyleSheet("QLabel {background:#3f3f3f;color:#e6e6e6;padding:0 8px;border:1px solid #565656;border-radius:2px;}")
        return label

    @staticmethod
    def _spin(minimum: float, maximum: float, decimals: int, value: float) -> SelectAllDoubleSpinBox:
        """手入力は確定時、矢印は即時に値を通知する共通の数値欄を作る。

        Args:
            minimum: 入力できる最小値。
            maximum: 入力できる最大値。
            decimals: 小数点以下の桁数。
            value: 初期値。

        Returns:
            SelectAllDoubleSpinBox: 範囲と確定方法を設定した数値欄。
        """
        spin = SelectAllDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(0.1)
        spin.setValue(value)
        spin.setKeyboardTracking(False)
        return spin
