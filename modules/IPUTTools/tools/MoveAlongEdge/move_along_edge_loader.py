from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class MoveAlongEdgePackageLoader(PackageLoaderBase):
    """MoveAlongEdge の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_move_along_edge_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


MoveAlongEdgeTool = MoveAlongEdgePackageLoader.load_tool_class("move_along_edge_tool", "MoveAlongEdgeTool")


__all__ = ["MoveAlongEdgeTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(MoveAlongEdgeTool.tool_id())
