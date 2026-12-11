"""Maya 実行環境に依存するウィンドウ取得、警告表示、ノード名処理を提供する。"""
from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds
import maya.OpenMayaUI as omui
from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class ArchiboltRuntime:
    """Maya API と Qt に依存する共通処理をまとめる。"""
    WINDOW_OBJECT_NAME: ClassVar[str] = "ArchiboltBevelWindow"

    @classmethod
    def maya_main_window(cls) -> QtWidgets.QWidget | None:
        """Maya メインウィンドウを Qt ウィジェットとして取得する。

        Returns:
            QtWidgets.QWidget | None: Maya メインウィンドウ。取得できない場合は None。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @classmethod
    def warning(cls, message: str) -> None:
        """Archibolt Bevel の接頭辞付きで Maya に警告を表示する。

        Args:
            message: Maya に表示する警告文。
        """
        cmds.warning(f"[Archibolt Bevel] {message}")
