"""UV shell の特徴量構築処理を提供する。"""

from __future__ import annotations

import maya.api.OpenMaya as om

from .mesh_api import MeshApi
from .models import ShellFeatures


class ShellFeatureBuilder:
    """mesh 内の UV shell 特徴量をまとめて構築する。"""

    @classmethod
    def build_all(cls, mesh_name: str) -> dict[int, ShellFeatures]:
        """mesh 上の全 UV shell の特徴量を構築する。

        Args:
            mesh_name: mesh shape または transform 名。

        Returns:
            dict[int, ShellFeatures] : shell id をキーにした特徴量。
        """
        dag, mesh_fn = MeshApi.mesh_fn(mesh_name)
        mesh_full = dag.fullPathName()
        uv_set = MeshApi.current_uv_set(mesh_fn)
        shell_ids_per_uv, shell_count = MeshApi.uv_shell_ids(mesh_fn, uv_set)
        shell_data = _ShellFeatureData(mesh_fn, mesh_full, uv_set, shell_ids_per_uv, shell_count)
        shell_data.collect()
        return shell_data.features()


class _ShellFeatureData:
    """ShellFeatureBuilder の集計状態を保持する。"""

    mesh_fn: om.MFnMesh
    mesh_full: str
    uv_set: str
    shell_ids_per_uv: list[int]
    shell_count: int
    uv_count: int

    def __init__(self, mesh_fn: om.MFnMesh, mesh_full: str, uv_set: str, shell_ids_per_uv: list[int], shell_count: int) -> None:
        """_ShellFeatureData を初期化する。

        Args:
            mesh_fn: 対象 mesh の MFnMesh。
            mesh_full: 対象 mesh の full path。
            uv_set: 取得対象の UV set 名。
            shell_ids_per_uv: UV id から shell id への対応表。
            shell_count: mesh 内の UV shell 数。
        """
        self.mesh_fn = mesh_fn
        self.mesh_full = mesh_full
        self.uv_set = uv_set
        self.shell_ids_per_uv = shell_ids_per_uv
        self.shell_count = shell_count
        self.uv_count = len(shell_ids_per_uv)
        self.shell_to_uvs: dict[int, list[int]] = {}
        self.shell_face_ids: dict[int, list[int]] = {}
        self.shell_vertex_set: dict[int, set[int]] = {}
        self.shell_edge_set: dict[int, set[tuple[int, int]]] = {}
        self.shell_area: dict[int, float] = {}
        self.u_array: list[float] = []
        self.v_array: list[float] = []
        self._initialize()

    def _initialize(self) -> None:
        """集計用コンテナを初期化する。"""
        for shell_id in range(self.shell_count):
            self.shell_to_uvs[shell_id] = []
            self.shell_face_ids[shell_id] = []
            self.shell_vertex_set[shell_id] = set()
            self.shell_edge_set[shell_id] = set()
            self.shell_area[shell_id] = 0.0
        for uv_id, shell_id in enumerate(self.shell_ids_per_uv):
            self.shell_to_uvs[int(shell_id)].append(uv_id)
        self._read_uv_arrays()

    def _read_uv_arrays(self) -> None:
        """UV 座標配列を一括取得する。"""
        uv_result = self.mesh_fn.getUVs(self.uv_set)
        if isinstance(uv_result, (tuple, list)) and len(uv_result) == 2:
            self.u_array = list(uv_result[0])
            self.v_array = list(uv_result[1])

    def collect(self) -> None:
        """face 単位で UV shell 特徴量を集計する。"""
        polygon_count = int(self.mesh_fn.numPolygons)
        for face_id in range(polygon_count):
            self._collect_face(face_id)

    def _collect_face(self, face_id: int) -> None:
        """指定 face の情報を shell 集計へ反映する。

        Args:
            face_id: 集計対象の face id。
        """
        verts = list(self.mesh_fn.getPolygonVertices(face_id))
        if not verts:
            return
        face_uv_ids = self._face_uv_ids(face_id, len(verts))
        touched = self._touched_shell_ids(face_uv_ids)
        if not touched:
            return
        edges = self._face_edges(verts)
        area_contrib = self._face_area(face_uv_ids)
        int_verts: list[int] = []
        for vertex_id in verts:
            int_verts.append(int(vertex_id))
        for shell_id in touched:
            self.shell_face_ids[shell_id].append(face_id)
            self.shell_vertex_set[shell_id].update(int_verts)
            self.shell_edge_set[shell_id].update(edges)
            self.shell_area[shell_id] += area_contrib

    def _face_uv_ids(self, face_id: int, vertex_count: int) -> list[int]:
        """face を構成する UV id を取得する。

        Args:
            face_id: 取得対象の face id。
            vertex_count: face を構成する vertex 数。

        Returns:
            list[int] : face 頂点順の UV id。
        """
        if hasattr(self.mesh_fn, "getPolygonUVids"):
            return list(self.mesh_fn.getPolygonUVids(face_id, self.uv_set))
        face_uv_ids: list[int] = []
        for local_vertex_index in range(vertex_count):
            face_uv_ids.append(int(self.mesh_fn.getPolygonUVid(face_id, local_vertex_index, self.uv_set)))
        return face_uv_ids

    def _touched_shell_ids(self, face_uv_ids: list[int]) -> set[int]:
        """face が触れている shell id を返す。

        Args:
            face_uv_ids: face を構成する UV id。

        Returns:
            set[int] : face が触れている shell id。
        """
        touched: set[int] = set()
        for uv_id in face_uv_ids:
            if 0 <= uv_id < self.uv_count:
                touched.add(int(self.shell_ids_per_uv[uv_id]))
        return touched

    def _face_edges(self, verts: list[int]) -> list[tuple[int, int]]:
        """face の edge を vertex pair として返す。

        Args:
            verts: face を構成する vertex id。

        Returns:
            list[tuple[int, int]] : 小さい vertex id を先にした edge 一覧。
        """
        edges: list[tuple[int, int]] = []
        vertex_count = len(verts)
        for index in range(vertex_count):
            start = int(verts[index])
            end = int(verts[(index + 1) % vertex_count])
            if start > end:
                start, end = end, start
            edges.append((start, end))
        return edges

    def _face_area(self, face_uv_ids: list[int]) -> float:
        """face の UV 空間面積を返す。

        Args:
            face_uv_ids: face を構成する UV id。

        Returns:
            float : UV 空間上の面積。
        """
        if len(self.u_array) != self.uv_count or len(self.v_array) != self.uv_count:
            return 0.0
        valid_ids: list[int] = []
        for uv_id in face_uv_ids:
            if 0 <= uv_id < self.uv_count:
                valid_ids.append(uv_id)
        return self._polygon_area_2d(valid_ids)

    def _polygon_area_2d(self, uv_ids: list[int]) -> float:
        """shoelace formula で polygon の面積を計算する。

        Args:
            uv_ids: polygon 頂点順の UV id。

        Returns:
            float : UV 空間上の絶対面積。
        """
        point_count = len(uv_ids)
        if point_count < 3:
            return 0.0
        total = 0.0
        for index in range(point_count):
            next_index = (index + 1) % point_count
            current_uv_id = uv_ids[index]
            next_uv_id = uv_ids[next_index]
            total += self.u_array[current_uv_id] * self.v_array[next_uv_id] - self.u_array[next_uv_id] * self.v_array[current_uv_id]
        return abs(total) * 0.5

    def features(self) -> dict[int, ShellFeatures]:
        """集計済み情報から ShellFeatures を構築する。

        Returns:
            dict[int, ShellFeatures] : shell id をキーにした特徴量。
        """
        features: dict[int, ShellFeatures] = {}
        for shell_id, uv_ids in self.shell_to_uvs.items():
            face_ids = sorted(self.shell_face_ids[shell_id])
            vertex_set = self.shell_vertex_set[shell_id]
            edge_set = self.shell_edge_set[shell_id]
            features[shell_id] = ShellFeatures(
                mesh=self.mesh_full,
                shell_id=shell_id,
                uv_ids=sorted(uv_ids),
                face_ids=face_ids,
                vertex_ids=sorted(vertex_set),
                edge_count=len(edge_set),
                face_count=len(face_ids),
                vertex_count=len(vertex_set),
                area=self.shell_area[shell_id],
            )
        return features
