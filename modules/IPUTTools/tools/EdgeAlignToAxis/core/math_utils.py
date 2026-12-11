"""EdgeAlignToAxis の行列計算とベクトル計算を扱う。"""

from __future__ import annotations

import math
from collections.abc import Mapping
from types import MappingProxyType
from typing import ClassVar

import maya.api.OpenMaya as om2


class MathUtils:
    """エッジ方向をワールド軸へ合わせるための数学処理をまとめる。"""

    EPSILON: ClassVar[float] = 1.0e-8
    ANGLE_EPSILON_DEG: ClassVar[float] = 1.0e-4
    AXIS_VECTORS: ClassVar[Mapping[str, tuple[float, float, float]]] = MappingProxyType({
        "X": (1.0, 0.0, 0.0),
        "Y": (0.0, 1.0, 0.0),
        "Z": (0.0, 0.0, 1.0),
    })

    @classmethod
    def matrix_to_list(cls, matrix: om2.MMatrix) -> list[float]:
        """
        Maya API の行列を cmds.xform に渡せる形式へ変換する。

        Args:
            matrix: 変換する Maya API 行列。

        Returns:
            list[float]: 16 要素の行列リスト。
        """
        values: list[float] = []
        for index in range(16):
            values.append(float(matrix[index]))
        return values

    @classmethod
    def create_translation_matrix(cls, x: float, y: float, z: float) -> om2.MMatrix:
        """
        指定量だけ移動するための変換行列を生成する。

        Args:
            x: X 方向の移動量。
            y: Y 方向の移動量。
            z: Z 方向の移動量。

        Returns:
            om2.MMatrix: 生成した移動行列。
        """
        return om2.MMatrix([1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, x, y, z, 1.0])

    @classmethod
    def get_axis_vector(cls, axis_name: str, negative: bool = False) -> om2.MVector:
        """
        軸名と符号から、整列先となるワールド軸ベクトルを取得する。

        Args:
            axis_name: X、Y、Z のいずれか。
            negative: 負方向を使用する場合は True。

        Returns:
            om2.MVector: 対象のワールド軸ベクトル。
        """
        if axis_name not in cls.AXIS_VECTORS:
            raise ValueError("axis_name must be X, Y, or Z.")
        return om2.MVector(cls.AXIS_VECTORS[axis_name]) * (-1.0 if negative else 1.0)

    @classmethod
    def safe_normal(cls, vector: om2.MVector) -> om2.MVector | None:
        """
        長さが十分なベクトルだけを正規化し、無効な方向を呼び出し元で判定できるようにする。

        Args:
            vector: 正規化するベクトル。

        Returns:
            om2.MVector | None: 正規化後のベクトル。短すぎる場合は None。
        """
        if vector.length() < cls.EPSILON:
            return None
        result = om2.MVector(vector)
        result.normalize()
        return result

    @classmethod
    def angle_degrees(cls, a: om2.MVector, b: om2.MVector) -> float:
        """
        2 つの方向ベクトルの角度を度数で求め、整列誤差の表示に利用する。

        Args:
            a: 1 つ目のベクトル。
            b: 2 つ目のベクトル。

        Returns:
            float: 角度。計算できない場合は 0.0。
        """
        an = cls.safe_normal(a)
        bn = cls.safe_normal(b)
        if an is None or bn is None:
            return 0.0
        dot = max(-1.0, min(1.0, float(an * bn)))
        return math.degrees(math.acos(dot))

    @classmethod
    def project_onto_plane(cls, vector: om2.MVector, normal: om2.MVector) -> om2.MVector:
        """
        ベクトルから法線方向の成分を除き、平面上で扱える方向を得る。

        Args:
            vector: 投影するベクトル。
            normal: 平面法線。

        Returns:
            om2.MVector: 投影後のベクトル。
        """
        return vector - normal * float(vector * normal)

    @classmethod
    def basis_matrix_from_rows(cls, x_axis: om2.MVector, y_axis: om2.MVector, z_axis: om2.MVector) -> om2.MMatrix:
        """
        行ベクトルを基底として持つ Maya API 行列を生成する。

        Args:
            x_axis: X 行に入れる基底ベクトル。
            y_axis: Y 行に入れる基底ベクトル。
            z_axis: Z 行に入れる基底ベクトル。

        Returns:
            om2.MMatrix: 生成した基底行列。
        """
        return om2.MMatrix([x_axis.x, x_axis.y, x_axis.z, 0.0, y_axis.x, y_axis.y, y_axis.z, 0.0, z_axis.x, z_axis.y, z_axis.z, 0.0, 0.0, 0.0, 0.0, 1.0])

    @classmethod
    def build_orthonormal_basis(cls, primary_vec: om2.MVector, secondary_vec: om2.MVector) -> tuple[om2.MVector, om2.MVector, om2.MVector]:
        """
        2 本のエッジ方向から直交基底を作り、回転計算に使える安定した座標系を得る。

        Args:
            primary_vec: 主方向のベクトル。
            secondary_vec: 副方向のベクトル。

        Returns:
            tuple[om2.MVector, om2.MVector, om2.MVector]: X、Y、Z の直交基底。
        """
        x_axis = cls.safe_normal(primary_vec)
        if x_axis is None:
            raise RuntimeError("Primary edge is too short.")
        y_raw = cls.project_onto_plane(secondary_vec, x_axis)
        y_axis = cls.safe_normal(y_raw)
        if y_axis is None:
            raise RuntimeError("Primary edge and Secondary edge are parallel or nearly parallel.")
        z_axis = cls.safe_normal(x_axis ^ y_axis)
        if z_axis is None:
            raise RuntimeError("Could not build basis from selected edges.")
        y_axis = cls.safe_normal(z_axis ^ x_axis)
        if y_axis is None:
            raise RuntimeError("Could not rebuild orthogonal basis.")
        return x_axis, y_axis, z_axis

    @classmethod
    def calc_row_vector_rotation_from_basis(cls, source_basis: tuple[om2.MVector, om2.MVector, om2.MVector], target_basis: tuple[om2.MVector, om2.MVector, om2.MVector]) -> om2.MMatrix:
        """
        行ベクトル基底同士の差分から、source を target に合わせる回転行列を求める。

        Args:
            source_basis: 変換元の直交基底。
            target_basis: 変換先の直交基底。

        Returns:
            om2.MMatrix: 回転行列。
        """
        source_matrix = cls.basis_matrix_from_rows(*source_basis)
        target_matrix = cls.basis_matrix_from_rows(*target_basis)
        return source_matrix.inverse() * target_matrix
