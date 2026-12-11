from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.package_loader import PackageLoaderBase


class ResetStartupCamerasPackageLoader(PackageLoaderBase):
    """ResetStartupCameras の core パッケージを読み込む。"""

    package_name: ClassVar[str] = "_iput_reset_startup_cameras_core"
    package_root: ClassVar[Path] = Path(__file__).resolve().parent / "core"


ResetStartupCamerasTool = ResetStartupCamerasPackageLoader.load_tool_class("reset_startup_cameras_tool", "ResetStartupCamerasTool")

__all__ = ["ResetStartupCamerasTool"]


if __name__ == "__main__":
    from IPUTToolsManager.menu import manager
    manager().open_tool(ResetStartupCamerasTool.tool_id())
