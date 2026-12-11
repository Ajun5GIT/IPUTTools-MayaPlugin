from __future__ import annotations

import traceback
from typing import ClassVar

from maya import cmds
from PySide6 import QtCore, QtWidgets

from IPUTToolsManager.logs import ManagerLog


class ErrorReporter:
    """IPUT Tools 全体のエラー通知を担当する。"""

    SUPPORT_MESSAGE: ClassVar[str] = "お手数ですがエラーをコピーしていただき学内TA組織にお知らせください。"
    DETAIL_STYLE_SHEET: ClassVar[str] = "QTextEdit { background: #2b2b2b; color: #f1f1f1; border: 1px solid #555; font-family: Consolas, Meiryo, monospace; font-size: 12px; }"

    @classmethod
    def show_modal(cls, title: str, message: str, details: str | None = None) -> None:
        """Qt モーダルでエラー内容を表示する。

        Args:
            title: ダイアログのタイトル。
            message: ユーザーへ表示する概要文。
            details: コピー対象として表示する詳細文。
        """
        copy_text = cls._build_copy_text(title, message, details)
        try:
            app = QtWidgets.QApplication.instance()
            if app is None:
                raise RuntimeError("QApplication が見つかりません。")
            dialog = cls._create_dialog(title, message, copy_text)
            cls._exec_dialog(dialog)
        except Exception as exc:
            print("[IPUTTools] Failed to show error modal.")
            print("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            raise

    @classmethod
    def report_exception(cls, title: str, message: str, exc: BaseException) -> None:
        """例外を Script Editor とモーダルへ通知する。

        Args:
            title: ダイアログのタイトル。
            message: エラーの概要文。
            exc: 通知対象の例外。
        """
        if getattr(exc, "_iput_tools_reported", False):
            return
        setattr(exc, "_iput_tools_reported", True)
        details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).strip()
        ManagerLog.error(message, details)
        print(f"[IPUTTools] {message}")
        print(details)
        cls._send_maya_warning(message)
        cls.show_modal(title, message, details)

    @classmethod
    def report_message(cls, title: str, message: str, details: str | None = None) -> None:
        """通常の問題を Script Editor とモーダルへ通知する。

        Args:
            title: ダイアログのタイトル。
            message: 問題の概要文。
            details: コピー対象として表示する詳細文。
        """
        print(f"[IPUTTools] {message}")
        if details:
            print(details)
        ManagerLog.warning(message, details or "")
        cls._send_maya_warning(message)
        cls.show_modal(title, message, details)

    @classmethod
    def _send_maya_warning(cls, message: str) -> None:
        """Maya の warning へメッセージを送る。

        Args:
            message: warning に表示する文。
        """
        try:
            cmds.warning(message)
        except Exception as exc:
            print("[IPUTTools] Failed to send Maya warning.")
            print("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            raise

    @classmethod
    def _create_dialog(cls, title: str, message: str, copy_text: str) -> QtWidgets.QDialog:
        """エラー表示用の Qt ダイアログを作成する。

        Args:
            title: ダイアログのタイトル。
            message: ユーザーへ表示する概要文。
            copy_text: コピー欄へ表示する本文。

        Returns:
            QtWidgets.QDialog: 作成したダイアログ。
        """
        dialog = QtWidgets.QDialog()
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        dialog.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowCloseButtonHint)
        dialog.setMinimumSize(620, 360)
        layout = cls._create_dialog_layout(dialog)
        cls._add_summary_labels(layout, message)
        cls._add_copy_area(layout, copy_text)
        cls._add_button_row(layout, dialog, copy_text)
        return dialog

    @staticmethod
    def _create_dialog_layout(dialog: QtWidgets.QDialog) -> QtWidgets.QVBoxLayout:
        """ダイアログの基本レイアウトを作成する。

        Args:
            dialog: レイアウトを設定するダイアログ。

        Returns:
            QtWidgets.QVBoxLayout: 作成した縦レイアウト。
        """
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        return layout

    @classmethod
    def _add_summary_labels(cls, layout: QtWidgets.QVBoxLayout, message: str) -> None:
        """概要文と連絡依頼文をレイアウトへ追加する。

        Args:
            layout: 追加先の縦レイアウト。
            message: ユーザーへ表示する概要文。
        """
        summary_label = QtWidgets.QLabel(message)
        summary_label.setWordWrap(True)
        layout.addWidget(summary_label)

        support_label = QtWidgets.QLabel(cls.SUPPORT_MESSAGE)
        support_label.setWordWrap(True)
        layout.addWidget(support_label)

        copy_label = QtWidgets.QLabel("コピーして送る内容")
        layout.addWidget(copy_label)

    @classmethod
    def _add_copy_area(cls, layout: QtWidgets.QVBoxLayout, copy_text: str) -> None:
        """コピー対象の詳細欄をレイアウトへ追加する。

        Args:
            layout: 追加先の縦レイアウト。
            copy_text: 詳細欄へ表示する本文。
        """
        text_edit = QtWidgets.QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText(copy_text)
        text_edit.setLineWrapMode(QtWidgets.QTextEdit.NoWrap)
        text_edit.setStyleSheet(cls.DETAIL_STYLE_SHEET)
        layout.addWidget(text_edit, 1)

    @classmethod
    def _add_button_row(cls, layout: QtWidgets.QVBoxLayout, dialog: QtWidgets.QDialog, copy_text: str) -> None:
        """コピーボタンと閉じるボタンをレイアウトへ追加する。

        Args:
            layout: 追加先の縦レイアウト。
            dialog: 閉じる対象のダイアログ。
            copy_text: クリップボードへコピーする本文。
        """
        button_row = QtWidgets.QHBoxLayout()
        button_row.addStretch()
        copy_button = QtWidgets.QPushButton("コピー")
        close_button = QtWidgets.QPushButton("閉じる")
        copy_button.clicked.connect(lambda: cls._copy_to_clipboard(copy_text, copy_button))
        close_button.clicked.connect(dialog.accept)
        button_row.addWidget(copy_button)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)

    @classmethod
    def _copy_to_clipboard(cls, text: str, button: QtWidgets.QPushButton) -> None:
        """指定された本文をクリップボードへコピーする。

        Args:
            text: コピーする本文。
            button: コピー完了表示を行うボタン。
        """
        clipboard = QtWidgets.QApplication.clipboard()
        clipboard.setText(text)
        button.setText("コピーしました")
        QtCore.QTimer.singleShot(1600, lambda: button.setText("コピー"))

    @classmethod
    def _build_copy_text(cls, title: str, message: str, details: str | None) -> str:
        """コピー対象の本文を組み立てる。

        Args:
            title: エラーの分類名。
            message: エラーの概要文。
            details: エラーの詳細文。

        Returns:
            str: ユーザーが学内TA組織へ送るための本文。
        """
        text = f"[{title}]\n{message}"
        if details:
            text = f"{text}\n\n{details}"
        return text

    @classmethod
    def _exec_dialog(cls, dialog: QtWidgets.QDialog) -> int:
        """PySide の差異を吸収してダイアログを実行する。

        Args:
            dialog: 実行する QDialog。

        Returns:
            int: ダイアログの終了コード。
        """
        return dialog.exec()
