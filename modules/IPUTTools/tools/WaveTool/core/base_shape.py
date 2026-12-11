"""プレビューとメッシュ生成で共有する波形座標計算の契約を定義する。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar


class WaveShape(ABC):
    """波形ごとの座標計算とユニット幅を共通の契約へまとめる。"""

    name: ClassVar[str] = 'wave'


    @abstractmethod
    def unit_points(self, params: dict[str, float | int | bool]) -> list[tuple[float, float]]:
        """プレビューとメッシュ生成が同じ輪郭を使えるよう、一周期の点列を定義する。

        Args:
            params: UIから渡された波形パラメータ。

        Returns:
            list[tuple[float, float]]: X、Y座標の制御点リスト。
        """
        raise NotImplementedError

    @abstractmethod
    def unit_length(self, params: dict[str, float | int | bool]) -> float:
        """複数ユニットを途切れず接続するため、次の周期を配置するX方向の間隔を示す。

        Args:
            params: UIから渡された波形パラメータ。

        Returns:
            float: 1ユニット分の長さ。
        """
        raise NotImplementedError
