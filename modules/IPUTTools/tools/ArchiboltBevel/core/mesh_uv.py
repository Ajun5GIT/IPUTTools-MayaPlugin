"""元面との対応を保持し、生成点のUVだけを補間する。"""
from __future__ import annotations

from collections.abc import Generator
import maya.api.OpenMaya as om
from .mesh_cache import MeshCache


class MeshUVWriter:
    """出力接続の対応を再利用し、幅変更ごとにUV座標を更新する。"""

    def __init__(self, cache: MeshCache, points: list[om.MPoint], counts: list[int], connects: list[int], sources: list[int | None]) -> None:
        """元面と出力接続の参照だけを受け取り、UV計算を形状生成から分離する。"""
        self._cache: MeshCache = cache
        self._points: list[om.MPoint] = points
        self._counts: list[int] = counts
        self._connects: list[int] = connects
        self._sources: list[int | None] = sources

    def _source_normal(self, face: int) -> om.MVector:
        """元面の投影法線を必要になった時だけ計算し、キャッシュを共有する。"""
        if face not in self._cache.normals:
            self._cache.normals[face] = om.MFnMesh(self._cache.mesh_object).getPolygonNormal(face)
        return om.MVector(self._cache.normals[face])

    def copy_steps(self, output: om.MFnMesh) -> Generator[None, None, None]:
        """UVシームと元面のUVを保ち、生成点だけを元面の三角形上へ補間する。

        Args:
            output: UVを書き込む生成メッシュ。
        """
        layout = (tuple(self._counts), tuple(self._connects), tuple(self._sources))
        cache = self._cache
        if cache.uv_output_layout != layout:
            cache.uv_output_layout = layout
            cache.uv_output_plans.clear()
        for uv_set, (source_u, source_v, uv_counts, uv_ids, offsets) in self._cache.uvs.items():
            if uv_set not in output.getUVSetNames():
                raise RuntimeError(f"Output UV set was not prepared: {uv_set}")
            us, vs = list(source_u), list(source_v)
            plan = cache.uv_output_plans.get(uv_set)
            if plan is None:
                counts, ids, jobs = [], [], []
                interpolated, projections = {}, {}
                cursor = 0
                for face_index, count in enumerate(self._counts):
                    if face_index % 256 == 255:
                        yield
                    source = self._sources[face_index]
                    vertices = self._connects[cursor:cursor + count]
                    cursor += count
                    if source is None or not uv_counts[source]:
                        counts.append(0)
                        continue
                    original = self._cache.faces[source]
                    counts.append(count)
                    if tuple(vertices) == original:
                        ids.extend(uv_ids[offsets[source]:offsets[source + 1]])
                        continue
                    by_vertex = cache.uv_face_map(uv_set, source)
                    if source not in projections:
                        projections[source] = self._source_normal(source), self._points[original[0]]
                    normal, origin = projections[source]
                    for vertex in vertices:
                        if vertex in by_vertex:
                            ids.append(by_vertex[vertex])
                            continue
                        key = (source, vertex)
                        index = interpolated.get(key)
                        if index is None:
                            index = len(source_u) + len(jobs)
                            interpolated[key] = index
                            jobs.append((source, vertex, by_vertex, normal, origin))
                        ids.append(index)
                plan = counts, ids, jobs
                cache.uv_output_plans[uv_set] = plan
            counts, ids, jobs = plan
            for job_index, (source, vertex, by_vertex, normal, origin) in enumerate(jobs):
                if job_index % 128 == 127:
                    yield
                point = self._points[vertex]
                projected = point - normal * ((point - origin) * normal)
                uv = cache.interpolate_uv(source, projected, by_vertex, source_u, source_v)
                us.append(uv[0]); vs.append(uv[1])
            if us:
                output.setUVs(us, vs, uv_set)
                output.assignUVs(counts, ids, uv_set)
            yield
