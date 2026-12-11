"""ツールごとのドラッグ倍率をシーンから独立した設定として保存する。"""

from __future__ import annotations

import math
from maya import cmds


class DragPreferences:
    """他ツールの感度を上書きしない固有のoptionVarを使用する。"""

    def __init__(self, tool_name: str) -> None:
        """保存先の名前をツール識別子から組み立てる。

        Args:
            tool_name: 英数字で構成するツール固有の名前。
        """
        self._name: str = f"IPUT_{tool_name}_dragMultiplier"

    def read(self) -> float:
        """未設定の環境では標準感度で開始する。

        Returns:
            float: 保存された正のドラッグ倍率。未設定時は1.0。
        """
        value = float(cmds.optionVar(query=self._name)) if cmds.optionVar(exists=self._name) else 1.0
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"ドラッグ倍率の設定が不正です: {self._name} = {value}")
        return value

    def save(self, value: float) -> None:
        """次回起動と別シーンでも同じ操作感を使用できるよう保存する。

        Args:
            value: 有限で正のドラッグ倍率。
        """
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError("ドラッグ倍率は正の有限値で指定してください。")
        cmds.optionVar(floatValue=(self._name, value))
