from __future__ import annotations

from typing import ClassVar

import math

import maya.cmds as cmds

from ...checker_base import CheckerBase, CheckDetail, CheckIssue
from ...ui.validation_result import ValidationResult


class UvSetUnion:
    """UVシェル抽出で使うUnion-Find構造。"""

    parent: list[int]
    rank: list[int]

    def __init__(self, count: int) -> None:
        """UVを初期グループへ分け、接続関係からシェルを統合する準備を行う。

        Args:
            count: グループ分けするUVの総数。
        """
        self.parent = list(range(count))
        self.rank = [0] * count

    def find(self, value: int) -> int:
        """所属するグループ代表を取得します。

        Args:
            value: 検索対象のindex。

        Returns:
            int: グループ代表のindex。
        """
        current = value
        while self.parent[current] != current:
            self.parent[current] = self.parent[self.parent[current]]
            current = self.parent[current]
        return current

    def union(self, first: int, second: int) -> None:
        """2つの要素を同じグループに統合します。

        Args:
            first: 1つ目のindex。
            second: 2つ目のindex。
        """
        first_root = self.find(first)
        second_root = self.find(second)
        if first_root == second_root:
            return
        if self.rank[first_root] < self.rank[second_root]:
            self.parent[first_root] = second_root
            return
        if self.rank[first_root] > self.rank[second_root]:
            self.parent[second_root] = first_root
            return
        self.parent[second_root] = first_root
        self.rank[first_root] += 1


class UvSceneMixin:
    """UVチェックで使うシーン取得とUV計算を提供します。"""

    def _mesh_shapes(self) -> list[str]:
        """中間オブジェクトを除いたメッシュShapeを取得します。

        Returns:
            list[str]: メッシュShapeのフルパス一覧。
        """
        meshes = cmds.ls(type="mesh", ni=True, long=True) or []
        return sorted(meshes)

    def _parent_transform(self, shape: str) -> str:
        """Shapeの親Transformを取得します。

        Args:
            shape: 親Transformを取得するShapeのフルパス。

        Returns:
            str: 親Transformのフルパス。取得できない場合はShape自身。
        """
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            return parents[0]
        return shape

    def _uv_sets(self, shape: str) -> list[str]:
        """ShapeのUVセットを取得します。

        Args:
            shape: UVセットを取得するShapeのフルパス。

        Returns:
            list[str]: UVセット名一覧。
        """
        uv_sets = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
        return list(uv_sets)

    def _uv_count(self, shape: str) -> int:
        """ShapeのUV数を取得します。

        Args:
            shape: UV数を取得するShapeのフルパス。

        Returns:
            int: UV数。
        """
        return int(cmds.polyEvaluate(shape, uv=True) or 0)

    def _uv_coordinates(self, shape: str) -> list[tuple[float, float]]:
        """ShapeのUV座標を取得します。

        Args:
            shape: UV座標を取得するShapeのフルパス。

        Returns:
            list[tuple[float, float]]: UV index順のUV座標一覧。
        """
        uv_count = self._uv_count(shape)
        if uv_count <= 0:
            return []
        uv_range = f"{shape}.map[0:{uv_count - 1}]"
        u_values = cmds.polyEditUV(uv_range, query=True, u=True) or []
        v_values = cmds.polyEditUV(uv_range, query=True, v=True) or []
        result: list[tuple[float, float]] = []
        count = min(len(u_values), len(v_values))
        for index in range(count):
            result.append((float(u_values[index]), float(v_values[index])))
        return result

    def _face_uv_indices(self, shape: str) -> dict[int, list[int]]:
        """フェースごとのUV indexを取得します。

        Args:
            shape: UV indexを取得するShapeのフルパス。

        Returns:
            dict[int, list[int]]: フェースindexとUV index一覧の対応表。
        """
        result: dict[int, list[int]] = {}
        face_count = int(cmds.polyEvaluate(shape, face=True) or 0)
        for face_index in range(face_count):
            face = f"{shape}.f[{face_index}]"
            uv_components = cmds.polyListComponentConversion(face, toUV=True) or []
            expanded = cmds.filterExpand(uv_components, sm=35, expand=True) or []
            uv_indices: list[int] = []
            for uv_component in expanded:
                uv_index = self._component_index(uv_component)
                if uv_index is None:
                    continue
                uv_indices.append(uv_index)
            if uv_indices:
                result[face_index] = uv_indices
        return result

    def _component_index(self, component: str) -> int | None:
        """コンポーネント文字列からindexを取得します。

        Args:
            component: Mayaコンポーネント文字列。

        Returns:
            int | None: コンポーネントindex。取得できない場合はNone。
        """
        left = component.rfind("[")
        right = component.rfind("]")
        if left == -1 or right == -1 or right <= left + 1:
            return None
        text = component[left + 1:right]
        if not text.isdigit():
            return None
        return int(text)

    def _face_uv_points(self, uv_coordinates: list[tuple[float, float]], uv_indices: list[int]) -> list[tuple[float, float]]:
        """フェースのUV座標を取得します。

        Args:
            uv_coordinates: UV index順のUV座標一覧。
            uv_indices: フェースを構成するUV index一覧。

        Returns:
            list[tuple[float, float]]: フェースUV座標一覧。
        """
        result: list[tuple[float, float]] = []
        for uv_index in uv_indices:
            if uv_index < 0 or uv_index >= len(uv_coordinates):
                continue
            result.append(uv_coordinates[uv_index])
        return result

    def _signed_area(self, points: list[tuple[float, float]]) -> float:
        """2Dポリゴンの符号付き面積を計算します。

        Args:
            points: 2Dポリゴンの頂点座標一覧。

        Returns:
            float: 符号付き面積。
        """
        if len(points) < 3:
            return 0.0
        area = 0.0
        count = len(points)
        for index in range(count):
            current = points[index]
            next_point = points[(index + 1) % count]
            area += current[0] * next_point[1] - next_point[0] * current[1]
        return area * 0.5

    def _uv_shells(self, shape: str) -> list[set[int]]:
        """UV共有に基づいてフェースをシェルへ分けます。

        Args:
            shape: シェルを取得するShapeのフルパス。

        Returns:
            list[set[int]]: UVシェルごとのフェースindex集合。
        """
        face_count = int(cmds.polyEvaluate(shape, face=True) or 0)
        if face_count <= 0:
            return []
        union = UvSetUnion(face_count)
        uv_to_faces: dict[int, list[int]] = {}
        face_uv_map = self._face_uv_indices(shape)
        for face_index, uv_indices in face_uv_map.items():
            for uv_index in uv_indices:
                if uv_index not in uv_to_faces:
                    uv_to_faces[uv_index] = []
                uv_to_faces[uv_index].append(face_index)
        for faces in uv_to_faces.values():
            base = faces[0]
            for index in range(1, len(faces)):
                union.union(base, faces[index])
        groups: dict[int, set[int]] = {}
        for face_index in range(face_count):
            root = union.find(face_index)
            if root not in groups:
                groups[root] = set()
            groups[root].add(face_index)
        return list(groups.values())

    def _shell_aabb(self, face_uv_map: dict[int, list[int]], uv_coordinates: list[tuple[float, float]], faces: set[int]) -> tuple[float, float, float, float]:
        """UVシェルのAABBを取得します。

        Args:
            face_uv_map: フェースindexとUV index一覧の対応表。
            uv_coordinates: UV index順のUV座標一覧。
            faces: 対象シェルのフェースindex集合。

        Returns:
            tuple[float, float, float, float]: minU、maxU、minV、maxV。
        """
        min_u = float("inf")
        max_u = float("-inf")
        min_v = float("inf")
        max_v = float("-inf")
        for face_index in faces:
            uv_indices = face_uv_map.get(face_index, [])
            for uv_index in uv_indices:
                if uv_index < 0 or uv_index >= len(uv_coordinates):
                    continue
                u_value, v_value = uv_coordinates[uv_index]
                min_u = min(min_u, u_value)
                max_u = max(max_u, u_value)
                min_v = min(min_v, v_value)
                max_v = max(max_v, v_value)
        if min_u == float("inf"):
            return 0.0, 0.0, 0.0, 0.0
        return min_u, max_u, min_v, max_v

    def _aabb_overlap_area(self, first: tuple[float, float, float, float], second: tuple[float, float, float, float], epsilon: float) -> float:
        """2つのAABBの重なり面積を取得します。

        Args:
            first: 1つ目のAABB。
            second: 2つ目のAABB。
            epsilon: 許容誤差。

        Returns:
            float: 重なり面積。有効な重なりがない場合は0。
        """
        overlap_u = min(first[1], second[1]) - max(first[0], second[0])
        overlap_v = min(first[3], second[3]) - max(first[2], second[2])
        if overlap_u <= epsilon or overlap_v <= epsilon:
            return 0.0
        return overlap_u * overlap_v


class UvComponentChecker(UvSceneMixin, CheckerBase):
    """UVコンポーネントを検出するチェッカー基底クラス。"""

    def find_targets(self) -> list[str]:
        """問題のあるUV関連コンポーネントを取得します。

        Returns:
            list[str]: 問題のあるUV関連コンポーネント一覧。
        """
        return self._find_components()

    def _find_components(self) -> list[str]:
        """問題のあるコンポーネントを取得します。

        Returns:
            list[str]: 問題のあるコンポーネントのフルパス一覧。
        """
        raise NotImplementedError


class UvRangeChecker(UvComponentChecker):
    """0-1範囲外UVを検出するチェッカー。"""

    name: ClassVar[str] = 'UV 0-1範囲'
    tooltip: ClassVar[str] = 'UVが0-1範囲内に収まっているか確認します。'
    issue_message: ClassVar[str] = 'UVが0-1範囲外にある状態になっています。UV配置の修正が必要です。'
    tolerance: ClassVar[float] = 1e-05

    def _find_components(self) -> list[str]:
        """0-1範囲外UVを取得します。

        Returns:
            list[str]: 0-1範囲外UVコンポーネント一覧。
        """
        result: list[str] = []
        for shape in self._mesh_shapes():
            uv_coordinates = self._uv_coordinates(shape)
            for uv_index, point in enumerate(uv_coordinates):
                if self._inside_zero_to_one(point):
                    continue
                result.append(f"{shape}.map[{uv_index}]")
        return sorted(result)

    def _inside_zero_to_one(self, point: tuple[float, float]) -> bool:
        """UV座標が0-1範囲内か判定します。

        Args:
            point: 判定対象UV座標。

        Returns:
            bool: 0-1範囲内の場合はTrue。
        """
        return 0.0 - self.tolerance <= point[0] <= 1.0 + self.tolerance and 0.0 - self.tolerance <= point[1] <= 1.0 + self.tolerance


class UvUnassignedChecker(UvSceneMixin, CheckerBase):
    """UVを持たないメッシュを検出するチェッカー。"""

    name: ClassVar[str] = '未割り当てUV'
    tooltip: ClassVar[str] = 'UV未割り当てのメッシュがないか確認します。'

    def check(self) -> ValidationResult:
        """UVを持たないメッシュを検出します。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_unassigned_uv_transforms()
        return self.build_result_from_issues(self.create_issues(targets, "未割り当てのUVがある状態になっています。UVの割り当てが必要です。"))

    def _find_unassigned_uv_transforms(self) -> list[str]:
        """UVを持たないTransformを取得します。

        Returns:
            list[str]: UVを持たないTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._mesh_shapes():
            if self._uv_count(shape) > 0:
                continue
            result.add(self._parent_transform(shape))
        return sorted(result)


class UvMultiSetChecker(UvSceneMixin, CheckerBase):
    """複数UVセットを持つメッシュを検出するチェッカー。"""

    name: ClassVar[str] = '複数UVセット'
    tooltip: ClassVar[str] = '不要な複数UVセットがないか確認します。'

    def check(self) -> ValidationResult:
        """複数UVセットを持つメッシュを検出します。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_multi_uv_set_shapes()
        messages: list[str] = []
        for shape in targets:
            messages.append(self._message_for_shape(shape))
        return self.build_result_from_issues(self.create_issues(targets, messages))

    def fix(self, detail: CheckDetail) -> None:
        """基準UVセット以外を削除します。

        Args:
            detail: 修正対象の詳細行。
        """
        uv_sets = self._uv_sets(detail.asset)
        if len(uv_sets) <= 1:
            return
        keep_set = self._primary_uv_set(uv_sets)
        for uv_set in uv_sets:
            if uv_set == keep_set:
                continue
            cmds.polyUVSet(detail.asset, delete=True, uvSet=uv_set)
        cmds.polyUVSet(detail.asset, currentUVSet=True, uvSet=keep_set)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正前確認に表示する内容を返します。

        Args:
            detail: 修正対象の詳細行。

        Returns:
            str: 修正内容の説明。
        """
        uv_sets = self._uv_sets(detail.asset)
        keep_set = self._primary_uv_set(uv_sets)
        return f"{self.display_asset_name(detail.asset)} の {keep_set} 以外のUVセットを削除します。"

    def _find_multi_uv_set_shapes(self) -> list[str]:
        """複数UVセットを持つShapeを取得します。

        Returns:
            list[str]: 複数UVセットを持つShapeのフルパス一覧。
        """
        result: list[str] = []
        for shape in self._mesh_shapes():
            if len(self._uv_sets(shape)) <= 1:
                continue
            result.append(shape)
        return sorted(result)

    def _message_for_shape(self, shape: str) -> str:
        """Shape用の問題説明文を作成します。

        Args:
            shape: 問題説明を作成するShapeのフルパス。

        Returns:
            str: 問題説明文。
        """
        uv_sets = self._uv_sets(shape)
        joined_names = ", ".join(uv_sets)
        return f"複数のUVセットがある状態になっています。不要なUVセットの整理が必要です。現在のUVセット: {joined_names}"

    def _primary_uv_set(self, uv_sets: list[str]) -> str:
        """保持するUVセットを取得します。

        Args:
            uv_sets: UVセット名一覧。

        Returns:
            str: 保持するUVセット名。
        """
        if "map1" in uv_sets:
            return "map1"
        if uv_sets:
            return uv_sets[0]
        return "map1"


class UvOverlapChecker(UvComponentChecker):
    """重なったUVシェルを検出するチェッカー。"""

    name: ClassVar[str] = 'UV重なり'
    tooltip: ClassVar[str] = 'UVシェル同士が重なっていないか確認します。'
    issue_message: ClassVar[str] = '重なったUVがある状態になっています。UVの重なり解消が必要です。'
    minimum_overlap_area: ClassVar[float] = 1e-06
    tolerance: ClassVar[float] = 1e-06

    def _find_components(self) -> list[str]:
        """重なったUVシェルに属するフェースを取得します。

        Returns:
            list[str]: 重なったUVシェルに属するフェース一覧。
        """
        result: set[str] = set()
        for shape in self._mesh_shapes():
            uv_coordinates = self._uv_coordinates(shape)
            if not uv_coordinates:
                continue
            face_uv_map = self._face_uv_indices(shape)
            shells = self._uv_shells(shape)
            boxes: list[tuple[float, float, float, float]] = []
            for shell in shells:
                boxes.append(self._shell_aabb(face_uv_map, uv_coordinates, shell))
            overlapped: set[int] = set()
            for first_index in range(len(boxes)):
                for second_index in range(first_index + 1, len(boxes)):
                    area = self._aabb_overlap_area(boxes[first_index], boxes[second_index], self.tolerance)
                    if area < self.minimum_overlap_area:
                        continue
                    overlapped.add(first_index)
                    overlapped.add(second_index)
            for shell_index in overlapped:
                for face_index in shells[shell_index]:
                    result.add(f"{shape}.f[{face_index}]")
        return sorted(result)


class UvFlippedChecker(UvComponentChecker):
    """反転UVを検出するチェッカー。"""

    name: ClassVar[str] = '反転UV'
    tooltip: ClassVar[str] = '反転したUVがないか確認します。'
    issue_message: ClassVar[str] = '反転したUVがある状態になっています。UV方向の修正が必要です。'
    tolerance: ClassVar[float] = 1e-10

    def _find_components(self) -> list[str]:
        """反転UVフェースを取得します。

        Returns:
            list[str]: 反転UVフェース一覧。
        """
        result: list[str] = []
        for shape in self._mesh_shapes():
            uv_coordinates = self._uv_coordinates(shape)
            face_uv_map = self._face_uv_indices(shape)
            for face_index, uv_indices in face_uv_map.items():
                points = self._face_uv_points(uv_coordinates, uv_indices)
                if self._signed_area(points) >= -self.tolerance:
                    continue
                result.append(f"{shape}.f[{face_index}]")
        return sorted(result)


class UdimShellChecker(UvComponentChecker):
    """UDIM向けUVシェル配置を検出するチェッカー。"""

    name: ClassVar[str] = 'UDIMシェル'
    tooltip: ClassVar[str] = 'UVシェルがUDIMタイルをまたがず、正の領域に収まっているか確認します。'
    tolerance: ClassVar[float] = 1e-05

    def check(self) -> ValidationResult:
        """UDIM配置ルールに違反するシェルを検出します。

        Returns:
            ValidationResult: 検出結果。
        """
        issues = self.find_issues()
        return self.build_result_from_issues(issues)

    def find_issues(self) -> list[CheckIssue]:
        """UDIM配置ルールに違反するシェルを取得します。

        Returns:
            list[CheckIssue]: シェル単位の問題一覧。
        """
        issues: list[CheckIssue] = []
        for shape in self._mesh_shapes():
            uv_coordinates = self._uv_coordinates(shape)
            if not uv_coordinates:
                continue
            face_uv_map = self._face_uv_indices(shape)
            shells = self._uv_shells(shape)
            for shell in shells:
                box = self._shell_aabb(face_uv_map, uv_coordinates, shell)
                negative = self._has_negative_area(box)
                crossing = self._crosses_tile_boundary(box)
                if not negative and not crossing:
                    continue
                targets = self._shell_targets(shape, shell)
                issues.append(CheckIssue(message=self._shell_issue_message(box, negative, crossing), targets=targets))
        return issues

    def _find_components(self) -> list[str]:
        """UDIM配置ルールに違反するシェルのフェースを取得します。

        Returns:
            list[str]: UDIM配置ルールに違反するフェース一覧。
        """
        result: list[str] = []
        for shape in self._mesh_shapes():
            uv_coordinates = self._uv_coordinates(shape)
            if not uv_coordinates:
                continue
            face_uv_map = self._face_uv_indices(shape)
            shells = self._uv_shells(shape)
            for shell in shells:
                box = self._shell_aabb(face_uv_map, uv_coordinates, shell)
                if not self._has_negative_area(box) and not self._crosses_tile_boundary(box):
                    continue
                for face_index in shell:
                    result.append(f"{shape}.f[{face_index}]")
        return sorted(result)

    def _shell_targets(self, shape: str, shell: set[int]) -> list[str]:
        """シェルを1行の詳細対象として表すフェース一覧を作成します。

        Args:
            shape: 対象Shapeのフルパス。
            shell: シェルに含まれるフェースindex集合。

        Returns:
            list[str]: フェースコンポーネント一覧。
        """
        faces: list[str] = []
        for face_index in sorted(shell):
            faces.append(f"{shape}.f[{face_index}]")
        return faces

    def _has_negative_area(self, box: tuple[float, float, float, float]) -> bool:
        """シェルAABBが負のUV領域に出ているか判定します。

        Args:
            box: minU、maxU、minV、maxV。

        Returns:
            bool: 負のUV領域に出ている場合はTrue。
        """
        min_u, _, min_v, _ = box
        return min_u < 0.0 - self.tolerance or min_v < 0.0 - self.tolerance

    def _crosses_tile_boundary(self, box: tuple[float, float, float, float]) -> bool:
        """シェルAABBが整数タイル境界をまたいでいるか判定します。

        Args:
            box: minU、maxU、minV、maxV。

        Returns:
            bool: 整数タイル境界をまたいでいる場合はTrue。
        """
        min_u, max_u, min_v, max_v = box
        tile_u = math.floor(min_u + self.tolerance)
        tile_v = math.floor(min_v + self.tolerance)
        inside_u = max_u <= tile_u + 1.0 + self.tolerance
        inside_v = max_v <= tile_v + 1.0 + self.tolerance
        return not inside_u or not inside_v

    def _shell_issue_message(self, box: tuple[float, float, float, float], negative: bool, crossing: bool) -> str:
        """シェル状態に応じた問題説明を作成します。

        Args:
            box: minU、maxU、minV、maxV。
            negative: 負の領域に出ているか。
            crossing: 整数タイル境界をまたいでいるか。

        Returns:
            str: 詳細行に表示する問題説明。
        """
        box_text = self._box_text(box)
        if negative and crossing:
            return f"UDIMシェルが負の領域に出ており、さらにタイル境界をまたいでいる状態です。シェルを1つの正のUDIMタイル内に収める必要があります。範囲: {box_text}"
        if negative:
            return f"UDIMシェルが負の領域に出ている状態です。U/Vが0以上になる正のUDIMタイル内へ移動する必要があります。範囲: {box_text}"
        return f"UDIMシェルがタイル境界をまたいでいる状態です。シェルを1つのUDIMタイル内に収める必要があります。範囲: {box_text}"

    def _box_text(self, box: tuple[float, float, float, float]) -> str:
        """AABBを表示用文字列にします。

        Args:
            box: minU、maxU、minV、maxV。

        Returns:
            str: 表示用AABB文字列。
        """
        min_u, max_u, min_v, max_v = box
        return f"U {min_u:.3f}-{max_u:.3f}, V {min_v:.3f}-{max_v:.3f}"

    def _shell_inside_positive_single_tile(self, box: tuple[float, float, float, float]) -> bool:
        """シェルAABBが正の1UDIMタイル内に収まるか判定します。

        Args:
            box: minU、maxU、minV、maxV。

        Returns:
            bool: 正の1UDIMタイル内に収まる場合はTrue。
        """
        if self._has_negative_area(box):
            return False
        return not self._crosses_tile_boundary(box)
