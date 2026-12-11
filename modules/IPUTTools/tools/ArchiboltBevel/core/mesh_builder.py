"""選択エッジから Archibolt Bevel の出力メッシュを生成する処理を提供する。"""
from __future__ import annotations

from collections.abc import Sequence, Generator

import maya.api.OpenMaya as om

from .geometry import clean_face_vertices, orient_face, polygon_normal, project_onto_plane, project_orthogonal_to_axis, safe_normal
from .constants import GEOMETRY_EPS
from .mesh_cache import MeshCache, OffsetRecord
from .coplanar import dissolve_profile_borders, dissolve_terminal_vertices
from .settings import ArchiboltSettings, MeshBuildResult, OffsetKey
from .topology import EdgeComponent, EdgeInfo, face_neighbor_away_from_edge, analyze_selected_edges
from .steps import finish_steps
from .mesh_uv import MeshUVWriter
from .profiles import ProfileSampler
from .mesh_output import create_mesh_data
from .mesh_validation import MeshValidationInput, validate_faces


from .bevel_caps import BevelCapBuilder
from .bevel_faces import BevelFaceRebuilder
from .bevel_strips import BevelStripBuilder


class ArchiboltMeshBuilder:
    """解析済みの選択エッジと設定値から、新しいベベル形状のメッシュデータを組み立てる。"""
    dag_path: om.MDagPath
    mesh_obj: om.MObject
    mesh_fn: om.MFnMesh
    world_matrix: om.MMatrix
    selected_edges: set[int]
    settings: ArchiboltSettings
    source_cache: MeshCache
    points: list[om.MPoint]
    original_point_count: int
    untouched_sources: set[int]
    untouched_output_faces: set[int]
    removed_old_face_count: int
    generated_strip_face_count: int
    generated_cap_face_count: int
    dissolved_border_count: int
    dissolved_vertex_count: int

    def __init__(self, dag_path: om.MDagPath, selected_edges: set[int], settings: ArchiboltSettings, mesh_data: om.MObject | None = None, source_cache: MeshCache | None = None) -> None:
        """基準形状の読み取り専用キャッシュを共有し、この生成に必要な配列だけを用意する。"""
        self.dag_path = om.MDagPath(dag_path)
        self.mesh_obj = mesh_data if mesh_data is not None else self.dag_path.node()
        self.mesh_fn = om.MFnMesh(self.mesh_obj)
        self.world_matrix = self.dag_path.inclusiveMatrix()
        self.selected_edges = set(selected_edges)
        self.settings = settings

        self.source_cache = source_cache or MeshCache(self.mesh_obj)
        self.points = list(self.source_cache.points)
        self.original_point_count = len(self.points)
        self.face_counts: list[int] = []
        self.face_connects: list[int] = []
        self.new_face_source: list[int | None] = []

        self.edge_infos: dict[int, EdgeInfo] = {}
        self.components: list[EdgeComponent] = []
        self.active_edges: set[int] = set()
        self.offset_points: dict[OffsetKey, om.MPoint] = {}
        self.cap_replacements: dict[tuple[int, int], list[int]] = {}
        self.fan_end_vertices: set[int] = set()
        self.fan_end_profiles: dict[int, list[int]] = {}
        self.boundary_end_vertices: set[int] = set()
        self.allowed_open_boundary_edges: set[tuple[int, int]] = set()
        self.edge_line_indices: dict[int, list[tuple[int, int]]] = {}
        self._profile_sampler: ProfileSampler = ProfileSampler(settings)
        self.edge_face_sides: dict[int, tuple[int, int]] = {}
        self.edge_to_component: dict[int, int] = {}
        self.affected_face_ids: set[int] = set()
        self.selected_edge_lookup: dict[tuple[int, int], int] = {}
        self.output_face_signatures: set[tuple[int, ...]] = set()
        self.untouched_sources = set()
        self.untouched_output_faces = set()
        self.warnings: list[str] = []
        self.removed_old_face_count = 0
        self.generated_strip_face_count = 0
        self.generated_cap_face_count = 0
        self.caps: BevelCapBuilder = BevelCapBuilder(self)
        self.faces: BevelFaceRebuilder = BevelFaceRebuilder(self)
        self.strips: BevelStripBuilder = BevelStripBuilder(self)

    def build_mesh_data(self) -> MeshBuildResult:
        """元の接続情報からメモリ上に生成し、シーンは変更しない。"""
        return finish_steps(self.build_mesh_data_steps())

    def build_mesh_data_steps(self) -> Generator[None, None, MeshBuildResult]:
        """途中で破棄可能な計算。完成した結果だけを呼び出し側へ返す。"""
        self._analyze()
        if not self.active_edges:
            raise RuntimeError("No safely processable selected edges were found.\n" + "\n".join(self.warnings))
        yield
        self._create_offsets()
        yield
        yield from self.strips.append_steps()
        self.caps.build_replacements()
        yield
        yield from self.faces.rebuild_steps()
        self.caps.append_end_faces()
        yield
        self.caps.fill_boundary_holes()
        yield
        candidates = []
        for edge_id, lines in self.edge_line_indices.items():
            a, b = self.edge_face_sides[edge_id]
            candidates.extend([(lines[0][0], lines[0][1], a), (lines[-1][0], lines[-1][1], b)])
        self._cleanup_profile_borders(candidates)
        yield
        self._validate_constructed_faces()
        yield

        used = sorted(set(self.face_connects))
        remap = {old: new for new, old in enumerate(used)}
        data = om.MFnMeshData().create()
        mesh = om.MFnMesh()
        mesh_object, mesh = create_mesh_data(self.points, used, remap, self.face_counts, self.face_connects, tuple(self.source_cache.uvs), data)
        yield
        writer = MeshUVWriter(self.source_cache, self.points, self.face_counts, self.face_connects, self.new_face_source)
        yield from writer.copy_steps(mesh)
        yield
        if self.settings.harden_edges:
            mesh.setEdgeSmoothings(list(range(mesh.numEdges)), [False] * mesh.numEdges)
            mesh.cleanupEdgeSmoothing()
        mesh.updateSurface()
        return MeshBuildResult(data, mesh_object, list(self.new_face_source), list(self.warnings))

    def _cleanup_profile_borders(self, candidates: list[tuple[int, int, int]]) -> None:
        """標準の段の終端整理は接続だけで決まる。同じ入力接続なら結果を再利用する。"""
        standard_profile = abs(self.settings.profile_intensity - 1.0) < 1.e-12
        stair_corners = {v for lines in self.edge_line_indices.values() for line in lines[1:-1] for v in line}
        key = None
        if standard_profile:
            key = (tuple(self.face_counts), tuple(self.face_connects), tuple(self.new_face_source),
                   tuple(candidates), frozenset(stair_corners), frozenset(self.allowed_open_boundary_edges))
            cached = self.source_cache.profile_cleanup
            if cached is not None and cached[0] == key:
                counts, connects, sources, borders, vertices, boundaries = cached[1]
                self.face_counts, self.face_connects, self.new_face_source = list(counts), list(connects), list(sources)
                self.dissolved_border_count, self.dissolved_vertex_count = borders, vertices
                self.allowed_open_boundary_edges = set(boundaries)
                return
        self.face_counts, self.face_connects, self.new_face_source, self.dissolved_border_count = dissolve_profile_borders(
            self.points, self.face_counts, self.face_connects, self.new_face_source, candidates, self.original_point_count,
            extend_source_faces=standard_profile)
        self.face_counts, self.face_connects, removed, self.allowed_open_boundary_edges = dissolve_terminal_vertices(
            self.face_counts, self.face_connects, candidates, stair_corners,
            self.original_point_count, self.allowed_open_boundary_edges)
        self.dissolved_vertex_count = len(removed)
        if key is not None:
            self.source_cache.profile_cleanup = (key, (tuple(self.face_counts), tuple(self.face_connects),
                tuple(self.new_face_source), self.dissolved_border_count, self.dissolved_vertex_count,
                frozenset(self.allowed_open_boundary_edges)))

    def _face_vertices(self, face_id: int) -> tuple[int, ...]:
        """基準メッシュの接続を参照し、幅変更のたびのMaya API呼び出しを避ける。

        Args:
            face_id: 基準メッシュの面ID。

        Returns:
            元面を構成する頂点IDの並び。
        """
        return self.source_cache.faces[face_id]

    def _vertex_faces(self, vertex_id: int) -> list[int]:
        """元頂点に接する面を返し、端部のキャップ構築に使用する。

        Args:
            vertex_id: 基準メッシュの頂点ID。

        Returns:
            指定した元頂点に接する面ID。
        """
        return self.source_cache.vertex_faces.get(vertex_id, [])

    def _normal(self, face_id: int) -> om.MVector:
        """元面の法線を必要な時だけ読み込み、同じ基準形状の更新間で再利用する。

        Args:
            face_id: 基準メッシュの面ID。

        Returns:
            オブジェクト空間における元面の法線。
        """
        if face_id not in self.source_cache.normals:
            self.source_cache.normals[face_id] = self.mesh_fn.getPolygonNormal(face_id)
        return om.MVector(self.source_cache.normals[face_id])


    def _append_output_face(self, verts: Sequence[int], source_face_id: int | None, kind: str) -> bool:
        """重複を避けながら生成フェースを出力配列へ追加し、元フェースとの対応を記録する。

        Args:
            verts: フェースを構成する頂点 ID 列。
            source_face_id: マテリアル参照元のフェース ID。
            kind: 警告に使う生成フェース種別。

        Returns:
            bool: 出力フェースとして追加できた場合は True。
        """
        cleaned = clean_face_vertices(verts)
        if not cleaned:
            return False

        signature = tuple(sorted(cleaned))
        if signature in self.output_face_signatures:
            self.warnings.append(f"Skipped duplicate {kind} face using vertices {signature}.")
            return False

        self.output_face_signatures.add(signature)
        self.face_counts.append(len(cleaned))
        self.face_connects.extend(cleaned)
        self.new_face_source.append(source_face_id)
        return True

    def _face_normal_safe(self, face_id: int) -> om.MVector:
        """Maya からフェース法線を取得し、失敗時は警告付きで上方向を返す。

        Args:
            face_id: 対象フェース ID。

        Returns:
            om.MVector: 正規化済みのフェース法線。
        """
        try:
            normal = om.MVector(self._normal(face_id))
            if normal.length() > GEOMETRY_EPS:
                normal.normalize()
                return normal
        except (RuntimeError, ValueError, IndexError, KeyError) as exc:
            self.warnings.append(f"Face normal fallback used for face {face_id}: {exc}")
        return om.MVector(0.0, 1.0, 0.0)

    def _shared_vertex_between_edges(self, edge_a: int, edge_b: int) -> int | None:
        """2 本のエッジが共有する頂点 ID を探す。

        Args:
            edge_a: 1 本目のエッジ情報または ID。
            edge_b: 2 本目のエッジ情報または ID。

        Returns:
            int | None: 共有頂点 ID。共有しない場合は None。
        """
        info_a = self.edge_infos[edge_a]
        info_b = self.edge_infos[edge_b]
        vertices_a = {info_a.v0, info_a.v1}
        vertices_b = {info_b.v0, info_b.v1}
        shared = sorted(vertices_a.intersection(vertices_b))
        return shared[0] if shared else None

    def _edge_face_slot(self, edge_id: int, face_id: int) -> int | None:
        """エッジに割り当てた face A/B のどちらに指定フェースが属するかを返す。

        Args:
            edge_id: 対象エッジ ID。
            face_id: 対象フェース ID。

        Returns:
            int | None: face A は 0、face B は 1、該当なしは None。
        """
        sides = self.edge_face_sides.get(edge_id)
        if not sides:
            return None
        if face_id == sides[0]:
            return 0
        if face_id == sides[1]:
            return 1
        return None

    def _edge_face_side_vector_at_vertex(self, edge_id: int, face_id: int, vertex_id: int,) -> om.MVector:
        """指定頂点からフェース内側へ向かう方向を、エッジ方向成分を除いて求める。

        Args:
            edge_id: 対象エッジ ID。
            face_id: 対象フェース ID。
            vertex_id: 対象頂点 ID。

        Returns:
            om.MVector: フェース側を示す単位方向。
        """
        info = self.edge_infos[edge_id]

        try:
            face_verts = self._face_vertices(face_id)
            side_vertex = face_neighbor_away_from_edge(
                face_verts,
                info.v0,
                info.v1,
                vertex_id,
            )

            side_vector = om.MVector(self.points[side_vertex]) - om.MVector(self.points[vertex_id])
            edge_vector = om.MVector(self.points[info.v1]) - om.MVector(self.points[info.v0])
            side_vector = project_orthogonal_to_axis(side_vector, edge_vector)

            if side_vector.length() > GEOMETRY_EPS:
                side_vector.normalize()
                return side_vector
        except (RuntimeError, ValueError, IndexError, KeyError) as exc:
            self.warnings.append(f"Face side vector fallback used for edge {edge_id}, face {face_id}: {exc}")

        return self._face_normal_safe(face_id)

    def _side_continuity_score(self, previous_edge_id: int, edge_id: int, proposed_sides: tuple[int, int],) -> float:
        """隣り合うエッジ間で face A/B の割り当てが滑らかにつながる度合いを評価する。

        Args:
            previous_edge_id: 直前のエッジ ID。
            edge_id: 対象エッジ ID。
            proposed_sides: 評価する face A/B の候補。

        Returns:
            float: 大きいほど前エッジとの側面対応が自然なスコア。
        """
        previous_sides = self.edge_face_sides.get(previous_edge_id)
        if not previous_sides:
            return 0.0

        shared_vertex = self._shared_vertex_between_edges(previous_edge_id, edge_id)

        if shared_vertex is None:
            prev_a = self._face_normal_safe(previous_sides[0])
            prev_b = self._face_normal_safe(previous_sides[1])
            cur_a = self._face_normal_safe(proposed_sides[0])
            cur_b = self._face_normal_safe(proposed_sides[1])
            return (prev_a * cur_a) + (prev_b * cur_b)

        prev_a = self._edge_face_side_vector_at_vertex(
            previous_edge_id,
            previous_sides[0],
            shared_vertex,
        )
        prev_b = self._edge_face_side_vector_at_vertex(
            previous_edge_id,
            previous_sides[1],
            shared_vertex,
        )
        cur_a = self._edge_face_side_vector_at_vertex(
            edge_id,
            proposed_sides[0],
            shared_vertex,
        )
        cur_b = self._edge_face_side_vector_at_vertex(
            edge_id,
            proposed_sides[1],
            shared_vertex,
        )

        return (prev_a * cur_a) + (prev_b * cur_b)

    def _oriented_sides_from_previous(self, previous_edge_id: int, edge_id: int,) -> tuple[int, int]:
        """直前エッジの face A/B 割り当てを基準に、現在エッジの 2 フェース順を決める。

        Args:
            previous_edge_id: 直前のエッジ ID。
            edge_id: 対象エッジ ID。

        Returns:
            tuple[int, int]: face A/B として使うフェース ID の組。
        """
        previous_info = self.edge_infos[previous_edge_id]
        current_info = self.edge_infos[edge_id]
        current_faces = tuple(current_info.faces)

        shared_faces = sorted(set(previous_info.faces).intersection(current_faces))

        if shared_faces:
            shared_face = shared_faces[0]
            previous_slot = self._edge_face_slot(previous_edge_id, shared_face)

            if previous_slot is None:
                return current_faces

            other_face = current_faces[1] if current_faces[0] == shared_face else current_faces[0]

            if previous_slot == 0:
                return shared_face, other_face
            return other_face, shared_face

        direct = current_faces
        swapped = (current_faces[1], current_faces[0])

        direct_score = self._side_continuity_score(previous_edge_id, edge_id, direct)
        swapped_score = self._side_continuity_score(previous_edge_id, edge_id, swapped)

        if swapped_score > direct_score:
            return swapped
        return direct

    def _assign_component_face_sides(self, component: EdgeComponent) -> None:
        """エッジ島内の順序に沿って、各エッジの face A/B 対応を割り当てる。

        Args:
            component: 処理対象のエッジ島。
        """
        ordered_edges = list(component.ordered_edge_ids or component.edge_ids)
        if not ordered_edges:
            return

        first_edge_id = ordered_edges[0]
        self.edge_face_sides[first_edge_id] = tuple(self.edge_infos[first_edge_id].faces)

        for index in range(1, len(ordered_edges)):
            previous_edge_id = ordered_edges[index - 1]
            edge_id = ordered_edges[index]
            self.edge_face_sides[edge_id] = self._oriented_sides_from_previous(
                previous_edge_id,
                edge_id,
            )

        if component.is_loop and len(ordered_edges) > 1:
            first_edge_id = ordered_edges[0]
            last_edge_id = ordered_edges[-1]

            shared_faces = sorted(
                set(self.edge_infos[first_edge_id].faces).intersection(
                    self.edge_infos[last_edge_id].faces
                )
            )

            for shared_face in shared_faces:
                first_slot = self._edge_face_slot(first_edge_id, shared_face)
                last_slot = self._edge_face_slot(last_edge_id, shared_face)

                if first_slot is not None and last_slot is not None and first_slot != last_slot:
                    self.warnings.append(
                        f"Loop side propagation mismatch: face {shared_face} is slot {first_slot} "
                        f"on first edge {first_edge_id}, but slot {last_slot} on last edge {last_edge_id}."
                    )

    def _validate_constructed_faces(self) -> None:
        """元の開口を保った接続か検証してから、メッシュの生成へ進める。"""
        data = MeshValidationInput(self.face_counts, self.face_connects, self.new_face_source, self.untouched_sources, self.original_point_count, self.allowed_open_boundary_edges)
        validate_faces(data, self.source_cache)

    def _analyze(self) -> None:
        """選択エッジを処理可能なエッジ島へ分類し、生成で使う参照テーブルを準備する。"""
        key = (tuple(sorted(self.selected_edges)), self.settings.flip_sides)
        attributes = ("edge_infos", "components", "active_edges", "edge_to_component",
                      "selected_edge_lookup", "edge_face_sides", "affected_face_ids")
        if not self.settings.show_island_classification and key in self.source_cache.analysis:
            cached, warnings = self.source_cache.analysis[key]
            for name, value in zip(attributes, cached):
                setattr(self, name, value.copy())
            self.warnings.extend(warnings)
            return
        warning_start = len(self.warnings)
        self.edge_infos, self.components, warnings = analyze_selected_edges(
            self.mesh_obj,
            self.selected_edges,
        )
        self.warnings.extend(warnings)

        if self.settings.show_island_classification:
            self.warnings.append(f"Selected edge IDs: {sorted(self.selected_edges)}")

        for component in self.components:
            if self.settings.show_island_classification:
                self.warnings.append(
                    f"Island {component.component_id}: type={component.island_type}, "
                    f"edges={component.edge_ids}, ordered_edges={component.ordered_edge_ids}, "
                    f"ordered_vertices={component.ordered_vertices}"
                )
            self.active_edges.update(component.edge_ids)
            for edge_id in component.edge_ids:
                self.edge_to_component[edge_id] = component.component_id

        self.selected_edge_lookup = {}
        for edge_id in self.active_edges:
            edge_info = self.edge_infos[edge_id]
            vertex_pair = tuple(sorted((edge_info.v0, edge_info.v1)))
            self.selected_edge_lookup[vertex_pair] = edge_id

        self.edge_face_sides = {}

        for component in self.components:
            self._assign_component_face_sides(component)

        self._align_parallel_component_sides()

        if self.settings.flip_sides:
            flipped_sides: dict[int, tuple[int, int]] = {}
            for edge_id, (face_a, face_b) in self.edge_face_sides.items():
                flipped_sides[edge_id] = (face_b, face_a)
            self.edge_face_sides = flipped_sides

        for edge_id in self.active_edges:
            self.affected_face_ids.update(self.edge_infos[edge_id].faces)

        if self.settings.show_island_classification:
            for component in self.components:
                side_report = []
                for edge_id in component.ordered_edge_ids:
                    side_report.append(f"{edge_id}:{self.edge_face_sides.get(edge_id)}")
                self.warnings.append(f"Island {component.component_id} face sides: {', '.join(side_report)}")
        if not self.settings.show_island_classification:
            cached_attributes = []
            for name in attributes:
                cached_attributes.append(getattr(self, name).copy())
            self.source_cache.analysis[key] = (cached_attributes,
                                                self.warnings[warning_start:])

    def _offset_records(self) -> list[OffsetRecord]:
        """単位幅あたりの移動量を求め、入力上限と実際の形状で共用する。"""
        cache_key = (tuple(sorted(self.active_edges)), self.settings.flip_sides,
                     self.settings.uniform_width, tuple(self.world_matrix), om.MDistance.uiUnit())
        if cache_key in self.source_cache.offsets:
            return self.source_cache.offsets[cache_key]
        records = []
        unit = om.MDistance(1.0, om.MDistance.uiUnit()).asCentimeters()
        for edge_id in sorted(self.active_edges):
            info = self.edge_infos[edge_id]
            axis = om.MVector((self.points[info.v1] - self.points[info.v0]) * self.world_matrix)
            if axis.length() < GEOMETRY_EPS:
                raise RuntimeError(f"Selected edge {edge_id} has zero length.")
            axis.normalize()
            for slot, face_id in enumerate(self.edge_face_sides[edge_id]):
                face_verts = self._face_vertices(face_id)
                for vertex_id in (info.v0, info.v1):
                    neighbor = face_neighbor_away_from_edge(face_verts, info.v0, info.v1, vertex_id)
                    delta = self.points[neighbor] - self.points[vertex_id]
                    factor = 1.0
                    if self.settings.uniform_width:
                        world_delta = delta * self.world_matrix
                        distance = (world_delta - axis * (world_delta * axis)).length()
                        if distance < GEOMETRY_EPS:
                            raise RuntimeError(f"Face {face_id} is too narrow beside edge {edge_id}.")
                        factor = unit / distance
                    records.append((OffsetKey(edge_id, face_id, vertex_id), delta, slot, factor, neighbor))
        self.source_cache.offsets[cache_key] = records
        return records

    @staticmethod
    def _constraints_from_records(records: list[OffsetRecord]) -> list[tuple[float, float]]:
        """隣接する端点の移動量をまとめ、両幅の衝突を同じ制約式で判定する。

        Args:
            records: 選択端点の単位幅あたりの移動量。

        Returns:
            両側の幅に掛ける係数の組。係数と幅の積の和で重なりを判定する。
        """
        boundaries = {}
        for key, _delta, slot, factor, neighbor in records:
            boundary = (key.face_id, min(key.vertex_id, neighbor), max(key.vertex_id, neighbor))
            coefficients = boundaries.setdefault(boundary, {}).setdefault(key.vertex_id, [0.0, 0.0])
            coefficients[slot] = max(coefficients[slot], factor)
        constraints = []
        for ends in boundaries.values():
            constraints.append((sum(v[0] for v in ends.values()), sum(v[1] for v in ends.values())))
        return constraints

    def width_constraints(self) -> list[tuple[float, float]]:
        """生成と入力欄で共用する制約を、選択エッジの隣接面から求める。

        Returns:
            両側の幅に掛ける係数の組。係数と幅の積の和で重なりを判定する。
        """
        if not self.active_edges:
            self._analyze()
        if not self.active_edges:
            raise RuntimeError("No safely processable selected edges were found.")
        return self._constraints_from_records(self._offset_records())

    def relative_spans_cm(self) -> tuple[list[float], list[float]]:
        """初期幅とドラッグ感度に使う、割合1.0相当の両側の実寸法を返す。"""
        if not self.active_edges:
            self._analyze()
        distances: tuple[list[float], list[float]] = ([], [])
        unit_cm = om.MDistance(1.0, om.MDistance.uiUnit()).asCentimeters()
        for _key, _delta, side, factor, _neighbor in self._offset_records():
            distances[side].append(unit_cm / factor)
        return distances

    def _create_offsets(self) -> None:
        """入力欄で確定した幅を、そのまま形状へ反映する。"""
        from .width_limits import OVERLAP_LIMIT, validate_widths
        a, b = self.settings.face_a_offset, self.settings.face_b_offset
        validate_widths(a, b)
        records = self._offset_records()
        if any(ca * a + cb * b > OVERLAP_LIMIT + 1.e-9
               for ca, cb in self._constraints_from_records(records)):
            raise RuntimeError("Bevel widths exceed the editable range. Reduce the width before building.")
        for key, delta, slot, factor, _neighbor in records:
            self.offset_points[key] = self.points[key.vertex_id] + delta * ((a if slot == 0 else b) * factor)

    def _align_parallel_component_sides(self) -> None:
        """離れた平行辺でも共有する面のA/Bが反転しないようにそろえる。"""
        by_face: dict[int, list[int]] = {}
        for edge_id in sorted(self.active_edges):
            for face in self.edge_infos[edge_id].faces:
                by_face.setdefault(face, []).append(edge_id)
        links: dict[int, list[tuple[int, bool]]] = {}
        for face, edges in by_face.items():
            for i, a in enumerate(edges):
                info_a = self.edge_infos[a]
                direction_a = safe_normal(self.points[info_a.v1] - self.points[info_a.v0])
                for b in edges[i + 1:]:
                    ca, cb = self.edge_to_component[a], self.edge_to_component[b]
                    if ca == cb:
                        continue
                    info_b = self.edge_infos[b]
                    direction_b = safe_normal(self.points[info_b.v1] - self.points[info_b.v0])
                    if abs(direction_a * direction_b) < 0.999:
                        continue
                    flip = self._edge_face_slot(a, face) != self._edge_face_slot(b, face)
                    links.setdefault(ca, []).append((cb, flip))
                    links.setdefault(cb, []).append((ca, flip))
        flips: dict[int, bool] = {}
        for component in self.components:
            seed = component.component_id
            if seed in flips:
                continue
            flips[seed] = False
            pending = [seed]
            while pending:
                current = pending.pop()
                for neighbor, parity in links.get(current, []):
                    if neighbor not in flips:
                        flips[neighbor] = flips[current] ^ parity
                        pending.append(neighbor)
        for edge_id, sides in list(self.edge_face_sides.items()):
            if flips.get(self.edge_to_component[edge_id], False):
                self.edge_face_sides[edge_id] = sides[::-1]


    @staticmethod
    def _point_distance_sq(point_a: om.MPoint, point_b: om.MPoint) -> float:
        """2 点間の距離の二乗を計算する。

        Args:
            point_a: 1 つ目の点。
            point_b: 2 つ目の点。

        Returns:
            float: 距離の二乗。
        """
        delta = om.MVector(point_a) - om.MVector(point_b)
        return delta * delta


    def _edge_face_boundary_level(self, edge_id: int, face_id: int) -> int:
        """エッジ上の指定フェース側で、プロファイル境界の指定レベルの頂点 ID を返す。

        Args:
            edge_id: 対象エッジ ID。
            face_id: 対象フェース ID。

        Returns:
            int | None: 対応する頂点 ID。範囲外なら None。
        """
        face_a, face_b = self.edge_face_sides[edge_id]
        if face_id == face_a:
            return 0
        if face_id == face_b:
            return -1
        raise RuntimeError(f"Face {face_id} is not adjacent to edge {edge_id}.")


