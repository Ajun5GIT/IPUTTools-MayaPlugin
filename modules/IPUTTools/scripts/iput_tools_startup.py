from __future__ import annotations

from maya import cmds

from IPUTToolsManager.errors import ErrorReporter
from IPUTToolsManager.menu import SHELF_NAME, manager


class IPUTToolsStartup:
    """Maya 起動完了後に IPUT Tools の UI を安定して作成する。"""

    @classmethod
    def create_startup_ui(cls) -> None:
        """メニューとシェルフを作成し、シェルフが空なら遅延後に再作成する。"""
        try:
            manager().create_menu()
            manager().create_shelf()
            cmds.evalDeferred("import iput_tools_startup; iput_tools_startup.rebuild_shelf_if_empty()", lowestPriority=True)
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "Maya 起動時の IPUT Tools UI 作成に失敗しました。", exc)
            raise

    @classmethod
    def rebuild_shelf_if_empty(cls) -> None:
        """Maya の shelf 復元後に IPUT Tools シェルフが空なら再作成する。"""
        try:
            if cls._shelf_child_count() == 0:
                manager().create_shelf()
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "IPUT Tools シェルフの起動時再作成に失敗しました。", exc)
            raise

    @staticmethod
    def _shelf_child_count() -> int:
        """IPUT Tools シェルフの子 UI 数を返す。

        Returns:
            int: shelfLayout の childArray 数。シェルフが未作成なら 0。
        """
        if not cmds.shelfLayout(SHELF_NAME, exists=True):
            return 0
        children = cmds.shelfLayout(SHELF_NAME, query=True, childArray=True) or []
        return len(children)


def create_startup_ui() -> None:
    """Maya の deferred queue から呼び出す起動時 UI 作成関数。"""
    IPUTToolsStartup.create_startup_ui()


def rebuild_shelf_if_empty() -> None:
    """Maya の deferred queue から呼び出すシェルフ再作成関数。"""
    IPUTToolsStartup.rebuild_shelf_if_empty()
