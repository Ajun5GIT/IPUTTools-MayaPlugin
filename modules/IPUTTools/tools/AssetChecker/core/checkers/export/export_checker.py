from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds
import maya.api.OpenMaya as om

from ...checker_base import CheckerBase
from ...ui.validation_result import ValidationResult


class ExportSceneMixin:
    """Export関連チェックで使うシーン取得処理を提供するMixin。"""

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


class LockedNormalChecker(ExportSceneMixin, CheckerBase):
    """ロック法線を持つメッシュを検出するチェッカー。"""

    name: ClassVar[str] = 'ロック法線'
    tooltip: ClassVar[str] = 'ロックされた法線を持つメッシュがないか確認します。'

    def check(self) -> ValidationResult:
        """ロック法線を持つメッシュを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_locked_normal_transforms()
        return self.build_result_from_issues(self.create_issues(targets, "ロックされた法線がある状態になっています。書き出し前に法線状態の確認が必要です。"))

    def _find_locked_normal_transforms(self) -> list[str]:
        """ロック法線を持つTransformを取得する。

        Returns:
            list[str]: ロック法線を持つTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._mesh_shapes():
            if not self._has_locked_normal(shape):
                continue
            result.add(self._parent_transform(shape))
        return sorted(result)

    def _has_locked_normal(self, shape: str) -> bool:
        """Shapeがロック法線を持つか判定する。

        Args:
            shape: 判定対象のShapeフルパス。

        Returns:
            bool: ロック法線を持つ場合はTrue。
        """
        selection = om.MSelectionList()
        selection.add(shape)
        mesh = om.MFnMesh(selection.getDagPath(0))
        for normal_id in range(mesh.numNormals):
            if mesh.isNormalLocked(normal_id):
                return True
        return False


class UnknownNodeChecker(CheckerBase):
    """Unknownノードを検出するチェッカー。"""

    name: ClassVar[str] = 'Unknownノード'
    tooltip: ClassVar[str] = '書き出し前に不要なUnknownノードが残っていないか確認します。'

    def check(self) -> ValidationResult:
        """Unknownノードを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = sorted(cmds.ls(type="unknown", long=True) or [])
        return self.build_result_from_issues(self.create_issues(targets, "Unknownノードが残っている状態になっています。不要なプラグイン依存や残骸の確認が必要です。"))


class ReferenceNodeChecker(CheckerBase):
    """参照ノードを検出するチェッカー。"""

    name: ClassVar[str] = '参照ノード'
    tooltip: ClassVar[str] = '書き出し前にReferenceが残っていないか確認します。'

    def check(self) -> ValidationResult:
        """参照ノードを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_reference_nodes()
        return self.build_result_from_issues(self.create_issues(targets, "参照ノードが残っている状態になっています。書き出し前にimportまたは整理が必要です。"))

    def _find_reference_nodes(self) -> list[str]:
        """参照ノードを取得する。

        Returns:
            list[str]: 参照ノード一覧。
        """
        result: list[str] = []
        reference_nodes = cmds.ls(type="reference", long=True) or []
        for node in reference_nodes:
            if node == "sharedReferenceNode":
                continue
            if not cmds.referenceQuery(node, isNodeReferenced=True):
                continue
            result.append(node)
        return sorted(result)
