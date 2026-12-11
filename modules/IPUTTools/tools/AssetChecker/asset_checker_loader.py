from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class AssetCheckerPackageLoader(PackageLoaderBase):
    """AssetChecker の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_asset_checker_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


AssetCheckerTool = AssetCheckerPackageLoader.load_tool_class("ui.window", "AssetCheckerTool")

__all__ = ["AssetCheckerTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(AssetCheckerTool.tool_id())
