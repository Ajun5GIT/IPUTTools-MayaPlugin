"""同梱プラグインの照会結果だけを検証し、不明な形式を未選択に置き換えない。"""

from __future__ import annotations

import math


class MoveAlongEdgeStateParser:
    """参照情報の欠落や非有限値を検出し、UIに誤った状態を表示しない。"""

    @classmethod
    def parse(cls, result: str) -> tuple[str | None, float, float, float]:
        """正式なkey=value形式から、参照の有無と単位方向を取り出す。

        Args:
            result: 同梱のmoveAlongEdgeQueryコマンドが返す状態文字列。

        Returns:
            tuple[str | None, float, float, float]: 参照辺とXYZ方向。未設定の辺はNone。
        """
        if not isinstance(result, str):
            raise TypeError(f"参照状態が文字列ではありません: {result!r}")
        data: dict[str, str] = {}
        for item in result.split(";"):
            key, separator, value = item.partition("=")
            if not separator or key in data:
                raise ValueError(f"参照状態の形式が不正です: {result}")
            data[key] = value
        for key in ("valid", "edge", "x", "y", "z"):
            if key not in data:
                raise ValueError(f"参照状態に項目がありません: {key}")
        if data["valid"] == "0":
            return None, 0.0, 0.0, 0.0
        if data["valid"] != "1" or not data["edge"]:
            raise ValueError(f"参照状態が不正です: {result}")
        x, y, z = float(data["x"]), float(data["y"]), float(data["z"])
        if not all(map(math.isfinite, (x, y, z))):
            raise ValueError(f"参照方向に有限でない数値があります: {result}")
        return data["edge"], x, y, z
