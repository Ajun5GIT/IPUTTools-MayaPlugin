"""AssetValidationTab モジュール.

Maya Asset Checker の「検証タブ」UI定義。
検証テーブル・統計フィルタ・詳細パネルを統合管理します。

Example:
    >>> tab = AssetValidationTab(validators=my_validators)
    >>> tab.show()
"""

from __future__ import annotations
from collections.abc import Callable
from PySide6 import QtWidgets, QtCore
from IPUTToolsManager.errors import ErrorReporter

from .validation_result import ValidationResult, ValidationState
from ..checker_base import CheckDetail, CheckerBase
from .asset_validation_tab_footer import AssetValidationTabFooter, FilterMode
from .asset_validation_row import ValidationRow
from .detail_panel import DetailPanel


class AssetValidationTab(QtWidgets.QWidget):
    """アセット検証タブ（メインUIクラス）."""

    validators: list[CheckerBase]
    log_callback: Callable[[str, str], None] | None
    h_splitter: QtWidgets.QSplitter
    left_widget: QtWidgets.QWidget
    detail_panel: DetailPanel
    sub_footer: AssetValidationTabFooter
    table: QtWidgets.QTableWidget

    def __init__(self, validators: list[CheckerBase] | None = None, parent: QtWidgets.QWidget | None = None, log_callback: Callable[[str, str], None] | None = None) -> None:
        """初期化.

        Args:
            validators: バリデーションを実行するクラスのリスト。
            parent: 親ウィジェット。
            log_callback: 検証結果ログを出力するコールバック。
        """
        super().__init__(parent)
        self.validators = validators or []
        self.rows: list[ValidationRow] = []
        self.log_callback = log_callback

        self._build_ui()

    def _build_ui(self) -> None:
        """メインスプリッターとペイン全体を構築.
        """
        self.h_splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.h_splitter.setChildrenCollapsible(False)
        self.h_splitter.setHandleWidth(4)

        self._create_left_panel()
        self._create_right_panel()
        self._configure_splitter()

    def _create_left_panel(self) -> None:
        """左ペイン（テーブル＋フッター）を構築.
        """
        self.left_widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(self.left_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._create_table(layout)
        self._create_footer(layout)

        self.h_splitter.addWidget(self.left_widget)

    def _create_right_panel(self) -> None:
        """右ペイン（詳細パネル）を構築.
        """
        self.detail_panel = DetailPanel(self)
        self.h_splitter.addWidget(self.detail_panel)

    def _create_footer(self, layout: QtWidgets.QVBoxLayout) -> None:
        """サブフッター（統計・フィルタ）を作成しレイアウトに追加.

        Args:
            layout: フッターを追加する親レイアウト。
        """
        self.sub_footer = AssetValidationTabFooter(
            on_filter_changed=self._apply_filter,
            on_validate_all=self.run_all_validations,
        )
        layout.addWidget(self.sub_footer, 0)
        self._update_statistics()

    def _configure_splitter(self) -> None:
        """スプリッター設定とレイアウト配置.
        """
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.h_splitter)

        self.h_splitter.setStretchFactor(0, 0)
        self.h_splitter.setStretchFactor(1, 1)
        self.left_widget.setMinimumWidth(200)
        self.detail_panel.setMinimumWidth(150)

    def _create_table(self, layout: QtWidgets.QVBoxLayout) -> None:
        """検証結果テーブルを生成して追加.

        Args:
            layout: テーブルを追加する親レイアウト。
        """
        self.table = QtWidgets.QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["項目", "実行", "結果", "詳細"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)

        self.table.setShowGrid(True)
        self.table.setGridStyle(QtCore.Qt.SolidLine)
        self.table.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.table.setFrameShadow(QtWidgets.QFrame.Sunken)
        self.table.setStyleSheet("""
            QTableWidget { gridline-color: #555555; }
            QTableWidget::item { padding: 0; margin: 0; border: none; }
        """)
        self.table.setMinimumWidth(200)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for i in range(1, 4):
            header.setSectionResizeMode(i, QtWidgets.QHeaderView.Interactive)
        header.setMinimumSectionSize(50)
        self.table.setColumnWidth(1, 80)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 100)

        layout.addWidget(self.table)
        self._setup_rows(self.validators)

    def _setup_rows(self, validators: list[CheckerBase]) -> None:
        """テーブル行を検証リストから生成.

        Args:
            validators: バリデータのリスト。
        """
        self.table.clearContents()
        self.table.setRowCount(len(validators))
        self.rows.clear()
        for i, v in enumerate(validators):
            self.rows.append(
                ValidationRow(
                    self.table, i, v,
                    run_callback=self._run_validation,
                    detail_callback=self._show_detail_panel
                )
            )
        if hasattr(self, 'sub_footer'):
            self._update_statistics()

    def _run_validation(self, row: int) -> None:
        """指定行のバリデーションを実行.

        Args:
            row: 実行対象の行番号。
        """
        result = self._execute_validator(row)
        self.rows[row].result = result
        self.rows[row].status_label._set_state(result.state)
        self.rows[row].detail_button.setEnabled(True)
        self._update_statistics()
        self._refresh_detail_panel_if_current(row)

        level = "warning" if result.state == ValidationState.FAIL else "info"
        if result.state == ValidationState.ERROR:
            level = "error"
        self._emit_log(f"[{result.state.name}] {self.validators[row].name}", level)

    def _refresh_detail_panel_if_current(self, row: int) -> None:
        """詳細を表示中の検証が更新されたとき、その画面にも最新結果を反映する。

        Args:
            row: 再検証した行番号。
        """
        if self.detail_panel.current_row_index != row:
            return
        result = self.rows[row].result
        self.detail_panel.populate(result.state, result.details, row, self)

    def _emit_log(self, text: str, level: str = "info") -> None:
        """分類ごとの結果を、画面所有者が指定した共通ログへ送信する。

        Args:
            text: 結果や失敗内容。
            level: ログの重要度。
        """
        if not self.log_callback:
            return
        self.log_callback(text, level)

    def _execute_validator(self, row: int) -> ValidationResult:
        """バリデータを安全に実行.

        Args:
            row: 実行対象の行番号。

        Returns:
            ValidationResult: 実行結果。
        """
        v = self.validators[row]
        self.rows[row].status_label._set_state(ValidationState.PENDING)
        try:
            return v.execute()
        except Exception as e:
            ErrorReporter.report_exception("IPUT Tools Error", f"Asset Checker の「{v.name}」を検証できませんでした。", e)
            return ValidationResult(
                ValidationState.ERROR, "検証処理エラー",
                [CheckDetail(asset=getattr(v, "asset", "Unknown"),
                        issue=f"バリデーション中に例外: {e}",
                        checker=v,
                        targets=[getattr(v, "asset", "Unknown")])]
            )

    def run_all_validations(self) -> None:
        """全検証を一括実行.
        """
        for r in range(self.table.rowCount()):
            self._run_validation(r)

    def _show_detail_panel(self, row: int) -> None:
        """指定行の詳細を右パネルに表示.

        Args:
            row: 詳細表示対象の行番号。
        """
        res = self.rows[row].result
        self.detail_panel.populate(res.state, res.details, row, self)

        for r in self.rows:
            r.detail_button.setStyleSheet("")

        self.rows[row].detail_button.setStyleSheet("""
            QPushButton {
                font-weight: bold;
                background-color: palette(highlight);
                color: palette(highlighted-text);
            }
        """)

    def _apply_filter(self, _: object = None) -> None:
        """選択されたフィルタに基づいて行の表示を制御.

        Args:
            _: 未使用（フィルタ変更イベント用）。
        """
        modes = self.sub_footer.selected_filter_modes()
        for r, row in enumerate(self.rows):
            st = row.result.state
            visible = (
                    (st == ValidationState.PENDING and FilterMode.PENDING in modes) or
                    (st == ValidationState.SUCCESS and FilterMode.SUCCESS in modes) or
                    (st in (ValidationState.FAIL, ValidationState.ERROR) and FilterMode.FAIL in modes)
            )
            self.table.setRowHidden(r, not visible)

    def _update_statistics(self) -> None:
        """統計情報を集計してサブフッターへ反映.
        """
        pending = 0
        success = 0
        fail = 0

        for row in self.rows:
            if row.result.state == ValidationState.PENDING:
                pending += 1
            elif row.result.state == ValidationState.SUCCESS:
                success += 1
            elif row.result.state in (ValidationState.FAIL, ValidationState.ERROR):
                fail += 1

        self.sub_footer.update_statistics(pending, success, fail)
