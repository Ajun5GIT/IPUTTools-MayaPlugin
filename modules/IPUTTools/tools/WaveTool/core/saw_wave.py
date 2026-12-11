"""のこぎり波メッシュの形状計算を定義する。"""

from __future__ import annotations

from typing import ClassVar


from .base_shape import WaveShape


class SawWave(WaveShape):
    """のこぎり波の傾斜幅と高さから共通の制御点を求める。"""

    name: ClassVar[str] = 'saw'

    def unit_points(self, params: dict[str, float | int | bool]) -> list[tuple[float, float]]:
        """左右のX方向変位と高さから、プレビューと生成で共有する山形の輪郭を定義する。

        Args:
            params: UIから渡されたのこぎり波パラメータ。

        Returns:
            list[tuple[float, float]]: X、Y座標の制御点リスト。
        """
        left_slope = float(params.get("left_slope", 1.0))
        right_slope = float(params.get("right_slope", 1.0))
        height = float(params.get("height", 1.0))
        return [(0.0, 0.0), (left_slope, height), (left_slope + right_slope, 0.0)]

    def unit_length(self, params: dict[str, float | int | bool]) -> float:
        """左右のX方向変位を合計し、次の山形を配置する基準位置をそろえる。

        Args:
            params: UIから渡されたのこぎり波パラメータ。

        Returns:
            float: 左右の傾斜幅を足した長さ。
        """
        return float(params.get("left_slope", 1.0)) + float(params.get("right_slope", 1.0))
