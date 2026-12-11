"""Maya 実行環境に依存する処理を提供する。"""

from __future__ import annotations

from typing import ClassVar

import maya.OpenMayaUI as omui

from PySide6 import QtWidgets
from shiboken6 import wrapInstance


class MoveAlongEdgeRuntime:
    """MoveAlongEdge の Maya runtime 操作を担当する。"""

    window_object_name: ClassVar[str] = 'AJ_MoveAlongEdgeTool_CPP_UI'
    guide_context_name: ClassVar[str] = 'moveAlongEdgeGuideContext1'

    @classmethod
    def maya_main_window(cls) -> QtWidgets.QWidget | None:
        """Mayaを親にするためのQtウィジェットを返し、単体実行では親なしを許可する。

        Returns:
            QtWidgets.QWidget | None: Maya メインウィンドウ。取得できない場合は None。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @classmethod
    def delete_existing_window(cls) -> None:
        """既存画面の終了処理を通し、購読とガイドを二重に解除しない。"""
        app = QtWidgets.QApplication.instance()
        if app is None:
            return
        for widget in app.topLevelWidgets():
            if widget.objectName() != cls.window_object_name:
                continue
            widget.close()
            widget.deleteLater()
