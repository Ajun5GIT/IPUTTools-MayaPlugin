from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class UVShellLayoutPackageLoader(PackageLoaderBase):
    """UVShellLayout の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_uv_shell_layout_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


UVShellLayoutTool = UVShellLayoutPackageLoader.load_tool_class("uv_shell_layout_tool", "UVShellLayoutTool")

__all__ = ["UVShellLayoutTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(UVShellLayoutTool.tool_id())
