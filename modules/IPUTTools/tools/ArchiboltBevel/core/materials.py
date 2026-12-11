"""面とマテリアルの対応を読み書きし、連続した面指定へまとめる。"""
from __future__ import annotations

from collections.abc import Sequence
from contextlib import contextmanager
from collections.abc import Generator

import maya.api.OpenMaya as om
import maya.cmds as cmds

DEFAULT_MATERIAL = "initialShadingGroup"


def read_materials(shape: str) -> tuple[str, ...]:
    """Undo用に、各面が参照しているシェーディンググループ名を保存する。"""
    selection = om.MSelectionList()
    selection.add(shape)
    path = selection.getDagPath(0)
    shaders, indices = om.MFnMesh(path).getConnectedShaders(path.instanceNumber())
    names = []
    for shader in shaders:
        names.append(om.MFnDependencyNode(shader).name())
    result = []
    for index in indices:
        result.append(names[index] if index >= 0 else DEFAULT_MATERIAL)
    return tuple(result)


def mapped_materials(materials: Sequence[str], sources: Sequence[int | None]) -> tuple[str, ...]:
    """元面の対応を使い、ベベルで増減した面の割り当てを決める。"""
    result = []
    for source in sources:
        result.append(materials[source] if source is not None else DEFAULT_MATERIAL)
    return tuple(result)


def _face_ranges(shape: str, indices: list[int]) -> list[str]:
    """連続する面を範囲指定に圧縮し、大きいメッシュのsets呼び出しを軽くする。"""
    faces = []
    first = last = indices[0]
    for index in indices[1:] + [None]:
        if index == last + 1:
            last = index
            continue
        faces.append(f"{shape}.f[{first}:{last}]" if first != last else f"{shape}.f[{first}]")
        first = last = index
    return faces


def assign_materials(shape: str, materials: Sequence[str]) -> None:
    """現在の面へ割り当てる。呼び出し元が必要に応じてUndo記録を制御する。"""
    groups: dict[str, list[int]] = {}
    for index, shader in enumerate(materials):
        groups.setdefault(shader, []).append(index)
    if len(groups) == 1:
        cmds.sets(shape, edit=True, forceElement=next(iter(groups)))
        return
    for shader, indices in groups.items():
        cmds.sets(_face_ranges(shape, indices), edit=True, forceElement=shader)


@contextmanager
def without_undo_recording() -> Generator[None, None, None]:
    """Undo/Redo中の補助割り当てを記録せず、既存キューを保ったまま戻す。

    このスコープではQtへ制御を戻さない。外部のユーザー操作が記録されなくなる
    時間を作らず、コマンド自身のUndo/Redoに必要な処理だけを実行する。
    """
    enabled = cmds.undoInfo(query=True, state=True)
    if enabled:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        yield
    finally:
        if enabled:
            cmds.undoInfo(stateWithoutFlush=True)
