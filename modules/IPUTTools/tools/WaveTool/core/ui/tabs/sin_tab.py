"""サイン風波形の入力タブを定義する。"""

from __future__ import annotations

from typing import ClassVar

from PySide6 import QtCore, QtWidgets
from IPUTToolsManager.numeric_input import SelectAllDoubleSpinBox, SelectAllSpinBox

from ..widgets import FormWidgets


class SinTab(QtWidgets.QWidget):
    """サイン風波形に必要な幅、高さ、分割、上部幅、曲率を入力するタブ。"""

    width_spin: SelectAllDoubleSpinBox
    height_spin: SelectAllDoubleSpinBox
    divisions_spin: SelectAllSpinBox
    flat_top_width_spin: SelectAllDoubleSpinBox
    edge_curvature_spin: SelectAllDoubleSpinBox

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

        self.width_spin = SelectAllDoubleSpinBox()
        self.width_spin.setRange(0.01, 100.0)
        self.width_spin.setSingleStep(0.1)
        self.width_spin.setValue(3.0)

        self.height_spin = SelectAllDoubleSpinBox()
        self.height_spin.setRange(0.01, 100.0)
        self.height_spin.setSingleStep(0.1)
        self.height_spin.setValue(1.0)

        self.divisions_spin = SelectAllSpinBox()
        self.divisions_spin.setRange(2, 200)
        self.divisions_spin.setValue(20)

        self.flat_top_width_spin = SelectAllDoubleSpinBox()
        self.flat_top_width_spin.setRange(0.0, 1.0)
        self.flat_top_width_spin.setDecimals(2)
        self.flat_top_width_spin.setSingleStep(0.05)
        self.flat_top_width_spin.setValue(0.0)

        self.edge_curvature_spin = SelectAllDoubleSpinBox()
        self.edge_curvature_spin.setRange(0.5, 10.0)
        self.edge_curvature_spin.setDecimals(1)
        self.edge_curvature_spin.setSingleStep(0.5)
        self.edge_curvature_spin.setValue(0.5)

        FormWidgets.add_drag_spin_row(layout, "幅", self.width_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "高さ", self.height_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "1ユニットの分割数", self.divisions_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "上部の幅", self.flat_top_width_spin, field_width)
        FormWidgets.add_drag_spin_row(layout, "曲率", self.edge_curvature_spin, field_width)

        for widget in (self.width_spin, self.height_spin, self.divisions_spin, self.flat_top_width_spin, self.edge_curvature_spin):
            widget.valueChanged.connect(self.changed)
        outer.addWidget(form_host)

    def params(self) -> dict[str, float | int]:
        """プレビューと生成へ同じ入力を渡せるよう、ウィジェットを含まない値の辞書にまとめる。

        Returns:
            dict[str, float | int]: 幅、高さ、分割数、上部幅、曲率。
        """
        return {
            "width": self.width_spin.value(),
            "height": self.height_spin.value(),
            "divisions_per_unit": self.divisions_spin.value(),
            "flat_top_width": self.flat_top_width_spin.value(),
            "edge_curvature": self.edge_curvature_spin.value(),
        }

    def set_params(self, params: dict[str, float | int | bool]) -> None:
        """操作点とUndoからの値を入力欄へ戻し、中間状態を生成せず変更通知を一度にまとめる。

        Args:
            params: 更新するサイン風波形パラメータ。
        """
        if "width" in params:
            FormWidgets.set_value(self.width_spin, float(params["width"]))
        if "height" in params:
            FormWidgets.set_value(self.height_spin, float(params["height"]))
        if "divisions_per_unit" in params:
            FormWidgets.set_value(self.divisions_spin, int(params["divisions_per_unit"]))
        if "flat_top_width" in params:
            FormWidgets.set_value(self.flat_top_width_spin, float(params["flat_top_width"]))
        if "edge_curvature" in params:
            FormWidgets.set_value(self.edge_curvature_spin, float(params["edge_curvature"]))
        self.changed.emit()
