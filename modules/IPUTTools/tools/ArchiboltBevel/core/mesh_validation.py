"""生成メッシュをシーンへ反映する前の接続検証。"""
from dataclasses import dataclass
from .mesh_cache import MeshCache


@dataclass(frozen=True)
class MeshValidationInput:
    """既存の開口と未編集面を区別して検証するための入力。"""
    counts: list[int]
    connects: list[int]
    sources: list[int | None]
    untouched_sources: set[int]
    original_point_count: int
    allowed_boundaries: set[tuple[int, int]]


def validate_faces(data: MeshValidationInput, cache: MeshCache) -> None:
    """完成品の重複・非多様体・新しい開口を検出し、反映前に例外で止める。"""
    face_cursor = 0
    edge_use, seen, duplicate_count = cache.validation_base(data.untouched_sources)

    for face_index, face_count in enumerate(data.counts):
        verts = data.connects[face_cursor:face_cursor + face_count]
        face_cursor += face_count
        source = data.sources[face_index]
        if source in data.untouched_sources and tuple(verts) == cache.faces[source]:
            continue
        signature = tuple(sorted(verts))
        if signature in seen:
            duplicate_count += 1
        seen.add(signature)

        for i, vertex_id in enumerate(verts):
            next_vertex = verts[(i + 1) % len(verts)]
            edge_key = (vertex_id, next_vertex) if vertex_id < next_vertex else (next_vertex, vertex_id)
            edge_use[edge_key] = edge_use.get(edge_key, 0) + 1

    if duplicate_count:
        raise RuntimeError(f"Duplicate bevel faces detected: {duplicate_count}. Reduce the widths or change the selection.")

    if any(count > 2 for count in edge_use.values()):
        raise RuntimeError("The bevel would create non-manifold edges. Reduce the widths or change the selection.")

    generated_boundary_edges: list[tuple[int, int]] = []
    for edge, count in edge_use.items():
        if count != 1:
            continue
        if edge[0] < data.original_point_count and edge[1] < data.original_point_count:
            continue
        if edge in data.allowed_boundaries:
            continue
        generated_boundary_edges.append(edge)
    if generated_boundary_edges:
        raise RuntimeError("The bevel would leave open boundaries. Reduce the widths or change the selection.")
    if any(edge_use.get(edge) != 1 for edge in data.allowed_boundaries):
        raise RuntimeError("The bevel would break an existing open boundary. Reduce the widths or change the selection.")
