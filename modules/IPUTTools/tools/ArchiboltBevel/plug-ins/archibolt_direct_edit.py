"""元shapeのメッシュ入力を置き換える、Undo/Redo対応のMayaコマンド。"""
from __future__ import annotations

import sys
import types

import maya.api.OpenMaya as om
import maya.cmds as cmds
from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location
from types import ModuleType
from typing import Any

COMMAND = "archiboltBevelEdit"
DRAG_COMMAND = "archiboltBevelDrag"
DRAG_UPDATE_COMMAND = "archiboltBevelDragUpdate"
REGISTRY = "_archibolt_bevel_pending_edits"
MeshEditItem = tuple[str, om.MObject, tuple[str, ...]]


def _load_support(name: str, path: Path) -> ModuleType:
    """Mayaの読込順に依存せず、同梱ファイルを絶対パスで読み込む。

    Mayaは__file__無しで実行するため、この関数のco_filenameをプラグインの
    実際の配置場所として使用する。
    """
    spec = spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load Archibolt support module: {path}")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_support_root = Path(_load_support.__code__.co_filename).resolve().parent
_state_support = _load_support("_archibolt_mesh_state", _support_root.parent / "core" / "native_mesh_state.py")
_material_support = _load_support("_archibolt_materials", _support_root.parent / "core" / "materials.py")
MeshEditState = _state_support.MeshEditState


def _materials(shape: str) -> tuple[str, ...]:
    """同梱サービスで面ごとの割り当てを保存する。"""
    return _material_support.read_materials(shape)


def _assign_materials(shape: str, materials: tuple[str, ...]) -> None:
    """コマンド自身が戻せる割り当てを、新たなUndo項目を作らず反映する。"""
    with _material_support.without_undo_recording():
        _material_support.assign_materials(shape, materials)


def maya_useNewAPI() -> None:
    """MayaへPython API 2.0の引数を使うプラグインであることを通知する。"""
    pass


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


class DirectMeshEdit(om.MPxCommand):
    """通常の数値変更を一つのUndoコマンドへ記録する。"""
    state: MeshEditState

    def isUndoable(self) -> bool:
        """このコマンドをUndoへ記録する必要があるかMayaへ伝える。

        Returns:
            条件を満たす場合はTrue。
        """
        return True

    def doIt(self, args: om.MArgList) -> None:
        """トークンで受け取ったデータを適用し、MayaがUndo/Redoできる状態を保持する。

        Args:
            args: 受け渡しトークンを含むMayaのコマンド引数。
        """
        shape, after = _pending().pop(args.asString(0))
        self.state = MeshEditState(shape, after)
        self.redoIt()

    def redoIt(self) -> None:
        """保持した最終形状へ戻し、複数対象の途中失敗は開始状態へ巻き戻す。"""
        self.state.redoIt()

    def undoIt(self) -> None:
        """開始形状と接続を復元し、次のRedoに必要な最終データを維持する。"""
        self.state.undoIt()


class DirectMeshDrag(om.MPxCommand):
    """1回のドラッグ。開始時と最後に表示した形だけを保持する。"""
    shapes: list[str]
    before_materials: list[tuple[str, ...]]
    after_materials: list[tuple[str, ...]]
    states: list[MeshEditState]
    applied: bool

    def isUndoable(self) -> bool:
        """このコマンドをUndoへ記録する必要があるかMayaへ伝える。

        Returns:
            条件を満たす場合はTrue。
        """
        return True

    def doIt(self, args: om.MArgList) -> None:
        """トークンで受け取ったデータを適用し、MayaがUndo/Redoできる状態を保持する。

        Args:
            args: 受け渡しトークンを含むMayaのコマンド引数。
        """
        token = args.asString(0)
        items = _pending().pop(token)
        self.shapes, self.before_materials, self.after_materials, self.states = [], [], [], []
        for shape, data, materials in items:
            self.shapes.append(shape)
            self.before_materials.append(_materials(shape))
            self.after_materials.append(materials)
            self.states.append(MeshEditState(shape, data))
        self.applied = False
        self.redoIt()
        _pending()[token] = self

    def redoIt(self) -> None:
        """保持した最終形状へ戻し、複数対象の途中失敗は開始状態へ巻き戻す。"""
        done = []
        try:
            for state in self.states:
                state.redoIt()
                done.append(state)
            for shape, materials in zip(self.shapes, self.after_materials):
                _assign_materials(shape, materials)
        except Exception:
            for state in reversed(done):
                state.undoIt()
            for shape, materials in zip(self.shapes, self.before_materials):
                _assign_materials(shape, materials)
            raise
        self.applied = True

    def undoIt(self) -> None:
        """開始形状と接続を復元し、次のRedoに必要な最終データを維持する。"""
        for state in reversed(self.states):
            state.undoIt()
        for shape, materials in zip(self.shapes, self.before_materials):
            _assign_materials(shape, materials)
        self.applied = False

    def update(self, items: list[MeshEditItem]) -> None:
        """一つのドラッグの最新データを差し替え、失敗時は直前に表示した形状へ戻す。

        Args:
            items: shape・生成データ・各面のマテリアルの組。
        """
        shapes = []
        for shape, _data, _materials in items:
            shapes.append(shape)
        if not self.applied or shapes != self.shapes:
            raise RuntimeError("The drag edit was interrupted. Release the mouse and select edges again.")
        old_data = []
        for state in self.states:
            old_data.append(state.after)
        try:
            for state, (shape, data, materials) in zip(self.states, items):
                state.replace_drag_geometry(data)
                _assign_materials(shape, materials)
        except Exception:
            for state, shape, data, materials in zip(self.states, self.shapes, old_data, self.after_materials):
                state.replace_drag_geometry(data)
                _assign_materials(shape, materials)
            raise
        for state, (_shape, data, _materials) in zip(self.states, items):
            state.after = data
        self.after_materials = []
        for _shape, _data, materials in items:
            self.after_materials.append(materials)


class DirectMeshDragUpdate(om.MPxCommand):
    """進行中のドラッグを更新する、Undo項目を増やさないコマンド。"""
    def isUndoable(self) -> bool:
        """このコマンドをUndoへ記録する必要があるかMayaへ伝える。

        Returns:
            条件を満たす場合はTrue。
        """
        return False

    def doIt(self, args: om.MArgList) -> None:
        """トークンで受け取ったデータを適用し、MayaがUndo/Redoできる状態を保持する。

        Args:
            args: 受け渡しトークンを含むMayaのコマンド引数。
        """
        command, items = _pending().pop(args.asString(0))
        command.update(items)


def initializePlugin(obj: om.MObject) -> None:
    """直接編集・ドラッグ開始・途中更新の三コマンドをMayaへ登録する。

    Args:
        obj: Mayaから渡されるプラグインオブジェクト。
    """
    plugin = om.MFnPlugin(obj, "IPUTTools", "3.2", "Any")
    plugin.registerCommand(COMMAND, DirectMeshEdit)
    plugin.registerCommand(DRAG_COMMAND, DirectMeshDrag)
    plugin.registerCommand(DRAG_UPDATE_COMMAND, DirectMeshDragUpdate)


def uninitializePlugin(obj: om.MObject) -> None:
    """登録を逆順に解除し、アンロード後に古いコマンドを残さない。

    Args:
        obj: Mayaから渡されるプラグインオブジェクト。
    """
    plugin = om.MFnPlugin(obj)
    plugin.deregisterCommand(DRAG_UPDATE_COMMAND)
    plugin.deregisterCommand(DRAG_COMMAND)
    plugin.deregisterCommand(COMMAND)
