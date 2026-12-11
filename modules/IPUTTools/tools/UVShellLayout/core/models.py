"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

import math
from collections.abc import Mapping
from types import MappingProxyType
from dataclasses import dataclass, field
from typing import ClassVar, Iterable, Literal, Sequence

import maya.api.OpenMaya as om

AxisName = Literal["X", "Y", "Z"]
DirectionSign = Literal["+", "-"]
Vector3 = tuple[float, float, float]


@dataclass(frozen=True)
class ToolSettings:
    """画面の寸法、描画制御、計算の許容値を保持する。
    """

    window_object_name: str = "AJ_UVShellLayoutFast"
    command_epsilon: float = 1.0e-10
    orient_epsilon: float = 1.0e-6
    suspend_refresh: bool = True
    refresh_texture_editor: bool = True
    verbose: bool = True


@dataclass(frozen=True)
class LayoutOptions:
    """一回の配置操作で選択した並び順・向き・間隔を保持する。
    """

    mesh_name: str | None = None
    world_order: bool = False
    sort_axis: AxisName = "X"
    sort_sign: DirectionSign = "+"
    view_axis: AxisName = "Z"
    view_sign: DirectionSign = "-"
    orient: bool = False
    padding: float = 0.005
    uv_set: str = "map1"


@dataclass
class UVBounds:
    """シェルを囲むUV範囲と、配置に必要な寸法・中心を提供する。
    """

    min_u: float
    min_v: float
    max_u: float
    max_v: float

    @property
    def width(self) -> float:
        """シェルの横方向の占有量を、配置時の次の開始位置の計算に使う。

        Returns:
            float: U方向の範囲幅。
        """

        return self.max_u - self.min_u

    @property
    def height(self) -> float:
        """シェルの縦方向の占有量を、範囲や向きの評価に使う。

        Returns:
            float: V方向の範囲幅。
        """

        return self.max_v - self.min_v

    @property
    def center_u(self) -> float:
        """シェルの回転や整列に使う横方向の範囲中心を返す。

        Returns:
            float: U方向の範囲中心。
        """

        return (self.min_u + self.max_u) * 0.5

    @property
    def center_v(self) -> float:
        """シェルの回転や整列に使う縦方向の範囲中心を返す。

        Returns:
            float: V方向の範囲中心。
        """

        return (self.min_v + self.max_v) * 0.5

    @classmethod
    def from_indices(cls, uv_indices: Iterable[int], uv_positions: Sequence[tuple[float, float]]) -> UVBounds | None:
        """指定UVだけを囲む範囲を求め、シェルのサイズと中心を算出可能にする。

        Args:
            uv_indices: 処理対象のUV番号。
            uv_positions: UV番号順のU・V座標。

        Returns:
            UVBounds | None: 対象UVの範囲。有効な座標がない場合はNone。
        """

        min_u = math.inf
        min_v = math.inf
        max_u = -math.inf
        max_v = -math.inf

        for index in uv_indices:
            if index < 0 or index >= len(uv_positions):
                continue

            u, v = uv_positions[index]
            min_u = min(min_u, u)
            min_v = min(min_v, v)
            max_u = max(max_u, u)
            max_v = max(max_v, v)

        if min_u == math.inf:
            return None

        return cls(min_u=min_u, min_v=min_v, max_u=max_u, max_v=max_v)


class GeometryUtil:
    """ワールド方向とUV平面の対応を、シーン編集なしで計算する。
    """

    AXIS_INDEX: ClassVar[Mapping[str, int]] = MappingProxyType({'X': 0, 'Y': 1, 'Z': 2})

    @staticmethod
    def direction_vector(axis: str, sign: str) -> Vector3:
        """軸名と符号を、ワールド方向の評価に使う単位ベクトルへ変換する。

        Args:
            axis: 評価するワールド軸。X、Y、Zのいずれか。
            sign: 軸方向の符号。+または-。

        Returns:
            Vector3: 指定したワールド方向の単位ベクトル。
        """

        vector = [0.0, 0.0, 0.0]
        vector[GeometryUtil.AXIS_INDEX.get(axis, 1)] = -1.0 if sign == "-" else 1.0
        return vector[0], vector[1], vector[2]

    @staticmethod
    def triangle_area2(p0: om.MPoint, p1: om.MPoint, p2: om.MPoint) -> float:
        """三角形の面積に比例する重みを求め、形状の分割数に偏らない集計に使う。

        Args:
            p0: 三角形の一つ目のワールド座標。
            p1: 三角形の二つ目のワールド座標。
            p2: 三角形の三つ目のワールド座標。

        Returns:
            float: 三角形の面積の二倍。
        """

        e1x = p1.x - p0.x
        e1y = p1.y - p0.y
        e1z = p1.z - p0.z
        e2x = p2.x - p0.x
        e2y = p2.y - p0.y
        e2z = p2.z - p0.z

        cross_x = e1y * e2z - e1z * e2y
        cross_y = e1z * e2x - e1x * e2z
        cross_z = e1x * e2y - e1y * e2x
        return math.sqrt(cross_x * cross_x + cross_y * cross_y + cross_z * cross_z)

    @staticmethod
    def scalar_value(point: om.MPoint, axis: AxisName, sign: DirectionSign) -> float:
        """ワールド位置を指定軸方向へ射影し、その方向の前後関係を比較する。

        Args:
            point: 評価するワールド座標。
            axis: 評価するワールド軸。X、Y、Zのいずれか。
            sign: 軸方向の符号。+または-。

        Returns:
            float: 符号付きの軸方向座標。
        """

        axis_index = GeometryUtil.AXIS_INDEX.get(axis, 1)
        value = (point.x, point.y, point.z)[axis_index]
        return -value if sign == "-" else value

    @staticmethod
    def view_right_direction(view_axis: AxisName, view_sign: DirectionSign) -> tuple[AxisName, DirectionSign]:
        """視線方向から画面右方向に対応するワールド軸を取得する。

        Args:
            view_axis: アーティストが見ている方向の軸名。
            view_sign: アーティストが見ている方向の符号。

        Returns:
            tuple[AxisName, DirectionSign] : 画面右方向として扱うワールド軸と符号。
        """
        if view_axis == "Z" and view_sign == "-":
            return "X", "+"
        if view_axis == "Z" and view_sign == "+":
            return "X", "-"
        if view_axis == "X" and view_sign == "+":
            return "Z", "+"
        if view_axis == "X" and view_sign == "-":
            return "Z", "-"
        if view_axis == "Y" and view_sign == "+":
            return "X", "+"
        return "X", "-"

    @staticmethod
    def project_height_gradient_to_uv(p0: om.MPoint, p1: om.MPoint, p2: om.MPoint, uv0: tuple[float, float], uv1: tuple[float, float], uv2: tuple[float, float], axis: AxisName, sign: DirectionSign) -> tuple[float, float, float] | None:
        """ワールド軸の増加方向をUV平面へ写し、シェルの向き合わせに使う。

        Args:
            p0: 三角形の一つ目のワールド座標。
            p1: 三角形の二つ目のワールド座標。
            p2: 三角形の三つ目のワールド座標。
            uv0: 一つ目の頂点に対応するUV座標。
            uv1: 二つ目の頂点に対応するUV座標。
            uv2: 三つ目の頂点に対応するUV座標。
            axis: 評価するワールド軸。X、Y、Zのいずれか。
            sign: 軸方向の符号。+または-。

        Returns:
            tuple[float, float, float] | None: UV上の勾配U・Vと面積重み。退化した三角形ではNone。
        """

        u0, v0 = uv0
        u1, v1 = uv1
        u2, v2 = uv2
        s0 = GeometryUtil.scalar_value(p0, axis, sign)
        s1 = GeometryUtil.scalar_value(p1, axis, sign)
        s2 = GeometryUtil.scalar_value(p2, axis, sign)

        du1 = u1 - u0
        dv1 = v1 - v0
        du2 = u2 - u0
        dv2 = v2 - v0
        ds1 = s1 - s0
        ds2 = s2 - s0

        det_uv = du1 * dv2 - du2 * dv1
        if abs(det_uv) < 1.0e-12:
            return None

        gradient_u = (ds1 * dv2 - ds2 * dv1) / det_uv
        gradient_v = (du1 * ds2 - du2 * ds1) / det_uv
        if math.hypot(gradient_u, gradient_v) < 1.0e-12:
            return None

        weight = GeometryUtil.triangle_area2(p0, p1, p2)
        if weight < 1.0e-12:
            return None

        return gradient_u, gradient_v, weight


@dataclass
class ShellRecord:
    """一つのシェルに属する面・UV・位置・方向の集計結果を保持する。
    """

    shell_id: int
    uv_indices: set[int] = field(default_factory=set)
    face_indices: set[int] = field(default_factory=set)
    bounds: UVBounds | None = None
    average_u: float = 0.0
    average_v: float = 0.0
    world_x_sum: float = 0.0
    world_y_sum: float = 0.0
    world_z_sum: float = 0.0
    world_weight: float = 0.0
    u_align_samples: dict[int, tuple[float, float, float]] = field(default_factory=dict)
    v_align_samples: dict[int, tuple[float, float, float]] = field(default_factory=dict)

    def refresh_uv_stats(self, uv_positions: Sequence[tuple[float, float]]) -> bool:
        """現在のUV位置から範囲と平均位置を更新し、変形後のシェル配置に反映する。

        Args:
            uv_positions: UV番号順のU・V座標。

        Returns:
            bool: 有効なUVを集計できた場合はTrue。
        """

        self.bounds = UVBounds.from_indices(self.uv_indices, uv_positions)
        if self.bounds is None:
            return False

        total_u = 0.0
        total_v = 0.0
        count = 0

        for index in self.uv_indices:
            if index < 0 or index >= len(uv_positions):
                continue

            u, v = uv_positions[index]
            total_u += u
            total_v += v
            count += 1

        if count == 0:
            return False

        self.average_u = total_u / count
        self.average_v = total_v / count
        return True

    def add_world_triangle(self, p0: om.MPoint, p1: om.MPoint, p2: om.MPoint) -> float:
        """三角形の面積で重心を重み付けし、シェルのワールド位置へ加算する。

        Args:
            p0: 三角形の一つ目のワールド座標。
            p1: 三角形の二つ目のワールド座標。
            p2: 三角形の三つ目のワールド座標。

        Returns:
            float: 今回加算した重み。三角形面積の二倍。
        """

        area2 = GeometryUtil.triangle_area2(p0, p1, p2)
        if area2 <= 1.0e-20:
            return 0.0

        centroid_x = (p0.x + p1.x + p2.x) / 3.0
        centroid_y = (p0.y + p1.y + p2.y) / 3.0
        centroid_z = (p0.z + p1.z + p2.z) / 3.0

        self.world_x_sum += centroid_x * area2
        self.world_y_sum += centroid_y * area2
        self.world_z_sum += centroid_z * area2
        self.world_weight += area2
        return area2

    def add_height_sample(self, uv_index: int, point: om.MPoint, uv: tuple[float, float], axis: AxisName, sign: DirectionSign, target: Literal["U", "V"]) -> None:
        """ワールド方向とUV位置の対応を保存し、極端な頂点一つに依存せず向きを求める。

        Args:
            uv_index: 対応するUV番号。
            point: 評価するワールド座標。
            uv: 対応するUV座標。
            axis: 評価するワールド軸。X、Y、Zのいずれか。
            sign: 軸方向の符号。+または-。
            target: 向きを蓄積するUV軸。UまたはV。
        """

        axis_index = GeometryUtil.AXIS_INDEX.get(axis, 1)
        sign_mul = -1.0 if sign == "-" else 1.0
        world_value = (point.x, point.y, point.z)[axis_index] * sign_mul
        sample = (world_value, uv[0], uv[1])

        if target == "U":
            self.u_align_samples[uv_index] = sample
        else:
            self.v_align_samples[uv_index] = sample

    def world_centroid(self) -> Vector3:
        """面積で重み付けした中心を返し、ワールド上の並び順を判定する。

        Returns:
            Vector3: ワールド座標の重心。面積がない場合はゼロ。
        """

        if self.world_weight <= 0.0:
            return 0.0, 0.0, 0.0

        return (
            self.world_x_sum / self.world_weight,
            self.world_y_sum / self.world_weight,
            self.world_z_sum / self.world_weight,
        )

    @property
    def pivot_u(self) -> float:
        """シェル回転の横方向の基準位置を、範囲中心または平均座標から選ぶ。

        Returns:
            float: 回転・整列に使うU座標。
        """

        return self.bounds.center_u if self.bounds is not None else self.average_u

    @property
    def pivot_v(self) -> float:
        """シェル回転の縦方向の基準位置を、範囲中心または平均座標から選ぶ。

        Returns:
            float: 回転・整列に使うV座標。
        """

        return self.bounds.center_v if self.bounds is not None else self.average_v

    def u_align_angle(self, epsilon: float) -> float:
        """ワールド方向の増加がUVの右向きになるよう、シェルの回転量を求める。

        Args:
            epsilon: 方向を有効と判断する数値許容値。

        Returns:
            float: U方向へ揃えるラジアン角度。判定できない場合はゼロ。
        """

        direction = self._height_direction_from_samples(self.u_align_samples, epsilon)
        if direction is None:
            return 0.0

        dir_u, dir_v = direction
        return -math.atan2(dir_v, dir_u)

    def v_align_angle(self, epsilon: float) -> float:
        """ワールド方向の増加がUVの上向きになるよう、シェルの回転量を求める。

        Args:
            epsilon: 方向を有効と判断する数値許容値。

        Returns:
            float: V方向へ揃えるラジアン角度。判定できない場合はゼロ。
        """

        direction = self._height_direction_from_samples(self.v_align_samples, epsilon)
        if direction is None:
            return 0.0

        dir_u, dir_v = direction
        return math.atan2(dir_u, dir_v)

    @staticmethod
    def _height_direction_from_samples(samples: dict[int, tuple[float, float, float]], epsilon: float) -> tuple[float, float] | None:
        """低い側と高い側のUV群の平均位置を比較し、ワールド方向のUV上の向きを求める。

        Args:
            samples: ワールド軸方向の値とUV座標の対応。
            epsilon: 方向を有効と判断する数値許容値。

        Returns:
            tuple[float, float] | None: UV平面上の単位方向。判断できない場合はNone。
        """

        values = sorted(samples.values(), key=lambda item: item[0])
        if len(values) < 2:
            return None

        edge_count = max(3, int(len(values) * 0.15))
        edge_count = min(edge_count, max(1, len(values) // 2))

        low_values = values[:edge_count]
        high_values = values[-edge_count:]

        low_u_total = 0.0
        low_v_total = 0.0
        for item in low_values:
            low_u_total += item[1]
            low_v_total += item[2]
        high_u_total = 0.0
        high_v_total = 0.0
        for item in high_values:
            high_u_total += item[1]
            high_v_total += item[2]
        low_u = low_u_total / len(low_values)
        low_v = low_v_total / len(low_values)
        high_u = high_u_total / len(high_values)
        high_v = high_v_total / len(high_values)

        dir_u = high_u - low_u
        dir_v = high_v - low_v
        length = math.hypot(dir_u, dir_v)
        if length < epsilon:
            return None

        return dir_u / length, dir_v / length
