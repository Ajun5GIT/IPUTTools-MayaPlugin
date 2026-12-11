"""サイン風波形メッシュの形状計算を定義する。"""

from __future__ import annotations

from typing import ClassVar

import numpy as np

from .base_shape import WaveShape


class SinWave(WaveShape):
    """プレビューと生成処理に共通の滑らかなサイン風座標を提供する。"""

    name: ClassVar[str] = 'sin'

    def unit_points(self, params: dict[str, float | int | bool]) -> list[tuple[float, float]]:
        """曲面の区間長が偏らないよう点を配置し、プレビューと生成に共通の輪郭を渡す。

        Args:
            params: UIから渡されたサイン風波形パラメータ。

        Returns:
            list[tuple[float, float]]: X、Y座標の制御点リスト。
        """
        width = float(params.get("width", 3.0))
        height = float(params.get("height", 1.0))
        divisions = max(2, int(params.get("divisions_per_unit", 20)))
        xs, ys = self._unit_polyline_equal_chord(width, height, divisions, params)
        points: list[tuple[float, float]] = []
        for index in range(len(xs)):
            points.append((float(xs[index]), float(ys[index])))
        return points

    def unit_length(self, params: dict[str, float | int | bool]) -> float:
        """一周期の横幅を返し、分割数に影響されずユニットを接続できるようにする。

        Args:
            params: UIから渡されたサイン風波形パラメータ。

        Returns:
            float: 波形の幅。
        """
        return float(params.get("width", 3.0))


    def _unit_polyline_equal_chord(self, width: float, height: float, divisions: int, params: dict[str, float | int | bool]) -> tuple[np.ndarray, np.ndarray]:
        """密な補助点から距離を求め、曲線上の区間長が均等に近づくよう再配置する。

        Args:
            width: 1ユニットの幅。
            height: 波形の高さ。
            divisions: 分割数。
            params: UIから渡されたサイン風波形パラメータ。

        Returns:
            tuple[np.ndarray, np.ndarray]: X座標配列とY座標配列。
        """
        dense = max(200, divisions * 40)
        t_dense = np.linspace(0.0, 1.0, dense + 1)
        y_dense_values: list[float] = []
        for value in t_dense:
            y_dense_values.append(self._trapezoid01(float(value), params))

        x_dense = t_dense * width
        y_dense = np.array(y_dense_values, dtype=float) * height
        dx = np.diff(x_dense)
        dy = np.diff(y_dense)
        segment_lengths = np.hypot(dx, dy)
        cumulative = np.empty(dense + 1, dtype=float)
        cumulative[0] = 0.0
        cumulative[1:] = np.cumsum(segment_lengths)
        total = cumulative[-1] if cumulative[-1] > 0 else 1.0
        targets = np.linspace(0.0, total, divisions + 1)
        t_equal = np.interp(targets, cumulative, t_dense)
        x_equal = t_equal * width
        y_equal_values: list[float] = []
        for value in t_equal:
            y_equal_values.append(self._trapezoid01(float(value), params))
        y_equal = np.array(y_equal_values, dtype=float) * height
        return x_equal, y_equal

    def _trapezoid01(self, x01: float, params: dict[str, float | int | bool]) -> float:
        """上部幅と曲率の設定を反映した輪郭の高さを、寸法に依存しない比率で求める。

        Args:
            x01: 正規化されたX座標。
            params: UIから渡されたサイン風波形パラメータ。

        Returns:
            float: 0から1の範囲に収まる波形値。
        """
        x = float(np.clip(x01, 0.0, 1.0))
        top = float(np.clip(params.get("flat_top_width", 0.0), 0.0, 1.0))
        curvature = max(1.0e-6, float(params.get("edge_curvature", 0.5)))
        span = float(np.clip(params.get("span", 1.0), 0.0, 1.0))
        center = float(params.get("center", 0.5))
        half = span * 0.5
        center = float(np.clip(center, half, 1.0 - half))
        start = center - half
        end = center + half
        total = end - start
        flat_span = total * top
        edge_width = (total - flat_span) * 0.5
        left_top = start + edge_width
        right_top = end - edge_width

        if x < start:
            return 0.0
        if x < left_top:
            t = 0.0 if edge_width == 0.0 else (x - start) / edge_width
            return float(self._edge_curve(t, curvature))
        if x < right_top:
            return 1.0
        if x < end:
            t = 0.0 if edge_width == 0.0 else (x - right_top) / edge_width
            return float(self._edge_curve(1.0 - t, curvature))
        return 0.0

    @staticmethod
    def _edge_curve(t: float, curvature: float) -> float:
        """曲率の設定から立ち上がりを補間し、山と谷の接続に急な変化を生じさせない。

        Args:
            t: 0から1の補間位置。
            curvature: 曲線の立ち上がりを調整する値。

        Returns:
            float: 滑らかに補間された0から1の値。
        """
        t = float(np.clip(t, 0.0, 1.0))
        curvature = max(1.0e-6, float(curvature))
        power = t ** curvature
        inverse_power = (1.0 - t) ** curvature
        s = power / (power + inverse_power)
        u = s * s * s * (s * (s * 6.0 - 15.0) + 10.0)
        return 0.5 - 0.5 * np.cos(np.pi * u)
