"""Archibolt Bevel のメッシュ生成で使う幾何計算を提供する。"""
from __future__ import annotations

from collections.abc import Sequence

import maya.api.OpenMaya as om

from .constants import GEOMETRY_EPS


def safe_normal(vector: om.MVector | om.MPoint, fallback: om.MVector | om.MPoint | None = None) -> om.MVector:
    """長さが十分なベクトルを正規化し、無効な場合はフォールバック方向を返す。

    Args:
        vector: 対象ベクトル。
        fallback: 対象が無効な場合に使う代替ベクトル。

    Returns:
        om.MVector: 正規化済みの安全な方向ベクトル。
    """
    v = om.MVector(vector)
    if v.length() < GEOMETRY_EPS:
        if fallback is None:
            return om.MVector(0.0, 1.0, 0.0)
        fb = om.MVector(fallback)
        if fb.length() < GEOMETRY_EPS:
            return om.MVector(0.0, 1.0, 0.0)
        fb.normalize()
        return fb
    v.normalize()
    return v

def project_onto_plane(vector: om.MVector | om.MPoint, plane_normal: om.MVector | om.MPoint) -> om.MVector:
    """指定した法線を持つ平面へベクトルを射影する。

    Args:
        vector: 対象ベクトル。
        plane_normal: 射影先平面の法線。

    Returns:
        om.MVector: 法線方向成分を除いたベクトル。
    """
    n = safe_normal(plane_normal)
    v = om.MVector(vector)
    return v - n * (v * n)

def project_orthogonal_to_axis(vector: om.MVector | om.MPoint, axis: om.MVector | om.MPoint) -> om.MVector:
    """指定軸に沿う成分を取り除き、軸に直交する成分だけを返す。

    Args:
        vector: 対象ベクトル。
        axis: 除去する軸方向。

    Returns:
        om.MVector: 軸方向成分を除いたベクトル。
    """
    a = safe_normal(axis)
    v = om.MVector(vector)
    return v - a * (v * a)

def _append_clean_face(face_counts: list[int], face_connects: list[int], verts: Sequence[int]) -> bool:
    """連続重複や閉じ点を取り除いた有効なフェースだけを出力配列へ追加する。

    Args:
        face_counts: 面ごとの頂点数を追記する配列。
        face_connects: 面ごとの頂点IDを追記する配列。
        verts: フェースを構成する頂点 ID 列。

    Returns:
        bool: フェースを追加できた場合は True。
    """
    cleaned = []
    for v in verts:
        if not cleaned or cleaned[-1] != v:
            cleaned.append(int(v))

    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1]:
        cleaned.pop()

    if len(cleaned) < 3:
        return False

    if len(set(cleaned)) < 3:
        return False

    face_counts.append(len(cleaned))
    face_connects.extend(cleaned)
    return True

def clean_face_vertices(verts: Sequence[int]) -> list[int]:
    """フェース頂点列から連続重複と閉じ点を除去し、無効な面は空リストにする。

    Args:
        verts: フェースを構成する頂点 ID 列。

    Returns:
        list[int]: 整理済みの頂点 ID 列。
    """
    cleaned = []
    for v in verts:
        if not cleaned or cleaned[-1] != int(v):
            cleaned.append(int(v))

    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1]:
        cleaned.pop()

    if len(cleaned) < 3 or len(set(cleaned)) < 3:
        return []
    return cleaned

def _polygon_area_vector(points: Sequence[om.MPoint], indices: Sequence[int]) -> om.MVector:
    """APIオブジェクトの生成を抑えて面積ベクトルを求める。"""
    if len(indices) < 3:
        return om.MVector()
    origin = points[indices[0]]
    ox, oy, oz = origin.x, origin.y, origin.z
    normal_x = normal_y = normal_z = 0.0
    previous = points[indices[1]]
    ax, ay, az = previous.x - ox, previous.y - oy, previous.z - oz
    for index in indices[2:]:
        point = points[index]
        bx, by, bz = point.x - ox, point.y - oy, point.z - oz
        normal_x += ay * bz - az * by
        normal_y += az * bx - ax * bz
        normal_z += ax * by - ay * bx
        ax, ay, az = bx, by, bz
    return om.MVector(normal_x, normal_y, normal_z)


def polygon_normal(points: Sequence[om.MPoint], indices: Sequence[int]) -> om.MVector:
    """頂点 ID 列からポリゴン法線を計算する。

    Args:
        points: 参照する頂点座標配列。
        indices: フェースを構成する頂点 ID 列。

    Returns:
        om.MVector: 計算できた単位法線。無効な場合はゼロベクトル。
    """
    normal = _polygon_area_vector(points, indices)
    if normal.length() < GEOMETRY_EPS:
        return om.MVector()
    normal.normalize()
    return normal

def orient_face(points: Sequence[om.MPoint], indices: Sequence[int], reference_normal: om.MVector | om.MPoint) -> list[int]:
    """フェース頂点列の向きを参照法線と同じ向きになるよう必要に応じて反転する。

    Args:
        points: 参照する頂点座標配列。
        indices: フェースを構成する頂点 ID 列。
        reference_normal: フェースの向きを合わせる参照法線。

    Returns:
        list[int]: 向きを調整した頂点 ID 列。
    """
    normal = _polygon_area_vector(points, indices)
    ref = om.MVector(reference_normal)
    if normal.length() < GEOMETRY_EPS or ref.length() < GEOMETRY_EPS:
        return list(indices)
    if normal * ref < 0.0:
        return list(reversed(indices))
    return list(indices)

def solve_two_vector_coeffs(target: om.MVector | om.MPoint, u: om.MVector | om.MPoint, v: om.MVector | om.MPoint,) -> tuple[float, float]:
    """2 つの基底方向の線形結合で目標ベクトルを表す係数を求める。

    Args:
        target: 表現したい目標ベクトル。
        u: 1 つ目の基底方向。
        v: 2 つ目の基底方向。

    Returns:
        tuple[float, float]: 2 方向に掛ける係数。
    """
    target = om.MVector(target)
    u = om.MVector(u)
    v = om.MVector(v)

    uu = u * u
    uv = u * v
    vv = v * v
    ut = u * target
    vt = v * target

    det = uu * vv - uv * uv
    if abs(det) < 1.0e-10:
        raise RuntimeError("The two profile directions are nearly parallel.")

    a = (ut * vv - vt * uv) / det
    b = (vt * uu - ut * uv) / det
    return a, b
