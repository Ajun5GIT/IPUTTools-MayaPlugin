from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class EdgeAlignPackageLoader(PackageLoaderBase):
    """EdgeAlignToAxis の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_edge_align_to_axis_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


EdgeAlignToAxisTool = EdgeAlignPackageLoader.load_tool_class("edge_align_to_axis_tool", "EdgeAlignToAxisTool")

__all__ = ["EdgeAlignToAxisTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(EdgeAlignToAxisTool.tool_id())
