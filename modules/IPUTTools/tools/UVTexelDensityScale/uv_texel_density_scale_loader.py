from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class UVTexelDensityScalePackageLoader(PackageLoaderBase):
    """UVTexelDensityScale の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_uv_texel_density_scale_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


UVTexelDensityScaleTool = UVTexelDensityScalePackageLoader.load_tool_class("uv_texel_density_scale_tool", "UVTexelDensityScaleTool")

__all__ = ["UVTexelDensityScaleTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(UVTexelDensityScaleTool.tool_id())
