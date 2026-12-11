"""ベベル境界に接する元の面を、生成済みの輪郭に合わせて再構築する。"""

from __future__ import annotations

from typing import TYPE_CHECKING
from weakref import proxy
from collections.abc import Sequence, Generator
from .steps import finish_steps

if TYPE_CHECKING:
    from .mesh_builder import ArchiboltMeshBuilder


class BevelFaceRebuilder:
    """ベベル境界に接する元の面を、生成済みの輪郭に合わせて再構築する。"""

    def __init__(self, builder: ArchiboltMeshBuilder) -> None:
        """同じ生成工程の配列を共有し、独立した形状の複製を作らない。

        Args:
            builder: この生成処理の状態と共通の面追加操作。
        """
        self._builder: ArchiboltMeshBuilder = proxy(builder)

    def _face_selected_edges(self, face_verts: Sequence[int]) -> list[tuple[int, int, int]]:
        """指定フェースに含まれる選択エッジ ID を列挙する。

        Args:
            face_verts: フェース境界順の頂点 ID 列。

        Returns:
            list[int]: フェース境界上の選択エッジ ID。
        """
        result = []
        count = len(face_verts)
        selected_lookup: dict[tuple[int, int], int] = {}
        for edge_id in self._builder.active_edges:
            key = tuple(sorted((self._builder.edge_infos[edge_id].v0, self._builder.edge_infos[edge_id].v1)))
            selected_lookup[key] = edge_id
        for i in range(count):
            a = face_verts[i]
            b = face_verts[(i + 1) % count]
            edge_id = selected_lookup.get(tuple(sorted((a, b))))
            if edge_id is not None:
                result.append((i, a, b))
        return result

    def _face_selected_edge_records(self, face_id: int, face_verts: Sequence[int],) -> list[tuple[int, int, int, int]]:
        """指定フェース上の選択エッジについて、境界上の位置と頂点情報を集める。

        Args:
            face_id: 対象フェース ID。
            face_verts: フェース境界順の頂点 ID 列。

        Returns:
            list[tuple[int, int, int, int]]: 境界インデックス、エッジ ID、両端頂点 ID の一覧。
        """
        result: list[tuple[int, int, int, int]] = []
        count = len(face_verts)

        for i in range(count):
            a = face_verts[i]
            b = face_verts[(i + 1) % count]

            edge_id = self._builder.selected_edge_lookup.get(tuple(sorted((a, b))))
            if edge_id is None:
                continue

            if face_id not in self._builder.edge_infos[edge_id].faces:
                continue

            result.append((i, a, b, edge_id))

        return result

    def _is_chain_turn_rebuild_filler_face(self, face_id: int, face_verts: Sequence[int],) -> bool:
        """元フェース再構築時に、チェーン曲がり角の補助面として扱うべきか判定する。

        Args:
            face_id: 対象フェース ID。
            face_verts: フェース境界順の頂点 ID 列。

        Returns:
            bool: 補助面として抑制対象なら True。
        """
        if not self._builder.settings.suppress_turn_filler_faces:
            return False

        records = self._face_selected_edge_records(face_id, face_verts)
        if len(records) != 2:
            return False

        edge_a = records[0][3]
        edge_b = records[1][3]

        component_id_a = self._builder.edge_to_component.get(edge_a)
        component_id_b = self._builder.edge_to_component.get(edge_b)

        if component_id_a is None or component_id_b is None:
            return False

        if component_id_a != component_id_b:
            return False

        shared_vertex = self._builder._shared_vertex_between_edges(edge_a, edge_b)
        if shared_vertex is None:
            return False

        if shared_vertex not in face_verts:
            return False

        component = None
        for item in self._builder.components:
            if item.component_id == component_id_a:
                component = item
                break

        if component is None:
            return False

        if component.vertex_degree.get(shared_vertex, 0) != 2:
            return False

        ordered_edges = list(component.ordered_edge_ids)
        if edge_a not in ordered_edges or edge_b not in ordered_edges:
            return False

        index_a = ordered_edges.index(edge_a)
        index_b = ordered_edges.index(edge_b)
        distance = abs(index_a - index_b)

        adjacent_in_chain = distance == 1
        if component.is_loop and len(ordered_edges) > 2:
            adjacent_in_chain = adjacent_in_chain or distance == len(ordered_edges) - 1

        if not adjacent_in_chain:
            return False

        rec_a = records[0]
        rec_b = records[1]

        edge_a_uses_shared = rec_a[1] == shared_vertex or rec_a[2] == shared_vertex
        edge_b_uses_shared = rec_b[1] == shared_vertex or rec_b[2] == shared_vertex

        return edge_a_uses_shared and edge_b_uses_shared

    def _build_rebuilt_original_face_vertices(self, face_id: int, face_verts: Sequence[int],) -> tuple[list[int], bool]:
        """選択エッジで切り欠かれる元フェースを、オフセット境界へ差し替えた頂点列に再構築する。

        Args:
            face_id: 対象フェース ID。
            face_verts: フェース境界順の頂点 ID 列。

        Returns:
            list[int]: 再構築後のフェース頂点 ID 列。
        """
        new_verts: list[int] = []
        count = len(face_verts)
        face_touched_by_selection = face_id in self._builder.affected_face_ids

        for i, vertex_id in enumerate(face_verts):
            prev_vertex = face_verts[(i - 1) % count]
            next_vertex = face_verts[(i + 1) % count]

            outgoing_edge_id = self._builder.selected_edge_lookup.get(tuple(sorted((vertex_id, next_vertex))))
            if outgoing_edge_id is not None and face_id not in self._builder.edge_infos[outgoing_edge_id].faces:
                outgoing_edge_id = None

            incoming_edge_id = self._builder.selected_edge_lookup.get(tuple(sorted((prev_vertex, vertex_id))))
            if incoming_edge_id is not None and face_id not in self._builder.edge_infos[incoming_edge_id].faces:
                incoming_edge_id = None

            if outgoing_edge_id is not None:
                face_touched_by_selection = True
                level = self._builder._edge_face_boundary_level(outgoing_edge_id, face_id)
                new_verts.append(self._builder.caps.profile_boundary_index(outgoing_edge_id, vertex_id, level))
                new_verts.append(self._builder.caps.profile_boundary_index(outgoing_edge_id, next_vertex, level))
                continue

            if incoming_edge_id is not None:
                face_touched_by_selection = True
                continue

            cap_replacement = self._builder.cap_replacements.get((face_id, vertex_id))
            if cap_replacement:
                face_touched_by_selection = True
                new_verts.extend(cap_replacement)
            else:
                new_verts.append(vertex_id)

        return new_verts, face_touched_by_selection

    def _rebuild_original_faces(self) -> None:
        """影響を受けた元フェースを置換し、影響外のフェースはそのまま出力へ追加する。"""
        finish_steps(self.rebuild_steps())

    def rebuild_steps(self) -> Generator[None, None, None]:
        """選択辺の周囲だけをつなぎ直し、未編集面は元の接続と対応を保つ。"""
        for face_id, face_verts in enumerate(self._builder.source_cache.faces):
            if face_id % 256 == 255:
                yield
            if face_id not in self._builder.affected_face_ids:
                self._builder.untouched_sources.add(face_id)
                self._builder.untouched_output_faces.add(len(self._builder.face_counts))
                self._builder.face_counts.append(len(face_verts))
                self._builder.face_connects.extend(face_verts)
                self._builder.new_face_source.append(face_id)
                continue
            is_turn_fill_face = self._is_chain_turn_rebuild_filler_face(
                face_id,
                face_verts,
            )

            new_verts, face_touched_by_selection = self._build_rebuilt_original_face_vertices(
                face_id,
                face_verts,
            )

            if face_touched_by_selection:
                self._builder.removed_old_face_count += 1

            if is_turn_fill_face:
                if self._builder.settings.show_removed_faces:
                    self._builder.warnings.append(
                        f"Skipped overlapping chain-turn fill face: face_id={face_id}, "
                        f"old_verts={face_verts}, new_verts={new_verts}"
                    )
                continue

            kind = "rebuilt-original" if face_touched_by_selection else "original"
            self._builder._append_output_face(new_verts, face_id, kind)

        if self._builder.settings.show_removed_faces:
            self._builder.warnings.append(f"Affected old face IDs removed/rebuilt: {sorted(self._builder.affected_face_ids)}")
