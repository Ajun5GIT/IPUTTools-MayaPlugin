"""Maya API 2.0 のメッシュ操作を薄く包む。"""

from __future__ import annotations

from typing import Any

import maya.api.OpenMaya as om


class MayaMeshApi:
    """UV Texel Density計算で使うMayaメッシュAPIの互換レイヤー。"""

    @staticmethod
    def dag_path(mesh_name: str) -> om.MDagPath:
        """メッシュ名からshapeのDAGパスを取得する。

        Args:
            mesh_name: transformまたはshapeのMayaノード名。

        Returns:
            om.MDagPath : shapeへ解決したDAGパス。
        """
        selection = om.MSelectionList()
        selection.add(mesh_name)
        dag_path = selection.getDagPath(0)

        if dag_path.node().hasFn(om.MFn.kTransform):
            dag_path.extendToShape()

        return dag_path

    @staticmethod
    def current_uv_set_name(mesh_fn: om.MFnMesh) -> str:
        """メッシュの現在UVセット名を取得する。

        Args:
            mesh_fn: 対象メッシュのMFnMesh。

        Returns:
            str : 現在UVセット名。現在名が空の場合は先頭のUVセット名。
        """
        current_name = mesh_fn.currentUVSetName()
        if current_name:
            return current_name

        uv_sets = mesh_fn.getUVSetNames()
        if uv_sets:
            return uv_sets[0]
        return ""

    @staticmethod
    def uv_shell_ids(mesh_fn: om.MFnMesh, uv_set_name: str) -> tuple[list[int], int]:
        """UVごとのシェルIDとシェル数を取得する。

        Args:
            mesh_fn: 対象メッシュのMFnMesh。
            uv_set_name: 調査するUVセット名。

        Returns:
            tuple[list[int], int] : UV番号順のシェルID配列と総シェル数。
        """
        try:
            result = mesh_fn.getUvShellsIds(uv_set_name)
        except TypeError:
            result = mesh_fn.getUvShellsIds()

        if not isinstance(result, (list, tuple)) or len(result) != 2:
            raise RuntimeError(f"Unexpected getUvShellsIds() return value: {result}")

        first, second = result
        if isinstance(first, int):
            return list(second), int(first)

        return list(first), int(second)

    @staticmethod
    def uvs(mesh_fn: om.MFnMesh, uv_set_name: str) -> tuple[Any, Any]:
        """UV座標配列を取得する。

        Args:
            mesh_fn: 対象メッシュのMFnMesh。
            uv_set_name: 調査するUVセット名。

        Returns:
            tuple[Any, Any] : U座標配列とV座標配列。
        """
        try:
            return mesh_fn.getUVs(uv_set_name)
        except TypeError:
            return mesh_fn.getUVs()

    @staticmethod
    def polygon_has_uvs(poly_iter: om.MItMeshPolygon, uv_set_name: str) -> bool:
        """現在フェースがUVを持つか調べる。

        Args:
            poly_iter: 対象フェースを指しているMItMeshPolygon。
            uv_set_name: 調査するUVセット名。

        Returns:
            bool : UVを持つ場合はTrue。
        """
        try:
            return bool(poly_iter.hasUVs(uv_set_name))
        except TypeError:
            return bool(poly_iter.hasUVs())

    @staticmethod
    def polygon_uv_index(poly_iter: om.MItMeshPolygon, local_vertex_index: int, uv_set_name: str) -> int:
        """現在フェースのローカル頂点に対応するUV番号を取得する。

        Args:
            poly_iter: 対象フェースを指しているMItMeshPolygon。
            local_vertex_index: フェース内の頂点番号。
            uv_set_name: 調査するUVセット名。

        Returns:
            int : 対応するUV番号。
        """
        try:
            return int(poly_iter.getUVIndex(local_vertex_index, uv_set_name))
        except TypeError:
            return int(poly_iter.getUVIndex(local_vertex_index))

    @staticmethod
    def polygon_uv_area(poly_iter: om.MItMeshPolygon, uv_set_name: str) -> float:
        """現在フェースのUV面積を取得する。

        Args:
            poly_iter: 対象フェースを指しているMItMeshPolygon。
            uv_set_name: 調査するUVセット名。

        Returns:
            float : UV空間上のフェース面積。
        """
        try:
            return float(poly_iter.getUVArea(uv_set_name))
        except TypeError:
            return float(poly_iter.getUVArea())

    @staticmethod
    def polygon_world_area(poly_iter: om.MItMeshPolygon) -> float:
        """現在フェースのワールド面積を取得する。

        Args:
            poly_iter: 対象フェースを指しているMItMeshPolygon。

        Returns:
            float : ワールド空間上のフェース面積。
        """
        try:
            return float(poly_iter.getArea(om.MSpace.kWorld))
        except TypeError:
            return float(poly_iter.getArea())
