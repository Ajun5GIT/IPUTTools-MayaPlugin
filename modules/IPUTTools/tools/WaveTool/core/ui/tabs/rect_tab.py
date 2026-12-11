"""矩形波の入力タブを定義する。"""

from __future__ import annotations

from typing import ClassVar

from PySide6 import QtCore, QtWidgets
from IPUTToolsManager.numeric_input import SelectAllDoubleSpinBox

from ..widgets import FormWidgets


class RectTab(QtWidgets.QWidget):
    """矩形波に必要な幅、高さ、終端設定を入力するタブ。"""

    width_top_spin: SelectAllDoubleSpinBox
    width_bottom_spin: SelectAllDoubleSpinBox
    height_spin: SelectAllDoubleSpinBox
    close_end_check: QtWidgets.QCheckBox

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

        self.width_top_spin = SelectAllDoubleSpinBox()
        self.width_top_spin.setRange(0.01, 100.0)
        self.width_top_spin.setSingleStep(0.1)
        self.width_top_spin.setValue(1.0)

        self.width_bottom_spin = SelectAllDoubleSpinBox()
        self.width_bottom_spin.setRange(0.01, 100.0)
        self.width_bottom_spin.setSingleStep(0.1)
        self.width_bottom_spin.setValue(1.0)

        self.height_spin = SelectAllDoubleSpinBox()
        self.height_spin.setRange(0.01, 100.0)
        self.height_spin.setSingleStep(0.1)
        self.height_spin.setValue(1.0)

        self.close_end_check = QtWidgets.QCheckBox()
        self.close_end_check.setChecked(True)

        FormWidgets.add_drag_spin_row(layout, "上の幅", self.width_top_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "下の幅", self.width_bottom_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "高さ", self.height_spin, field_width)
        layout.addRow("終端を閉じる", FormWidgets.right_aligned(self.close_end_check, field_width))

        for widget in (self.width_top_spin, self.width_bottom_spin, self.height_spin):
            widget.valueChanged.connect(self.changed)
        self.close_end_check.stateChanged.connect(self.changed)
        outer.addWidget(form_host)

    def params(self) -> dict[str, float | bool]:
        """プレビューと生成へ同じ入力を渡せるよう、ウィジェットを含まない値の辞書にまとめる。

        Returns:
            dict[str, float | bool]: 矩形波の上幅、下幅、高さ、終端設定。
        """
        return {
            "width_top": self.width_top_spin.value(),
            "width_bottom": self.width_bottom_spin.value(),
            "height": self.height_spin.value(),
            "close_end": self.close_end_check.isChecked(),
        }

    def set_params(self, params: dict[str, float | int | bool]) -> None:
        """操作点とUndoからの値を入力欄へ戻し、中間状態を生成せず変更通知を一度にまとめる。

        Args:
            params: 更新する矩形波パラメータ。
        """
        if "width_top" in params:
            FormWidgets.set_value(self.width_top_spin, float(params["width_top"]))
        if "width_bottom" in params:
            FormWidgets.set_value(self.width_bottom_spin, float(params["width_bottom"]))
        if "height" in params:
            FormWidgets.set_value(self.height_spin, float(params["height"]))
        if "close_end" in params:
            FormWidgets.set_value(self.close_end_check, bool(params["close_end"]))
        self.changed.emit()
