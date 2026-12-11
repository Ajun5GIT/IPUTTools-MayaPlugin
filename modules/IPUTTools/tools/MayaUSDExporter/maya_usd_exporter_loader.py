from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class MayaUSDExporterPackageLoader(PackageLoaderBase):
    """MayaUSDExporter の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_maya_usd_exporter_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


MayaUSDExporterTool = MayaUSDExporterPackageLoader.load_tool_class("maya_usd_exporter_tool", "MayaUSDExporterTool")

__all__ = ["MayaUSDExporterTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(MayaUSDExporterTool.tool_id())
