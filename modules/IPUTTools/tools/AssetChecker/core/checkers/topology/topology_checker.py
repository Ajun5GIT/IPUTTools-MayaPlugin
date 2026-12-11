from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds
import maya.api.OpenMaya as om

from ...checker_base import CheckDetail, CheckerBase


class TopologyComponentChecker(CheckerBase):
    """トポロジーコンポーネントを検出するチェッカー基底クラス。"""

    def find_targets(self) -> list[str]:
        """問題のあるコンポーネントを取得します。

        Returns:
            list[str]: 問題のあるコンポーネント一覧。
        """
        return self._find_components()

    def _find_components(self) -> list[str]:
        """問題のあるコンポーネントを取得する。

        Returns:
            list[str]: 問題のあるコンポーネントのフルパス一覧。
        """
        raise NotImplementedError

    def _mesh_shapes(self) -> list[str]:
        """中間オブジェクトを除いたメッシュShapeを取得する。

        Returns:
            list[str]: メッシュShapeのフルパス一覧。
        """
        meshes = cmds.ls(type="mesh", ni=True, long=True) or []
        return sorted(meshes)

    def _parent_transform(self, shape: str) -> str:
        """Shapeの親Transformを取得する。

        Args:
            shape: 親Transformを取得するShapeフルパス。

        Returns:
            str: 親Transformのフルパス。取得できない場合はShape自身。
        """
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            return parents[0]
        return shape

    def _numbers_after_colon(self, line: str) -> list[int]:
        """MayaのpolyInfo行からコロン以降の整数を取得する。

        Args:
            line: MayaのpolyInfo出力行。

        Returns:
            list[int]: 抽出した整数一覧。
        """
        if ":" in line:
            text = line.split(":", 1)[1]
        else:
            text = line
        result: list[int] = []
        for token in text.strip().split():
            if not token.lstrip("-").isdigit():
                continue
            result.append(int(token))
        return result

    def _edge_vertex_indices(self, mesh: str, edge_index: int) -> tuple[int, int] | None:
        """エッジの両端頂点indexを取得する。

        Args:
            mesh: 対象メッシュShapeのフルパス。
            edge_index: 対象エッジindex。

        Returns:
            tuple[int, int] | None: 両端頂点index。取得できない場合はNone。
        """
        info = cmds.polyInfo(f"{mesh}.e[{edge_index}]", edgeToVertex=True) or []
        if not info:
            return None
        values = self._numbers_after_colon(info[0])
        if len(values) < 2:
            return None
        return values[-2], values[-1]

    def _vertex_edge_ids(self, mesh: str, vertex_index: int) -> list[int]:
        """頂点に接続しているエッジindexを取得する。

        Args:
            mesh: 対象メッシュShapeのフルパス。
            vertex_index: 対象頂点index。

        Returns:
            list[int]: 接続エッジindex一覧。
        """
        info = cmds.polyInfo(f"{mesh}.vtx[{vertex_index}]", vertexToEdge=True) or []
        if not info:
            return []
        return self._numbers_after_colon(info[0])

    def _vertex_position(self, mesh: str, vertex_index: int, cache: dict[int, list[float]]) -> list[float]:
        """頂点座標を取得する。

        Args:
            mesh: 対象メッシュShapeのフルパス。
            vertex_index: 対象頂点index。
            cache: 頂点座標キャッシュ。

        Returns:
            list[float]: ワールド座標。
        """
        if vertex_index not in cache:
            cache[vertex_index] = cmds.pointPosition(f"{mesh}.vtx[{vertex_index}]", world=True)
        return cache[vertex_index]

    def _edge_endpoints(self, mesh: str) -> dict[int, tuple[int, int]]:
        """メッシュ内エッジの両端頂点indexを取得する。

        Args:
            mesh: 対象メッシュShapeのフルパス。

        Returns:
            dict[int, tuple[int, int]]: エッジindexと両端頂点indexの対応表。
        """
        result: dict[int, tuple[int, int]] = {}
        edge_count = cmds.polyEvaluate(mesh, edge=True) or 0
        for edge_index in range(edge_count):
            endpoints = self._edge_vertex_indices(mesh, edge_index)
            if endpoints is None:
                continue
            result[edge_index] = endpoints
        return result

    def _is_point_on_open_segment(self, point: list[float], start: list[float], end: list[float], epsilon: float = 1e-6) -> bool:
        """点が線分の端点以外に乗っているか判定する。

        Args:
            point: 判定する点の座標。
            start: 線分開始点の座標。
            end: 線分終了点の座標。
            epsilon: 許容距離。

        Returns:
            bool: 点が線分上にある場合はTrue。
        """
        ab_x = end[0] - start[0]
        ab_y = end[1] - start[1]
        ab_z = end[2] - start[2]
        ap_x = point[0] - start[0]
        ap_y = point[1] - start[1]
        ap_z = point[2] - start[2]
        ab_length = ab_x * ab_x + ab_y * ab_y + ab_z * ab_z
        if ab_length <= 1e-16:
            return False
        t = (ap_x * ab_x + ap_y * ab_y + ap_z * ab_z) / ab_length
        if t <= 1e-8 or t >= 1 - 1e-8:
            return False
        cross_x = ab_y * ap_z - ab_z * ap_y
        cross_y = ab_z * ap_x - ab_x * ap_z
        cross_z = ab_x * ap_y - ab_y * ap_x
        distance = (cross_x * cross_x + cross_y * cross_y + cross_z * cross_z) ** 0.5 / (ab_length ** 0.5)
        return distance < epsilon

    def _face_vertex_indices(self, mesh: str, face_index: int) -> list[int]:
        """フェースを構成する頂点indexを取得する。

        Args:
            mesh: 対象メッシュShapeのフルパス。
            face_index: 対象フェースindex。

        Returns:
            list[int]: フェース頂点index一覧。
        """
        info = cmds.polyInfo(f"{mesh}.f[{face_index}]", faceToVertex=True) or []
        if not info:
            return []
        return self._numbers_after_colon(info[0])

    def _face_points(self, mesh: str, face_index: int) -> list[list[float]]:
        """フェースを構成する頂点座標を取得する。

        Args:
            mesh: 対象メッシュShapeのフルパス。
            face_index: 対象フェースindex。

        Returns:
            list[list[float]]: フェース頂点のワールド座標一覧。
        """
        result: list[list[float]] = []
        vertex_indices = self._face_vertex_indices(mesh, face_index)
        for vertex_index in vertex_indices:
            result.append(cmds.pointPosition(f"{mesh}.vtx[{vertex_index}]", world=True))
        return result

    def _polygon_normal(self, points: list[list[float]]) -> list[float]:
        """頂点列からポリゴン法線を計算する。

        Args:
            points: ポリゴン頂点座標一覧。

        Returns:
            list[float]: 正規化済み法線ベクトル。
        """
        normal = [0.0, 0.0, 0.0]
        count = len(points)
        for index in range(count):
            current = points[index]
            next_point = points[(index + 1) % count]
            normal[0] += (current[1] - next_point[1]) * (current[2] + next_point[2])
            normal[1] += (current[2] - next_point[2]) * (current[0] + next_point[0])
            normal[2] += (current[0] - next_point[0]) * (current[1] + next_point[1])
        length = (normal[0] * normal[0] + normal[1] * normal[1] + normal[2] * normal[2]) ** 0.5
        if length <= 1e-12:
            return [0.0, 0.0, 0.0]
        return [normal[0] / length, normal[1] / length, normal[2] / length]

    def _dot(self, first: list[float], second: list[float]) -> float:
        """2つのベクトルの内積を計算する。

        Args:
            first: 1つ目のベクトル。
            second: 2つ目のベクトル。

        Returns:
            float: 内積。
        """
        return first[0] * second[0] + first[1] * second[1] + first[2] * second[2]

    def _cross(self, first: list[float], second: list[float]) -> list[float]:
        """2つのベクトルの外積を計算する。

        Args:
            first: 1つ目のベクトル。
            second: 2つ目のベクトル。

        Returns:
            list[float]: 外積ベクトル。
        """
        return [
            first[1] * second[2] - first[2] * second[1],
            first[2] * second[0] - first[0] * second[2],
            first[0] * second[1] - first[1] * second[0],
        ]

    def _subtract(self, first: list[float], second: list[float]) -> list[float]:
        """2点間のベクトルを計算する。

        Args:
            first: 終点座標。
            second: 始点座標。

        Returns:
            list[float]: firstからsecondを引いたベクトル。
        """
        return [first[0] - second[0], first[1] - second[1], first[2] - second[2]]

    def _delete_component(self, component: str) -> None:
        """コンポーネントを削除する。

        Args:
            component: 削除するコンポーネント。
        """
        cmds.delete(component)


class NgonChecker(TopologyComponentChecker):
    """Nゴンを検出するチェッカー。"""

    name: ClassVar[str] = 'Nゴン'
    tooltip: ClassVar[str] = '5角形以上のポリゴンがないか確認します。'
    issue_message: ClassVar[str] = 'Nゴンが含まれる状態になっています。4角形以下への整理が必要です。'

    def _find_components(self) -> list[str]:
        """5頂点以上のフェースを取得する。

        Returns:
            list[str]: Nゴンフェースのフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            face_count = cmds.polyEvaluate(mesh, face=True) or 0
            for face_index in range(face_count):
                info = cmds.polyInfo(f"{mesh}.f[{face_index}]", faceToVertex=True) or []
                if not info:
                    continue
                vertex_ids = self._numbers_after_colon(info[0])
                if len(vertex_ids) <= 4:
                    continue
                result.append(f"{mesh}.f[{face_index}]")
        return sorted(result)


class LaminaFaceChecker(TopologyComponentChecker):
    """ラミナフェースを検出するチェッカー。"""

    name: ClassVar[str] = 'ラミナフェース'
    tooltip: ClassVar[str] = 'ラミナフェースがないか確認します。'
    issue_message: ClassVar[str] = 'ラミナフェースが含まれる状態になっています。重なった面の修正が必要です。'

    def _find_components(self) -> list[str]:
        """ラミナフェースを取得する。

        Returns:
            list[str]: ラミナフェースのフルパス一覧。
        """
        result: set[str] = set()
        for mesh in self._mesh_shapes():
            lines = cmds.polyInfo(mesh, laminaFaces=True) or []
            for line in lines:
                component = line.strip().split()[-1]
                if ".f[" not in component:
                    continue
                result.add(component)
        return sorted(result)

    def fix(self, detail: CheckDetail) -> None:
        """ラミナフェースを削除する。

        Args:
            detail: 修正対象の詳細情報。
        """
        self._delete_component(detail.asset)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} のラミナフェースを削除します。"


class ConcaveFaceChecker(TopologyComponentChecker):
    """凹フェースを検出するチェッカー。"""

    name: ClassVar[str] = '凹フェース'
    tooltip: ClassVar[str] = '凹形状のフェースがないか確認します。'
    issue_message: ClassVar[str] = '凹フェースになっている状態です。面の分割またはトポロジー整理が必要です。'

    def _find_components(self) -> list[str]:
        """凹フェースを取得する。

        Returns:
            list[str]: 凹フェースのフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            face_count = cmds.polyEvaluate(mesh, face=True) or 0
            for face_index in range(face_count):
                points = self._face_points(mesh, face_index)
                if self._is_concave(points):
                    result.append(f"{mesh}.f[{face_index}]")
        return sorted(result)

    def _is_concave(self, points: list[list[float]]) -> bool:
        """頂点列が凹形状か判定する。

        Args:
            points: フェース頂点座標一覧。

        Returns:
            bool: 凹形状の場合はTrue。
        """
        if len(points) < 4:
            return False
        normal = self._polygon_normal(points)
        if self._dot(normal, normal) <= 1e-12:
            return False
        sign = 0
        count = len(points)
        for index in range(count):
            previous_point = points[index - 1]
            current_point = points[index]
            next_point = points[(index + 1) % count]
            first_edge = self._subtract(current_point, previous_point)
            second_edge = self._subtract(next_point, current_point)
            cross = self._cross(first_edge, second_edge)
            value = self._dot(cross, normal)
            if abs(value) <= 1e-10:
                continue
            current_sign = 1 if value > 0.0 else -1
            if sign == 0:
                sign = current_sign
                continue
            if sign != current_sign:
                return True
        return False


class NonPlanarFaceChecker(TopologyComponentChecker):
    """非平面フェースを検出するチェッカー。"""

    name: ClassVar[str] = '非平面フェース'
    tooltip: ClassVar[str] = '1つの平面上にないフェースがないか確認します。'
    issue_message: ClassVar[str] = '非平面フェースになっている状態です。面の分割または頂点位置の整理が必要です。'
    tolerance: ClassVar[float] = 1e-05

    def _find_components(self) -> list[str]:
        """非平面フェースを取得する。

        Returns:
            list[str]: 非平面フェースのフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            face_count = cmds.polyEvaluate(mesh, face=True) or 0
            for face_index in range(face_count):
                points = self._face_points(mesh, face_index)
                if self._is_non_planar(points):
                    result.append(f"{mesh}.f[{face_index}]")
        return sorted(result)

    def _is_non_planar(self, points: list[list[float]]) -> bool:
        """頂点列が非平面か判定する。

        Args:
            points: フェース頂点座標一覧。

        Returns:
            bool: 非平面の場合はTrue。
        """
        if len(points) < 4:
            return False
        normal = self._polygon_normal(points)
        if self._dot(normal, normal) <= 1e-12:
            return False
        origin = points[0]
        for point in points[1:]:
            vector = self._subtract(point, origin)
            distance = abs(self._dot(vector, normal))
            if distance > self.tolerance:
                return True
        return False


class NonManifoldGeometryChecker(TopologyComponentChecker):
    """非多様体ジオメトリを検出するチェッカー。"""

    name: ClassVar[str] = '非多様体ジオメトリ'
    tooltip: ClassVar[str] = 'Non-manifoldなジオメトリがないか確認します。'
    issue_message: ClassVar[str] = '非多様体ジオメトリが含まれる状態になっています。メッシュ構造の修正が必要です。'

    def _find_components(self) -> list[str]:
        """非多様体頂点周辺の代表フェースを取得する。

        Returns:
            list[str]: 非多様体箇所の代表フェース一覧。
        """
        result: set[str] = set()
        for mesh in self._mesh_shapes():
            lines = cmds.polyInfo(mesh, nonManifoldVertices=True) or []
            for line in lines:
                vertex = line.strip().split()[-1]
                if ".vtx[" not in vertex:
                    continue
                faces = cmds.polyListComponentConversion(vertex, toFace=True) or []
                if not faces:
                    continue
                result.add(faces[0])
        return sorted(result)


class NonManifoldEdgeChecker(TopologyComponentChecker):
    """非多様体エッジを検出するチェッカー。"""

    name: ClassVar[str] = '非多様体エッジ'
    tooltip: ClassVar[str] = 'Non-manifoldなエッジがないか確認します。'
    issue_message: ClassVar[str] = '非多様体エッジが含まれる状態になっています。エッジ接続の修正が必要です。'

    def _find_components(self) -> list[str]:
        """非多様体エッジを取得する。

        Returns:
            list[str]: 非多様体エッジのフルパス一覧。
        """
        result: set[str] = set()
        for mesh in self._mesh_shapes():
            lines = cmds.polyInfo(mesh, nonManifoldEdges=True) or []
            for line in lines:
                edge = line.strip().split()[-1]
                if ".e[" not in edge:
                    continue
                result.add(edge)
        return sorted(result)


class OpenEdgeChecker(TopologyComponentChecker):
    """オープンエッジを検出するチェッカー。"""

    name: ClassVar[str] = 'オープンエッジ'
    tooltip: ClassVar[str] = '境界エッジがないか確認します。'
    issue_message: ClassVar[str] = 'オープンエッジが含まれる状態になっています。穴や境界の確認が必要です。'

    def _find_components(self) -> list[str]:
        """接続フェースが2未満のエッジを取得する。

        Returns:
            list[str]: オープンエッジのフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            edge_count = cmds.polyEvaluate(mesh, edge=True) or 0
            for edge_index in range(edge_count):
                info = cmds.polyInfo(f"{mesh}.e[{edge_index}]", edgeToFace=True) or []
                if not info:
                    result.append(f"{mesh}.e[{edge_index}]")
                    continue
                face_ids = self._numbers_after_colon(info[0])
                if len(face_ids) < 2:
                    result.append(f"{mesh}.e[{edge_index}]")
        return sorted(result)


class ZeroLengthEdgeChecker(TopologyComponentChecker):
    """長さゼロのエッジを検出するチェッカー。"""

    name: ClassVar[str] = '長さゼロのエッジ'
    tooltip: ClassVar[str] = '長さがほぼ0のエッジがないか確認します。'
    issue_message: ClassVar[str] = '長さゼロのエッジが含まれる状態になっています。不要なエッジの修正が必要です。'
    tolerance: ClassVar[float] = 1e-08

    def _find_components(self) -> list[str]:
        """長さが許容値以下のエッジを取得する。

        Returns:
            list[str]: 長さゼロのエッジのフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            edge_count = cmds.polyEvaluate(mesh, edge=True) or 0
            for edge_index in range(edge_count):
                endpoints = self._edge_vertex_indices(mesh, edge_index)
                if endpoints is None:
                    continue
                start = cmds.pointPosition(f"{mesh}.vtx[{endpoints[0]}]", world=True)
                end = cmds.pointPosition(f"{mesh}.vtx[{endpoints[1]}]", world=True)
                dx = start[0] - end[0]
                dy = start[1] - end[1]
                dz = start[2] - end[2]
                if dx * dx + dy * dy + dz * dz > self.tolerance * self.tolerance:
                    continue
                result.append(f"{mesh}.e[{edge_index}]")
        return sorted(result)


class ZeroAreaFaceChecker(TopologyComponentChecker):
    """面積ゼロのフェースを検出するチェッカー。"""

    name: ClassVar[str] = '面積ゼロのフェース'
    tooltip: ClassVar[str] = '面積がほぼ0のフェースがないか確認します。'
    issue_message: ClassVar[str] = '面積ゼロのフェースが含まれる状態になっています。不要な面の修正が必要です。'
    tolerance: ClassVar[float] = 1e-08

    def _find_components(self) -> list[str]:
        """面積が許容値以下のフェースを取得する。

        Returns:
            list[str]: 面積ゼロのフェースのフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            selection = om.MSelectionList()
            selection.add(mesh)
            faces = om.MItMeshPolygon(selection.getDagPath(0))
            while not faces.isDone():
                if faces.getArea(om.MSpace.kWorld) <= self.tolerance:
                    result.append(f"{mesh}.f[{faces.index()}]")
                faces.next()
        return sorted(result)

    def fix(self, detail: CheckDetail) -> None:
        """面積ゼロのフェースを削除する。

        Args:
            detail: 修正対象の詳細情報。
        """
        self._delete_component(detail.asset)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} の面積ゼロフェースを削除します。"


class PoleChecker(TopologyComponentChecker):
    """接続数の多いポール頂点を検出するチェッカー。"""

    name: ClassVar[str] = 'ポール'
    tooltip: ClassVar[str] = '接続数が多すぎる頂点がないか確認します。'
    issue_message: ClassVar[str] = '接続数の多いポール頂点が含まれる状態になっています。トポロジーの確認が必要です。'
    threshold: ClassVar[int] = 5

    def _find_components(self) -> list[str]:
        """接続エッジ数が上限を超える頂点を取得する。

        Returns:
            list[str]: ポール頂点のフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            vertex_count = cmds.polyEvaluate(mesh, vertex=True) or 0
            for vertex_index in range(vertex_count):
                edge_ids = self._vertex_edge_ids(mesh, vertex_index)
                if len(edge_ids) <= self.threshold:
                    continue
                result.append(f"{mesh}.vtx[{vertex_index}]")
        return sorted(result)


class TVertexChecker(TopologyComponentChecker):
    """T頂点を検出するチェッカー。"""

    name: ClassVar[str] = 'T頂点'
    tooltip: ClassVar[str] = 'T-Vertexがないか確認します。'
    issue_message: ClassVar[str] = 'T頂点が含まれる状態になっています。頂点とエッジの接続整理が必要です。'

    def _find_components(self) -> list[str]:
        """エッジ上に乗った未接続頂点を取得する。

        Returns:
            list[str]: T頂点のフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            vertex_count = cmds.polyEvaluate(mesh, vertex=True) or 0
            endpoints = self._edge_endpoints(mesh)
            position_cache: dict[int, list[float]] = {}
            for vertex_index in range(vertex_count):
                if self._is_t_vertex(mesh, vertex_index, endpoints, position_cache):
                    result.append(f"{mesh}.vtx[{vertex_index}]")
        return sorted(result)

    def _is_t_vertex(self, mesh: str, vertex_index: int, endpoints: dict[int, tuple[int, int]], position_cache: dict[int, list[float]]) -> bool:
        """頂点がT頂点か判定する。

        Args:
            mesh: 対象メッシュShapeのフルパス。
            vertex_index: 判定する頂点index。
            endpoints: エッジindexと両端頂点indexの対応表。
            position_cache: 頂点座標キャッシュ。

        Returns:
            bool: T頂点の場合はTrue。
        """
        point = self._vertex_position(mesh, vertex_index, position_cache)
        for start_index, end_index in endpoints.values():
            if vertex_index in (start_index, end_index):
                continue
            start = self._vertex_position(mesh, start_index, position_cache)
            end = self._vertex_position(mesh, end_index, position_cache)
            if self._is_point_on_open_segment(point, start, end):
                return True
        return False


class IsolatedVertexChecker(TopologyComponentChecker):
    """孤立頂点を検出するチェッカー。"""

    name: ClassVar[str] = '孤立頂点'
    tooltip: ClassVar[str] = '孤立頂点がないか確認します。'
    issue_message: ClassVar[str] = '孤立頂点が含まれる状態になっています。不要な頂点の削除が必要です。'

    def _find_components(self) -> list[str]:
        """接続エッジ数が0の頂点を取得する。

        Returns:
            list[str]: 孤立頂点のフルパス一覧。
        """
        result: list[str] = []
        for mesh in self._mesh_shapes():
            vertex_count = cmds.polyEvaluate(mesh, vertex=True) or 0
            for vertex_index in range(vertex_count):
                edge_ids = self._vertex_edge_ids(mesh, vertex_index)
                if edge_ids:
                    continue
                result.append(f"{mesh}.vtx[{vertex_index}]")
        return sorted(result)

    def fix(self, detail: CheckDetail) -> None:
        """孤立頂点を削除する。

        Args:
            detail: 修正対象の詳細情報。
        """
        self._delete_component(detail.asset)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} の孤立頂点を削除します。"
