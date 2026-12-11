"""のこぎり波の入力タブを定義する。"""

from __future__ import annotations

from typing import ClassVar

from PySide6 import QtCore, QtWidgets
from IPUTToolsManager.numeric_input import SelectAllDoubleSpinBox

from ..widgets import FormWidgets


class SawTab(QtWidgets.QWidget):
    """のこぎり波に必要な左右傾斜と高さを入力するタブ。"""

    left_slope_spin: SelectAllDoubleSpinBox
    right_slope_spin: SelectAllDoubleSpinBox
    height_spin: SelectAllDoubleSpinBox

    changed: ClassVar[QtCore.Signal] = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None, field_width: int = 120) -> None:
        """波形固有の入力だけを受け持ち、共通の数値操作と変更通知を利用できるようにする。

        Args:
            parent: 親ウィジェット。
            field_width: 入力欄に与える固定幅。
        """
        super().__init__(parent)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignHCenter)
        form_host = QtWidgets.QWidget()
        layout = QtWidgets.QFormLayout(form_host)
        layout.setRowWrapPolicy(QtWidgets.QFormLayout.DontWrapRows)
        layout.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        layout.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)

        self.left_slope_spin = SelectAllDoubleSpinBox()
        self.left_slope_spin.setRange(-100.0, 100.0)
        self.left_slope_spin.setDecimals(3)
        self.left_slope_spin.setSingleStep(0.1)
        self.left_slope_spin.setValue(1.0)

        self.right_slope_spin = SelectAllDoubleSpinBox()
        self.right_slope_spin.setRange(-100.0, 100.0)
        self.right_slope_spin.setDecimals(3)
        self.right_slope_spin.setSingleStep(0.1)
        self.right_slope_spin.setValue(1.0)

        self.height_spin = SelectAllDoubleSpinBox()
        self.height_spin.setRange(0.01, 100.0)
        self.height_spin.setDecimals(3)
        self.height_spin.setSingleStep(0.1)
        self.height_spin.setValue(1.0)

        FormWidgets.add_drag_spin_row(layout, "左斜辺", self.left_slope_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "右斜辺", self.right_slope_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "高さ", self.height_spin, field_width)

        for widget in (self.left_slope_spin, self.right_slope_spin, self.height_spin):
            widget.valueChanged.connect(self.changed)
        outer.addWidget(form_host)

    def params(self) -> dict[str, float]:
        """プレビューと生成へ同じ入力を渡せるよう、ウィジェットを含まない値の辞書にまとめる。

        Returns:
            dict[str, float]: 左斜辺、右斜辺、高さ。
        """
        return {
            "left_slope": self.left_slope_spin.value(),
            "right_slope": self.right_slope_spin.value(),
            "height": self.height_spin.value(),
        }

    def set_params(self, params: dict[str, float | int | bool]) -> None:
        """操作点とUndoからの値を入力欄へ戻し、中間状態を生成せず変更通知を一度にまとめる。

        Args:
            params: 更新するのこぎり波パラメータ。
        """
        if "left_slope" in params:
            FormWidgets.set_value(self.left_slope_spin, float(params["left_slope"]))
        if "right_slope" in params:
            FormWidgets.set_value(self.right_slope_spin, float(params["right_slope"]))
        if "height" in params:
            FormWidgets.set_value(self.height_spin, float(params["height"]))
        self.changed.emit()
