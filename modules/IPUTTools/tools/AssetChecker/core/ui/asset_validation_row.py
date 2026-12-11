"""ValidationRow: テーブル1行分のUI要素.

このモジュールは、各バリデーション行のUI部品をまとめて構築する
`ValidationRow` クラスを提供します。
"""
from __future__ import annotations

from collections.abc import Callable
from PySide6 import QtWidgets, QtCore
from .validation_result import ValidationResult, ValidationState
from .validation_result_label import ValidationResultWidget
from ..checker_base import CheckDetail, CheckerBase

class ValidationRow:
    """テーブル1行分のUI要素をまとめるクラス.

    バリデーション名、実行ボタン、結果表示ウィジェット、詳細ボタンなど、
    各セルを生成してテーブルに配置します。

    Attributes:
        result (ValidationResult): 現在のバリデーション結果。
        name (str): バリデーション名。
        status_label (ValidationResultWidget): 結果表示用のカスタムウィジェット。
        detail_button (QtWidgets.QPushButton): 詳細ダイアログ表示用のボタン。
    """

    result: ValidationResult
    name: str
    status_label: ValidationResultWidget
    detail_button: QtWidgets.QPushButton

    def __init__(self, table: QtWidgets.QTableWidget, row_index: int, validator: CheckerBase, run_callback: Callable[[int], None], detail_callback: Callable[[int], None]) -> None:
        """行のUIを構築する.

        Args:
            table: 対象となるテーブルウィジェット。
            row_index: この行のインデックス。
            validator: 実行するバリデーションクラスのインスタンス。
            run_callback: 実行ボタン押下時に呼ばれるコールバック。
                行番号が引数として渡される。
            detail_callback: 詳細ボタン押下時に呼ばれるコールバック。
                行番号が引数として渡される。

        Notes:
            初期状態では `ValidationState.PENDING` の結果を持つ。
        """
        self.result = ValidationResult(
            ValidationState.PENDING, "未実行", [CheckDetail(asset="None", issue="まだ実行されていません。")]
        )
        self.name = validator.name

        self._create_name_cell(table, row_index, validator)
        self._create_execute_button(table, row_index, run_callback)
        self._create_status_cell(table, row_index)
        self._create_detail_button(table, row_index, detail_callback)

    def _create_name_cell(self, table: QtWidgets.QTableWidget, row_index: int, validator: CheckerBase) -> None:
        """バリデーション名セルを作成.

        Args:
            table: 配置先テーブル。
            row_index: 行インデックス。
            validator: バリデーション情報（名前やツールチップ）。

        """
        cell_widget = QtWidgets.QWidget()
        cell_layout = QtWidgets.QHBoxLayout(cell_widget)
        cell_layout.setContentsMargins(4, 0, 4, 0)
        cell_layout.setSpacing(0)

        name_label = QtWidgets.QLabel(validator.name)
        name_label.setToolTip(validator.tooltip or "")
        name_label.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred
        )
        name_label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)

        cell_layout.addWidget(name_label)
        table.setCellWidget(row_index, 0, cell_widget)

    def _create_execute_button(self, table: QtWidgets.QTableWidget, row_index: int, execute_callback: Callable[[int], None]) -> None:
        """バリデーション実行ボタンセルを作成.

        Args:
            table: 配置先テーブル。
            row_index: 行インデックス。
            execute_callback: 実行ボタン押下時のコールバック。
                行番号が引数として渡される。

        """
        cell_widget = QtWidgets.QWidget()
        cell_layout = QtWidgets.QHBoxLayout(cell_widget)
        cell_layout.setContentsMargins(2, 2, 2, 2)
        cell_layout.setSpacing(0)

        btn = QtWidgets.QPushButton("チェック")
        btn.clicked.connect(lambda: execute_callback(row_index))

        cell_layout.addWidget(btn)
        table.setCellWidget(row_index, 1, cell_widget)

    def _create_status_cell(self, table: QtWidgets.QTableWidget, row_index: int) -> None:
        """バリデーション結果表示セルを作成.

        初期状態では `ValidationState.PENDING` が設定される。

        Args:
            table: 配置先テーブル。
            row_index: 行インデックス。

        """
        cell_widget = QtWidgets.QWidget()
        cell_layout = QtWidgets.QHBoxLayout(cell_widget)
        cell_layout.setContentsMargins(2, 2, 2, 2)
        cell_layout.setSpacing(0)

        self.status_label = ValidationResultWidget()
        self.status_label._set_state(ValidationState.PENDING)

        cell_layout.addWidget(self.status_label)
        table.setCellWidget(row_index, 2, cell_widget)

    def _create_detail_button(self, table: QtWidgets.QTableWidget, row_index: int, detail_callback: Callable[[int], None]) -> None:
        """バリデーション詳細ボタンセルを作成.

        Args:
            table: 配置先テーブル。
            row_index: 行インデックス。
            detail_callback: 詳細ボタン押下時のコールバック。
                行番号が引数として渡される。

        """
        detail_btn = QtWidgets.QPushButton("詳細")
        detail_btn.clicked.connect(lambda: detail_callback(row_index))
        detail_btn.setEnabled(False)

        cell_widget = QtWidgets.QWidget()
        cell_layout = QtWidgets.QHBoxLayout(cell_widget)
        cell_layout.setContentsMargins(2, 2, 2, 2)
        cell_layout.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        cell_layout.addWidget(detail_btn)
        table.setCellWidget(row_index, 3, cell_widget)

        self.detail_button = detail_btn
