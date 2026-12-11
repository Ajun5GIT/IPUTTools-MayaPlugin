"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

import maya.OpenMayaUI as omui

from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class MayaQt:
    """Mayaの画面とQtウィジェットを親子付けする。
    """

    @staticmethod
    def main_window() -> QtWidgets.QWidget | None:
        """Mayaの画面を親として取得し、ツールを同じアプリケーションに従属させる。

        Returns:
            QtWidgets.QWidget | None: Mayaのメイン画面。取得できない場合はNone。
        """

        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None

        return wrapInstance(int(pointer), QtWidgets.QWidget)
