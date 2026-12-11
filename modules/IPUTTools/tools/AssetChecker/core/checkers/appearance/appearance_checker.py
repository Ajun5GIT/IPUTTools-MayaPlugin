from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds

from ...checker_base import CheckerBase
from ...ui.validation_result import ValidationResult


class AppearanceSceneMixin:
    """見た目関連チェックで使うシーン取得処理を提供するMixin。"""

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


class UnassignedMaterialChecker(AppearanceSceneMixin, CheckerBase):
    """マテリアル未割り当てメッシュを検出するチェッカー。"""

    name: ClassVar[str] = '未割り当てマテリアル'
    tooltip: ClassVar[str] = 'マテリアルが割り当てられていないメッシュがないか確認します。'

    def check(self) -> ValidationResult:
        """マテリアル未割り当てメッシュを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_unassigned_material_transforms()
        return self.build_result_from_issues(self.create_issues(targets, "マテリアルが割り当てられていない状態になっています。表示用マテリアルの割り当てが必要です。"))

    def _find_unassigned_material_transforms(self) -> list[str]:
        """マテリアル未割り当てTransformを取得する。

        Returns:
            list[str]: マテリアル未割り当てTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._mesh_shapes():
            if self._has_shading_engine(shape):
                continue
            result.add(self._parent_transform(shape))
        return sorted(result)

    def _has_shading_engine(self, shape: str) -> bool:
        """ShapeにshadingEngine接続があるか判定する。

        Args:
            shape: 判定対象のShapeフルパス。

        Returns:
            bool: shadingEngine接続がある場合はTrue。
        """
        shading_engines = cmds.listConnections(shape, type="shadingEngine") or []
        return bool(shading_engines)


class MultipleColorSetChecker(AppearanceSceneMixin, CheckerBase):
    """複数カラーセットを持つメッシュを検出するチェッカー。"""

    name: ClassVar[str] = '複数カラーセット'
    tooltip: ClassVar[str] = '複数のカラーセットを持つメッシュがないか確認します。'

    def check(self) -> ValidationResult:
        """複数カラーセットを持つメッシュを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_multiple_color_set_transforms()
        messages = self._build_messages(targets)
        return self.build_result_from_issues(self.create_issues(targets, messages))

    def _find_multiple_color_set_transforms(self) -> list[str]:
        """複数カラーセットを持つTransformを取得する。

        Returns:
            list[str]: 複数カラーセットを持つTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._mesh_shapes():
            color_sets = self._color_sets(shape)
            if len(color_sets) <= 1:
                continue
            result.add(self._parent_transform(shape))
        return sorted(result)

    def _build_messages(self, targets: list[str]) -> list[str]:
        """カラーセットチェックの詳細文を作成する。

        Args:
            targets: 詳細文を作成するTransformのフルパス一覧。

        Returns:
            list[str]: 各Transformに対応する詳細文一覧。
        """
        messages: list[str] = []
        for target in targets:
            color_sets = self._color_sets_for_transform(target)
            messages.append(f"カラーセットが{len(color_sets)}個ある状態になっています。不要なカラーセットの整理が必要です。")
        return messages

    def _color_sets_for_transform(self, transform: str) -> list[str]:
        """Transform配下のカラーセットを取得する。

        Args:
            transform: カラーセットを取得するTransformのフルパス。

        Returns:
            list[str]: カラーセット名一覧。
        """
        result: list[str] = []
        shapes = cmds.listRelatives(transform, shapes=True, fullPath=True) or []
        for shape in shapes:
            for color_set in self._color_sets(shape):
                result.append(color_set)
        return result

    def _color_sets(self, shape: str) -> list[str]:
        """Shapeのカラーセットを取得する。

        Args:
            shape: カラーセットを取得するShapeフルパス。

        Returns:
            list[str]: カラーセット名一覧。
        """
        color_sets = cmds.polyColorSet(shape, query=True, allColorSets=True) or []
        return list(color_sets)
