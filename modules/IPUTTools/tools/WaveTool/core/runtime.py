"""Maya上でQtウィジェットを親子付けするための実行時補助を定義する。"""

from __future__ import annotations

import maya.OpenMayaUI as omui
from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class MayaQt:
    """MayaメインウィンドウをQtの親ウィジェットとして扱う補助クラス。"""

    @staticmethod
    def main_window() -> QtWidgets.QWidget | None:
        """ツールの所有者をMayaにそろえ、独立したアプリケーションウィンドウとして扱われることを防ぐ。

        Returns:
            QtWidgets.QWidget | None: Mayaメインウィンドウ。取得できない場合はNone。
        """
        ptr = omui.MQtUtil.mainWindow()
        if ptr is None:
            return None
        return wrapInstance(int(ptr), QtWidgets.QWidget)
