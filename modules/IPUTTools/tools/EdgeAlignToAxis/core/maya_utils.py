"""EdgeAlignToAxis の Maya selection/mesh 操作を扱う。"""

from __future__ import annotations

from maya import cmds
import maya.api.OpenMaya as om2

from .edge_info import EdgeInfo
from .math_utils import MathUtils


class MayaUtils:
    """Maya API と cmds を使うエッジ取得・整列処理をまとめる。"""

    @classmethod
    def get_mesh_dag_path(cls, dag_path: om2.MDagPath) -> om2.MDagPath | None:
        """
        transform または shape から mesh shape の DAG パスを取得する。

        Args:
            dag_path: 判定対象の DAG パス。

        Returns:
            om2.MDagPath | None: mesh shape の DAG パス。見つからない場合は None。
        """
        if dag_path.node().hasFn(om2.MFn.kMesh):
            return om2.MDagPath(dag_path)

        if dag_path.node().hasFn(om2.MFn.kTransform):
            for index in range(dag_path.childCount()):
                child = dag_path.child(index)
                if child.hasFn(om2.MFn.kMesh):
                    return om2.MDagPath.getAPathTo(child)
        return None

    @classmethod
    def get_transform_name(cls, mesh_dag_path: om2.MDagPath) -> str:
        """
        mesh shape の DAG パスから親 transform 名を取得する。

        Args:
            mesh_dag_path: mesh shape の DAG パス。

        Returns:
            str: 親 transform のフルパス。
        """
        transform_dag = om2.MDagPath(mesh_dag_path)
        if transform_dag.node().hasFn(om2.MFn.kMesh):
            transform_dag.pop()
        return transform_dag.fullPathName()

    @classmethod
    def parse_edge_component(cls, edge_component: str) -> tuple[str | None, om2.MDagPath | None, int | None]:
        """
        Maya の edge component 文字列から transform、mesh、edge ID を抽出する。

        Args:
            edge_component: Maya の edge component 文字列。

        Returns:
            tuple[str | None, om2.MDagPath | None, int | None]: transform 名、mesh DAG、edge ID。対象外の場合は各値が None。
        """
        try:
            selection = om2.MSelectionList()
            selection.add(edge_component)
            dag_path, component = selection.getComponent(0)
        except RuntimeError as exc:
            raise RuntimeError(f"Edge component を解析できません: {edge_component}") from exc

        if component.isNull() or not component.hasFn(om2.MFn.kMeshEdgeComponent):
            return None, None, None

        try:
            elements = om2.MFnSingleIndexedComponent(component).getElements()
        except RuntimeError as exc:
            raise RuntimeError(f"Edge component の index を取得できません: {edge_component}") from exc

        if not elements:
            return None, None, None

        mesh_dag_path = cls.get_mesh_dag_path(dag_path)
        if mesh_dag_path is None:
            return None, None, None

        edge_index = int(elements[0])
        transform_name = cls.get_transform_name(mesh_dag_path)
        return transform_name, mesh_dag_path, edge_index

    @classmethod
    def get_selected_edges(cls, limit: int = 2) -> list[str]:
        """
        現在の選択から edge component を順序付きで取得する。

        Args:
            limit: 返す最大エッジ数。

        Returns:
            list[str]: 選択された edge component。
        """
        ordered_edges = cls._selected_edges_from_ordered_selection(limit)
        if len(ordered_edges) >= limit:
            return ordered_edges[:limit]

        ordered_edges = cls._selected_edges_from_active_list(limit)
        if len(ordered_edges) >= limit:
            return ordered_edges[:limit]

        selection = cmds.ls(selection=True, flatten=True) or []
        edges: list[str] = []
        for item in ordered_edges:
            edges.append(item)
        for item in selection:
            if ".e[" in item and item not in edges:
                edges.append(item)

        if len(edges) < limit:
            converted = cmds.polyListComponentConversion(selection, toEdge=True) or []
            converted = cmds.ls(converted, flatten=True) or []
            for item in converted:
                if ".e[" in item and item not in edges:
                    edges.append(item)

        return edges[:limit]

    @classmethod
    def _selected_edges_from_ordered_selection(cls, limit: int) -> list[str]:
        """
        Maya の orderedSelection から edge component を取得し、選択順を維持する。

        Args:
            limit: 返す最大 edge 数。

        Returns:
            list[str]: 選択順に並んだ edge component 一覧。
        """
        if not cmds.selectPref(query=True, trackSelectionOrder=True):
            cmds.selectPref(trackSelectionOrder=True)

        selection = cmds.ls(orderedSelection=True, flatten=True) or []
        edges: list[str] = []
        for item in selection:
            if ".e[" in item and item not in edges:
                edges.append(item)
            if len(edges) >= limit:
                break
        return edges

    @classmethod
    def _selected_edges_from_active_list(cls, limit: int) -> list[str]:
        """
        Maya の ActiveSelectionList から edge component を取得し、API 側の選択順を利用する。

        Args:
            limit: 返す最大 edge 数。

        Returns:
            list[str]: ActiveSelectionList 順に近い edge component 一覧。
        """
        selection = om2.MGlobal.getActiveSelectionList()
        edges: list[str] = []
        for selection_index in range(selection.length()):
            if len(edges) >= limit:
                break
            try:
                dag_path, component = selection.getComponent(selection_index)
            except RuntimeError as exc:
                cmds.warning(f"Edge Align To Axis: 選択要素を取得できませんでした: {exc}")
                continue
            if component.isNull() or not component.hasFn(om2.MFn.kMeshEdgeComponent):
                continue
            mesh_path = cls.get_mesh_dag_path(dag_path)
            if mesh_path is None:
                continue
            transform_name = cls.get_transform_name(mesh_path)
            component_fn = om2.MFnSingleIndexedComponent(component)
            for edge_id in component_fn.getElements():
                component_name = f"{transform_name}.e[{int(edge_id)}]"
                if component_name not in edges:
                    edges.append(component_name)
                if len(edges) >= limit:
                    break
        return edges

    @classmethod
    def get_edge_info(cls, edge_component: str) -> EdgeInfo:
        """
        edge component から整列処理に必要な幾何情報を取得する。

        Args:
            edge_component: Maya の edge component 文字列。

        Returns:
            EdgeInfo: 取得したエッジ情報。
        """
        transform_name, mesh_dag_path, edge_index = cls.parse_edge_component(edge_component)
        if transform_name is None or mesh_dag_path is None or edge_index is None:
            raise RuntimeError("Valid mesh edge could not be found from the selection.")

        mesh_fn = om2.MFnMesh(mesh_dag_path)
        if edge_index < 0 or edge_index >= mesh_fn.numEdges:
            raise RuntimeError("Selected edge index is out of range.")

        vertex_a, vertex_b = mesh_fn.getEdgeVertices(edge_index)
        point_a = mesh_fn.getPoint(int(vertex_a), om2.MSpace.kWorld)
        point_b = mesh_fn.getPoint(int(vertex_b), om2.MSpace.kWorld)
        info = EdgeInfo(
            component=edge_component,
            transform_name=transform_name,
            mesh_dag_path=mesh_dag_path,
            edge_index=edge_index,
            point_a=point_a,
            point_b=point_b,
            vertex_a=int(vertex_a),
            vertex_b=int(vertex_b),
        )

        if info.length < MathUtils.EPSILON:
            raise RuntimeError("Selected edge is too short to align.")
        return info

    @classmethod
    def get_world_matrix(cls, transform_name: str) -> om2.MMatrix:
        """
        transform のワールド行列を取得し、API 計算で使える形式にする。

        Args:
            transform_name: 対象 transform 名。

        Returns:
            om2.MMatrix: ワールド行列。
        """
        values = cmds.xform(transform_name, query=True, worldSpace=True, matrix=True)
        matrix_values: list[float] = []
        for value in values:
            matrix_values.append(float(value))
        return om2.MMatrix(matrix_values)

    @classmethod
    def set_world_matrix(cls, transform_name: str, world_matrix: om2.MMatrix) -> None:
        """
        transform のワールド行列を設定し、計算済みの整列結果を Maya シーンへ反映する。

        Args:
            transform_name: 対象 transform 名。
            world_matrix: 設定するワールド行列。
        """
        cmds.xform(transform_name, worldSpace=True, matrix=MathUtils.matrix_to_list(world_matrix))

    @classmethod
    def find_shared_vertex(cls, edge_a: EdgeInfo, edge_b: EdgeInfo) -> int | None:
        """
        2 エッジの共有頂点を探し、隣接判定とピボット決定に使う。

        Args:
            edge_a: 1 本目のエッジ情報。
            edge_b: 2 本目のエッジ情報。

        Returns:
            int | None: 共有頂点 ID。共有していない場合は None。
        """
        vertices_a = {edge_a.vertex_a, edge_a.vertex_b}
        vertices_b = {edge_b.vertex_a, edge_b.vertex_b}
        shared = vertices_a & vertices_b
        if not shared:
            return None
        for vertex_index in shared:
            return vertex_index
        return None

    @classmethod
    def get_vertex_world_position(cls, mesh_dag_path: om2.MDagPath, vertex_index: int) -> om2.MPoint:
        """
        指定頂点のワールド座標を取得し、回転ピボットや移動量の計算に利用する。

        Args:
            mesh_dag_path: mesh shape の DAG パス。
            vertex_index: 対象頂点 ID。

        Returns:
            om2.MPoint: ワールド座標。
        """
        mesh_fn = om2.MFnMesh(mesh_dag_path)
        return mesh_fn.getPoint(vertex_index, om2.MSpace.kWorld)

    @classmethod
    def validate_two_edges(cls, primary_info: EdgeInfo, secondary_info: EdgeInfo) -> int:
        """
        2 本のエッジが同一メッシュ上で隣接しているか検証し、共有頂点を返す。

        Args:
            primary_info: 主エッジ情報。
            secondary_info: 副エッジ情報。

        Returns:
            int: 共有頂点 ID。
        """
        if primary_info.transform_name != secondary_info.transform_name:
            raise RuntimeError("Primary and Secondary must be on the same transform.")
        if primary_info.mesh_dag_path.fullPathName() != secondary_info.mesh_dag_path.fullPathName():
            raise RuntimeError("Primary and Secondary must be on the same mesh shape.")
        if primary_info.edge_index == secondary_info.edge_index:
            raise RuntimeError("Primary and Secondary are the same edge.")

        shared_vertex = cls.find_shared_vertex(primary_info, secondary_info)
        if shared_vertex is None:
            raise RuntimeError("Selected two edges are not adjacent. They must share one vertex.")
        return shared_vertex

    @classmethod
    def align_two_edges_to_world_axes(cls, primary_info: EdgeInfo, primary_axis: str, primary_negative: bool, secondary_info: EdgeInfo, secondary_axis: str, secondary_negative: bool, translation_mode: str) -> tuple[float, float]:
        """
        隣接する 2 本のエッジを指定したワールド軸へ整列し、最終誤差を返す。

        Args:
            primary_info: 主エッジ情報。
            primary_axis: 主エッジを合わせる軸名。
            primary_negative: 主エッジを負方向へ合わせる場合は True。
            secondary_info: 副エッジ情報。
            secondary_axis: 副エッジを合わせる軸名。
            secondary_negative: 副エッジを負方向へ合わせる場合は True。
            translation_mode: 回転のみ、または共有頂点を原点へ移動するモード。

        Returns:
            tuple[float, float]: 主エッジと平面法線の最終角度誤差。
        """
        shared_vertex = cls.validate_two_edges(primary_info, secondary_info)
        target_primary = MathUtils.get_axis_vector(primary_axis, primary_negative)
        target_secondary = MathUtils.get_axis_vector(secondary_axis, secondary_negative)
        target_primary_n = MathUtils.safe_normal(target_primary)
        target_secondary_n = MathUtils.safe_normal(target_secondary)

        if target_primary_n is None or target_secondary_n is None:
            raise RuntimeError("Invalid target axis.")
        if abs(float(target_primary_n * target_secondary_n)) > 1.0 - 1.0e-6:
            raise RuntimeError("Primary axis and Secondary axis must not be parallel.")

        pivot = cls.get_vertex_world_position(primary_info.mesh_dag_path, shared_vertex)
        source_primary_vec = primary_info.outward_vector_from_shared_vertex(shared_vertex)
        source_secondary_vec = secondary_info.outward_vector_from_shared_vertex(shared_vertex)
        source_basis = MathUtils.build_orthonormal_basis(source_primary_vec, source_secondary_vec)
        target_basis = MathUtils.build_orthonormal_basis(target_primary_n, target_secondary_n)
        rotation_matrix = MathUtils.calc_row_vector_rotation_from_basis(source_basis, target_basis)
        to_origin = MathUtils.create_translation_matrix(-pivot.x, -pivot.y, -pivot.z)
        back = MathUtils.create_translation_matrix(pivot.x, pivot.y, pivot.z)
        current_world = cls.get_world_matrix(primary_info.transform_name)
        cls.set_world_matrix(primary_info.transform_name, current_world * to_origin * rotation_matrix * back)

        if translation_mode == "rotate_and_move":
            updated_primary = cls.get_edge_info(primary_info.component)
            updated_shared = cls.get_vertex_world_position(updated_primary.mesh_dag_path, shared_vertex)
            move_to_origin = MathUtils.create_translation_matrix(-updated_shared.x, -updated_shared.y, -updated_shared.z)
            current_world = cls.get_world_matrix(primary_info.transform_name)
            cls.set_world_matrix(primary_info.transform_name, current_world * move_to_origin)

        final_primary = cls.get_edge_info(primary_info.component)
        final_secondary = cls.get_edge_info(secondary_info.component)
        final_primary_vec = final_primary.outward_vector_from_shared_vertex(shared_vertex)
        final_secondary_vec = final_secondary.outward_vector_from_shared_vertex(shared_vertex)
        primary_error = MathUtils.angle_degrees(final_primary_vec, target_primary_n)
        final_plane_normal = MathUtils.safe_normal(final_primary_vec ^ final_secondary_vec)
        target_plane_normal = MathUtils.safe_normal(target_primary_n ^ target_secondary_n)
        if final_plane_normal is None or target_plane_normal is None:
            raise RuntimeError("Could not evaluate final alignment plane.")
        plane_error = min(MathUtils.angle_degrees(final_plane_normal, target_plane_normal), MathUtils.angle_degrees(final_plane_normal, -target_plane_normal))
        return primary_error, plane_error
