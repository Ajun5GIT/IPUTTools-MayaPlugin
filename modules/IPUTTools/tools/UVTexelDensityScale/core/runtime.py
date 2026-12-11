"""Maya上でQtウィジェットを親子付けするための実行時補助を定義する。"""

from __future__ import annotations

try:
    import maya.OpenMayaUI as omui
except ImportError:
    omui = None

from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class MayaQt:
    """MayaメインウィンドウをQtの親ウィジェットとして扱う補助クラス。"""

    @staticmethod
    def main_window() -> QtWidgets.QWidget | None:
        """MayaメインウィンドウをQWidgetとして取得する。

        Returns:
            QtWidgets.QWidget | None : Maya上ではメインウィンドウ、Maya外ではNone。
        """
        if omui is None:
            return None

        ptr = omui.MQtUtil.mainWindow()
        if ptr is None:
            return None

        return wrapInstance(int(ptr), QtWidgets.QWidget)
