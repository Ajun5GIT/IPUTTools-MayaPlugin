"""Wave Toolのレイアウトを保ち、共通数値入力をフォームへ組み込む。"""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets
from IPUTToolsManager.numeric_input import DragLabel


class FormWidgets:
    """各波形タブで同じ幅と操作を持つ入力行を組み立てる。"""

    @staticmethod
    def set_value(widget: QtWidgets.QAbstractSpinBox | QtWidgets.QCheckBox, value: float | int | bool) -> None:
        """複数項目の復元中に再生成を発生させず、元のシグナル停止状態も保つ。

        Args:
            widget: 数値または終端設定を復元する入力部品。
            value: 入力欄へ反映する値。
        """
        with QtCore.QSignalBlocker(widget):
            if isinstance(widget, QtWidgets.QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QtWidgets.QSpinBox):
                widget.setValue(int(value))
            elif isinstance(widget, QtWidgets.QDoubleSpinBox):
                widget.setValue(float(value))
            else:
                raise TypeError(f"対応していない入力部品です: {type(widget).__name__}")

    @staticmethod
    def right_aligned(widget: QtWidgets.QWidget, field_width: int) -> QtWidgets.QWidget:
        """入力欄を右寄せして、異なるタブでも配置をそろえる。

        Args:
            widget: 配置する入力ウィジェット。
            field_width: 入力欄に与える固定幅。

        Returns:
            QtWidgets.QWidget: 右寄せレイアウトを持つラッパー。
        """
        widget.setFixedWidth(field_width)
        wrapper = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()
        layout.addWidget(widget)
        return wrapper

    @staticmethod
    def add_drag_spin_row(layout: QtWidgets.QFormLayout, label_text: str, spin_box: QtWidgets.QAbstractSpinBox, field_width: int) -> DragLabel:
        """ラベル選択とMaya内中ドラッグに対応した入力行を追加する。

        Args:
            layout: 行を追加するフォーム。
            label_text: 数値の意味を表す項目名。
            spin_box: ドラッグで変更する数値欄。
            field_width: 数値欄に確保する幅。

        Returns:
            DragLabel: 編集開始・更新・終了を通知するラベル。
        """
        label = DragLabel(label_text, spin_box)
        label.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        layout.addRow(label, FormWidgets.right_aligned(spin_box, field_width))
        return label
