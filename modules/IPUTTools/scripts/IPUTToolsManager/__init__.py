"""共通部品のimportだけではMayaのUIや監視フックを初期化しない公開窓口。"""

from __future__ import annotations

import importlib
from typing import ClassVar


class PackageExports:
    """公開クラスの参照を、呼び出し元が実際に要求した時点で解決する。"""

    MODULES: ClassVar[tuple[tuple[str, str], ...]] = (("ErrorReporter", "errors"), ("IconManager", "icons"), ("IPUTToolsManager", "menu"), ("ToolBase", "tool_base"), ("ToolRegistry", "tool_registry"))

    @classmethod
    def resolve(cls, name: str) -> object:
        """下位の共通モジュールへ、メニュー作成などの副作用を持ち込まない。

        Args:
            name: パッケージから要求された公開クラス名。

        Returns:
            object: 指定された公開クラス。
        """
        for attribute, module in cls.MODULES:
            if name == attribute:
                return getattr(importlib.import_module(f"IPUTToolsManager.{module}"), attribute)
        raise AttributeError(f"IPUTToolsManagerに公開属性はありません: {name}")


def __getattr__(name: str) -> object:
    """Pythonのパッケージ属性参照を遅延読み込みへ接続する。

    Args:
        name: Pythonが要求した属性名。

    Returns:
        object: 対応する公開クラス。
    """
    return PackageExports.resolve(name)


__all__ = ["ErrorReporter", "IconManager", "IPUTToolsManager", "ToolBase", "ToolRegistry"]
