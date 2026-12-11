"""EdgeAlignToAxis の Maya/Qt 実行環境に依存する処理を扱う。"""

from __future__ import annotations

import maya.OpenMayaUI as omui

from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class EdgeAlignRuntime:
    """Maya ウィンドウ取得など、実行環境に依存する処理をまとめる。"""

    @classmethod
    def maya_main_window(cls) -> QtWidgets.QWidget | None:
        """
        Maya のメインウィンドウを Qt ウィジェットとして取得する。

        Returns:
            QtWidgets.QWidget | None: Maya メインウィンドウ。取得できない場合は None。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @classmethod
    def close_window(cls, object_name: str) -> None:
        """
        指定した objectName を持つ既存ウィンドウを閉じ、重複表示を防ぐ。

        Args:
            object_name: 閉じる対象ウィンドウの objectName。
        """
        app = QtWidgets.QApplication.instance()
        if app is None:
            return

        for widget in app.topLevelWidgets():
            if widget.objectName() != object_name:
                continue
            widget.close()
            widget.deleteLater()
