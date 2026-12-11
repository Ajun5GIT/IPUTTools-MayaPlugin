from __future__ import annotations

from typing import ClassVar

import maya.OpenMayaUI as omui
from PySide6 import QtCore, QtWidgets
from shiboken6 import wrapInstance

from IPUTToolsManager.logs import LogEntry, ManagerLog


class ManagerWindow(QtWidgets.QDialog):
    """IPUT Tools Managerのログを閲覧する管理ウィンドウ。"""

    info_check: QtWidgets.QCheckBox
    warning_check: QtWidgets.QCheckBox
    error_check: QtWidgets.QCheckBox
    log_view: QtWidgets.QPlainTextEdit
    status_label: QtWidgets.QLabel

    object_name: ClassVar[str] = "IPUTToolsManagerWindow"

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """管理ウィンドウを初期化する。

        Args:
            parent: 親ウィジェット。
        """
        super().__init__(parent)
        self.setObjectName(self.object_name)
        self.setWindowTitle("IPUT Tools Manager")
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowMinMaxButtonsHint)
        self.resize(760, 520)
        self.info_check = QtWidgets.QCheckBox("Info")
        self.warning_check = QtWidgets.QCheckBox("Warning")
        self.error_check = QtWidgets.QCheckBox("Error")
        self.log_view = QtWidgets.QPlainTextEdit()
        self.status_label = QtWidgets.QLabel()
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """フィルタ、ログ表示、操作ボタンを構築する。"""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(4)

        filter_row = QtWidgets.QHBoxLayout()
        for checkbox in (self.info_check, self.warning_check, self.error_check):
            checkbox.setChecked(True)
            checkbox.stateChanged.connect(self.refresh)
            filter_row.addWidget(checkbox)
        filter_row.addStretch()
        refresh_button = QtWidgets.QPushButton("Refresh")
        copy_button = QtWidgets.QPushButton("Copy")
        clear_button = QtWidgets.QPushButton("Clear")
        refresh_button.clicked.connect(self.refresh)
        copy_button.clicked.connect(self.copy_visible_logs)
        clear_button.clicked.connect(self.clear_logs)
        filter_row.addWidget(refresh_button)
        filter_row.addWidget(copy_button)
        filter_row.addWidget(clear_button)
        root.addLayout(filter_row)

        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.log_view.document().setDocumentMargin(2)
        self.log_view.setFont(self.font())
        self.log_view.setStyleSheet("QPlainTextEdit { background: #262626; color: #eeeeee; font-family: Consolas, Meiryo, monospace; }")
        root.addWidget(self.log_view, 1)
        root.addWidget(self.status_label)

    def refresh(self) -> None:
        """現在のフィルタに合うログを表示へ反映する。"""
        entries = self._filtered_entries()
        text_lines: list[str] = []
        for entry in entries:
            text_lines.append(entry.format())
        self.log_view.setPlainText("\n".join(text_lines))
        self.status_label.setText(f"{len(entries)} / {len(ManagerLog.entries())} logs")

    def copy_visible_logs(self) -> None:
        """現在表示しているログをクリップボードへコピーする。"""
        QtWidgets.QApplication.clipboard().setText(self.log_view.toPlainText())
        self.status_label.setText("Copied visible logs.")

    def clear_logs(self) -> None:
        """保存中のログを削除して表示を更新する。"""
        ManagerLog.clear()
        self.refresh()

    def _filtered_entries(self) -> list[LogEntry]:
        """チェック状態に合うログだけを返す。

        Returns:
            list[LogEntry] : 表示対象ログ。
        """
        enabled_levels: set[str] = set()
        if self.info_check.isChecked():
            enabled_levels.add("INFO")
        if self.warning_check.isChecked():
            enabled_levels.add("WARNING")
        if self.error_check.isChecked():
            enabled_levels.add("ERROR")

        result: list[LogEntry] = []
        for entry in ManagerLog.entries():
            if entry.level in enabled_levels:
                result.append(entry)
        return result


class ManagerWindowController:
    """管理ウィンドウの多重起動を防いで表示する。"""

    _window: ClassVar[ManagerWindow | None] = None

    @classmethod
    def show(cls) -> ManagerWindow:
        """管理ウィンドウを表示する。

        Returns:
            ManagerWindow : 表示した管理ウィンドウ。
        """
        app = QtWidgets.QApplication.instance()
        if app is not None:
            for widget in app.allWidgets():
                if widget.objectName() == ManagerWindow.object_name:
                    if isinstance(widget, ManagerWindow):
                        widget.refresh()
                        cls._window = widget
                    cls._raise_window(widget)
                    QtCore.QTimer.singleShot(80, lambda target=widget: cls._raise_window(target))
                    QtCore.QTimer.singleShot(200, lambda target=widget: cls._raise_window(target))
                    return widget

        window = ManagerWindow(parent=cls._maya_main_window())
        cls._window = window
        cls._raise_window(window)
        QtCore.QTimer.singleShot(80, lambda target=window: cls._raise_window(target))
        QtCore.QTimer.singleShot(200, lambda target=window: cls._raise_window(target))
        return window

    @classmethod
    def _maya_main_window(cls) -> QtWidgets.QWidget | None:
        """MayaメインウィンドウをQt親として取得する。

        Returns:
            QtWidgets.QWidget | None : 取得できたMayaメインウィンドウ。取得できない場合はNone。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @classmethod
    def _raise_window(cls, window: QtWidgets.QWidget) -> None:
        """Manager WindowをMaya UIより前面へ移動する。

        Args:
            window: 前面へ移動するManager Window。
        """
        window.show()
        window.raise_()
        window.activateWindow()
