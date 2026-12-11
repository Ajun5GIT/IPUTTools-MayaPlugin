"""チェック結果ラベル UI モジュール.

このモジュールは、検証チェックの状態に応じてラベルのテキスト・背景色・フォント色を更新する
`ValidationResultWidget` クラスを提供します。

Example:
    >>> widget = ValidationResultWidget()
    >>> widget._set_state(ValidationState.SUCCESS)
"""

from __future__ import annotations

from PySide6 import QtWidgets, QtCore
from .validation_result import ValidationState, STATE_DESIGN

class ValidationResultWidget(QtWidgets.QWidget):
    """検証結果を表示するラベル付きウィジェット.

    検証状態に応じてラベルのテキスト・背景色・フォント色を変更します。

    Attributes:
        label (QtWidgets.QLabel): 検証状態テキストを表示するラベル。
        state (ValidationState): 現在の検証状態。
    """

    label: QtWidgets.QLabel
    state: ValidationState

    def __init__(self, parent: QtWidgets.QWidget = None) -> None:
        """ValidationResultWidget の初期化.

        Args:
            parent: 親ウィジェット。

        Notes:
            初期状態では `ValidationState.PENDING` が設定されます。
        """
        super().__init__(parent)

        self.label = QtWidgets.QLabel()
        self.label.setAlignment(QtCore.Qt.AlignCenter)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)

        self.state = ValidationState.PENDING
        self._set_state(self.state)

    def _set_state(self, new_state: ValidationState) -> None:
        """状態を更新して UI に反映する.

        Args:
            new_state: 新しいチェック状態。

        Notes:
            内部で `STATE_DESIGN` からデザインを取得し `_update_ui` を呼び出します。
        """
        self.state = new_state
        new_design = STATE_DESIGN[new_state]
        self._update_ui(new_design.text, new_design.bg_color, new_design.font_color)

    def _update_ui(self, text: str, bg_color: str, font_color: str) -> None:
        """ラベルと背景スタイルを更新する.

        Args:
            text: 表示する文字列。
            bg_color: 背景色の CSS カラーコード。
            font_color: フォント色の CSS カラーコード。

        Notes:
            ラベル文字列と色を更新し、ウィジェット背景の色・角丸スタイルを適用します。
        """
        self.label.setText(text)
        self.label.setStyleSheet(
            f"font-weight: bold; color: {font_color};"
        )
        self.setStyleSheet(f"""
            background-color: {bg_color};
            border-radius: 6px;
        """)
