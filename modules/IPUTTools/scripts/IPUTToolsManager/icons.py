from __future__ import annotations

import os
import traceback
from pathlib import Path
from typing import Any
from shiboken6 import isValid


class IconManager:
    """IPUT Tools のアイコン解決と適用を担当するクラス。"""

    @classmethod
    def resolve_path(cls, icon_name: str) -> str:
        """アイコン名から実際のファイルパスを解決する。

        Args:
            icon_name: 絶対パス、相対パス、または旧 icons フォルダ基準のファイル名。

        Returns:
            Maya や Qt に渡せる正規化済みパス。
        """
        if os.path.isabs(icon_name):
            return os.path.normpath(icon_name)
        if os.path.exists(icon_name):
            return os.path.normpath(icon_name)
        manager_dir = Path(__file__).resolve().parent
        root_dir = manager_dir.parents[1]
        return os.path.normpath(str(root_dir / "icons" / icon_name))

    @classmethod
    def apply_window_icon(cls, widget: Any, icon_name: str) -> Any:
        """指定されたウィンドウにだけアイコンを適用する。

        Args:
            widget: アイコン適用対象の Qt ウィジェット。
            icon_name: 適用するアイコンのパスまたはファイル名。

        Returns:
            受け取った widget。widget が None の場合は None。
        """
        if widget is None:
            return None
        path = cls.resolve_path(icon_name)
        if not os.path.exists(path):
            print(f"[IPUTTools] Icon file was not found: {path}")
            return widget

        QtGui, QtCore = cls._qt_modules()
        icon = QtGui.QIcon(path)

        def apply_once() -> None:
            """適用予約の間に破棄されたウィンドウには触れない。"""
            if not isValid(widget):
                return
            targets = cls._window_targets(widget)
            seen: set[int] = set()
            for target in targets:
                key = cls._widget_key(target)
                if key in seen:
                    continue
                seen.add(key)
                target.setWindowIcon(icon)

        try:
            apply_once()
            QtCore.QTimer.singleShot(0, apply_once)
            QtCore.QTimer.singleShot(100, apply_once)
        except Exception as exc:
            print("[IPUTTools] Failed to apply window icon.")
            print("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            raise
        return widget

    @classmethod
    def _qt_modules(cls) -> tuple[Any, Any]:
        """利用可能な Qt モジュールを取得する。

        Returns:
            QtGui と QtCore のタプル。
        """
        from PySide6 import QtCore, QtGui
        return QtGui, QtCore

    @classmethod
    def _window_targets(cls, widget: Any) -> list[Any]:
        """アイコンを適用すべき Qt ウィンドウ候補を返す。

        Args:
            widget: 起点となる Qt ウィジェット。

        Returns:
            widget と親ウィンドウを含む候補リスト。
        """
        targets: list[Any] = [widget]
        window = widget.window()
        if window is not None and window is not widget:
            targets.append(window)
        return targets

    @classmethod
    def _widget_key(cls, widget: Any) -> int:
        """Qt ウィジェットを重複判定するためのキーを返す。

        Args:
            widget: 対象の Qt ウィジェット。

        Returns:
            winId が取得できる場合はその整数値。取得できない場合は id。
        """
        try:
            return int(widget.winId())
        except Exception as exc:
            print("[IPUTTools] Failed to get Qt widget winId. Falling back to Python object id.")
            print("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            return id(widget)


