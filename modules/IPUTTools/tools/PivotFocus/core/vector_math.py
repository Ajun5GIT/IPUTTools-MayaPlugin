from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class Vector3:
    """Maya から受け取る 3 要素座標を、意図が分かる演算単位として扱う値オブジェクト。"""

    epsilon: ClassVar[float] = 1.0e-8

    x: float
    y: float
    z: float

    @classmethod
    def from_sequence(cls, values: list[float] | tuple[float, float, float]) -> "Vector3":
        """Maya コマンドが返す配列から Vector3 を作り、以降の計算を型付きで扱えるようにする。

        Args:
            values: X、Y、Z の順に並ぶ数値配列。

        Returns:
            Vector3: 3 要素を float 化した座標。
        """
        return cls(float(values[0]), float(values[1]), float(values[2]))

    def add(self, other: "Vector3") -> "Vector3":
        """2 つの座標または方向を足し、中心計算などに使える合成ベクトルを返す。

        Args:
            other: 加算する Vector3。

        Returns:
            Vector3: 加算結果。
        """
        return Vector3(self.x + other.x, self.y + other.y, self.z + other.z)

    def subtract(self, other: "Vector3") -> "Vector3":
        """2 つの座標の差を取り、基準点から見た相対方向を得る。

        Args:
            other: 減算する Vector3。

        Returns:
            Vector3: 減算結果。
        """
        return Vector3(self.x - other.x, self.y - other.y, self.z - other.z)

    def multiply(self, scale: float) -> "Vector3":
        """方向や座標を指定倍率で伸縮し、距離計算後のカメラ位置算出に使う。

        Args:
            scale: 乗算する倍率。

        Returns:
            Vector3: 乗算結果。
        """
        return Vector3(self.x * scale, self.y * scale, self.z * scale)

    def dot(self, other: "Vector3") -> float:
        """2 つの方向の内積を返し、カメラ軸上の距離成分を求められるようにする。

        Args:
            other: 内積を取る Vector3。

        Returns:
            float: 内積値。
        """
        return (self.x * other.x) + (self.y * other.y) + (self.z * other.z)

    def length(self) -> float:
        """ベクトルの長さを返し、正規化や距離比較の基準にする。

        Returns:
            float: ベクトル長。
        """
        return math.sqrt(self.dot(self))

    def normalized(self) -> "Vector3":
        """ゼロ長を避けながら単位方向を返し、カメラ行列から安定した軸方向を得る。

        Returns:
            Vector3: 正規化された方向。長さが不足する場合はゼロベクトル。
        """
        length = self.length()
        if length <= self.epsilon:
            return Vector3(0.0, 0.0, 0.0)
        return Vector3(self.x / length, self.y / length, self.z / length)

    def to_list(self) -> list[float]:
        """Maya コマンドへ渡せる list 形式に戻す。

        Returns:
            list[float]: X、Y、Z の順に並ぶ座標。
        """
        return [self.x, self.y, self.z]
