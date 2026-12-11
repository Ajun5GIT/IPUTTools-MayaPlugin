from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class PivotFocusPackageLoader(PackageLoaderBase):
    """PivotFocus の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_pivot_focus_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


PivotFocusTool = PivotFocusPackageLoader.load_tool_class("pivot_focus_tool", "PivotFocusTool")

__all__ = ["PivotFocusTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(PivotFocusTool.tool_id())
