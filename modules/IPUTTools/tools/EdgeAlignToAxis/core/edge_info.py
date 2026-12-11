"""EdgeAlignToAxis のエッジ情報データを扱う。"""

from __future__ import annotations

from dataclasses import dataclass

import maya.api.OpenMaya as om2


@dataclass
class EdgeInfo:
    """Maya の mesh edge から取得した位置と頂点情報を保持する。"""

    component: str
    transform_name: str
    mesh_dag_path: om2.MDagPath
    edge_index: int
    point_a: om2.MPoint
    point_b: om2.MPoint
    vertex_a: int
    vertex_b: int

    @property
    def vector(self) -> om2.MVector:
        """
        エッジの端点差分から、現在のワールド方向を得る。

        Returns:
            om2.MVector: point_a から point_b へ向かうベクトル。
        """
        return om2.MVector(self.point_b - self.point_a)

    @property
    def length(self) -> float:
        """
        エッジのワールド空間上の長さを得て、有効な整列対象か判定できるようにする。

        Returns:
            float: エッジの長さ。
        """
        return self.vector.length()

    def outward_vector_from_shared_vertex(self, shared_vertex_index: int) -> om2.MVector:
        """
        隣接エッジの共有頂点から外側へ向かう方向を取得する。

        Args:
            shared_vertex_index: 2 エッジが共有する頂点 ID。

        Returns:
            om2.MVector: 共有頂点から反対側へ向かうベクトル。
        """
        if self.vertex_a == shared_vertex_index:
            return om2.MVector(self.point_b - self.point_a)
        if self.vertex_b == shared_vertex_index:
            return om2.MVector(self.point_a - self.point_b)
        raise RuntimeError("Shared vertex is not part of this edge.")
