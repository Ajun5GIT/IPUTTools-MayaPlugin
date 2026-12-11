"""DetailPanel モジュール.

Maya Asset Checker の右側に常設表示される「検証詳細」パネル。
Fail時の詳細リスト・フォーカス・修正処理を管理します。
"""
from __future__ import annotations

from typing import TYPE_CHECKING
from PySide6 import QtWidgets, QtCore, QtGui
from IPUTToolsManager.errors import ErrorReporter
from .validation_result import ValidationState
from ..checker_base import CheckDetail

if TYPE_CHECKING:
    from .asset_validation_tab import AssetValidationTab

class CheckBoxWithCheckmark(QtWidgets.QCheckBox):
    """✓マークを中央に描画するカスタムチェックボックス."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """初期化.

        Args:
            parent: 親ウィジェット。
        """
        super().__init__(parent)
        self.setFixedSize(80, 32)
        self.setChecked(True)
        self.setMouseTracking(True)
        self.setStyleSheet("""
            QCheckBox::indicator {
                width: 100%;
                height: 100%;
                background: transparent;
            }
        """)
        self.stateChanged.connect(self.update)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        """✓マーク描画処理.

        Args:
            event: ペイントイベント。
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        size = 22
        x = (self.width() - size) // 2
        y = (self.height() - size) // 2
        rect = QtCore.QRect(x, y, size, size)

        if not self.isEnabled():
            painter.fillRect(rect, QtGui.QColor("#202020"))
            painter.setPen(QtGui.QPen(QtGui.QColor("#555555"), 2))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 3, 3)
            painter.setPen(QtGui.QPen(QtGui.QColor("#666666"), 2))
            painter.drawLine(x + 6, y + size // 2, x + size - 6, y + size // 2)
            return

        bg_color = QtGui.QColor("#3a3a3a" if self.underMouse() else "#2a2a2a")
        border_color = QtGui.QColor("#aaaaaa" if self.underMouse() else "#888888")
        painter.fillRect(rect, bg_color)
        painter.setPen(QtGui.QPen(border_color, 2))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 3, 3)

        if self.isChecked():
            pen = QtGui.QPen(QtGui.QColor("#cccccc"), 2.5)
            pen.setCapStyle(QtCore.Qt.RoundCap)
            pen.setJoinStyle(QtCore.Qt.RoundJoin)
            painter.setPen(pen)
            path = QtGui.QPainterPath()
            path.moveTo(x + 6, y + 11)
            path.lineTo(x + 10, y + 15)
            path.lineTo(x + 17, y + 7)
            painter.drawPath(path)

class DetailPanel(QtWidgets.QWidget):
    """検証結果の詳細を表示する常設右パネル."""

    parent_tab: AssetValidationTab | None
    summary_label: QtWidgets.QLabel
    default_label: QtWidgets.QLabel
    table: QtWidgets.QTableWidget
    footer_container: QtWidgets.QWidget
    btn_fix_all: QtWidgets.QPushButton

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """初期化.

        Args:
            parent: 親ウィジェット。
        """
        super().__init__(parent)
        self.status: ValidationState | None = None
        self.details: list[CheckDetail] = []
        self.fix_checkboxes: list[tuple[QtWidgets.QCheckBox, CheckDetail]] = []
        self.current_row_index: int | None = None
        self.parent_tab = None
        self._build_ui()

    def _build_ui(self) -> None:
        """パネル全体を構築.
        """
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.summary_label = self._create_summary_label()
        self.default_label = self._create_default_label()
        self.table = self._create_table()
        self.footer_container = self._create_footer()

        layout.addWidget(self.default_label)
        layout.addWidget(self.table)
        layout.addWidget(self.footer_container)

    def _create_summary_label(self) -> QtWidgets.QLabel:
        """検証内容と対応方法を、結果一覧の前に表示できる欄を作る。

        Returns:
            QtWidgets.QLabel: 検証項目の概要を表示するラベル。
        """
        label = QtWidgets.QLabel("左の項目を選択すると、チェック内容と必要な対応が表示されます。")
        label.setWordWrap(True)
        label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        label.setContentsMargins(8, 8, 8, 8)
        label.setFixedHeight(44)
        label.setStyleSheet(
            "font-size: 10pt; color: #d0d0d0; background-color: #303030;"
            "border: 1px solid #555555; border-bottom: none;"
        )
        return label

    def _create_default_label(self) -> QtWidgets.QLabel:
        """初期表示ラベルを作成.

        Returns:
            QtWidgets.QLabel: 初期表示用のラベル。
        """
        label = QtWidgets.QLabel("左の項目を選択してください")
        label.setAlignment(QtCore.Qt.AlignCenter)
        label.setStyleSheet(
            "font-size: 11pt; color: #a0a0a0; background-color: #2a2a2a;"
            "border: 1px solid #555555;"
        )
        return label

    def _create_table(self) -> QtWidgets.QTableWidget:
        """詳細テーブルを作成.

        Returns:
            QtWidgets.QTableWidget: 詳細表示用のテーブル。
        """
        table = QtWidgets.QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["詳細", "対象", "修正"])
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(32)
        table.setShowGrid(True)
        table.setGridStyle(QtCore.Qt.SolidLine)

        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Interactive)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.Interactive)
        header.setMinimumSectionSize(50)
        table.setColumnWidth(1, 120)
        table.setColumnWidth(2, 80)

        table.setStyleSheet("""
            QTableWidget { gridline-color: #555555; }
            QTableWidget::item { padding: 0px; margin: 0px; border: none; }
        """)
        table.setFrameShape(QtWidgets.QFrame.StyledPanel)
        table.setFrameShadow(QtWidgets.QFrame.Sunken)
        table.hide()
        return table

    def _create_footer(self) -> QtWidgets.QWidget:
        """下部の「チェック項目の解決」ボタン領域を作成.

        Returns:
            QtWidgets.QWidget: フッター用のウィジェット。
        """
        container = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(container)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)

        footer = QtWidgets.QWidget()
        footer.setFixedHeight(40)
        btn_layout = QtWidgets.QHBoxLayout(footer)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(16)
        btn_layout.addStretch()

        self.btn_fix_all = QtWidgets.QPushButton("チェック項目の解決")
        self.btn_fix_all.clicked.connect(self._on_fix_all)
        btn_layout.addWidget(self.btn_fix_all)

        layout.addWidget(footer)
        container.hide()
        return container

    def populate(self, status: ValidationState, details: list[CheckDetail], row_index: int | None = None, parent_tab: AssetValidationTab | None = None) -> None:
        """状態に応じてパネル内容を更新.

        Args:
            status: バリデーションの状態。
            details: 詳細情報のリスト。
            row_index: 対象行のインデックス。
            parent_tab: 親タブウィジェット。
        """
        self.status = status
        self.details = details
        self.current_row_index = row_index
        self.parent_tab = parent_tab
        self.table.clearContents()
        self.fix_checkboxes.clear()

        self.default_label.hide()
        self.summary_label.hide()

        if status == ValidationState.ERROR:
            self.table.show()
            self.footer_container.hide()
            self._populate_table(details, interactive=False, summary="検証処理にエラーが発生しました。問題箇所の判定や自動修正は実行できません。")
            return
        if status == ValidationState.FAIL:
            self.table.show()
            has_fixable_detail = False
            for detail in details:
                if detail.can_fix:
                    has_fixable_detail = True
                    break
            self.footer_container.setVisible(has_fixable_detail)
            self._populate_table(
                details,
                interactive=True,
            )
        else:
            self.footer_container.hide()
            self.table.show()
            self._populate_table(
                [],
                interactive=False,
                summary="この項目はチェック条件を満たしています。追加の修正は必要ありません。",
            )

    def _populate_table(self, details: list[CheckDetail], interactive: bool = True, summary: str = "") -> None:
        """FAILテーブルを生成.

        Args:
            details: 詳細情報のリスト。
        """
        self.table.clearSpans()
        start_row = 1 if summary else 0
        self.table.setRowCount(len(details) + start_row)
        if summary:
            self.table.setSpan(0, 0, 1, self.table.columnCount())
            self.table.setRowHeight(0, 32)
            self.table.setCellWidget(0, 0, self._create_summary_cell(summary))
        for i, d in enumerate(details):
            row = i + start_row
            self.table.setRowHeight(row, 32)
            self.table.setCellWidget(row, 0, self._create_detail_cell(d))
            self.table.setCellWidget(row, 1, self._create_focus_cell(d) if interactive else self._create_asset_cell(d))
            self.table.setCellWidget(row, 2, self._create_fix_checkbox_cell(d) if interactive else self._create_disabled_cell())

    def _create_summary_cell(self, text: str) -> QtWidgets.QWidget:
        """問題の要点を、詳細表の一つのセルに読みやすく収める。

        Args:
            text: 問題の要点を示す説明文。

        Returns:
            QtWidgets.QWidget: 問題の要点を表示するセル。
        """
        label = QtWidgets.QLabel(text)
        label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        label.setStyleSheet("color: #dcdcdc; padding-left: 2px;")
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.addWidget(label)
        return container

    def _create_detail_cell(self, detail: CheckDetail) -> QtWidgets.QWidget:
        """詳細テキストセルを作成.

        Args:
            detail: 詳細情報。

        Returns:
            QtWidgets.QWidget: 詳細セル用のウィジェット。
        """
        label = QtWidgets.QLabel(detail.issue)
        label.setToolTip(detail.issue)
        label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        label.setStyleSheet("color: #dcdcdc; padding-left: 2px;")
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.addWidget(label)
        return container

    def _create_focus_cell(self, detail: CheckDetail) -> QtWidgets.QWidget:
        """フォーカスボタンセルを作成.

        Args:
            detail: 詳細情報。

        Returns:
            QtWidgets.QWidget: フォーカスボタンセル用のウィジェット。
        """
        btn = QtWidgets.QPushButton("フォーカス")
        btn.setToolTip(self._detail_target_tooltip(detail))
        btn.setText("フォーカス")
        btn.clicked.connect(lambda *args, det=detail: det.select())
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(btn)
        return container

    def _create_asset_cell(self, detail: CheckDetail) -> QtWidgets.QWidget:
        """編集操作と区別できる読み取り専用の対象名を表示する。

        Args:
            detail: 対象の情報を含む検証詳細。

        Returns:
            QtWidgets.QWidget: 対象名と完全パスを表示するセル。
        """
        label = QtWidgets.QLabel(self._detail_target_label(detail) or "-")
        label.setToolTip(self._detail_target_tooltip(detail))
        label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        label.setStyleSheet("color: #cfcfcf; padding-left: 2px;")
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.addWidget(label)
        return container

    def _create_disabled_cell(self) -> QtWidgets.QWidget:
        """利用できない操作を無効なセルとして示し、表の配置を維持する。

        Returns:
            QtWidgets.QWidget: 操作のないことを示すセル。
        """
        label = QtWidgets.QLabel("-")
        label.setAlignment(QtCore.Qt.AlignCenter)
        label.setStyleSheet("color: #707070;")
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(label)
        return container

    def _create_fix_checkbox_cell(self, detail: CheckDetail) -> QtWidgets.QWidget:
        """解決チェックボックスセルを作成.

        Args:
            detail: 詳細情報。

        Returns:
            QtWidgets.QWidget: チェックボックスセル用のウィジェット。
        """
        chk = CheckBoxWithCheckmark()
        chk.setEnabled(detail.can_fix)
        chk.setChecked(detail.can_fix)
        if detail.can_fix:
            chk.setCursor(QtCore.Qt.PointingHandCursor)
            chk.setToolTip("この項目は自動修正できます。")
        else:
            chk.setCursor(QtCore.Qt.ForbiddenCursor)
            chk.setToolTip("この項目は自動修正に対応していません。")
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(chk)
        if detail.can_fix:
            self.fix_checkboxes.append((chk, detail))
        return container

    def _on_fix_all(self) -> None:
        """「チェック項目の解決」クリック時の処理.
        """
        targets: list[tuple[QtWidgets.QCheckBox, CheckDetail]] = []
        for checkbox, detail in self.fix_checkboxes:
            if checkbox.isChecked():
                targets.append((checkbox, detail))
        if not targets:
            QtWidgets.QMessageBox.information(self, "解決", "解決する項目が選択されていません。")
            return
        if not self._confirm_fix_action(targets):
            return

        failed = self._run_fix_for_detail(targets)
        self._remove_fixed_rows(targets, failed)
        self._show_fix_failures(failed)
        self._update_after_fix()

    def _confirm_fix_action(self, targets: list[tuple[QtWidgets.QCheckBox, CheckDetail]]) -> bool:
        """修正内容を確認するモーダルを表示する。

        Args:
            targets: 修正対象のチェックボックスと詳細情報のタプルのリスト。

        Returns:
            bool: ユーザーが適用を選択した場合はTrue。
        """
        dialog = self._create_fix_confirmation_dialog(targets)
        return dialog.exec() == QtWidgets.QDialog.Accepted

    def _create_fix_confirmation_dialog(self, targets: list[tuple[QtWidgets.QCheckBox, CheckDetail]]) -> QtWidgets.QDialog:
        """修正確認用のテーブル付きダイアログを作成する。

        Args:
            targets: 修正対象のチェックボックスと詳細情報のタプルのリスト。

        Returns:
            QtWidgets.QDialog: 修正確認用ダイアログ。
        """
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("修正の確認")
        dialog.setModal(True)
        dialog.resize(720, 360)

        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        title = QtWidgets.QLabel("以下の編集を加えます。適用しますか？")
        title.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        layout.addWidget(title)

        table = self._create_fix_confirmation_table(targets)
        layout.addWidget(table)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Yes | QtWidgets.QDialogButtonBox.No)
        buttons.button(QtWidgets.QDialogButtonBox.Yes).setText("適用")
        buttons.button(QtWidgets.QDialogButtonBox.No).setText("キャンセル")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog

    def _create_fix_confirmation_table(self, targets: list[tuple[QtWidgets.QCheckBox, CheckDetail]]) -> QtWidgets.QTableWidget:
        """修正内容一覧テーブルを作成する。

        Args:
            targets: 修正対象のチェックボックスと詳細情報のタプルのリスト。

        Returns:
            QtWidgets.QTableWidget: 修正内容一覧テーブル。
        """
        table = QtWidgets.QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["対象", "編集内容"])
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(32)
        table.setShowGrid(True)
        table.setGridStyle(QtCore.Qt.SolidLine)
        table.setFrameShape(QtWidgets.QFrame.StyledPanel)
        table.setFrameShadow(QtWidgets.QFrame.Sunken)
        table.setStyleSheet("""
            QTableWidget { gridline-color: #555555; }
            QTableWidget::item { padding: 0px; margin: 0px; border: none; }
        """)

        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Interactive)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        header.setMinimumSectionSize(80)
        table.setColumnWidth(0, 180)
        table.setRowCount(len(targets))

        for row, (_, detail) in enumerate(targets):
            table.setRowHeight(row, 32)
            table.setCellWidget(row, 0, self._create_fix_confirmation_cell(self._fix_target_label(detail)))
            table.setCellWidget(row, 1, self._create_fix_confirmation_cell(self._fix_description(detail)))
        return table

    def _create_fix_confirmation_cell(self, text: str) -> QtWidgets.QWidget:
        """修正確認テーブル用セルを作成する。

        Args:
            text: セルに表示するテキスト。

        Returns:
            QtWidgets.QWidget: テーブルセル用ウィジェット。
        """
        label = QtWidgets.QLabel(text)
        label.setToolTip(text)
        label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        label.setStyleSheet("color: #dcdcdc; padding-left: 2px;")
        container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.addWidget(label)
        return container

    def _fix_target_label(self, detail: CheckDetail) -> str:
        """修正対象の表示名を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: 修正対象の表示名。
        """
        return self._detail_target_label(detail)

    def _detail_target_label(self, detail: CheckDetail) -> str:
        """詳細行の対象表示名を取得する。

        Args:
            detail: 表示対象の詳細情報。

        Returns:
            str: 対象表示名。
        """
        if detail.display_target:
            return detail.display_target
        if detail.checker:
            return detail.checker.display_target_name(detail.targets or [detail.asset])
        return detail.asset

    def _detail_target_tooltip(self, detail: CheckDetail) -> str:
        """詳細行の対象ツールチップを取得する。

        Args:
            detail: 表示対象の詳細情報。

        Returns:
            str: 対象ツールチップ。
        """
        if detail.targets:
            return "\n".join(detail.targets)
        return detail.asset

    def _fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: 修正内容の説明文。
        """
        if detail.checker:
            return detail.checker.fix_description(detail)
        return f"{detail.asset} を修正します。"

    def _run_fix_for_detail(self, targets: list[tuple[QtWidgets.QCheckBox, CheckDetail]]) -> list[tuple[CheckDetail, Exception]]:
        """各Detail.fix() を安全に実行.

        Args:
            targets: 解決対象のチェックボックスと詳細情報のタプルのリスト。

        Returns:
            list[tuple[Detail, Exception]]: 失敗した詳細情報と例外のタプルのリスト。
        """
        failed = []
        for chk, det in targets:
            try:
                det.fix()
            except Exception as e:
                failed.append((det, e))
        return failed

    def _remove_fixed_rows(self, targets: list[tuple[QtWidgets.QCheckBox, CheckDetail]], failed: list[tuple[CheckDetail, Exception]]) -> None:
        """成功した行をテーブルから削除.

        Args:
            targets: 解決対象のチェックボックスと詳細情報のタプルのリスト。
            failed: 失敗した詳細情報と例外のタプルのリスト。
        """
        failed_details: list[CheckDetail] = []
        for detail, _ in failed:
            failed_details.append(detail)
        target_items = list(targets)
        for chk, det in target_items:
            if det in failed_details:
                continue
            for i, (_, d) in enumerate(self.fix_checkboxes):
                if d == det:
                    self.table.removeRow(i)
                    del self.fix_checkboxes[i]
                    del self.details[i]
                    break

    def _show_fix_failures(self, failed: list[tuple[CheckDetail, Exception]]) -> None:
        """失敗したfix結果を警告で表示.

        Args:
            failed: 失敗した詳細情報と例外のタプルのリスト。
        """
        if not failed:
            return
        errors: list[Exception] = []
        for detail, error in failed:
            error.add_note(f"修正対象: {detail.asset}\n問題: {detail.issue}")
            errors.append(error)
        ErrorReporter.report_exception("IPUT Tools Error", "Asset Checker の修正処理に失敗しました。", ExceptionGroup("自動修正の失敗", errors))

    def _update_after_fix(self) -> None:
        """全項目解決後、状態をSUCCESSに更新.
        """
        if not self.details and self.parent_tab and self.current_row_index is not None:
            from .validation_result import ValidationResult
            result = ValidationResult(ValidationState.SUCCESS, "全て解決しました", [])
            row = self.parent_tab.rows[self.current_row_index]
            row.result = result
            row.status_label._set_state(ValidationState.SUCCESS)
            self.parent_tab._update_statistics()
            self.populate(ValidationState.SUCCESS, [], self.current_row_index, self.parent_tab)
