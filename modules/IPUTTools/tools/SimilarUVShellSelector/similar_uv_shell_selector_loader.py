from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class SimilarUVShellSelectorPackageLoader(PackageLoaderBase):
    """SimilarUVShellSelector の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_similar_uv_shell_selector_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


SimilarUVShellSelectorTool = SimilarUVShellSelectorPackageLoader.load_tool_class("similar_uv_shell_selector_tool", "SimilarUVShellSelectorTool")

__all__ = ["SimilarUVShellSelectorTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(SimilarUVShellSelectorTool.tool_id())
