"""段の両端を元面へつなぎ、余分な終端の境界を除く。"""
from __future__ import annotations
from collections.abc import Sequence
import maya.api.OpenMaya as om

from .geometry import polygon_normal


def dissolve_profile_borders(points: Sequence[om.MPoint], counts: list[int], connects: list[int], sources: list[int | None], candidates: list[tuple[int, int, int]], original_count: int, extend_source_faces: bool = False) -> tuple[list[int], list[int], list[int | None], int]:
    """段の最初と最後の帯を元面へ戻し、意味のない終端辺を取り除く。

    標準の段は同じ元面を参照する帯だけを統合する。混合プロファイルでは同一平面も
    確認し、複数ループや穴を一枚の面へ変換しない。

    Args:
        points: 元頂点と生成頂点を含む座標。
        counts: 各面の頂点数。
        connects: 面ごとの頂点IDを連結した配列。
        sources: 出力面に対応する元面ID。新しいキャップはNone。
        candidates: 整理対象の終端辺と対応する元面ID。
        original_count: 保護する元頂点の数。
        extend_source_faces: 同じ元面の終端帯を非平面でも元へ戻すか。

    Returns:
        整理後の面頂点数・接続・元面対応と、取り除いた終端辺の数。
    """
    faces, cursor = [], 0
    adjacent = {}
    watched = {(a, b) if a < b else (b, a) for a, b, _ in candidates}
    for index, count in enumerate(counts):
        vertices = connects[cursor:cursor + count]
        cursor += count
        faces.append(vertices)
        if not any(v >= original_count for v in vertices):
            continue
        for a, b in zip(vertices, vertices[1:] + vertices[:1]):
            key = (a, b) if a < b else (b, a)
            if key in watched:
                adjacent.setdefault(key, set()).add(index)

    def remove_edges(index: int, vertices: list[int]) -> None:
        """面統合前の隣接情報を取り消し、次の候補の判定に古い辺を残さない。"""
        for a, b in zip(vertices, vertices[1:] + vertices[:1]):
            key = (a, b) if a < b else (b, a)
            if key in adjacent:
                adjacent[key].discard(index)

    merged_count = 0
    normals = {}
    for a, b, source in candidates:
        indices = adjacent.get((a, b) if a < b else (b, a), set())
        if len(indices) != 2:
            continue
        left, right = sorted(indices)
        if sources[left] != source or sources[right] != source:
            continue
        fv, gv = faces[left], faces[right]
        if not fv or not gv:
            continue


        if not extend_source_faces:
            if left not in normals:
                normals[left] = polygon_normal(points, fv)
            if right not in normals:
                normals[right] = polygon_normal(points, gv)
            normal = normals[left]
            if normal * normals[right] < 1.0 - 1.e-8:
                continue
            origin = points[fv[0]]
            tolerance = 1.e-7 * max(1.0, max((points[v] - origin).length() for v in gv))
            if any(abs((points[v] - origin) * normal) > tolerance for v in gv):
                continue

        joined = _joined_boundary(fv, gv)
        if joined is None:
            continue
        remove_edges(left, fv)
        remove_edges(right, gv)
        faces[left], faces[right] = joined, []
        for u, v in zip(joined, joined[1:] + joined[:1]):
            key = (u, v) if u < v else (v, u)
            if key in watched:
                adjacent.setdefault(key, set()).add(left)
        merged_count += 1
    output_counts, output_connects, output_sources = [], [], []
    for face, source in zip(faces, sources):
        if face:
            output_counts.append(len(face))
            output_connects.extend(face)
            output_sources.append(source)
    return output_counts, output_connects, output_sources, merged_count


def dissolve_terminal_vertices(counts: list[int], connects: list[int], borders: list[tuple[int, int, int]], protected: set[int], original_count: int, open_boundary_edges: set[tuple[int, int]]) -> tuple[list[int], list[int], set[int], set[tuple[int, int]]]:
    """消した終端辺の生成端点だけを除き、両側の面を同時につなぎ直す。

    マイターで折れた端点も終端帯の名残なので、元の分割点から実際の段の角へ
    直接つなぐ。元頂点と段の角は対象外にし、面や開口部の数は変えない。
    """
    faces, cursor = [], 0
    neighbors, incident, edges = {}, {}, set()
    terminal = {v for a, b, _ in borders for v in (a, b)
                if v >= original_count and v not in protected}
    for index, count in enumerate(counts):
        face = connects[cursor:cursor + count]
        cursor += count
        faces.append(face)
        for a, b in zip(face, face[1:] + face[:1]):
            edges.add((a, b) if a < b else (b, a))
            if a in terminal:
                neighbors.setdefault(a, set()).add(b)
            if b in terminal:
                neighbors.setdefault(b, set()).add(a)
        for v in terminal.intersection(face):
            incident.setdefault(v, set()).add(index)

    retained = {v for a, b, _ in borders if ((a, b) if a < b else (b, a)) in edges for v in (a, b)}
    eligible = terminal - retained
    boundary = set(open_boundary_edges)
    removed = set()
    for vertex in sorted(eligible):
        linked = neighbors.get(vertex, ())
        face_ids = incident.get(vertex, ())
        if len(linked) != 2 or not 1 <= len(face_ids) <= 2:
            continue
        a, b = sorted(linked)
        if (a, b) in edges or any(len(faces[index]) <= 3 for index in face_ids):
            continue
        expected_edges = {tuple(sorted((vertex, a))), tuple(sorted((vertex, b)))}
        boundary_links = boundary & expected_edges
        if boundary_links and boundary_links != expected_edges:
            continue
        for index in face_ids:
            faces[index].remove(vertex)
        if a in neighbors:
            neighbors[a].remove(vertex)
            neighbors[a].add(b)
        if b in neighbors:
            neighbors[b].remove(vertex)
            neighbors[b].add(a)
        del neighbors[vertex]
        edges.difference_update(expected_edges)
        edges.add((a, b))
        if boundary_links:
            boundary.difference_update(boundary_links)
            boundary.add((a, b))
        removed.add(vertex)
    output_counts, output_connects = [], []
    for face in faces:
        output_counts.append(len(face))
        output_connects.extend(face)
    return output_counts, output_connects, removed, boundary


def _joined_boundary(first: list[int], second: list[int]) -> list[int] | None:
    """共通辺を相殺し、穴や複数ループにならない場合だけ統合境界を返す。"""
    boundary = {}
    valid = True
    for face in (first, second):
        for u, v in zip(face, face[1:] + face[:1]):
            if (v, u) in boundary:
                del boundary[(v, u)]
            elif (u, v) in boundary:
                valid = False
            else:
                boundary[(u, v)] = True
    next_vertex = {}
    for u, v in boundary:
        if u in next_vertex:
            valid = False
        next_vertex[u] = v
    if not valid or len(next_vertex) < 3:
        return None
    start = next(iter(next_vertex))
    joined, current, visited = [], start, set()
    while current not in visited:
        joined.append(current)
        visited.add(current)
        current = next_vertex.get(current)
        if current is None:
            return None
    if current != start or len(joined) != len(boundary):
        return None
    return joined
