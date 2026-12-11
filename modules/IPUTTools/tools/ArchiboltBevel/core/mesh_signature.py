"""Undo/Redoで表示された形状が、この編集の記録に含まれるか照合する。"""
from array import array
from collections.abc import Iterable
import hashlib

import maya.api.OpenMaya as om


def mesh_signature(entries: Iterable[tuple[str, om.MObject]]) -> bytes:
    """UUID・頂点座標・接続を同じ順序でハッシュ化し、別メッシュとの混同を防ぐ。

    Args:
        entries: 対象UUIDと、シーンまたは保持済みメッシュデータの組。

    Returns:
        形状状態を比較するためのSHA-256ダイジェスト。
    """
    digest = hashlib.sha256()
    for identity, mesh_object in entries:
        digest.update(identity.encode("ascii"))
        mesh = om.MFnMesh(mesh_object)
        digest.update(array("d", (coordinate for point in mesh.getPoints() for coordinate in (point.x, point.y, point.z))).tobytes())
        counts, vertices = mesh.getVertices()
        digest.update(array("i", counts).tobytes())
        digest.update(array("i", vertices).tobytes())
    return digest.digest()
