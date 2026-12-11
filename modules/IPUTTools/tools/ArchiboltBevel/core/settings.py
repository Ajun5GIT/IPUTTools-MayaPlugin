"""Archibolt Bevel の設定値、オフセットキー、生成結果データを定義する。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import maya.api.OpenMaya as om


@dataclass
class ArchiboltSettings:
    """ベベル生成に使うオフセット、分割数、表示オプションを保持する。"""
    face_a_offset: float = 0.1
    face_b_offset: float = 0.1
    strip_count: int = 4
    profile_intensity: float = 1.0
    flip_sides: bool = False
    uniform_width: bool = True
    delete_history_before_bevel: bool = True
    merge_vertices: bool = True
    harden_edges: bool = True
    show_removed_faces: bool = False
    show_island_classification: bool = False
    suppress_turn_filler_faces: bool = False

@dataclass(frozen=True)
class OffsetKey:
    """エッジ、フェース、頂点の組み合わせでオフセット点を参照するキーを表す。"""
    edge_id: int
    face_id: int
    vertex_id: int

@dataclass
class MeshBuildResult:
    """シーンノードを作らずに生成したメッシュデータと元面の対応を保持する。"""
    mesh_data: om.MObject
    mesh_object: om.MObject
    face_sources: list[int | None]
    warnings: list[str]
