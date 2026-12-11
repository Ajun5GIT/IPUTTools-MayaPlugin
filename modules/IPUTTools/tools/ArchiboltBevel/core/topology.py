"""Maya の選択エッジを取得し、処理可能なエッジ島へ分類する処理を提供する。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from collections.abc import Iterable, Sequence

import maya.api.OpenMaya as om

from .constants import GEOMETRY_EPS


class EdgeSelectionRequired(RuntimeError):
    """未選択を計算処理の障害と区別し、利用者へ選択操作を案内する。"""


@dataclass
class MeshSelection:
    """1 つのメッシュ shape と、そのメッシュ上で選択されたエッジ ID 群を保持する。"""
    dag_path: om.MDagPath
    edge_ids: set[int] = field(default_factory=set)

def get_selected_mesh_edges() -> list[MeshSelection]:
    """現在の Maya 選択から、メッシュ shape ごとの選択エッジ ID を収集する。

    Returns:
        list[MeshSelection]: メッシュ別にまとめた選択エッジ情報。
    """
    selection = om.MGlobal.getActiveSelectionList()
    if selection.length() == 0:
        raise EdgeSelectionRequired("Select one or more polygon mesh edges.")

    by_shape: dict[str, MeshSelection] = {}
    iter_sel = om.MItSelectionList(selection, om.MFn.kMeshEdgeComponent)

    while not iter_sel.isDone():
        dag, comp = iter_sel.getComponent()
        if comp.isNull():
            iter_sel.next()
            continue

        dag.extendToShape()
        key = dag.fullPathName()
        comp_fn = om.MFnSingleIndexedComponent(comp)
        edge_ids: set[int] = set()
        for edge_id in comp_fn.getElements():
            edge_ids.add(int(edge_id))

        if key not in by_shape:
            by_shape[key] = MeshSelection(dag_path=om.MDagPath(dag), edge_ids=set())
        by_shape[key].edge_ids.update(edge_ids)
        iter_sel.next()

    result: list[MeshSelection] = []
    for item in by_shape.values():
        if item.edge_ids:
            result.append(item)
    if not result:
        raise EdgeSelectionRequired("Select one or more polygon mesh edges.")
    return result

@dataclass(frozen=True)
class EdgeInfo:
    """エッジ ID、両端頂点、隣接する 2 つのフェース ID を保持する。"""
    edge_id: int
    v0: int
    v1: int
    faces: tuple[int, int]

@dataclass
class EdgeComponent:
    """連結した選択エッジ島の並び順、頂点次数、島種別を保持する。"""
    component_id: int
    edge_ids: list[int]
    vertex_degree: dict[int, int]
    ordered_edge_ids: list[int]
    ordered_vertices: list[int]
    island_type: str
    is_loop: bool
    is_chain: bool

def _edge_direction_away_from_vertex(points: Sequence[om.MPoint], info: EdgeInfo, vertex_id: int,) -> om.MVector:
    """エッジ上の指定頂点から反対側の頂点へ向かう単位方向を求める。

    Args:
        points: 参照する頂点座標配列。
        info: 方向を調べる辺の端点と隣接面。
        vertex_id: 対象頂点 ID。

    Returns:
        om.MVector: 反対側へ向かう単位方向。無効な場合はゼロベクトル。
    """
    if vertex_id == info.v0:
        other_vertex = info.v1
    elif vertex_id == info.v1:
        other_vertex = info.v0
    else:
        return om.MVector()

    direction = om.MVector(points[other_vertex]) - om.MVector(points[vertex_id])
    if direction.length() < GEOMETRY_EPS:
        return om.MVector()

    direction.normalize()
    return direction

def _chain_turn_angle_degrees_at_vertex(points: Sequence[om.MPoint], edge_a: EdgeInfo, edge_b: EdgeInfo, vertex_id: int,) -> float | None:
    """2 本のエッジが共有頂点で作る曲がり角を度数で計算する。

    Args:
        points: 参照する頂点座標配列。
        edge_a: 1 本目のエッジ情報または ID。
        edge_b: 2 本目のエッジ情報または ID。
        vertex_id: 対象頂点 ID。

    Returns:
        float | None: 曲がり角の角度。方向が無効な場合は None。
    """
    dir_a = _edge_direction_away_from_vertex(points, edge_a, vertex_id)
    dir_b = _edge_direction_away_from_vertex(points, edge_b, vertex_id)

    if dir_a.length() < GEOMETRY_EPS or dir_b.length() < GEOMETRY_EPS:
        return None

    dot = max(-1.0, min(1.0, dir_a * dir_b))
    return math.degrees(math.acos(dot))

def _is_processable_chain_turn_at_vertex(points: Sequence[om.MPoint], edge_a: EdgeInfo, edge_b: EdgeInfo, vertex_id: int, min_angle_degrees: float = 15.0,) -> bool:
    """共有フェースを持たないチェーン曲がり角が、安全に処理できる角度か判定する。

    Args:
        points: 参照する頂点座標配列。
        edge_a: 1 本目のエッジ情報または ID。
        edge_b: 2 本目のエッジ情報または ID。
        vertex_id: 対象頂点 ID。
        min_angle_degrees: 処理可能とみなす最小角度。

    Returns:
        bool: 最小角度以上で処理可能なら True。
    """
    angle = _chain_turn_angle_degrees_at_vertex(points, edge_a, edge_b, vertex_id)
    if angle is None:
        return False

    return angle >= min_angle_degrees

def _edge_vertices(mesh_obj: om.MObject, edge_id: int) -> tuple[int, int]:
    """Maya メッシュから指定エッジの両端頂点 ID を取得する。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。
        edge_id: 対象エッジ ID。

    Returns:
        tuple[int, int]: エッジ両端の頂点 ID。
    """
    it = om.MItMeshEdge(mesh_obj)
    it.setIndex(edge_id)
    return int(it.vertexId(0)), int(it.vertexId(1))

def _edge_connected_faces(mesh_obj: om.MObject, edge_id: int) -> list[int]:
    """Maya メッシュから指定エッジに接続するフェース ID を取得する。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。
        edge_id: 対象エッジ ID。

    Returns:
        list[int]: 接続フェース ID の一覧。
    """
    it = om.MItMeshEdge(mesh_obj)
    it.setIndex(edge_id)
    result: list[int] = []
    for face_id in it.getConnectedFaces():
        result.append(int(face_id))
    return result

def _face_vertices(mesh_obj: om.MObject, face_id: int) -> list[int]:
    """Maya メッシュから指定フェースの境界頂点 ID を取得する。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。
        face_id: 対象フェース ID。

    Returns:
        list[int]: フェース境界順の頂点 ID。
    """
    it = om.MItMeshPolygon(mesh_obj)
    it.setIndex(face_id)
    result: list[int] = []
    for vertex_id in it.getVertices():
        result.append(int(vertex_id))
    return result

def _iter_all_faces(mesh_obj: om.MObject) -> Iterable[tuple[int, list[int]]]:
    """Maya メッシュ内の全フェース ID と境界頂点列を順に返す。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。

    Returns:
        Iterable[tuple[int, list[int]]]: フェース ID と頂点 ID 列の反復子。
    """
    it = om.MItMeshPolygon(mesh_obj)
    while not it.isDone():
        vertices: list[int] = []
        for vertex_id in it.getVertices():
            vertices.append(int(vertex_id))
        yield int(it.index()), vertices
        it.next()

def _vertex_connected_faces(mesh_obj: om.MObject, vertex_id: int) -> list[int]:
    """Maya メッシュから指定頂点に接続するフェース ID を取得する。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。
        vertex_id: 対象頂点 ID。

    Returns:
        list[int]: 接続フェース ID の一覧。
    """
    it = om.MItMeshVertex(mesh_obj)
    it.setIndex(vertex_id)
    result: list[int] = []
    for face_id in it.getConnectedFaces():
        result.append(int(face_id))
    return result

def face_neighbor_away_from_edge(face_verts: Sequence[int], edge_v0: int, edge_v1: int, at_vertex: int) -> int:
    """フェース境界上で、指定頂点から選択エッジとは反対側にある隣接頂点を取得する。

    Args:
        face_verts: フェース境界順の頂点 ID 列。
        edge_v0: エッジの片側頂点 ID。
        edge_v1: エッジのもう片側の頂点 ID。
        at_vertex: 基準にする頂点 ID。

    Returns:
        int: フェース内側方向を示す隣接頂点 ID。
    """
    count = len(face_verts)
    for i, v in enumerate(face_verts):
        if v != at_vertex:
            continue
        prev_v = face_verts[(i - 1) % count]
        next_v = face_verts[(i + 1) % count]
        if prev_v == edge_v0 or prev_v == edge_v1:
            return next_v
        if next_v == edge_v0 or next_v == edge_v1:
            return prev_v
    raise RuntimeError("Could not find the selected edge in face boundary.")

def _order_open_chain_edges(edge_infos: dict[int, EdgeInfo], component_edges: set[int], degree: dict[int, int]) -> tuple[list[int], list[int]]:
    """開いたエッジチェーンを端点から反対端までたどり、エッジ順と頂点順を決める。

    Args:
        edge_infos: エッジ ID からエッジ情報への対応。
        component_edges: 同じ島に含まれるエッジ ID 集合。
        degree: 頂点 ID から選択エッジ接続数への対応。

    Returns:
        tuple[list[int], list[int]]: 並び替えたエッジ ID と頂点 ID。
    """
    edge_by_vertices: dict[int, list[int]] = {}
    for edge_id in component_edges:
        info = edge_infos[edge_id]
        edge_by_vertices.setdefault(info.v0, []).append(edge_id)
        edge_by_vertices.setdefault(info.v1, []).append(edge_id)

    end_vertices: list[int] = []
    for vertex_id, degree_count in degree.items():
        if degree_count == 1:
            end_vertices.append(vertex_id)
    end_vertices.sort()
    if len(component_edges) == 1:
        info = edge_infos[next(iter(component_edges))]
        return [info.edge_id], [info.v0, info.v1]
    if len(end_vertices) != 2:
        raise RuntimeError("Open chain must have exactly two end vertices.")

    ordered_edges: list[int] = []
    ordered_vertices: list[int] = [end_vertices[0]]
    current_vertex = end_vertices[0]
    previous_edge = None

    while len(ordered_edges) < len(component_edges):
        candidates: list[int] = []
        for edge_id in edge_by_vertices[current_vertex]:
            if edge_id == previous_edge:
                continue
            if edge_id in ordered_edges:
                continue
            candidates.append(edge_id)
        if len(candidates) != 1:
            raise RuntimeError(f"Could not sort open chain at vertex {current_vertex}.")

        edge_id = candidates[0]
        info = edge_infos[edge_id]
        next_vertex = info.v1 if info.v0 == current_vertex else info.v0
        ordered_edges.append(edge_id)
        ordered_vertices.append(next_vertex)
        previous_edge = edge_id
        current_vertex = next_vertex

    return ordered_edges, ordered_vertices

def _order_closed_loop_edges(edge_infos: dict[int, EdgeInfo], component_edges: set[int], degree: dict[int, int]) -> tuple[list[int], list[int]]:
    """閉じたエッジループを一周する順に並べ、対応する頂点順も作る。

    Args:
        edge_infos: エッジ ID からエッジ情報への対応。
        component_edges: 同じ島に含まれるエッジ ID 集合。
        degree: 頂点 ID から選択エッジ接続数への対応。

    Returns:
        tuple[list[int], list[int]]: ループ順のエッジ ID と頂点 ID。
    """
    edge_by_vertices: dict[int, list[int]] = {}
    for edge_id in component_edges:
        info = edge_infos[edge_id]
        edge_by_vertices.setdefault(info.v0, []).append(edge_id)
        edge_by_vertices.setdefault(info.v1, []).append(edge_id)

    start_edge = min(component_edges)
    start_info = edge_infos[start_edge]
    start_vertex = min(start_info.v0, start_info.v1)
    current_vertex = start_vertex
    previous_edge = None
    ordered_edges: list[int] = []
    ordered_vertices: list[int] = [start_vertex]

    while len(ordered_edges) < len(component_edges):
        candidates: list[int] = []
        for edge_id in edge_by_vertices[current_vertex]:
            if edge_id == previous_edge:
                continue
            if edge_id in ordered_edges:
                continue
            candidates.append(edge_id)
        if not candidates:
            break
        edge_id = min(candidates)
        info = edge_infos[edge_id]
        next_vertex = info.v1 if info.v0 == current_vertex else info.v0
        ordered_edges.append(edge_id)
        ordered_vertices.append(next_vertex)
        previous_edge = edge_id
        current_vertex = next_vertex

    if len(ordered_edges) != len(component_edges) or ordered_vertices[-1] != start_vertex:
        raise RuntimeError("Could not sort closed loop.")

    ordered_vertices.pop()
    return ordered_edges, ordered_vertices

def _build_edge_infos(mesh_obj: om.MObject, selected_edges: set[int], warnings: list[str]) -> dict[int, EdgeInfo]:
    """選択エッジの接続面と頂点を記録し、ベベル生成に使える基礎情報だけを残す。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。
        selected_edges: 処理対象のエッジ ID 集合。
        warnings: 除外理由を呼び出し元へ返すための警告リスト。

    Returns:
        dict[int, EdgeInfo]: 処理可能なエッジ ID と隣接情報の対応。
    """
    edge_infos: dict[int, EdgeInfo] = {}
    for edge_id in sorted(selected_edges):
        v0, v1 = _edge_vertices(mesh_obj, edge_id)
        faces = _edge_connected_faces(mesh_obj, edge_id)
        if len(faces) != 2:
            warnings.append(f"Edge {edge_id} is not connected to exactly two faces and was skipped.")
            continue
        edge_infos[edge_id] = EdgeInfo(edge_id=edge_id, v0=v0, v1=v1, faces=(faces[0], faces[1]))
    return edge_infos


def _build_vertex_to_edges(edge_infos: dict[int, EdgeInfo]) -> dict[int, set[int]]:
    """頂点から接続エッジを引ける表を作り、島の探索を単純なグラフ処理にする。

    Args:
        edge_infos: エッジ ID と隣接情報の対応。

    Returns:
        dict[int, set[int]]: 頂点 ID と接続する選択エッジ ID 集合の対応。
    """
    vertex_to_edges: dict[int, set[int]] = {}
    for info in edge_infos.values():
        vertex_to_edges.setdefault(info.v0, set()).add(info.edge_id)
        vertex_to_edges.setdefault(info.v1, set()).add(info.edge_id)
    return vertex_to_edges


def _pop_connected_component(seed: int, remaining: set[int], edge_infos: dict[int, EdgeInfo], vertex_to_edges: dict[int, set[int]]) -> set[int]:
    """未処理エッジからひとつの接続島を取り出し、後続の検証単位を確定する。

    Args:
        seed: 探索を始めるエッジ ID。
        remaining: まだ島へ割り当てていないエッジ ID 集合。
        edge_infos: エッジ ID と隣接情報の対応。
        vertex_to_edges: 頂点 ID と接続するエッジ ID 集合の対応。

    Returns:
        set[int]: 同じ島に属するエッジ ID 集合。
    """
    stack = [seed]
    component_edges = {seed}
    while stack:
        edge_id = stack.pop()
        info = edge_infos[edge_id]
        for vertex_id in (info.v0, info.v1):
            for neighbor_edge_id in vertex_to_edges.get(vertex_id, ()):
                if neighbor_edge_id in component_edges:
                    continue
                component_edges.add(neighbor_edge_id)
                remaining.discard(neighbor_edge_id)
                stack.append(neighbor_edge_id)
    return component_edges


def _component_vertex_degree(component_edges: set[int], edge_infos: dict[int, EdgeInfo]) -> dict[int, int]:
    """島内の頂点次数を数え、分岐・ループ・オープンチェーン判定に使う形へ整える。

    Args:
        component_edges: 同じ島に属するエッジ ID 集合。
        edge_infos: エッジ ID と隣接情報の対応。

    Returns:
        dict[int, int]: 頂点 ID と島内で接続している選択エッジ数の対応。
    """
    degree: dict[int, int] = {}
    for edge_id in component_edges:
        info = edge_infos[edge_id]
        degree[info.v0] = degree.get(info.v0, 0) + 1
        degree[info.v1] = degree.get(info.v1, 0) + 1
    return degree


def _branch_vertices(degree: dict[int, int]) -> list[int]:
    """処理順を一意に決められない分岐頂点を抽出し、島を安全に除外できるようにする。

    Args:
        degree: 頂点 ID と島内で接続している選択エッジ数の対応。

    Returns:
        list[int]: 分岐している頂点 ID。
    """
    vertices: list[int] = []
    for vertex_id, degree_count in degree.items():
        if degree_count > 2:
            vertices.append(vertex_id)
    return vertices


def _short_vertex_text(vertex_ids: list[int]) -> str:
    """警告に載せる頂点 ID を短くまとめ、Script Editor の表示を読みやすく保つ。

    Args:
        vertex_ids: 警告対象の頂点 ID。

    Returns:
        str: 最大 8 件までをカンマ区切りにした文字列。
    """
    texts: list[str] = []
    for vertex_id in sorted(vertex_ids)[:8]:
        texts.append(str(vertex_id))
    return ", ".join(texts)


def _incident_component_edges(vertex_id: int, component_edges: set[int], edge_infos: dict[int, EdgeInfo]) -> list[int]:
    """島内で指定頂点に接続するエッジだけを集め、曲がり角の妥当性検証に渡す。

    Args:
        vertex_id: 接続エッジを調べる頂点 ID。
        component_edges: 同じ島に属するエッジ ID 集合。
        edge_infos: エッジ ID と隣接情報の対応。

    Returns:
        list[int]: 指定頂点に接続する島内エッジ ID。
    """
    incident_edges: list[int] = []
    for edge_id in component_edges:
        info = edge_infos[edge_id]
        if info.v0 == vertex_id or info.v1 == vertex_id:
            incident_edges.append(edge_id)
    return incident_edges


def _invalid_turn_vertices(points: om.MPointArray, component_edges: set[int], degree: dict[int, int], edge_infos: dict[int, EdgeInfo]) -> list[int]:
    """共有面を持たない曲がり角を検証し、連続したチェーンとして扱えない頂点を返す。

    Args:
        points: メッシュ頂点のオブジェクト空間座標。
        component_edges: 同じ島に属するエッジ ID 集合。
        degree: 頂点 ID と島内で接続している選択エッジ数の対応。
        edge_infos: エッジ ID と隣接情報の対応。

    Returns:
        list[int]: ベベル生成で破綻する可能性がある曲がり角の頂点 ID。
    """
    invalid_vertices: list[int] = []
    for vertex_id, vertex_degree in degree.items():
        if vertex_degree != 2:
            continue
        incident_edges = _incident_component_edges(vertex_id, component_edges, edge_infos)
        edge_a = edge_infos[incident_edges[0]]
        edge_b = edge_infos[incident_edges[1]]
        shared_faces = set(edge_a.faces).intersection(edge_b.faces)
        if shared_faces:
            continue
        if _is_processable_chain_turn_at_vertex(points, edge_a, edge_b, vertex_id):
            continue
        invalid_vertices.append(vertex_id)
    return invalid_vertices


def _component_shape(component_edges: set[int], degree: dict[int, int]) -> tuple[bool, bool]:
    """島の次数から閉じたループか開いたチェーンかを判定し、対応外形状を除外できる状態にする。

    Args:
        component_edges: 同じ島に属するエッジ ID 集合。
        degree: 頂点 ID と島内で接続している選択エッジ数の対応。

    Returns:
        tuple[bool, bool]: 閉じたループかどうか、開いたチェーンかどうか。
    """
    degree_values = list(degree.values())
    is_loop = bool(degree_values)
    for degree_count in degree_values:
        if degree_count != 2:
            is_loop = False
            break

    open_ends: list[int] = []
    for vertex_id, degree_count in degree.items():
        if degree_count == 1:
            open_ends.append(vertex_id)
    is_chain = len(component_edges) == 1 or len(open_ends) == 2
    return is_loop, is_chain


def _ordered_component(edge_infos: dict[int, EdgeInfo], component_edges: set[int], degree: dict[int, int], is_loop: bool) -> tuple[list[int], list[int], str]:
    """島の形状に合う順序付けを行い、後段のメッシュ生成が同じ入力形式を扱えるようにする。

    Args:
        edge_infos: エッジ ID と隣接情報の対応。
        component_edges: 同じ島に属するエッジ ID 集合。
        degree: 頂点 ID と島内で接続している選択エッジ数の対応。
        is_loop: 閉じたループとして順序付けるかどうか。

    Returns:
        tuple[list[int], list[int], str]: 並び替え済みエッジ ID、頂点 ID、島の種別名。
    """
    if is_loop:
        ordered_edges, ordered_vertices = _order_closed_loop_edges(edge_infos, component_edges, degree)
        return ordered_edges, ordered_vertices, "closed loop"

    ordered_edges, ordered_vertices = _order_open_chain_edges(edge_infos, component_edges, degree)
    island_type = "single edge" if len(component_edges) == 1 else "open chain"
    return ordered_edges, ordered_vertices, island_type


def analyze_selected_edges(mesh_obj: om.MObject, selected_edges: set[int]) -> tuple[dict[int, EdgeInfo], list[EdgeComponent], list[str]]:
    """選択エッジを隣接関係で島に分け、分岐や非対応の島を除外して処理順を決める。

    Args:
        mesh_obj: Maya API のメッシュオブジェクト。
        selected_edges: 処理対象のエッジ ID 集合。

    Returns:
        tuple[dict[int, EdgeInfo], list[EdgeComponent], list[str]]: エッジ情報、処理可能なエッジ島、除外理由の警告。
    """
    warnings: list[str] = []
    points = om.MFnMesh(mesh_obj).getPoints(om.MSpace.kObject)
    edge_infos = _build_edge_infos(mesh_obj, selected_edges, warnings)
    vertex_to_edges = _build_vertex_to_edges(edge_infos)

    remaining = set(edge_infos.keys())
    components: list[EdgeComponent] = []

    while remaining:
        seed = remaining.pop()
        component_edges = _pop_connected_component(seed, remaining, edge_infos, vertex_to_edges)
        degree = _component_vertex_degree(component_edges, edge_infos)
        branch_vertices = _branch_vertices(degree)
        if branch_vertices:
            branch_text = _short_vertex_text(branch_vertices)
            warnings.append(
                f"Skipped a branching edge island ({len(component_edges)} edges). Branch vertices: {branch_text}"
            )
            continue

        invalid_turn_vertices = _invalid_turn_vertices(points, component_edges, degree, edge_infos)

        if invalid_turn_vertices:
            invalid_turn_text = _short_vertex_text(invalid_turn_vertices)
            warnings.append(
                f"Skipped an edge island with non-continuous no-shared-face turns at vertices: {invalid_turn_text}"
            )
            continue

        is_loop, is_chain = _component_shape(component_edges, degree)

        if not (is_loop or is_chain):
            warnings.append(f"Skipped an unsupported edge island with {len(component_edges)} edges.")
            continue

        try:
            ordered_edges, ordered_vertices, island_type = _ordered_component(edge_infos, component_edges, degree, is_loop)
        except Exception as exc:
            warnings.append(f"Skipped an unsortable edge island ({len(component_edges)} edges): {exc}")
            continue

        components.append(
            EdgeComponent(
                component_id=len(components),
                edge_ids=sorted(component_edges),
                vertex_degree=degree,
                ordered_edge_ids=ordered_edges,
                ordered_vertices=ordered_vertices,
                island_type=island_type,
                is_loop=is_loop,
                is_chain=is_chain,
            )
        )

    return edge_infos, components, warnings
