from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds
import maya.mel as mel

from ...checker_base import CheckDetail, CheckerBase
from ...ui.validation_result import ValidationResult


class HistoryChecker(CheckerBase):
    """すべてのコンストラクション履歴を検出するチェッカー。"""

    name: ClassVar[str] = '履歴'
    tooltip: ClassVar[str] = '履歴が残っていないか確認します。'

    def check(self) -> ValidationResult:
        """履歴を持つTransformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_transforms_with_history()
        return self.build_result_from_issues(self.create_issues(targets, "コンストラクション履歴が残っている状態になっています。履歴の削除が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """対象Transformの履歴をすべて削除する。

        Args:
            detail: 修正対象の詳細情報。
        """
        self._select_target(detail.asset)
        mel.eval("DeleteHistory;")

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} のコンストラクション履歴をすべて削除します。"

    def _find_transforms_with_history(self) -> list[str]:
        """履歴を持つTransformを取得する。

        Returns:
            list[str]: 履歴を持つTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._iter_final_mesh_shapes():
            if not self._has_history(shape):
                continue
            for parent in self._parent_transforms(shape):
                result.add(parent)
        return sorted(result)

    def _iter_final_mesh_shapes(self) -> list[str]:
        """中間オブジェクトを除いた最終メッシュShapeを取得する。

        Returns:
            list[str]: 最終メッシュShapeのフルパス一覧。
        """
        result: list[str] = []
        shapes = cmds.ls(type="mesh", dag=True, shapes=True, long=True) or []
        for shape in shapes:
            if cmds.getAttr(f"{shape}.intermediateObject"):
                continue
            result.append(shape)
        return result

    def _has_history(self, shape: str) -> bool:
        """Shapeが履歴を持つか判定する。

        Args:
            shape: 判定対象のShapeフルパス。

        Returns:
            bool: 履歴を持つ場合はTrue。
        """
        history_nodes = cmds.listHistory(shape, pruneDagObjects=True) or []
        for history_node in history_nodes:
            if history_node == shape:
                continue
            return True
        return False

    def _parent_transforms(self, shape: str) -> list[str]:
        """Shapeの親Transformを取得する。

        Args:
            shape: 親Transformを取得するShapeフルパス。

        Returns:
            list[str]: 親Transformのフルパス一覧。
        """
        return cmds.listRelatives(shape, parent=True, fullPath=True) or []

    def _select_target(self, target: str) -> None:
        """修正対象を選択する。

        Args:
            target: 選択するTransformまたはコンポーネント。
        """
        cmds.select(clear=True)
        cmds.select(target, replace=True)


class NonDeformerHistoryChecker(HistoryChecker):
    """デフォーマー以外のコンストラクション履歴を検出するチェッカー。"""

    name: ClassVar[str] = '非デフォーマー履歴'
    tooltip: ClassVar[str] = 'デフォーマー以外の不要な履歴が残っていないか確認します。'

    _allowed_deformer_types: ClassVar[frozenset[str]] = frozenset(
        {
            "skinCluster",
            "blendShape",
            "cluster",
            "lattice",
            "ffd",
            "wire",
            "nonLinear",
            "deltaMush",
            "sculpt",
        }
    )
    _construction_history_types: ClassVar[frozenset[str]] = frozenset({'deleteComponent', 'tweak'})

    def check(self) -> ValidationResult:
        """デフォーマー以外の履歴を持つTransformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_transforms_with_non_deformer_history()
        return self.build_result_from_issues(self.create_issues(targets, "不要なコンストラクション履歴がある状態になっています。履歴の削除が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """対象Transformの非デフォーマー履歴を削除する。

        Args:
            detail: 修正対象の詳細情報。
        """
        self._select_target(detail.asset)
        mel.eval("BakeNonDefHistory;")

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} の非デフォーマー履歴を削除します。"

    def _find_transforms_with_non_deformer_history(self) -> list[str]:
        """デフォーマー以外の履歴を持つTransformを取得する。

        Returns:
            list[str]: デフォーマー以外の履歴を持つTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._iter_final_mesh_shapes():
            if not self._has_non_deformer_history(shape):
                continue
            for parent in self._parent_transforms(shape):
                result.add(parent)
        return sorted(result)

    def _has_non_deformer_history(self, shape: str) -> bool:
        """Shapeがデフォーマー以外の履歴を持つか判定する。

        Args:
            shape: 判定対象のShapeフルパス。

        Returns:
            bool: デフォーマー以外の履歴を持つ場合はTrue。
        """
        history_nodes = cmds.listHistory(shape, pruneDagObjects=True) or []
        for history_node in history_nodes:
            node_type = cmds.nodeType(history_node)
            if self._is_allowed_history_type(node_type):
                continue
            if self._is_construction_history_type(node_type):
                return True
        return False

    def _is_allowed_history_type(self, node_type: str) -> bool:
        """許可する履歴タイプか判定する。

        Args:
            node_type: Mayaノードタイプ。

        Returns:
            bool: 許可する履歴タイプの場合はTrue。
        """
        return not node_type or node_type in self._allowed_deformer_types

    def _is_construction_history_type(self, node_type: str) -> bool:
        """不要なコンストラクション履歴タイプか判定する。

        Args:
            node_type: Mayaノードタイプ。

        Returns:
            bool: 不要なコンストラクション履歴タイプの場合はTrue。
        """
        return node_type.startswith("poly") or node_type in self._construction_history_types


class HistoryDepthChecker(HistoryChecker):
    """履歴ノード数が多すぎるTransformを検出するチェッカー。"""

    name: ClassVar[str] = '履歴数'
    tooltip: ClassVar[str] = '履歴ノード数が多すぎないか確認します。'
    max_history_count: ClassVar[int] = 10

    def check(self) -> ValidationResult:
        """履歴ノード数が上限を超えるTransformを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_transforms_with_deep_history()
        messages = self._build_depth_messages(targets)
        return self.build_result_from_issues(self.create_issues(targets, messages))

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        return f"{self.display_asset_name(detail.asset)} の履歴を削除し、履歴数を上限以下にします。"

    def _find_transforms_with_deep_history(self) -> list[str]:
        """履歴ノード数が上限を超えるTransformを取得する。

        Returns:
            list[str]: 履歴ノード数が上限を超えるTransformのフルパス一覧。
        """
        result: set[str] = set()
        for shape in self._iter_final_mesh_shapes():
            if self._history_count(shape) <= self.max_history_count:
                continue
            for parent in self._parent_transforms(shape):
                result.add(parent)
        return sorted(result)

    def _build_depth_messages(self, targets: list[str]) -> list[str]:
        """履歴数チェックの詳細文を作成する。

        Args:
            targets: 詳細文を作成するTransformのフルパス一覧。

        Returns:
            list[str]: 各Transformに対応する詳細文一覧。
        """
        messages: list[str] = []
        for target in targets:
            count = self._history_count_for_transform(target)
            messages.append(f"履歴ノード数が{count}個あり、上限の{self.max_history_count}個を超えている状態になっています。履歴の削除が必要です。")
        return messages

    def _history_count_for_transform(self, transform: str) -> int:
        """Transform配下の最終メッシュShapeの履歴数を取得する。

        Args:
            transform: 履歴数を取得するTransformのフルパス。

        Returns:
            int: 配下Shapeの最大履歴ノード数。
        """
        result = 0
        shapes = cmds.listRelatives(transform, shapes=True, fullPath=True) or []
        for shape in shapes:
            if cmds.nodeType(shape) != "mesh":
                continue
            if cmds.getAttr(f"{shape}.intermediateObject"):
                continue
            result = max(result, self._history_count(shape))
        return result

    def _history_count(self, shape: str) -> int:
        """Shapeの履歴ノード数を取得する。

        Args:
            shape: 履歴数を取得するShapeフルパス。

        Returns:
            int: Shape自身を除いた履歴ノード数。
        """
        count = 0
        history_nodes = cmds.listHistory(shape, pruneDagObjects=True) or []
        for history_node in history_nodes:
            if history_node == shape:
                continue
            count += 1
        return count
