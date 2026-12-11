from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class PlanarProjectionPackageLoader(PackageLoaderBase):
    """PlanarProjection の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_planar_projection_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


PlanarProjectionTool = PlanarProjectionPackageLoader.load_tool_class("planar_projection_tool", "PlanarProjectionTool")

__all__ = ["PlanarProjectionTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(PlanarProjectionTool.tool_id())
