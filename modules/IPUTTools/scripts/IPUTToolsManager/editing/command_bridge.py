"""一つのUndo操作へ最新の編集結果を渡す公開窓口を提供する。"""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from typing import ClassVar, Protocol
from uuid import uuid4

from maya import cmds
from IPUTToolsManager.plugin_loader import ManagedPluginLoader


class EditOperation(Protocol):
    """開始状態と最終結果を保持するツール固有編集の契約。"""

    def redo(self) -> None:
        """最後に成功した結果をシーンへ反映する。"""
        ...

    def undo(self) -> None:
        """この編集が開始される前の状態へシーンを戻す。"""
        ...

    def update(self, payload: object) -> None:
        """開始状態を維持して最新の完成データだけを置き換える。

        Args:
            payload: ツールの編集処理が検証した最終データ。
        """
        ...


class EditRegistry(ModuleType):
    """プラグイン名とツールのロード名に依存しない一時データの受け渡し先。"""

    NAME: ClassVar[str] = "_iput_numeric_edit_registry"

    def __init__(self) -> None:
        """受け渡し中だけデータを保持し、完了時にトークンを回収する。"""
        super().__init__(self.NAME)
        self.requests: dict[str, object] = {}

    @classmethod
    def instance(cls) -> EditRegistry:
        """Quick Reloadをまたいでも同じ受け渡し先を再利用する。

        Returns:
            EditRegistry: Mayaプロセス内の共有レジストリ。
        """
        if cls.NAME not in sys.modules:
            sys.modules[cls.NAME] = cls()
        return sys.modules[cls.NAME]


class EditCommandBridge:
    """Undoの登録とUndoを追加しない更新をMayaコマンドとして実行する。"""

    PLUGIN: ClassVar[str] = "iput_numeric_edit"

    @classmethod
    def ensure_loaded(cls) -> None:
        """モジュールとして登録済みの配置先だけから共通コマンドを読み込む。

        Raises:
            RuntimeError: モジュールの登録が未反映、または異なる配置先の旧版が読み込み済みの場合。
            FileNotFoundError: 配布物に必要なプラグインが含まれていない場合。
        """
        path = cls._plugin_path()
        ManagedPluginLoader.ensure_loaded(cls.PLUGIN, path)
        cmds.pluginInfo(cls.PLUGIN, edit=True, autoload=False)

    @classmethod
    def _plugin_path(cls) -> Path:
        """未登録の場所を直接読み込まず、インストール状態を検証する。

        Returns:
            Path: Mayaのモジュール用検索パスに登録された同梱プラグイン。

        Raises:
            RuntimeError: 標準の配置先がMayaの検索パスに含まれていない場合。
            FileNotFoundError: プラグインファイルが欠けている場合。
        """
        path = Path(__file__).resolve().parents[3] / "plug-ins" / f"{cls.PLUGIN}.py"
        return ManagedPluginLoader.registered_path(path)

    @classmethod
    def start(cls, edit: EditOperation) -> None:
        """最初の有効な結果を一つのUndo操作として登録する。

        Args:
            edit: 開始前と最終結果の復元を担当する編集オブジェクト。
        """
        cls.ensure_loaded()
        token = uuid4().hex
        registry = EditRegistry.instance()
        registry.requests[token] = edit
        try:
            cmds.iputNumericEdit(token)
        finally:
            registry.requests.pop(token, None)

    @staticmethod
    def update(edit: EditOperation, payload: object) -> None:
        """同じ編集を更新し、中間結果のUndo項目を作らない。

        Args:
            edit: 開始時のUndo操作が保持している編集オブジェクト。
            payload: 最新の完成データ。
        """
        token = uuid4().hex
        registry = EditRegistry.instance()
        registry.requests[token] = (edit, payload)
        try:
            cmds.iputNumericEditUpdate(token)
        finally:
            registry.requests.pop(token, None)
