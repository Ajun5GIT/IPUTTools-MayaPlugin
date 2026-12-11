"""IPUTTools内の専用plug-insフォルダから直接編集コマンドをロードする。"""
from __future__ import annotations

import sys
import types
import uuid
from pathlib import Path
from typing import Any, Protocol

import maya.api.OpenMaya as om
import maya.cmds as cmds
from IPUTToolsManager.plugin_loader import ManagedPluginLoader

COMMAND = "archiboltBevelEdit"
DRAG_COMMAND = "archiboltBevelDrag"
DRAG_UPDATE_COMMAND = "archiboltBevelDragUpdate"
PLUGIN_NAME = "archibolt_direct_edit"
PLUGIN_VERSION = "3.2"
PLUGIN_PATH = Path(__file__).resolve().parents[1] / "plug-ins" / (PLUGIN_NAME + ".py")
REGISTRY = "_archibolt_bevel_pending_edits"

MeshEditItem = tuple[str, om.MObject, tuple[str, ...]]


class DragCommand(Protocol):
    """プラグインのロード名に依存せず、最新データを受け取れる編集コマンド。"""

    def update(self, items: list[MeshEditItem]) -> None:
        """Undoの開始形状を保ったまま、最後に表示するデータを置き換える。"""
        ...


def _pending() -> dict[str, Any]:
    """ロード名が異なるツールとMayaプラグインの間で、トークン付きデータを受け渡す。

    Returns:
        ロード名に依存しない受け渡し領域。
    """
    if REGISTRY not in sys.modules:
        module = types.ModuleType(REGISTRY)
        module.edits = {}
        sys.modules[REGISTRY] = module
    return sys.modules[REGISTRY].edits


def ensure_plugin_loaded() -> None:

    """IPUTTools同梱の全編集コマンドを確認し、古いプラグインなら再起動を案内する。"""
    ManagedPluginLoader.ensure_loaded(PLUGIN_NAME, PLUGIN_PATH)
    commands = cmds.pluginInfo(PLUGIN_NAME, query=True, command=True) or []
    for command in (COMMAND, DRAG_COMMAND, DRAG_UPDATE_COMMAND):
        if command not in commands or not hasattr(cmds, command):
            raise RuntimeError(f"Restart Maya to load the updated Archibolt plug-in. Missing command: {command}. Plug-in: {PLUGIN_PATH}")
    if cmds.pluginInfo(PLUGIN_NAME, query=True, version=True) != PLUGIN_VERSION:
        raise RuntimeError(f"Restart Maya to load Archibolt plug-in {PLUGIN_VERSION}. Plug-in: {PLUGIN_PATH}")

    cmds.pluginInfo(PLUGIN_NAME, edit=True, autoload=False)


def edit_mesh(shape: str, mesh_data: om.MObject) -> None:
    """データを専用コマンドへ渡し、元shapeの変更をMayaのUndoへ記録する。

    Args:
        shape: 編集するshapeのフルパス。
    """
    ensure_plugin_loaded()
    token = uuid.uuid4().hex
    _pending()[token] = (shape, mesh_data)
    try:
        getattr(cmds, COMMAND)(token)

    finally:
        _pending().pop(token, None)


def start_drag_edit(items: list[MeshEditItem]) -> DragCommand:
    """開始形状を一度だけ記録し、以後の更新で再利用するドラッグコマンドを返す。

    Args:
        items: shape・生成データ・各面のマテリアルの組。

    Returns:
        開始形状と最新形状を保持するドラッグコマンド。
    """
    ensure_plugin_loaded()
    if not hasattr(cmds, DRAG_COMMAND):
        raise RuntimeError("Restart Maya to load the updated Archibolt drag plug-in.")
    token = uuid.uuid4().hex
    _pending()[token] = items
    try:
        getattr(cmds, DRAG_COMMAND)(token)
        return _pending().pop(token)
    finally:
        _pending().pop(token, None)


def update_drag_edit(command: DragCommand, items: list[MeshEditItem]) -> None:
    """新たなUndo項目を追加せず、同じドラッグの最新形状へ置き換える。

    Args:
        command: ドラッグ開始時に作成したUndoコマンド。
        items: shape・生成データ・各面のマテリアルの組。
    """
    token = uuid.uuid4().hex
    _pending()[token] = (command, items)
    try:
        getattr(cmds, DRAG_UPDATE_COMMAND)(token)
    finally:
        _pending().pop(token, None)
