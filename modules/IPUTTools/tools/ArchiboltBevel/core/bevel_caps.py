"""ベベルの端部・折れ曲がり・境界のキャップを構築する。"""

from __future__ import annotations

from typing import TYPE_CHECKING
from weakref import proxy
from collections.abc import Sequence
import maya.api.OpenMaya as om
from .geometry import orient_face, polygon_normal, safe_normal
from .constants import GEOMETRY_EPS
from .topology import face_neighbor_away_from_edge

if TYPE_CHECKING:
    from .mesh_builder import ArchiboltMeshBuilder


class BevelCapBuilder:
    """ベベルの端部・折れ曲がり・境界のキャップを構築する。"""

    def __init__(self, builder: ArchiboltMeshBuilder) -> None:
        """同じ生成工程の配列を共有し、独立した形状の複製を作らない。

        Args:
            builder: この生成処理の状態と共通の面追加操作。
        """
        self._builder: ArchiboltMeshBuilder = proxy(builder)

    def build_replacements(self) -> None:
        """元フェースを再構築するため、角頂点を置き換えるプロファイル頂点列を作る。"""
        selected_face_ids_by_vertex, selected_edges_by_vertex, component_degree = self._cap_replacement_maps()
        self._create_open_end_cap_replacements(component_degree, selected_face_ids_by_vertex, selected_edges_by_vertex)
        self._create_internal_turn_cap_replacements(component_degree, selected_face_ids_by_vertex, selected_edges_by_vertex)

    def _cap_replacement_maps(self) -> tuple[dict[int, set[int]], dict[int, list[int]], dict[int, int]]:
        """キャップ補正に必要な選択フェース・選択エッジ・頂点次数を同じ基準で集計する。

        Returns:
            tuple[dict[int, set[int]], dict[int, list[int]], dict[int, int]]: 頂点ごとの選択フェース、選択エッジ、島内次数。
        """
        selected_face_ids_by_vertex: dict[int, set[int]] = {}
        selected_edges_by_vertex: dict[int, list[int]] = {}
        component_degree: dict[int, int] = {}

        for component in self._builder.components:
            component_degree.update(component.vertex_degree)

        for edge_id in self._builder.active_edges:
            info = self._builder.edge_infos[edge_id]
            for vertex_id in (info.v0, info.v1):
                selected_edges_by_vertex.setdefault(vertex_id, []).append(edge_id)
                selected_face_ids_by_vertex.setdefault(vertex_id, set()).update(info.faces)
        return selected_face_ids_by_vertex, selected_edges_by_vertex, component_degree

    def _create_open_end_cap_replacements(self, component_degree: dict[int, int], selected_face_ids_by_vertex: dict[int, set[int]], selected_edges_by_vertex: dict[int, list[int]]) -> None:
        """開いたチェーン端の非選択フェースを、境界プロファイルで自然につながる形へ置き換える。

        Args:
            component_degree: 頂点 ID と島内で接続している選択エッジ数の対応。
            selected_face_ids_by_vertex: 頂点 ID と選択エッジが属するフェース ID 集合の対応。
            selected_edges_by_vertex: 頂点 ID と接続する選択エッジ ID 列の対応。
        """
        for vertex_id, degree in component_degree.items():
            if degree != 1:
                continue

            incident_edges = selected_edges_by_vertex.get(vertex_id, [])
            if len(incident_edges) != 1:
                self._builder.warnings.append(
                    f"Open end at vertex {vertex_id} has {len(incident_edges)} incident selected edges; cap patch was skipped."
                )
                continue

            edge_id = incident_edges[0]
            info = self._builder.edge_infos[edge_id]
            face_a, face_b = self._builder.edge_face_sides[edge_id]

            other_faces: list[int] = []
            for face_id in self._builder._vertex_faces(vertex_id):
                if face_id not in selected_face_ids_by_vertex.get(vertex_id, set()):
                    other_faces.append(face_id)

            if len(other_faces) != 1:
                if not other_faces and self._register_original_boundary_end(edge_id, vertex_id):
                    continue
                if len(other_faces) > 1 and self._patch_open_end_face_fan(edge_id, vertex_id, other_faces):
                    continue
                self._builder.warnings.append(
                    f"Open end at vertex {vertex_id} has {len(other_faces)} cap faces; cap patch was skipped."
                )
                continue

            cap_face = other_faces[0]
            cap_verts = self._builder._face_vertices(cap_face)

            try:
                neighbor_a = face_neighbor_away_from_edge(
                    self._builder._face_vertices(face_a),
                    info.v0,
                    info.v1,
                    vertex_id,
                )
                neighbor_b = face_neighbor_away_from_edge(
                    self._builder._face_vertices(face_b),
                    info.v0,
                    info.v1,
                    vertex_id,
                )
            except (RuntimeError, ValueError, IndexError, KeyError) as exc:
                self._builder.warnings.append(f"Could not patch open-end cap at vertex {vertex_id}: {exc}")
                continue

            profile = self._build_chain_end_profile(edge_id, vertex_id)
            if len(profile) < 2:
                self._builder.warnings.append(
                    f"Could not patch open-end cap at vertex {vertex_id}: profile has fewer than 2 points."
                )
                continue

            ordered = self._ordered_profile_corner_replacement(
                cap_verts,
                vertex_id,
                neighbor_a,
                neighbor_b,
                profile,
            )

            if ordered:
                self._builder.cap_replacements[(cap_face, vertex_id)] = ordered
                self._builder.affected_face_ids.add(cap_face)

                if self._builder.settings.show_removed_faces:
                    self._builder.warnings.append(
                        f"Patched open-end cap face: vertex={vertex_id}, face_id={cap_face}, "
                        f"old_verts={cap_verts}, profile={ordered}"
                    )
            else:
                self._builder.warnings.append(
                    f"Could not patch open-end cap at vertex {vertex_id}. cap_face={cap_face}, "
                    f"cap_verts={cap_verts}, neighbor_a={neighbor_a}, neighbor_b={neighbor_b}"
                )

    def _register_original_boundary_end(self, edge_id: int, vertex_id: int) -> bool:
        """元から開いた下端では、2本の元境界を新しい段の輪郭でつなぎ直す。"""
        info = self._builder.edge_infos[edge_id]
        neighbors = []
        for face in self._builder.edge_face_sides[edge_id]:
            neighbors.append(face_neighbor_away_from_edge(self._builder._face_vertices(face), info.v0, info.v1, vertex_id))
        if any(tuple(sorted((vertex_id, neighbor))) not in self._builder.source_cache.boundary_edges
               for neighbor in neighbors):
            return False
        profile = self._build_chain_end_profile(edge_id, vertex_id)
        if len(profile) < 2:
            return False
        path = [neighbors[0]] + profile + [neighbors[1]]
        self._builder.allowed_open_boundary_edges.update(tuple(sorted(pair)) for pair in zip(path, path[1:]))
        self._builder.boundary_end_vertices.add(vertex_id)
        return True

    def _patch_open_end_face_fan(self, edge_id: int, vertex_id: int, other_faces: list[int]) -> bool:
        """端点の先に複数面が続く場合、境界2辺を分割して元の面の接続を保つ。"""
        info = self._builder.edge_infos[edge_id]
        profile = self._build_chain_end_profile(edge_id, vertex_id)
        if len(profile) < 2:
            return False
        replacements = []
        trim = []
        for face, boundary in zip(self._builder.edge_face_sides[edge_id], (profile[:2], list(reversed(profile[-2:])))):
            first = self._builder.points[boundary[0]] - self._builder.points[vertex_id]
            second = self._builder.points[boundary[1]] - self._builder.points[vertex_id]
            collinear = (first ^ second).length() <= 1.e-8 * max(1.0, first.length() * second.length())
            on_edge = collinear and first * second >= 0.0 and second.length() <= first.length() + GEOMETRY_EPS
            trim.append(on_edge)
            boundary = boundary if on_edge else boundary[:1]
            neighbor = face_neighbor_away_from_edge(self._builder._face_vertices(face), info.v0, info.v1, vertex_id)
            matches = []
            for cap_face in other_faces:
                vertices = self._builder._face_vertices(cap_face)
                index = vertices.index(vertex_id)
                if vertices[index - 1] == neighbor:
                    matches.append((cap_face, list(boundary) + [vertex_id]))
                elif vertices[(index + 1) % len(vertices)] == neighbor:
                    matches.append((cap_face, [vertex_id] + list(reversed(boundary))))
            if len(matches) != 1:
                return False
            replacements.append(matches[0])
        if replacements[0][0] == replacements[1][0]:
            return False
        for cap_face, vertices in replacements:
            replacement = []
            for index, vertex in enumerate(vertices):
                if index == 0 or vertex != vertices[index - 1]:
                    replacement.append(vertex)
            self._builder.cap_replacements[cap_face, vertex_id] = replacement
            self._builder.affected_face_ids.add(cap_face)
        self._builder.fan_end_vertices.add(vertex_id)
        self._builder.fan_end_profiles[vertex_id] = profile[int(trim[0]):len(profile) - int(trim[1])]
        return True

    def _create_internal_turn_cap_replacements(self, component_degree: dict[int, int], selected_face_ids_by_vertex: dict[int, set[int]], selected_edges_by_vertex: dict[int, list[int]]) -> None:
        """共有面を持たない曲がり角の非選択フェースを、単一頂点置換で破綻しない形へ整える。

        Args:
            component_degree: 頂点 ID と島内で接続している選択エッジ数の対応。
            selected_face_ids_by_vertex: 頂点 ID と選択エッジが属するフェース ID 集合の対応。
            selected_edges_by_vertex: 頂点 ID と接続する選択エッジ ID 列の対応。
        """
        for vertex_id, degree in component_degree.items():
            if degree != 2:
                continue

            incident_edges = selected_edges_by_vertex.get(vertex_id, [])
            if len(incident_edges) != 2:
                continue

            edge_a = incident_edges[0]
            edge_b = incident_edges[1]
            info_a = self._builder.edge_infos[edge_a]
            info_b = self._builder.edge_infos[edge_b]

            shared_faces = set(info_a.faces).intersection(info_b.faces)
            if shared_faces:
                continue

            selected_faces = selected_face_ids_by_vertex.get(vertex_id, set())
            corner_faces: list[int] = []
            for face_id in self._builder._vertex_faces(vertex_id):
                if face_id not in selected_faces:
                    corner_faces.append(face_id)

            if not corner_faces:
                continue
            if len(corner_faces) != 1:
                self._builder.warnings.append(
                    f"Internal turn at vertex {vertex_id} has {len(corner_faces)} non-selected corner faces; turn cap patch was skipped."
                )
                continue

            corner_face = corner_faces[0]
            corner_verts = self._builder._face_vertices(corner_face)

            replacement_vertex = self._internal_turn_corner_replacement_vertex(
                edge_a,
                edge_b,
                corner_verts,
                vertex_id,
            )

            if replacement_vertex is None:
                self._builder.warnings.append(
                    f"Could not patch internal turn at vertex {vertex_id}. corner_face={corner_face}, "
                    f"corner_verts={corner_verts}, incident_edges={incident_edges}"
                )
                continue

            self._builder.cap_replacements[(corner_face, vertex_id)] = [replacement_vertex]
            self._builder.affected_face_ids.add(corner_face)

            if self._builder.settings.show_removed_faces:
                self._builder.warnings.append(
                    f"Patched internal turn corner face as single-vertex replacement: vertex={vertex_id}, "
                    f"face_id={corner_face}, old_verts={corner_verts}, replacement={replacement_vertex}"
                )

    def profile_boundary_index(self, edge_id: int, vertex_id: int, level: int) -> int:
        """指定エッジとフェース側に対応するプロファイル境界の頂点 ID 列を取得する。

        Args:
            edge_id: 対象エッジ ID。
            vertex_id: 対象頂点 ID。
            level: プロファイル境界のレベル番号。

        Returns:
            list[int]: ベベル境界を構成する頂点 ID 列。
        """
        line_indices = self._builder.edge_line_indices.get(edge_id)
        if not line_indices:
            raise RuntimeError(f"Missing generated profile for edge {edge_id}.")
        if level < 0:
            level = len(line_indices) + level
        info = self._builder.edge_infos[edge_id]
        if vertex_id == info.v0:
            return line_indices[level][0]
        if vertex_id == info.v1:
            return line_indices[level][1]
        raise RuntimeError(f"Vertex {vertex_id} is not on edge {edge_id}.")

    @staticmethod
    def _ordered_corner_replacement(face_verts: Sequence[int], old_vertex: int, neighbor_a: int, neighbor_b: int, new_a: int, new_b: int) -> list[int] | None:
        """フェース角の元頂点を置き換えるための頂点 ID 列を境界順に並べる。

        Args:
            face_verts: フェース境界順の頂点 ID 列。
            old_vertex: 差し替える元の角の頂点ID。
            neighbor_a: 元面の角に隣接するA側の頂点ID。
            neighbor_b: 元面の角に隣接するB側の頂点ID。
            new_a: A側のオフセット先の頂点ID。
            new_b: B側のオフセット先の頂点ID。

        Returns:
            list[int]: 元フェース再構築で差し込む頂点 ID 列。
        """
        count = len(face_verts)
        for i, vertex_id in enumerate(face_verts):
            if vertex_id != old_vertex:
                continue
            prev_v = face_verts[(i - 1) % count]
            next_v = face_verts[(i + 1) % count]
            if prev_v == neighbor_a and next_v == neighbor_b:
                return [new_a, new_b]
            if prev_v == neighbor_b and next_v == neighbor_a:
                return [new_b, new_a]
        return None

    @staticmethod
    def _ordered_profile_corner_replacement(face_verts: Sequence[int], old_vertex: int, neighbor_a: int, neighbor_b: int, profile: Sequence[int]) -> list[int] | None:
        """同一フェース上の 2 本の選択エッジから、角のプロファイル置換列を作る。

        Args:
            face_verts: フェース境界順の頂点 ID 列。
            old_vertex: 差し替える元の角の頂点ID。
            neighbor_a: 元面の角に隣接するA側の頂点ID。
            neighbor_b: 元面の角に隣接するB側の頂点ID。
            profile: 元の角に代わって面へ挿入する段の頂点列。

        Returns:
            list[int]: 角部分へ差し込む頂点 ID 列。
        """
        if len(profile) < 2:
            return None

        count = len(face_verts)

        for i, vertex_id in enumerate(face_verts):
            if vertex_id != old_vertex:
                continue

            prev_v = face_verts[(i - 1) % count]
            next_v = face_verts[(i + 1) % count]

            if prev_v == neighbor_a and next_v == neighbor_b:
                return list(profile)

            if prev_v == neighbor_b and next_v == neighbor_a:
                return list(reversed(profile))

        return None

    def _ordered_profile_corner_replacement_by_adjacent_vertices(self, face_verts: Sequence[int], old_vertex: int, profile: Sequence[int]) -> list[int] | None:
        """隣接頂点の位置関係を使って、角プロファイルの向きをそろえた置換列を作る。

        Args:
            face_verts: フェース境界順の頂点 ID 列。
            old_vertex: 差し替える元の角の頂点ID。
            profile: 元の角に代わって面へ挿入する段の頂点列。

        Returns:
            list[int]: 境界順に並んだ置換頂点 ID 列。
        """
        if len(profile) < 2:
            return None

        count = len(face_verts)
        for i, vertex_id in enumerate(face_verts):
            if vertex_id != old_vertex:
                continue

            prev_v = face_verts[(i - 1) % count]
            next_v = face_verts[(i + 1) % count]

            direct_score = (
                self._builder._point_distance_sq(self._builder.points[prev_v], self._builder.points[profile[0]]) +
                self._builder._point_distance_sq(self._builder.points[next_v], self._builder.points[profile[-1]])
            )
            reverse_score = (
                self._builder._point_distance_sq(self._builder.points[prev_v], self._builder.points[profile[-1]]) +
                self._builder._point_distance_sq(self._builder.points[next_v], self._builder.points[profile[0]])
            )

            if direct_score <= reverse_score:
                return list(profile)
            return list(reversed(profile))

        return None

    def _corner_face_neighbor_vertices_at(self, face_verts: Sequence[int], vertex_id: int) -> tuple[int, int] | None:
        """フェース境界上で角頂点の前後にある頂点 ID を取得する。

        Args:
            face_verts: フェース境界順の頂点 ID 列。
            vertex_id: 対象頂点 ID。

        Returns:
            tuple[int, int]: 前後の隣接頂点 ID。
        """
        count = len(face_verts)

        for i, current_vertex in enumerate(face_verts):
            if current_vertex != vertex_id:
                continue

            prev_v = int(face_verts[(i - 1) % count])
            next_v = int(face_verts[(i + 1) % count])
            return prev_v, next_v

        return None

    def _turn_corner_face_boundary_level(self, edge_id: int, corner_face_verts: Sequence[int], vertex_id: int,) -> int | None:
        """チェーンの曲がり角で、指定レベルに対応する境界頂点を求める。

        Args:
            edge_id: 対象エッジ ID。
            corner_face_verts: 角に接する元面の頂点列。
            vertex_id: 対象頂点 ID。

        Returns:
            int | None: 対応する頂点 ID。見つからない場合は None。
        """
        neighbors = self._corner_face_neighbor_vertices_at(corner_face_verts, vertex_id)
        if neighbors is None:
            return None

        corner_neighbors = set(neighbors)
        info = self._builder.edge_infos[edge_id]
        sides = self._builder.edge_face_sides.get(edge_id)
        if not sides:
            return None

        for slot, face_id in enumerate(sides):
            try:
                face_verts = self._builder._face_vertices(face_id)
                side_neighbor = face_neighbor_away_from_edge(
                    face_verts,
                    info.v0,
                    info.v1,
                    vertex_id,
                )
            except (RuntimeError, ValueError, IndexError, KeyError) as exc:
                self._builder.warnings.append(f"Corner side slot check failed for face {face_id}: {exc}")
                continue

            if side_neighbor in corner_neighbors:
                return 0 if slot == 0 else -1

        return None

    def _best_single_profile_vertex_for_corner_face(self, face_verts: Sequence[int], vertex_id: int, profile_vertices: Sequence[int],) -> int | None:
        """角フェース上で置換に最も適した単一プロファイル頂点を距離で選ぶ。

        Args:
            face_verts: フェース境界順の頂点 ID 列。
            vertex_id: 対象頂点 ID。
            profile_vertices: 角の面へつなぐ候補となる段の頂点列。

        Returns:
            int | None: 選択した頂点 ID。候補がなければ None。
        """
        if not profile_vertices:
            return None

        neighbors = self._corner_face_neighbor_vertices_at(face_verts, vertex_id)
        if neighbors is None:
            return int(profile_vertices[0])

        prev_v, next_v = neighbors

        def score(profile_vertex: int) -> float:
            """処理に必要な値を整理し、呼び出し元が利用できる結果を作る。

            Args:
                profile_vertex: 面への接続候補として評価する段の頂点ID。

            Returns:
                float: 処理結果。
            """
            return (
                self._builder._point_distance_sq(self._builder.points[prev_v], self._builder.points[profile_vertex]) +
                self._builder._point_distance_sq(self._builder.points[next_v], self._builder.points[profile_vertex])
            )

        return int(min(profile_vertices, key=score))

    def _internal_turn_corner_replacement_vertex(self, edge_a: int, edge_b: int, corner_face_verts: Sequence[int], vertex_id: int,) -> int | None:
        """共有フェースを持たないチェーン曲がり角の内側を埋める置換頂点を求める。

        Args:
            edge_a: 1 本目のエッジ情報または ID。
            edge_b: 2 本目のエッジ情報または ID。
            corner_face_verts: 角に接する元面の頂点列。
            vertex_id: 対象頂点 ID。

        Returns:
            int | None: 置換に使う頂点 ID。作れない場合は None。
        """
        level_a = self._turn_corner_face_boundary_level(
            edge_a,
            corner_face_verts,
            vertex_id,
        )
        level_b = self._turn_corner_face_boundary_level(
            edge_b,
            corner_face_verts,
            vertex_id,
        )

        candidate_vertices: list[int] = []

        for edge_id, level in ((edge_a, level_a), (edge_b, level_b)):
            if level is None:
                continue
            try:
                candidate_vertices.append(
                    self.profile_boundary_index(edge_id, vertex_id, level)
                )
            except (RuntimeError, ValueError, IndexError, KeyError) as exc:
                self._builder.warnings.append(f"Corner boundary candidate failed for edge {edge_id}: {exc}")

        unique_candidates: list[int] = []
        for candidate in candidate_vertices:
            if candidate not in unique_candidates:
                unique_candidates.append(candidate)

        if len(unique_candidates) == 1:
            return unique_candidates[0]

        if len(unique_candidates) > 1:
            self._builder.warnings.append(
                f"Internal turn at vertex {vertex_id} has mismatched corner boundary candidates "
                f"{unique_candidates}; using closest single vertex."
            )
            return self._best_single_profile_vertex_for_corner_face(
                corner_face_verts,
                vertex_id,
                unique_candidates,
            )

        fallback_candidates: list[int] = []
        for edge_id in (edge_a, edge_b):
            for level in (0, -1):
                try:
                    candidate = self.profile_boundary_index(edge_id, vertex_id, level)
                except (RuntimeError, ValueError, IndexError, KeyError) as exc:
                    self._builder.warnings.append(f"Fallback corner boundary candidate failed for edge {edge_id}: {exc}")
                    continue
                if candidate not in fallback_candidates:
                    fallback_candidates.append(candidate)

        return self._best_single_profile_vertex_for_corner_face(
            corner_face_verts,
            vertex_id,
            fallback_candidates,
        )

    def _build_chain_end_profile(self, edge_id: int, vertex_id: int) -> list[int]:
        """開いたエッジチェーンの端で、キャップ面に使うプロファイル頂点列を取得する。

        Args:
            edge_id: 対象エッジ ID。
            vertex_id: 対象頂点 ID。

        Returns:
            list[int]: 端キャップを構成する頂点 ID 列。
        """
        line_indices = self._builder.edge_line_indices.get(edge_id)
        if not line_indices:
            return []

        info = self._builder.edge_infos[edge_id]
        if vertex_id == info.v0:
            result: list[int] = []
            for pair in line_indices:
                result.append(pair[0])
            return result
        if vertex_id == info.v1:
            result = []
            for pair in line_indices:
                result.append(pair[1])
            return result
        return []

    def append_end_faces(self) -> None:
        """開いたエッジチェーンの端に残る穴をキャップ面で閉じる。"""
        replaced_end_vertices: set[int] = set()
        for _face_id, vertex_id in self._builder.cap_replacements.keys():
            replaced_end_vertices.add(vertex_id)

        for component in self._builder.components:
            if component.is_loop:
                continue

            end_vertices: list[int] = []
            for vertex_id, degree_count in component.vertex_degree.items():
                if degree_count == 1:
                    end_vertices.append(vertex_id)
            if not end_vertices and len(component.edge_ids) == 1:
                info = self._builder.edge_infos[component.edge_ids[0]]
                end_vertices = [info.v0, info.v1]

            for vertex_id in sorted(set(end_vertices)):
                if vertex_id in self._builder.boundary_end_vertices:
                    continue
                if vertex_id in replaced_end_vertices and vertex_id not in self._builder.fan_end_vertices:
                    continue

                incident_edges: list[int] = []
                for edge_id in component.edge_ids:
                    if self._builder.edge_infos[edge_id].v0 == vertex_id or self._builder.edge_infos[edge_id].v1 == vertex_id:
                        incident_edges.append(edge_id)
                if len(incident_edges) != 1:
                    self._builder.warnings.append(
                        f"Skipped end cap at vertex {vertex_id}: expected one incident selected edge, found {len(incident_edges)}."
                    )
                    continue

                edge_id = incident_edges[0]
                profile = self._build_chain_end_profile(edge_id, vertex_id)
                if len(profile) < 3:
                    self._builder.warnings.append(f"Skipped end cap at vertex {vertex_id}: profile has fewer than 3 points.")
                    continue

                if vertex_id in self._builder.fan_end_vertices:
                    profile = self._builder.fan_end_profiles[vertex_id]
                    if len(set(profile + [vertex_id])) < 3:
                        continue
                    cap_face = self._orient_fan_end_cap(profile, vertex_id)
                else:
                    reference_normal = self._end_cap_reference_normal(edge_id, vertex_id)
                    cap_face = orient_face(self._builder.points, profile, reference_normal)
                if self._builder._append_output_face(cap_face, self._end_cap_source_face(edge_id, vertex_id), "end-cap"):
                    self._builder.generated_cap_face_count += 1

    def _orient_fan_end_cap(self, profile: list[int], vertex_id: int) -> list[int]:
        """プロファイルと元の端点で閉じ、隣接する段面と逆向きの境界にする。"""
        cap = list(profile) + [vertex_id]
        a, b = profile[:2]
        cursor = 0
        for count in self._builder.face_counts:
            vertices = self._builder.face_connects[cursor:cursor + count]
            cursor += count
            for u, v in zip(vertices, vertices[1:] + vertices[:1]):
                if u == a and v == b:
                    return list(reversed(cap))
                if u == b and v == a:
                    return cap
        raise RuntimeError("Could not orient the end cap against its bevel strip.")

    def fill_boundary_holes(self) -> None:
        """生成境界に残った穴のループを検出し、補助キャップ面を追加する。"""
        face_cursor = 0


        edge_use = {}

        for face_index, face_count in enumerate(self._builder.face_counts):
            if face_index in self._builder.untouched_output_faces:
                face_cursor += face_count
                continue
            verts = self._builder.face_connects[face_cursor:face_cursor + face_count]
            face_cursor += face_count

            if len(verts) < 3:
                continue

            for i, a in enumerate(verts):
                b = verts[(i + 1) % len(verts)]
                if a < self._builder.original_point_count and b < self._builder.original_point_count:
                    continue
                key = (a, b) if a < b else (b, a)
                if key in self._builder.allowed_open_boundary_edges:
                    continue
                edge_use[key] = None if key in edge_use else (a, b)

        boundary_next: dict[int, list[int]] = {}

        for directed_edge in edge_use.values():
            if directed_edge is None:
                continue
            a, b = directed_edge
            boundary_next.setdefault(a, []).append(b)

        visited: set[tuple[int, int]] = set()
        loops: list[list[int]] = []

        for start in list(boundary_next.keys()):
            for first_next in list(boundary_next.get(start, [])):
                if (start, first_next) in visited:
                    continue

                loop = [start]
                current = start
                next_vertex = first_next

                while True:
                    visited.add((current, next_vertex))
                    loop.append(next_vertex)

                    if next_vertex == start:
                        break

                    candidates: list[int] = []
                    for candidate in boundary_next.get(next_vertex, []):
                        if (next_vertex, candidate) not in visited:
                            candidates.append(candidate)

                    if not candidates:
                        loop = []
                        break

                    current, next_vertex = next_vertex, candidates[0]

                if len(loop) >= 4 and loop[-1] == start:
                    loops.append(loop[:-1])

        for loop in loops:
            if len(loop) < 3 or len(set(loop)) < 3:
                continue

            has_generated_vertex = False
            for vertex_id in loop:
                if vertex_id >= self._builder.original_point_count:
                    has_generated_vertex = True
                    break
            if not has_generated_vertex:
                continue

            reference_normal = polygon_normal(self._builder.points, loop)
            if reference_normal.length() > GEOMETRY_EPS:
                reference_normal = -reference_normal
            else:
                reference_normal = om.MVector(0.0, 1.0, 0.0)

            cap_face = orient_face(
                self._builder.points,
                list(reversed(loop)),
                reference_normal,
            )

            if self._builder._append_output_face(cap_face, None, "generated-hole-cap"):
                self._builder.generated_cap_face_count += 1

    def _end_cap_source_face(self, edge_id: int, vertex_id: int) -> int | None:
        """端キャップへ割り当てる元フェース ID を、端頂点の接続フェースから選ぶ。

        Args:
            edge_id: 対象エッジ ID。
            vertex_id: 対象頂点 ID。

        Returns:
            int | None: マテリアル参照に使う元フェース ID。
        """
        selected_faces = set()
        for active_edge_id in self._builder.active_edges:
            info = self._builder.edge_infos[active_edge_id]
            if info.v0 == vertex_id or info.v1 == vertex_id:
                selected_faces.update(info.faces)

        other_faces: list[int] = []
        for face_id in self._builder._vertex_faces(vertex_id):
            if face_id not in selected_faces:
                other_faces.append(face_id)
        return other_faces[0] if other_faces else self._builder.edge_infos[edge_id].faces[0]

    def _end_cap_reference_normal(self, edge_id: int, vertex_id: int) -> om.MVector:
        """端キャップ面の向きを決める参照法線を取得する。

        Args:
            edge_id: 対象エッジ ID。
            vertex_id: 対象頂点 ID。

        Returns:
            om.MVector: キャップ面の向き合わせに使う法線。
        """
        source_face = self._end_cap_source_face(edge_id, vertex_id)
        if source_face is not None:
            normal = om.MVector(self._builder._normal(source_face))
            if normal.length() > GEOMETRY_EPS:
                return normal

        info = self._builder.edge_infos[edge_id]
        p0 = om.MVector(self._builder.points[info.v0])
        p1 = om.MVector(self._builder.points[info.v1])
        direction = safe_normal(p1 - p0)
        return -direction if vertex_id == info.v0 else direction
