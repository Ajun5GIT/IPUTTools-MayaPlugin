from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class WaveToolPackageLoader(PackageLoaderBase):
    """WaveTool の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_wave_tool_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


WaveTool = WaveToolPackageLoader.load_tool_class("wave_tool", "WaveTool")

__all__ = ["WaveTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(WaveTool.tool_id())
