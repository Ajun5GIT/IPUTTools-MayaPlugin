"""SimilarUVShellSelector の Maya runtime 操作を提供する。"""

from __future__ import annotations

from typing import ClassVar

import maya.OpenMayaUI as omui

from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class SimilarUVShellSelectorRuntime:
    """Maya main window と既存 UI の整理を担当する。"""

    window_object_name: ClassVar[str] = 'AJ_SimilarUVShellSelector'

    @classmethod
    def maya_main_window(cls) -> QtWidgets.QWidget | None:
        """Maya main window を QWidget として返す。

        Returns:
            QtWidgets.QWidget | None : Maya main window。取得できない場合は None。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @classmethod
    def delete_existing_window(cls) -> None:
        """同じ objectName の既存ウィンドウを閉じて削除予約する。"""
        main_window = cls.maya_main_window()
        if main_window is None:
            return
        for widget in main_window.findChildren(QtWidgets.QDialog, cls.window_object_name):
            widget.close()
            widget.deleteLater()
