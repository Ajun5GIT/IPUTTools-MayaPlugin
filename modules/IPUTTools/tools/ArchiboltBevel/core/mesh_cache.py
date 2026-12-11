"""編集開始時の接続とUV。数値更新で不変のデータを再利用する。"""
from __future__ import annotations

import maya.api.OpenMaya as om
from .settings import OffsetKey

OffsetRecord = tuple[OffsetKey, om.MVector, int, float, int]
UVSource = tuple[list[float], list[float], list[int], list[int], list[int]]
UVJob = tuple[int, int, dict[int, int], om.MVector, om.MPoint]
UVOutputPlan = tuple[list[int], list[int], list[UVJob]]
UVTriangle = tuple[om.MPoint, om.MVector, om.MVector, tuple[int, int, int]]


class MeshCache:
    """基準形状の読み取り情報と、同じ接続で再利用できる計算結果を保持する。"""
    mesh_object: om.MObject
    points: tuple[om.MPoint, ...]
    faces: list[tuple[int, ...]]
    vertex_faces: dict[int, list[int]]
    boundary_edges: set[tuple[int, int]]
    normals: dict[int, om.MVector]
    triangles: dict[int, list[tuple[int, int, int]]]
    uv_triangles: dict[tuple, list[UVTriangle]]
    uv_face_maps: dict[tuple[str, int], dict[int, int]]
    uv_output_layout: tuple | None
    uv_output_plans: dict[str, UVOutputPlan]
    profile_cleanup: tuple[tuple, tuple] | None
    validation_bases: dict[frozenset[int], tuple[dict[tuple[int, int], int], set[tuple[int, ...]], int]]
    analysis: dict[tuple, tuple]
    offsets: dict[tuple, list[OffsetRecord]]
    uvs: dict[str, UVSource]

    def __init__(self, mesh_object: om.MObject) -> None:
        """元形状の接続とUVを保存する。MPointは配列の寿命に依存しない所有コピーにする。"""
        fn = om.MFnMesh(mesh_object)
        self.mesh_object = om.MObject(mesh_object)

        self.points = tuple(om.MPoint(point) for point in fn.getPoints())
        counts, connects = fn.getVertices()
        self.faces = []
        self.vertex_faces = {}
        edge_use = {}
        offset = 0
        for face, count in enumerate(counts):
            vertices = tuple(connects[offset:offset + count])
            self.faces.append(vertices)
            for vertex in vertices:
                self.vertex_faces.setdefault(vertex, []).append(face)
            for a, b in zip(vertices, vertices[1:] + vertices[:1]):
                edge = (a, b) if a < b else (b, a)
                edge_use[edge] = edge_use.get(edge, 0) + 1
            offset += count
        self.boundary_edges = {edge for edge, count in edge_use.items() if count == 1}
        self.normals = {}

        self.triangles = {}
        self.uv_triangles = {}
        self.uv_face_maps = {}

        self.uv_output_layout = None
        self.uv_output_plans = {}
        self.profile_cleanup = None
        self.validation_bases = {}
        self.analysis = {}
        self.offsets = {}
        self.uvs = {}
        for name in fn.getUVSetNames():
            us, vs = fn.getUVs(name)
            uv_counts, uv_ids = fn.getAssignedUVs(name)
            offsets = [0]
            for count in uv_counts:
                offsets.append(offsets[-1] + count)
            self.uvs[name] = (list(us), list(vs), list(uv_counts), list(uv_ids), offsets)

    def validation_base(self, untouched_sources: set[int]) -> tuple[dict[tuple[int, int], int], set[tuple[int, ...]], int]:
        """編集されない面の検査結果だけ再利用し、出力面は毎回検査する。"""
        key = frozenset(untouched_sources)
        if key not in self.validation_bases:
            edges, signatures, duplicates = {}, set(), 0
            for source in key:
                face = self.faces[source]
                signature = tuple(sorted(face))
                if signature in signatures:
                    duplicates += 1
                signatures.add(signature)
                for a, b in zip(face, face[1:] + face[:1]):
                    edge = (a, b) if a < b else (b, a)
                    edges[edge] = edges.get(edge, 0) + 1
            self.validation_bases[key] = edges, signatures, duplicates
        edges, signatures, duplicates = self.validation_bases[key]
        return edges.copy(), signatures.copy(), duplicates

    def uv_face_map(self, uv_set: str, source: int) -> dict[int, int]:
        """元面の頂点とUVの対応を保存し、シームを維持した補間に使用する。

        Args:
            uv_set: 補間に使うUVセット名。
            source: UV対応を参照する元面ID。

        Returns:
            元頂点IDからUV IDへの対応。シームをまたぐ別の面とは共有しない。
        """
        key = (uv_set, source)
        if key not in self.uv_face_maps:
            _us, _vs, _counts, ids, offsets = self.uvs[uv_set]
            self.uv_face_maps[key] = dict(zip(self.faces[source], ids[offsets[source]:offsets[source + 1]]))
        return self.uv_face_maps[key]

    def interpolate_uv(self, face: int, point: om.MPoint, by_vertex: dict[int, int], us: list[float], vs: list[float]) -> tuple[float, float]:
        """元面の三角形で補間する。元面の外側でもMayaのUVAtPointを呼ばない。"""
        key = (face, tuple(by_vertex.values()))
        triangles = self.uv_triangles.get(key)
        if triangles is None:
            triangles = []
            if face not in self.triangles:
                polygon = om.MItMeshPolygon(self.mesh_object)
                polygon.setIndex(face)
                _points, vertices = polygon.getTriangles()
                self.triangles[face] = []
                for index in range(0, len(vertices), 3):
                    self.triangles[face].append(tuple(vertices[index:index + 3]))
            for triangle in self.triangles[face]:
                if any(v not in by_vertex for v in triangle):
                    continue
                a, b, c = (self.points[v] for v in triangle)
                ab, ac = b - a, c - a
                d00, d01, d11 = ab * ab, ab * ac, ac * ac
                denominator = d00 * d11 - d01 * d01
                if abs(denominator) < 1.e-24:
                    continue
                triangles.append((a, (ab * d11 - ac * d01) / denominator,
                                   (ac * d00 - ab * d01) / denominator, triangle))
            self.uv_triangles[key] = triangles
        best = None
        for a, v_axis, w_axis, triangle in triangles:
            ap = point - a
            v, w = ap * v_axis, ap * w_axis
            weights = (1.0 - v - w, v, w)
            penalty = max(0.0, v + w - 1.0) + max(0.0, -v) + max(0.0, -w)
            if best is None or penalty < best[0]:
                best = penalty, triangle, weights
            if penalty < 1.e-9:
                break
        if best is None:
            vertex = min(by_vertex, key=lambda v: (self.points[v] - point).length())
            index = by_vertex[vertex]
            return us[index], vs[index]
        _, triangle, weights = best

        i, j, k = (by_vertex[v] for v in triangle)
        a, b, c = weights
        return a * us[i] + b * us[j] + c * us[k], a * vs[i] + b * vs[j] + c * vs[k]
