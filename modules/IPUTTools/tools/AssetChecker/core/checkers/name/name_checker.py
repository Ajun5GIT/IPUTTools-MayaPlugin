from __future__ import annotations

from typing import ClassVar

import re

import maya.cmds as cmds

from ...checker_base import CheckDetail, CheckerBase
from ...ui.validation_result import ValidationResult


class NameSceneMixin:
    """名前チェックで使うシーン取得とリネーム処理を提供するMixin。"""

    _default_excluded_names: ClassVar[frozenset[str]] = frozenset({'persp', 'top', 'front', 'side'})

    def _iter_target_nodes(self) -> list[str]:
        """名前チェック対象のTransformとJointを取得する。

        Returns:
            list[str]: 名前チェック対象ノードのフルパス一覧。
        """
        result: set[str] = set()
        mesh_shapes = cmds.ls(type="mesh", ni=True, long=True) or []
        for shape in mesh_shapes:
            parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
            for parent in parents:
                result.add(parent)
        joints = cmds.ls(type="joint", long=True) or []
        for joint in joints:
            result.add(joint)
        transforms = cmds.ls(type="transform", long=True) or []
        for transform in transforms:
            result.add(transform)
        targets: list[str] = []
        for node in sorted(result):
            if self._short_name(node) in self._default_excluded_names:
                continue
            targets.append(node)
        return targets

    def _short_name(self, node: str) -> str:
        """フルパスから短いノード名を取得する。

        Args:
            node: 対象ノードのフルパス。

        Returns:
            str: パスを除いた短いノード名。
        """
        return node.split("|")[-1]

    def _strip_namespace(self, name: str) -> str:
        """名前からnamespace prefixを除去する。

        Args:
            name: 対象名。

        Returns:
            str: namespace prefixを除去した名前。
        """
        return name.split(":")[-1]

    def _sanitize_name(self, name: str) -> str:
        """命名規則に合わせた安全な名前を作成する。

        Args:
            name: 修正前の名前。

        Returns:
            str: 命名規則に合わせた名前。
        """
        sanitized = self._strip_namespace(name)
        sanitized = re.sub(r"[^A-Za-z0-9_]", "_", sanitized)
        sanitized = re.sub(r"_+", "_", sanitized)
        sanitized = sanitized.strip("_")
        if not sanitized:
            sanitized = "node"
        if "_" not in sanitized:
            sanitized = f"{sanitized}_node"
        if sanitized[0].isdigit():
            sanitized = f"node_{sanitized}"
        return sanitized

    def _rename_unique(self, node: str, base_name: str) -> str:
        """衝突しない名前でノードをリネームする。

        Args:
            node: リネーム対象ノードのフルパス。
            base_name: リネーム後の基準名。

        Returns:
            str: Mayaが返したリネーム後の名前。
        """
        candidate = base_name
        index = 1
        while cmds.objExists(candidate):
            candidate = f"{base_name}_{index:02d}"
            index += 1
        return cmds.rename(node, candidate)


class NamingChecker(NameSceneMixin, CheckerBase):
    """命名規則に合わないノード名を検出するチェッカー。"""

    name: ClassVar[str] = '命名規則'
    tooltip: ClassVar[str] = '名前がルール通りか確認します。'

    _allowed_name_pattern: ClassVar[re.Pattern[str]] = re.compile('^[A-Za-z0-9_]+$')

    def check(self) -> ValidationResult:
        """命名規則に合わないノードを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets: list[str] = []
        messages: list[str] = []
        for node in self._iter_target_nodes():
            message = self._invalid_name_message(node)
            if not message:
                continue
            targets.append(node)
            messages.append(message)
        return self.build_result_from_issues(self.create_issues(targets, messages))

    def fix(self, detail: CheckDetail) -> None:
        """命名規則に合う名前へリネームする。

        Args:
            detail: 修正対象の詳細情報。
        """
        short_name = self._short_name(detail.asset)
        new_name = self._sanitize_name(short_name)
        self._rename_unique(detail.asset, new_name)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        new_name = self._sanitize_name(self._short_name(detail.asset))
        return f"{self.display_asset_name(detail.asset)} を {new_name} にリネームします。"

    def _invalid_name_message(self, node: str) -> str:
        """命名規則に合わない理由を取得する。

        Args:
            node: 検査対象ノードのフルパス。

        Returns:
            str: 命名規則に合わない理由。問題がない場合は空文字。
        """
        name = self._short_name(node)
        if not self._allowed_name_pattern.match(name):
            return "使用できない文字が含まれる状態になっています。英数字とアンダースコアのみを使用してください。"
        if name.startswith("_") or name.endswith("_"):
            return "名前の先頭または末尾がアンダースコアの状態になっています。命名規則に合わせた修正が必要です。"
        if "__" in name:
            return "アンダースコアが連続した状態になっています。命名規則に合わせた修正が必要です。"
        if "_" not in name:
            return "区切り用のアンダースコアがない状態になっています。命名規則に合わせた修正が必要です。"
        return ""


class DuplicateNameChecker(NameSceneMixin, CheckerBase):
    """短いノード名が重複しているノードを検出するチェッカー。"""

    name: ClassVar[str] = '重複名'
    tooltip: ClassVar[str] = 'シーン内に重複した短い名前がないか確認します。'

    def check(self) -> ValidationResult:
        """短いノード名が重複しているノードを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_duplicate_nodes()
        return self.build_result_from_issues(self.create_issues(targets, "同じ短縮名のノードが存在する状態になっています。重複しない名前への変更が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """重複しない名前へリネームする。

        Args:
            detail: 修正対象の詳細情報。
        """
        base_name = self._sanitize_name(self._short_name(detail.asset))
        self._rename_unique(detail.asset, base_name)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        base_name = self._sanitize_name(self._short_name(detail.asset))
        return f"{self.display_asset_name(detail.asset)} を {base_name}_01 のような重複しない名前にリネームします。"

    def _find_duplicate_nodes(self) -> list[str]:
        """短いノード名が重複しているノードを取得する。

        Returns:
            list[str]: 短いノード名が重複しているノードのフルパス一覧。
        """
        name_map: dict[str, list[str]] = {}
        for node in self._iter_target_nodes():
            short_name = self._short_name(node)
            if short_name not in name_map:
                name_map[short_name] = []
            name_map[short_name].append(node)
        result: list[str] = []
        for nodes in name_map.values():
            if len(nodes) <= 1:
                continue
            for node in nodes:
                result.append(node)
        return sorted(result)


class NamespaceChecker(NameSceneMixin, CheckerBase):
    """namespace prefixを持つノードを検出するチェッカー。"""

    name: ClassVar[str] = '名前空間'
    tooltip: ClassVar[str] = '名前空間を持つノードがないか確認します。'

    def check(self) -> ValidationResult:
        """namespace prefixを持つノードを検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_namespace_nodes()
        return self.build_result_from_issues(self.create_issues(targets, "名前空間が付いた状態になっています。不要な名前空間の削除が必要です。"))

    def fix(self, detail: CheckDetail) -> None:
        """ノード名からnamespace prefixを除去する。

        Args:
            detail: 修正対象の詳細情報。
        """
        short_name = self._short_name(detail.asset)
        new_name = self._sanitize_name(self._strip_namespace(short_name))
        self._rename_unique(detail.asset, new_name)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        new_name = self._sanitize_name(self._strip_namespace(self._short_name(detail.asset)))
        return f"{self.display_asset_name(detail.asset)} からnamespace prefixを外し、{new_name} にリネームします。"

    def _find_namespace_nodes(self) -> list[str]:
        """namespace prefixを持つノードを取得する。

        Returns:
            list[str]: namespace prefixを持つノードのフルパス一覧。
        """
        result: list[str] = []
        nodes = cmds.ls(long=True) or []
        for node in nodes:
            if ":" not in self._short_name(node):
                continue
            result.append(node)
        return sorted(result)


class NameLengthChecker(NameSceneMixin, CheckerBase):
    """長すぎるノード名を検出するチェッカー。"""

    name: ClassVar[str] = '名前の長さ'
    tooltip: ClassVar[str] = '名前が長すぎないか確認します。'
    max_name_length: ClassVar[int] = 64

    def check(self) -> ValidationResult:
        """上限文字数を超えるノード名を検出する。

        Returns:
            ValidationResult: 検出結果。
        """
        targets = self._find_too_long_name_nodes()
        messages = self._build_length_messages(targets)
        return self.build_result_from_issues(self.create_issues(targets, messages))

    def fix(self, detail: CheckDetail) -> None:
        """上限文字数に収まる名前へリネームする。

        Args:
            detail: 修正対象の詳細情報。
        """
        new_name = self._shortened_name(self._short_name(detail.asset))
        self._rename_unique(detail.asset, new_name)

    def fix_description(self, detail: CheckDetail) -> str:
        """修正内容の説明文を取得する。

        Args:
            detail: 修正対象の詳細情報。

        Returns:
            str: ユーザー確認用の修正説明。
        """
        new_name = self._shortened_name(self._short_name(detail.asset))
        return f"{self.display_asset_name(detail.asset)} を {new_name} にリネームします。"

    def _find_too_long_name_nodes(self) -> list[str]:
        """上限文字数を超えるノードを取得する。

        Returns:
            list[str]: 上限文字数を超えるノードのフルパス一覧。
        """
        result: list[str] = []
        for node in self._iter_target_nodes():
            if len(self._short_name(node)) <= self.max_name_length:
                continue
            result.append(node)
        return sorted(result)

    def _build_length_messages(self, targets: list[str]) -> list[str]:
        """名前長チェックの詳細文を作成する。

        Args:
            targets: 詳細文を作成するノードのフルパス一覧。

        Returns:
            list[str]: 各ノードに対応する詳細文一覧。
        """
        messages: list[str] = []
        for target in targets:
            name_length = len(self._short_name(target))
            messages.append(f"名前が{name_length}文字あり、上限の{self.max_name_length}文字を超えている状態になっています。短い名前への変更が必要です。")
        return messages

    def _shortened_name(self, name: str) -> str:
        """上限文字数に収まる名前を作成する。

        Args:
            name: 修正前の名前。

        Returns:
            str: 上限文字数に収まる名前。
        """
        sanitized = self._sanitize_name(name)
        if len(sanitized) <= self.max_name_length:
            return sanitized
        suffix = "_short"
        keep_length = self.max_name_length - len(suffix)
        return f"{sanitized[:keep_length]}{suffix}"
