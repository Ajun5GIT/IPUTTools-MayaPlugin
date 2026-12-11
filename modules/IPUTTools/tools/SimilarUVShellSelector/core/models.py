"""SimilarUVShellSelector で扱うデータ構造を提供する。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ShellFeatures:
    """1つの UV shell のトポロジー情報と面積情報を保持する。"""

    mesh: str
    shell_id: int
    uv_ids: list[int]
    face_ids: list[int]
    vertex_ids: list[int]
    edge_count: int
    face_count: int
    vertex_count: int
    area: float

    def uv_components(self) -> list[str]:
        """UV component 文字列を返す。

        Returns:
            list[str] : mesh.map[n] 形式の UV component 文字列。
        """
        components: list[str] = []
        for uv_id in self.uv_ids:
            components.append(f"{self.mesh}.map[{uv_id}]")
        return components


@dataclass
class MatchSettings:
    """UV shell の類似判定に使う条件を保持する。"""

    use_face_count: bool = True
    use_vertex_count: bool = True
    use_edge_count: bool = True
    use_area: bool = True
    face_count_tol: int = 0
    vertex_count_tol: int = 0
    edge_count_tol: int = 0
    area_tol_percent: float = 5.0
