"""解析済みの辺と幅から、段を構成する帯状フェースを生成する。"""

from __future__ import annotations

from typing import TYPE_CHECKING
from weakref import proxy
from collections.abc import Sequence, Generator
import maya.api.OpenMaya as om
from .geometry import orient_face
from .constants import GEOMETRY_EPS
from .settings import OffsetKey
from .topology import EdgeComponent
from .steps import finish_steps

if TYPE_CHECKING:
    from .mesh_builder import ArchiboltMeshBuilder


class BevelStripBuilder:
    """解析済みの辺と幅から、段を構成する帯状フェースを生成する。"""

    def __init__(self, builder: ArchiboltMeshBuilder) -> None:
        """同じ生成工程の配列を共有し、独立した形状の複製を作らない。

        Args:
            builder: この生成処理の状態と共通の面追加操作。
        """
        self._builder: ArchiboltMeshBuilder = proxy(builder)

    def _append_stair_faces(self) -> None:
        """各エッジ島の両側オフセット境界間に、ベベルの段状フェースを生成する。"""
        finish_steps(self.append_steps())

    def append_steps(self) -> Generator[None, None, None]:
        """島ごとに段を構築し、計算の区切りで新しい入力による破棄を受け付ける。"""
        for component in self._builder.components:
            yield from self._append_island_stair_faces_steps(component)

    def _append_island_stair_faces(self, component: EdgeComponent) -> None:
        """1 つのエッジ島について、順序付きエッジごとのベベルストリップを追加する。

        Args:
            component: 処理対象のエッジ島。
        """
        finish_steps(self._append_island_stair_faces_steps(component))

    def _append_island_stair_faces_steps(self, component: EdgeComponent) -> Generator[None, None, None]:
        """共有頂点の段をマイターでつなぎ、連結した辺でも割れない面を作る。

        Args:
            component: 連結した選択辺の島。
        """
        edge_lines: dict[int, list[tuple[om.MPoint, om.MPoint]]] = {}
        vertex_level_samples: dict[tuple[int, int], list[tuple[int, om.MPoint, om.MVector]]] = {}
        fan_ends = {vertex for vertex, degree in component.vertex_degree.items()
                    if degree == 1 and len(self._builder._vertex_faces(vertex)) > 3}

        for edge_index, edge_id in enumerate(component.ordered_edge_ids):
            if edge_index % 8 == 7:
                yield
            info = self._builder.edge_infos[edge_id]
            face_a, face_b = self._builder.edge_face_sides[edge_id]

            q_a0 = self._builder.offset_points[OffsetKey(edge_id, face_a, info.v0)]
            q_a1 = self._builder.offset_points[OffsetKey(edge_id, face_a, info.v1)]
            q_b0 = self._builder.offset_points[OffsetKey(edge_id, face_b, info.v0)]
            q_b1 = self._builder.offset_points[OffsetKey(edge_id, face_b, info.v1)]

            face_a_normal = om.MVector(self._builder._normal(face_a))
            face_b_normal = om.MVector(self._builder._normal(face_b))

            try:
                lines = self._builder._profile_sampler.strip_lines(q_a0, q_a1, q_b0, q_b1, face_a_normal, face_b_normal,
                                                self._builder.points[info.v0], self._builder.points[info.v1])
            except (RuntimeError, ValueError, IndexError, KeyError) as exc:
                raise RuntimeError(f"Cannot build bevel on edge {edge_id}: {exc}") from exc

            edge_lines[edge_id] = lines
            for level, (p0, p1) in enumerate(lines):
                line_dir = p1 - p0

                vertex_level_samples.setdefault((info.v0, level), []).append(
                    (edge_id, p0, line_dir)
                )
                vertex_level_samples.setdefault((info.v1, level), []).append(
                    (edge_id, p1, line_dir)
                )

        vertex_level_indices: dict[tuple[int, int], int] = {}
        for point_index, ((vertex_id, level), samples) in enumerate(vertex_level_samples.items()):
            if point_index % 128 == 127:
                yield
            resolved = self._resolve_vertex_level_point(
                component,
                vertex_id,
                level,
                samples,
            )
            if vertex_id in fan_ends and (resolved - self._builder.points[vertex_id]).length() < GEOMETRY_EPS:
                vertex_level_indices[(vertex_id, level)] = vertex_id
            else:
                vertex_level_indices[(vertex_id, level)] = len(self._builder.points)
                self._builder.points.append(resolved)

        for edge_index, edge_id in enumerate(component.ordered_edge_ids):
            if edge_index % 8 == 7:
                yield
            info = self._builder.edge_infos[edge_id]
            lines = edge_lines[edge_id]
            line_indices: list[tuple[int, int]] = []
            for level in range(len(lines)):
                line_indices.append((vertex_level_indices[(info.v0, level)], vertex_level_indices[(info.v1, level)]))
            self._builder.edge_line_indices[edge_id] = line_indices

            face_a, face_b = self._builder.edge_face_sides[edge_id]
            face_a_normal = om.MVector(self._builder._normal(face_a))
            face_b_normal = om.MVector(self._builder._normal(face_b))
            reference_normal = face_a_normal + face_b_normal
            self._append_strip_faces_from_indices(line_indices, reference_normal, face_a, face_b)

    @staticmethod
    def _average_points(point_list: Sequence[om.MPoint]) -> om.MPoint:
        """複数点の平均位置を計算する。

        Args:
            point_list: 平均を取る点列。

        Returns:
            om.MPoint: 平均点。入力が空なら原点。
        """
        if not point_list:
            return om.MPoint()
        total = om.MVector()
        for point in point_list:
            total += om.MVector(point)
        return om.MPoint(total / float(len(point_list)))

    def _resolve_vertex_level_point(self, component: EdgeComponent, vertex_id: int, level: int, samples: Sequence[tuple[int, om.MPoint, om.MVector]],) -> om.MPoint:
        """複数エッジから集まる同一頂点レベルのサンプルを、マイターまたは平均で 1 点にまとめる。

        Args:
            component: 処理対象のエッジ島。
            vertex_id: 対象頂点 ID。
            level: プロファイル境界のレベル番号。
            samples: 同一頂点レベルに集まった候補点。

        Returns:
            om.MPoint: 統合されたプロファイル点。
        """
        if not samples:
            return om.MPoint(self._builder.points[vertex_id])

        if len(samples) == 1:
            return om.MPoint(samples[0][1])

        if len(samples) == 2 and component.vertex_degree.get(vertex_id, 0) == 2:
            if samples[0][1] == samples[1][1]:
                return om.MPoint(samples[0][1])
            miter_point = self._miter_two_vertex_level_samples(samples[0], samples[1])
            if miter_point is not None:
                return miter_point

        sample_points: list[om.MPoint] = []
        for sample in samples:
            sample_points.append(sample[1])
        return self._average_points(sample_points)

    def _miter_two_vertex_level_samples(self, sample_a: tuple[int, om.MPoint, om.MVector], sample_b: tuple[int, om.MPoint, om.MVector],) -> om.MPoint | None:
        """2 本のプロファイル方向の最接近点を使い、角のマイター位置を求める。

        Args:
            sample_a: 1 つ目の候補点と方向。
            sample_b: 2 つ目の候補点と方向。

        Returns:
            om.MPoint | None: マイター点。平行などで求められない場合は None。
        """
        _edge_a, point_a, dir_a = sample_a
        _edge_b, point_b, dir_b = sample_b

        return self._closest_point_between_lines(
            point_a,
            dir_a,
            point_b,
            dir_b,
        )

    @staticmethod
    def _closest_point_between_lines(point_a: om.MPoint, dir_a: om.MVector, point_b: om.MPoint, dir_b: om.MVector,) -> om.MPoint | None:
        """2 直線の最接近点の中点を計算する。

        Args:
            point_a: 1 つ目の点。
            dir_a: 1 つ目の直線方向。
            point_b: 2 つ目の点。
            dir_b: 2 つ目の直線方向。

        Returns:
            om.MPoint | None: 最接近点の中点。直線が無効または平行なら None。
        """
        p_a = om.MVector(point_a)
        p_b = om.MVector(point_b)

        u = om.MVector(dir_a)
        v = om.MVector(dir_b)

        if u.length() < GEOMETRY_EPS or v.length() < GEOMETRY_EPS:
            return None

        u.normalize()
        v.normalize()

        b = u * v
        denom = 1.0 - b * b
        if abs(denom) < 1.0e-8:
            return None

        w = p_a - p_b
        d = u * w
        e = v * w

        s = (b * e - d) / denom
        t = (e - b * d) / denom

        c_a = p_a + u * s
        c_b = p_b + v * t

        return om.MPoint((c_a + c_b) * 0.5)

    def _append_strip_faces_from_indices(self, line_indices: Sequence[tuple[int, int]], reference_normal: om.MVector, source_face_id: int, end_source_face_id: int | None = None) -> None:
        """既存のプロファイル境界インデックス列から、隣接レベル間の四角面を追加する。

        Args:
            line_indices: 各プロファイルレベルの両端頂点 ID。
            reference_normal: フェースの向きを合わせる参照法線。
            source_face_id: マテリアル参照元のフェース ID。
        """
        for i in range(len(line_indices) - 1):
            a0, a1 = line_indices[i]
            b0, b1 = line_indices[i + 1]
            face = orient_face(self._builder.points, [a0, a1, b1, b0], reference_normal)
            material_source = end_source_face_id if i == len(line_indices) - 2 and end_source_face_id is not None else source_face_id
            if self._builder._append_output_face(face, material_source, "strip"):
                self._builder.generated_strip_face_count += 1

    def _append_strip_faces(self, lines: Sequence[tuple[om.MPoint, om.MPoint]], idx_a0: int, idx_a1: int, idx_b0: int, idx_b1: int, reference_normal: om.MVector, source_face_id: int,) -> list[tuple[int, int]]:
        """プロファイル点列を必要に応じて新規頂点化し、隣接レベル間のフェースを追加する。

        Args:
            lines: プロファイル各レベルの両端点。
            idx_a0: face A 側開始頂点 ID。
            idx_a1: face A 側終了頂点 ID。
            idx_b0: face B 側開始頂点 ID。
            idx_b1: face B 側終了頂点 ID。
            reference_normal: フェースの向きを合わせる参照法線。
            source_face_id: マテリアル参照元のフェース ID。

        Returns:
            list[tuple[int, int]]: 生成した各レベルの両端頂点 ID。
        """
        line_indices: list[tuple[int, int]] = []
        last_index = len(lines) - 1

        for i, (p0, p1) in enumerate(lines):
            if i == 0:
                line_indices.append((idx_a0, idx_a1))
            elif i == last_index:
                line_indices.append((idx_b0, idx_b1))
            else:
                idx0 = len(self._builder.points)
                self._builder.points.append(om.MPoint(p0))
                idx1 = len(self._builder.points)
                self._builder.points.append(om.MPoint(p1))
                line_indices.append((idx0, idx1))

        for i in range(len(line_indices) - 1):
            a0, a1 = line_indices[i]
            b0, b1 = line_indices[i + 1]
            face = orient_face(self._builder.points, [a0, a1, b1, b0], reference_normal)
            if self._builder._append_output_face(face, source_face_id, "strip"):
                self._builder.generated_strip_face_count += 1

        return line_indices
