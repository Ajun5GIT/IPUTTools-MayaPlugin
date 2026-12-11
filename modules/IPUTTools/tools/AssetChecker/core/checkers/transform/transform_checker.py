from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds

from ...checker_base import CheckDetail, CheckerBase
from ...ui.validation_result import ValidationResult


class TransformSceneMixin:
    """Transform関連チェックで使うシーン取得と判定処理を提供するMixin。"""

    def _mesh_transforms(self) -> list[str]:
        """中間オブジェクトを除いたメッシュの親Transformを取得する。

        Returns:
            list[str]: メッシュ親Transformのフルパス一覧。
        """
        result: set[str] = set()
        shapes = cmds.ls(type="mesh", ni=True, long=True) or []
        for shape in shapes:
            parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
            for parent in parents:
                result.add(parent)
        return sorted(result)

    def _joint_nodes(self) -> list[str]:
        """Jointノードを取得する。

        Returns:
            list[str]: Jointノードのフルパス一覧。
        """
        joints = cmds.ls(type="joint", long=True) or []
        return sorted(joints)

    def _all_transforms(self) -> list[str]:
        """Transformノードを取得する。

        Returns:
            list[str]: Transformノードのフルパス一覧。
        """
        transforms = cmds.ls(type="transform", long=True) or []
        return sorted(transforms)

    def _is_default_transform(self, node: str) -> bool:
        """Transform値が初期値か判定する。

        Args:
            node: 判定対象Transformのフルパス。

        Returns:
            bool: Transform値が初期値の場合はTrue。
        """
        translate = cmds.getAttr(f"{node}.translate")[0]
        rotate = cmds.getAttr(f"{node}.rotate")[0]
        scale = cmds.getAttr(f"{node}.scale")[0]
        shear = cmds.getAttr(f"{node}.shear")[0]
        return translate == (0.0, 0.0, 0.0) and rotate == (0.0, 0.0, 0.0) and scale == (1.0, 1.0, 1.0) and shear == (0.0, 0.0, 0.0)

    def _is_nearly_zero(self, values: list[float] | tuple[float, ...], tolerance: float) -> bool:
        """数値列が許容誤差内で0か判定する。

        Args:
            values: 判定対象の数値列。
            tolerance: 許容誤差。

        Returns:
            bool: すべての値が許容誤差内で0の場合はTrue。
        """
        for value in values:
            if abs(value) > tolerance:
                return False
        return True

    def _has_mesh_shape(self, node: str) -> bool:
        """TransformがメッシュShapeを直接持つか判定する。

        Args:
            node: 判定対象Transformのフルパス。

        Returns:
            bool: メッシュShapeを直接持つ場合はTrue。
        """
        shapes = cmds.listRelatives(node, shapes=True, noIntermediate=True, type="mesh") or []
        return bool(shapes)

    def _has_mesh_in_ancestors(self, node: str) -> bool:
        """祖先TransformにメッシュShapeがあるか判定する。

        Args:
            node: 判定対象Transformのフルパス。

        Returns:
            bool: 祖先にメッシュShapeがある場合はTrue。
        """
        parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        while parents:
            parent = parents[0]
            if self._has_mesh_shape(parent):
                return True
            parents = cmds.listRelatives(parent, parent=True, fullPath=True) or []
        return False

    def _asset_roots(self) -> list[str]:
        """メッシュを含むアセットRoot候補を取得する。

        Returns:
            list[str]: アセットRoot候補のフルパス一覧。
        """
        result: set[str] = set()
        for transform in self._mesh_transforms():
            root = self._top_mesh_group(transform)
            result.add(root)
        return sorted(result)

    def _top_mesh_group(self, transform: str) -> str:
        """メッシュを含む最上位Transformを取得する。

        Args:
            transform: 起点Transformのフルパス。

        Returns:
            str: メッシュを含む最上位Transformのフルパス。
        """
        top = transform
        parents = cmds.listRelatives(top, parent=True, fullPath=True) or []
        while parents:
            parent = parents[0]
            descendants = cmds.listRelatives(parent, allDescendents=True, type="mesh") or []
            if not descendants:
                break
            top = parent
            parents = cmds.listRelatives(top, parent=True, fullPath=True) or []
        return top

    def _root_joints(self) -> list[str]:
        """親Jointを持たないRoot Jointを取得する。

        Returns:
            list[str]: Root Jointのフルパス一覧。
        """
        result: list[str] = []
        for joint in self._joint_nodes():
            parents = cmds.listRelatives(joint, parent=True, fullPath=True) or []
            if parents and cmds.nodeType(parents[0]) == "joint":
                continue
            result.append(joint)
        return sorted(result)

    def _pivot_at_origin(self, node: str, tolerance: float) -> bool:
        """Pivotが原点にあるか判定する。

        Args:
            node: 判定対象Transformのフルパス。
            tolerance: 許容誤差。

        Returns:
            bool: rotate pivotとscale pivotが原点にある場合はTrue。
        """
        rotate_pivot = cmds.xform(node, query=True, worldSpace=True, rotatePivot=True)
        scale_pivot = cmds.xform(node, query=True, worldSpace=True, scalePivot=True)
        return self._is_nearly_zero(rotate_pivot, tolerance) and self._is_nearly_zero(scale_pivot, tolerance)


class FreezeTransformChecker(TransformSceneMixin, CheckerBase):
    """初期値ではないTransform値を検出するチェッカー。"""

    name: ClassVar[str] = 'トランスフォーム'
    tooltip: ClassVar[str] = 'Freezeされていない、または不要なTransform値がないか確認します。'

    def check(self) -> ValidationResult:
        """初期値ではないTransform値を持つノードを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_unfrozen_transforms()
        return self.build_result_from_issues(self.create_issues(targets, "トランスフォーム値が初期値ではない状態になっています。フリーズまたは値の整理が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """Transform値をフリーズする。

        Args:
            detail: 修正対象の詳細情報。
        """
        cmds.makeIdentity(detail.asset, apply=True, translate=True, rotate=True, scale=True, normal=False)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} のTranslate/Rotate/Scaleをフリーズします。"

    def _find_unfrozen_transforms(self) -> list[str]:
        """初期値ではないTransform値を持つノードを取得する。

        Returns:
            list[str]: 初期値ではないTransform値を持つノードのフルパス一覧。
        """
        result: list[str] = []
        for transform in self._mesh_transforms():
            if self._is_default_transform(transform):
                continue
            result.append(transform)
        return sorted(result)


class CenterPivotChecker(TransformSceneMixin, CheckerBase):
    """原点にないPivotを検出するチェッカー。"""

    name: ClassVar[str] = '中心ピボット'
    tooltip: ClassVar[str] = 'Pivotが原点にあるか確認します。'
    tolerance: ClassVar[float] = 0.0001

    def check(self) -> ValidationResult:
        """原点にないPivotを持つRootを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_uncentered_pivots()
        return self.build_result_from_issues(self.create_issues(targets, "ピボットが中央にない状態になっています。中心へ移動する必要があります。"))

    def fix(self, detail: CheckDetail) -> None:
        """Pivotを原点へ移動する。

        Args:
            detail: 修正対象の詳細情報。
        """
        cmds.xform(detail.asset, worldSpace=True, pivots=(0.0, 0.0, 0.0))

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} のPivotを原点へ移動します。"

    def _find_uncentered_pivots(self) -> list[str]:
        """原点にないPivotを持つRootを取得する。

        Returns:
            list[str]: 原点にないPivotを持つRootのフルパス一覧。
        """
        result: set[str] = set()
        for root in self._asset_roots():
            if self._pivot_at_origin(root, self.tolerance):
                continue
            result.add(root)
        for root_joint in self._root_joints():
            position = cmds.xform(root_joint, query=True, worldSpace=True, translation=True)
            if self._is_nearly_zero(position, self.tolerance):
                continue
            result.add(root_joint)
        return sorted(result)


class ParentGeometryChecker(TransformSceneMixin, CheckerBase):
    """メッシュ配下にある不正なTransform階層を検出するチェッカー。"""

    name: ClassVar[str] = '親ジオメトリ'
    tooltip: ClassVar[str] = '不正な親子構造のジオメトリがないか確認します。'

    def check(self) -> ValidationResult:
        """メッシュを祖先に持つTransformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_parent_geometry_nodes()
        return self.build_result_from_issues(self.create_issues(targets, "親子構造に不適切なジオメトリがある状態になっています。階層の整理が必要です。"))

    def _find_parent_geometry_nodes(self) -> list[str]:
        """メッシュを祖先に持つTransformを取得する。

        Returns:
            list[str]: メッシュを祖先に持つTransformのフルパス一覧。
        """
        result: list[str] = []
        for transform in self._all_transforms():
            if self._has_mesh_shape(transform):
                continue
            if not self._has_mesh_in_ancestors(transform):
                continue
            result.append(transform)
        return sorted(result)


class EmptyGroupChecker(TransformSceneMixin, CheckerBase):
    """子を持たない空Transformを検出するチェッカー。"""

    name: ClassVar[str] = '空グループ'
    tooltip: ClassVar[str] = '空のグループがないか確認します。'

    def check(self) -> ValidationResult:
        """子を持たない空Transformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_empty_groups()
        return self.build_result_from_issues(self.create_issues(targets, "空のグループになっています。不要であれば削除が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """空Transformを削除する。

        Args:
            detail: 修正対象の詳細情報。
        """
        cmds.delete(detail.asset)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} を削除します。"

    def _find_empty_groups(self) -> list[str]:
        """子を持たない空Transformを取得する。

        Returns:
            list[str]: 子を持たない空Transformのフルパス一覧。
        """
        result: list[str] = []
        for transform in self._all_transforms():
            children = cmds.listRelatives(transform, children=True, fullPath=True) or []
            if children:
                continue
            result.append(transform)
        return sorted(result)


class NegativeScaleChecker(TransformSceneMixin, CheckerBase):
    """負のScale値を持つTransformを検出するチェッカー。"""

    name: ClassVar[str] = '負のスケール'
    tooltip: ClassVar[str] = '負のScale値を持つTransformがないか確認します。'

    def check(self) -> ValidationResult:
        """負のScale値を持つTransformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_negative_scale_transforms()
        return self.build_result_from_issues(self.create_issues(targets, "Scaleに負の値がある状態になっています。反転や書き出し結果の確認が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """負のScale値をTransformへ焼き込む。

        Args:
            detail: 修正対象の詳細情報。
        """
        cmds.makeIdentity(detail.asset, apply=True, translate=False, rotate=False, scale=True, normal=False)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} の負のScaleを形状へ焼き込みます。法線や見た目の確認が必要です。"

    def _find_negative_scale_transforms(self) -> list[str]:
        """負のScale値を持つTransformを取得する。

        Returns:
            list[str]: 負のScale値を持つTransformのフルパス一覧。
        """
        result: list[str] = []
        for transform in self._mesh_transforms():
            scale = cmds.getAttr(f"{transform}.scale")[0]
            if scale[0] >= 0.0 and scale[1] >= 0.0 and scale[2] >= 0.0:
                continue
            result.append(transform)
        return sorted(result)


class ShearChecker(TransformSceneMixin, CheckerBase):
    """Shear値が残っているTransformを検出するチェッカー。"""

    name: ClassVar[str] = 'シアー'
    tooltip: ClassVar[str] = 'Shear値が残っているTransformがないか確認します。'
    tolerance: ClassVar[float] = 1e-08

    def check(self) -> ValidationResult:
        """Shear値が残っているTransformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_sheared_transforms()
        return self.build_result_from_issues(self.create_issues(targets, "Shear値が残っている状態になっています。値を0に戻す必要があります。"))

    def fix(self, detail: CheckDetail) -> None:
        """Shear値を0に戻す。

        Args:
            detail: 修正対象の詳細情報。
        """
        cmds.setAttr(f"{detail.asset}.shear", 0.0, 0.0, 0.0)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} のShear値を0に戻します。"

    def _find_sheared_transforms(self) -> list[str]:
        """Shear値が残っているTransformを取得する。

        Returns:
            list[str]: Shear値が残っているTransformのフルパス一覧。
        """
        result: list[str] = []
        for transform in self._mesh_transforms():
            shear = cmds.getAttr(f"{transform}.shear")[0]
            if self._is_nearly_zero(shear, self.tolerance):
                continue
            result.append(transform)
        return sorted(result)
