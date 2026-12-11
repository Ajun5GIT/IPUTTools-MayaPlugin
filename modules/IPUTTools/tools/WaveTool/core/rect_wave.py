"""矩形波メッシュの形状計算を定義する。"""

from __future__ import annotations

from typing import ClassVar


from .base_shape import WaveShape


class RectWave(WaveShape):
    """プレビューとメッシュ生成に使用する矩形波の制御点を求める。"""

    name: ClassVar[str] = 'rect'

    def unit_points(self, params: dict[str, float | int | bool]) -> list[tuple[float, float]]:
        """矩形の山と谷を両方の表示で再現できるよう、一周期の折れ線を定義する。

        Args:
            params: UIから渡された矩形波パラメータ。

        Returns:
            list[tuple[float, float]]: X、Y座標の制御点リスト。
        """
        width_top = float(params.get("width_top", 1.0))
        width_bottom = float(params.get("width_bottom", 1.0))
        height = float(params.get("height", 1.0))
        return [(0.0, 0.0), (0.0, height), (width_top, height), (width_top, 0.0), (width_top + width_bottom, 0.0)]

    def unit_length(self, params: dict[str, float | int | bool]) -> float:
        """上部と下部の幅を合計し、繰り返す矩形波の接続位置をそろえる。

        Args:
            params: UIから渡された矩形波パラメータ。

        Returns:
            float: 上辺幅と下辺幅を足した長さ。
        """
        return float(params.get("width_top", 1.0)) + float(params.get("width_bottom", 1.0))
