"""IPUTToolsの共通ローダーから、このツールのパッケージを起動する。"""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class ArchiboltBevelPackageLoader(PackageLoaderBase):
    """ArchiboltBevel の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_archibolt_bevel_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


ArchiboltBevelTool = ArchiboltBevelPackageLoader.load_tool_class("archibolt_bevel_tool", "ArchiboltBevelTool")

__all__ = ["ArchiboltBevelTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(ArchiboltBevelTool.tool_id())
