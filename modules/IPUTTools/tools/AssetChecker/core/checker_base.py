from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, field
from typing import ClassVar

from .ui.validation_result import ValidationResult, ValidationState


@dataclass
class CheckIssue:
    """チェッカーが検出した問題を表す中間モデル。"""

    message: str = ""
    targets: list[str] = field(default_factory=list)
    display_target: str = ""

    @classmethod
    def from_target(cls, target: str, message: str, display_target: str = "") -> "CheckIssue":
        """単一対象の問題を作成します。

        Args:
            target: 問題対象のノードまたはコンポーネント。
            message: 対象の状態と必要な対応。
            display_target: UIに表示する対象名。空の場合は基底側で生成します。

        Returns:
            CheckIssue: 作成した問題情報。
        """
        return cls(message=message, targets=[target], display_target=display_target)


@dataclass
class CheckDetail:
    """UIが表示および操作する検証詳細。"""

    asset: str = ""
    issue: str = ""
    checker: "CheckerBase | None" = None
    targets: list[str] = field(default_factory=list)
    display_target: str = ""

    def __post_init__(self) -> None:
        """単一対象と複数対象の記述を正規化し、表示と選択操作の対象を一致させる。
        """
        if not self.targets and self.asset:
            self.targets = self._split_asset_text(self.asset)
        if not self.asset and self.targets:
            self.asset = self.targets[0]

    @property
    def can_fix(self) -> bool:
        """修正処理を持つチェッカーに限り、詳細画面の修正操作を有効にする。

        Returns:
            bool: この検証結果を自動修正できる場合はTrue。
        """
        return bool(self.checker and self.checker.can_fix)

    def select(self) -> bool:
        """詳細に示したシーン要素を選択し、利用者が問題箇所を確認できるよう画面を寄せる。

        Returns:
            bool: 対象を選択できた場合はTrue。対象が削除済みならFalse。
        """
        import maya.cmds as cmds

        targets = self.targets or self._split_asset_text(self.asset)
        if len(targets) > 1:
            cmds.select(clear=True)
            cmds.select(targets, replace=True)
            cmds.viewFit(all=False)
            return True

        target = self.asset
        if targets:
            target = targets[0]

        has_component_token = False
        for token in (".f[", ".e[", ".vtx[", ".map["):
            if token in target:
                has_component_token = True
                break

        if target and has_component_token:
            cmds.select(clear=True)
            cmds.select(target, replace=True)
            cmds.viewFit(all=False)
            return True

        if not cmds.objExists(target):
            candidates = cmds.ls(target, long=True) or []
            if not candidates:
                return False
            target = candidates[0]

        cmds.select(clear=True)
        cmds.select(target, replace=True)
        cmds.viewFit(all=False)
        return True

    def fix(self) -> None:
        """この詳細に対応したチェッカーへ修正を委譲し、処理がなければ明示的に失敗させる。
        """
        if not self.checker:
            raise NotImplementedError("No checker is attached to this detail.")
        self.checker.fix(self)

    def _split_asset_text(self, asset: str) -> list[str]:
        """詳細対象文字列を対象一覧に変換します。

        Args:
            asset: 詳細対象文字列。

        Returns:
            list[str]: 対象一覧。
        """
        if "\n" not in asset:
            return [asset]
        targets: list[str] = []
        for item in asset.splitlines():
            if not item:
                continue
            targets.append(item)
        return targets


class CheckerBase(ABC):
    """すべてのアセットチェッカーの基底クラス。"""

    name: ClassVar[str] = ""
    tooltip: ClassVar[str] = ""
    issue_message: ClassVar[str] = ""
    success_message: ClassVar[str] = "問題は検出されませんでした。"

    @property
    def can_fix(self) -> bool:
        """具象チェッカーが修正を実装しているかを確認し、利用できない操作を防ぐ。

        Returns:
            bool: 具象クラスが修正処理を実装している場合はTrue。
        """
        return type(self).fix is not CheckerBase.fix

    def check(self) -> ValidationResult:
        """問題を検出してUI用の結果へ変換します。

        Returns:
            ValidationResult: 検出結果。
        """
        issues = self.find_issues()
        return self.build_result_from_issues(issues)

    def find_issues(self) -> list[CheckIssue]:
        """問題一覧を取得します。

        Returns:
            list[CheckIssue]: 検出した問題一覧。
        """
        targets = self.find_targets()
        return self.create_issues(targets, self.issue_message)

    def find_targets(self) -> list[str]:
        """問題対象の一覧を取得します。

        Returns:
            list[str]: 問題対象の一覧。
        """
        raise NotImplementedError(f"{self.name} には問題対象の取得処理が実装されていません。")

    def fix(self, detail: CheckDetail) -> None:
        """修正未対応のチェッカーを誤って実行した場合に、成功したように扱わない。

        Args:
            detail: 修正対象のノードやコンポーネントを含む検証詳細。
        """
        raise NotImplementedError(f"{self.name} には修正処理が実装されていません。")

    def fix_description(self, detail: CheckDetail) -> str:
        """確認画面で、どの対象へ修正が適用されるかを利用者に示す。

        Args:
            detail: 適用前に説明する検証詳細。

        Returns:
            str: 修正対象を含む確認用の説明文。
        """
        return f"{self.display_asset_name(detail.asset)} を修正します。"

    def execute(self) -> ValidationResult:
        """チェックを実行します。

        Returns:
            ValidationResult: 検出結果。
        """
        return self.check()

    def build_result_from_issues(self, issues: list[CheckIssue]) -> ValidationResult:
        """問題一覧から検証結果を作成します。

        Args:
            issues: 検出した問題一覧。

        Returns:
            ValidationResult: UI用の検証結果。
        """
        if not issues:
            return self.build_success_result()
        details: list[CheckDetail] = []
        for issue in issues:
            details.append(self.create_detail(issue))
        return ValidationResult(ValidationState.FAIL, "FAIL", details)

    def build_success_result(self) -> ValidationResult:
        """成功時の検証結果を作成します。

        Returns:
            ValidationResult: 成功状態の検証結果。
        """
        detail = CheckDetail(asset="None", issue=self.success_message, checker=self, targets=["None"], display_target="None")
        return ValidationResult(ValidationState.SUCCESS, "SUCCESS", [detail])

    def create_detail(self, issue: CheckIssue) -> CheckDetail:
        """問題情報から詳細行を作成します。

        Args:
            issue: チェッカーが検出した問題。

        Returns:
            CheckDetail: UIが扱う詳細行。
        """
        asset = self.primary_target(issue.targets)
        display_target = issue.display_target or self.display_target_name(issue.targets)
        return CheckDetail(
            asset=asset,
            issue=self.format_issue(display_target, issue.message),
            checker=self,
            targets=issue.targets,
            display_target=display_target,
        )

    def create_issue(self, target: str, message: str, display_target: str = "") -> CheckIssue:
        """単一対象の問題を作成します。

        Args:
            target: 問題対象のノードまたはコンポーネント。
            message: 対象の状態と必要な対応。
            display_target: UIに表示する対象名。空の場合は基底側で生成します。

        Returns:
            CheckIssue: 作成した問題情報。
        """
        return CheckIssue.from_target(target, message, display_target)

    def create_issues(self, targets: list[str], message: str | list[str]) -> list[CheckIssue]:
        """対象一覧から問題一覧を作成します。

        Args:
            targets: 問題対象の一覧。
            message: 共通メッセージ、または対象ごとのメッセージ一覧。

        Returns:
            list[CheckIssue]: 作成した問題一覧。
        """
        issues: list[CheckIssue] = []
        if isinstance(message, list):
            if len(targets) != len(message):
                raise ValueError("targets and message must have the same length.")
            for index, target in enumerate(targets):
                issues.append(self.create_issue(target, message[index]))
            return issues

        for target in targets:
            issues.append(self.create_issue(target, message))
        return issues


    def primary_target(self, targets: list[str]) -> str:
        """代表対象を取得します。

        Args:
            targets: 対象一覧。

        Returns:
            str: 代表対象。
        """
        if targets:
            return targets[0]
        return ""

    def display_target_name(self, targets: list[str], max_length: int = 36) -> str:
        """対象一覧の表示名を取得します。

        Args:
            targets: 対象一覧。
            max_length: 最大文字数。

        Returns:
            str: UI表示用の対象名。
        """
        if not targets:
            return ""
        if len(targets) == 1:
            return self.display_asset_name(targets[0], max_length)
        first_name = self.display_asset_name(targets[0], max_length)
        return f"{first_name} ほか{len(targets) - 1}件"

    def display_asset_name(self, asset: str, max_length: int = 36) -> str:
        """対象の短い表示名を取得します。

        Args:
            asset: ノードまたはコンポーネント文字列。
            max_length: 最大文字数。

        Returns:
            str: UI表示用の短縮名。
        """
        targets = self.detail_assets(asset)
        if len(targets) > 1:
            return self.display_target_name(targets, max_length)

        short_name = (asset or "").split("|")[-1]
        if "." in asset:
            node_path, component = asset.split(".", 1)
            parent = self._parent_name(node_path)
            short_name = f"{parent}.{component}"
        if len(short_name) <= max_length:
            return short_name
        keep = max(8, (max_length - 3) // 2)
        return f"{short_name[:keep]}...{short_name[-keep:]}"

    def format_issue(self, target: str, message: str) -> str:
        """詳細メッセージを作成します。

        Args:
            target: 表示用対象名。
            message: 対象の状態と必要な対応。

        Returns:
            str: 詳細表示用メッセージ。
        """
        return f"{target} は {message}"

    def detail_assets(self, asset: str) -> list[str]:
        """詳細行に含まれる対象を取得します。

        Args:
            asset: 詳細行の対象文字列。

        Returns:
            list[str]: 対象一覧。
        """
        if "\n" not in asset:
            return [asset]
        targets: list[str] = []
        for item in asset.splitlines():
            if not item:
                continue
            targets.append(item)
        return targets

    def _parent_name(self, node_path: str) -> str:
        """Shapeの親Transform名を取得します。

        Args:
            node_path: ノードパス。

        Returns:
            str: 親Transform名。取得できない場合はノード自身の短縮名。
        """
        import maya.cmds as cmds

        parents = cmds.listRelatives(node_path, parent=True, fullPath=False) or []
        if parents:
            return parents[-1].split("|")[-1]
        return node_path.split("|")[-1]
