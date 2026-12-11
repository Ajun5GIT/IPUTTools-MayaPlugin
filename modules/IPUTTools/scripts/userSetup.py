from __future__ import annotations

from maya import cmds


class StartupBootstrap:
    """Maya 起動後に IPUT Tools の UI 作成を予約する。"""

    @classmethod
    def schedule(cls) -> None:
        """Maya の遅延実行キューの最後で IPUT Tools の UI 作成を実行する。"""
        cmds.evalDeferred("import iput_tools_startup; iput_tools_startup.create_startup_ui()", lowestPriority=True)


StartupBootstrap.schedule()
