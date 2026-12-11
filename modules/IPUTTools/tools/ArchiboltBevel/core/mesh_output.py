"""使用頂点を詰めて、UVセットを備えたメッシュデータを作る。"""
from __future__ import annotations

import maya.api.OpenMaya as om


def create_mesh_data(points: list[om.MPoint], used: list[int], remap: dict[int, int], counts: list[int], connects: list[int], uv_sets: tuple[str, ...], data: om.MObject) -> tuple[om.MObject, om.MFnMesh]:
    """通常はノードを作らず出力し、複数UVセットも欠落させない。

    API 2.0のcreateUVSetはmesh dataに対応しない。map1以外が必要な場合だけ
    一時ノードにセットを準備してデータへコピーし、必ずノードを削除する。
    この処理は選択とUndoキューを変更せず、元のshapeにも接続しない。

    Args:
        points: 未使用頂点も含む計算結果の座標。
        used: 出力に必要な頂点IDの並び。
        remap: 計算時IDから出力IDへの対応。
        counts: 各面の頂点数。
        connects: 計算時IDで表した面の接続。
        uv_sets: 元メッシュが持つUVセット名。
        data: 呼び出し元が寿命を管理する出力データ。

    Returns:
        出力のメッシュ本体と、その関数セット。ラッパーdataの寿命も呼び出し元が保持する。
    """
    vertices = []
    for vertex in used:
        vertices.append(points[vertex])
    indices = []
    for vertex in connects:
        indices.append(remap[vertex])
    if not uv_sets or uv_sets == ("map1",):
        mesh = om.MFnMesh()
        mesh_object = mesh.create(vertices, counts, indices, parent=data)
        return mesh_object, mesh
    return _create_with_uv_sets(vertices, counts, indices, uv_sets, data)


def _create_with_uv_sets(points: list[om.MPoint], counts: list[int], connects: list[int], uv_sets: tuple[str, ...], data: om.MObject) -> tuple[om.MObject, om.MFnMesh]:
    """ノード専用のUVセットAPIを短いスコープで使い、データだけを残す。"""
    mesh = om.MFnMesh()
    transform = mesh.create(points, counts, connects)
    cleanup = om.MDagModifier()
    cleanup.deleteNode(transform)
    try:
        if uv_sets[0] != "map1":
            mesh.renameUVSet("map1", uv_sets[0])
        for name in uv_sets:
            if name not in mesh.getUVSetNames():
                mesh.createUVSet(name)
        mesh_object = om.MFnMesh().copy(mesh.object(), data)
    finally:
        cleanup.doIt()
    return mesh_object, om.MFnMesh(mesh_object)
