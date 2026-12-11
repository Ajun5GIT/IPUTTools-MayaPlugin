"""SimilarUVShellSelector UI で使う小さな widget を提供する。"""

from __future__ import annotations

from PySide6 import QtWidgets
from IPUTToolsManager.numeric_input import DragLabel


class CriteriaRow(QtWidgets.QWidget):
    """類似判定条件の checkbox と spinbox をまとめる widget。"""

    def __init__(self, label: str, spinbox: QtWidgets.QAbstractSpinBox, parent: QtWidgets.QWidget | None = None) -> None:
        """CriteriaRow を初期化する。

        Args:
            label: checkbox に表示する文字列。
            spinbox: 許容値を入力する spinbox。
            parent: 親 widget。
        """
        super().__init__(parent)
        self.checkbox: QtWidgets.QCheckBox = QtWidgets.QCheckBox()
        self.checkbox.setAccessibleName(label)
        self.spinbox: QtWidgets.QAbstractSpinBox = spinbox
        self.name_label: DragLabel = DragLabel(label, spinbox)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.checkbox)
        layout.addWidget(self.name_label, 1)
        layout.addWidget(self.spinbox, 0)
        self.checkbox.toggled.connect(self._on_toggled)

    def _on_toggled(self, checked: bool) -> None:
        """checkbox 状態に合わせて spinbox の有効状態を切り替える。

        Args:
            checked: checkbox の現在状態。
        """
        self.spinbox.setEnabled(checked)
        self.name_label.setEnabled(checked)

    def apply_state(self, checked: bool, value: float) -> None:
        """checkbox と spinbox の値を反映する。

        Args:
            checked: checkbox を有効にする場合は True。
            value: spinbox に設定する値。
        """
        self.checkbox.setChecked(checked)
        self.spinbox.setValue(value)
        self._on_toggled(checked)

    def is_checked(self) -> bool:
        """checkbox が有効かを返す。

        Returns:
            bool : checkbox が checked の場合は True。
        """
        return self.checkbox.isChecked()

    def value(self) -> float:
        """spinbox の値を返す。

        Returns:
            float : 現在の tolerance 値。
        """
        return self.spinbox.value()
