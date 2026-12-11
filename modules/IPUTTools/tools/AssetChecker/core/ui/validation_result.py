"""チェック結果および状態を表すモジュール。"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum, auto
from typing import Final, TYPE_CHECKING

if TYPE_CHECKING:
    from ..checker_base import CheckDetail


@dataclass(frozen=True)
class StateDesign:
    """状態のデザイン情報を保持するデータクラス。

    Attributes:
        text: 表示テキスト。
        bg_color: 背景色。
        font_color: フォント色。
    """
    text: str
    bg_color: str
    font_color: str


class ValidationState(Enum):
    """バリデーション状態を表す列挙型。"""
    PENDING = auto()
    RUNNING = auto()
    SUCCESS = auto()
    FAIL = auto()
    ERROR = auto()

    @property
    def design(self) -> StateDesign:
        """この状態に対応するデザイン情報を取得.

        Returns:
            StateDesign: 状態に対応するデザイン情報。
        """
        return STATE_DESIGN[self]


STATE_DESIGN: Final[dict[ValidationState, StateDesign]] = {
    ValidationState.PENDING: StateDesign("未実行", "transparent", "#808080"),
    ValidationState.RUNNING: StateDesign("確認中", "#ffc107", "black"),
    ValidationState.SUCCESS: StateDesign("成功", "#28a745", "white"),
    ValidationState.FAIL: StateDesign("失敗", "#dc3545", "white"),
    ValidationState.ERROR: StateDesign("実行エラー", "#8f3342", "white"),
}


class ValidationResult:
    """チェック結果をまとめて保持するデータクラス。

    Attributes:
        state: バリデーションの状態。
        message: メッセージ。
        details: 詳細情報のリスト。
    """

    def __init__(self, state: ValidationState, message: str = "", details: list[CheckDetail] | None = None) -> None:
        """ValidationResult を初期化する.

        Args:
            state: バリデーションの状態。
            message: メッセージ。
            details: 詳細情報のリスト。
        """
        self.state: ValidationState = state
        self.message: str = message
        self.details: list[CheckDetail] = details or []
