"""ResetStartupCameras の Maya runtime 操作を提供する。"""

from __future__ import annotations

from typing import ClassVar

import maya.OpenMayaUI as omui

from PySide6.QtWidgets import QDialog, QWidget
from shiboken6 import wrapInstance


class ResetStartupCamerasRuntime:
    """Maya ウィンドウとの接続と既存 UI の整理を担当する。"""

    window_object_name: ClassVar[str] = 'IputTools_ResetStartupCameras'

    @classmethod
    def maya_main_window(cls) -> QWidget | None:
        """Maya の main window を QWidget として返す。

        Returns:
            QWidget | None: Mayaのメイン画面。UIのない実行環境ではNone。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QWidget)

    @classmethod
    def delete_existing_window(cls) -> None:
        """同じ objectName の既存ウィンドウを閉じて削除予約する。"""
        main_window = cls.maya_main_window()
        if main_window is None:
            return
        for widget in main_window.findChildren(QDialog, cls.window_object_name):
            widget.close()
            widget.deleteLater()
