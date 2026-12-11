"""モジュール標準の配置先から共通編集用のUndoコマンドを提供する。"""

from __future__ import annotations

import maya.api.OpenMaya as om
from IPUTToolsManager.editing.command_bridge import EditOperation, EditRegistry


class NumericEdit(om.MPxCommand):
    """一つのドラッグに対応する開始状態と最終結果を保持するコマンド。"""

    def __init__(self) -> None:
        """Mayaから実行データが届くまで編集状態を未設定にする。"""
        super().__init__()
        self._edit: EditOperation | None = None

    def isUndoable(self) -> bool:
        """有効な編集だけをMayaの履歴に登録する。

        Returns:
            bool: 実行データが設定済みならTrue。
        """
        return self._edit is not None

    def doIt(self, args: om.MArgList) -> None:
        """一時データを引き取り、最初の有効な結果を表示する。

        Args:
            args: 受け渡し用トークンを含むMaya引数。
        """
        self._edit = EditRegistry.instance().requests.pop(args.asString(0))
        self.redoIt()

    def redoIt(self) -> None:
        """更新済みの最終結果を同じ編集オブジェクトから復元する。"""
        self._edit.redo()

    def undoIt(self) -> None:
        """操作前の状態を復元し、ドラッグ途中の再反映を止める。"""
        self._edit.undo()


class NumericEditUpdate(om.MPxCommand):
    """履歴を増やさず、既存コマンドが保持する最新データを更新する。"""

    def isUndoable(self) -> bool:
        """途中表示を独立したUndo操作として登録しない。

        Returns:
            bool: 常にFalse。
        """
        return False

    def doIt(self, args: om.MArgList) -> None:
        """対象の編集へ最新データを渡し、検証・巻き戻しを委譲する。

        Args:
            args: 編集と更新データを示すトークン。
        """
        edit, payload = EditRegistry.instance().requests.pop(args.asString(0))
        edit.update(payload)


def maya_useNewAPI() -> None:
    """MayaへPython API 2.0で実行するプラグインであることを伝える。"""


def initializePlugin(obj: om.MObject) -> None:
    """開始用と更新用のコマンドを登録する。

    Args:
        obj: Mayaが渡すプラグインオブジェクト。
    """
    plugin = om.MFnPlugin(obj, "IPUTTools", "1.0", "Any")
    plugin.registerCommand("iputNumericEdit", NumericEdit)
    plugin.registerCommand("iputNumericEditUpdate", NumericEditUpdate)


def uninitializePlugin(obj: om.MObject) -> None:
    """Undo処理を残したまま強制アンロードせず、登録を逆順に解除する。

    Args:
        obj: Mayaが渡すプラグインオブジェクト。
    """
    plugin = om.MFnPlugin(obj)
    plugin.deregisterCommand("iputNumericEditUpdate")
    plugin.deregisterCommand("iputNumericEdit")
