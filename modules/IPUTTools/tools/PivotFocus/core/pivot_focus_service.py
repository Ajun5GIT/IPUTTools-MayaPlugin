from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar

from maya import cmds

from .vector_math import Vector3
from .viewport_resolver import PivotFocusViewportResolver, ViewCamera


@dataclass(frozen=True)
class CameraAxes:
    """カメラ行列から取り出した画面基準の Right、Up、Forward 方向を保持する。"""

    right: Vector3
    up: Vector3
    forward: Vector3


@dataclass(frozen=True)
class PivotBounds:
    """選択ピボット群をカメラ基準で見たときの中心と半径情報を保持する。"""

    center: Vector3
    half_width: float
    half_height: float
    half_depth: float


class PivotFocusService:
    """選択 transform の rotate pivot 群が現在のビューに収まるようにカメラを移動する。"""

    default_padding: ClassVar[float] = 1.25
    default_min_view_size: ClassVar[float] = 2.0
    minimum_distance: ClassVar[float] = 1.0e-5
    fallback_distance: ClassVar[float] = 100.0

    @classmethod
    def execute(cls, padding: float | None = None, min_view_size: float | None = None) -> None:
        """現在の選択とアクティブビューを使い、選択ピボット群へ視点を寄せる。

        Args:
            padding: 画面端との余白倍率。None の場合は既定値。
            min_view_size: ピボットが一点に近い場合の最低表示サイズ。None の場合は既定値。
        """
        resolved_padding = padding if padding is not None else cls.default_padding
        resolved_min_view_size = min_view_size if min_view_size is not None else cls.default_min_view_size
        transforms = PivotFocusViewportResolver.selected_transforms()
        if not transforms:
            cmds.warning("Pivot Focus: Select one or more transforms or components.")
            return

        view_camera = PivotFocusViewportResolver.active_view_camera()
        if view_camera is None:
            cmds.warning("Pivot Focus: No active modelPanel camera was found.")
            return

        pivots = cls._pivot_positions(transforms)
        axes = cls._camera_axes(view_camera.transform)
        bounds = cls._pivot_bounds(pivots, axes, resolved_min_view_size)
        if cmds.getAttr(f"{view_camera.shape}.orthographic"):
            cls._focus_orthographic_camera(view_camera, axes, bounds, resolved_padding)
        else:
            cls._focus_perspective_camera(view_camera, axes, bounds, resolved_padding)
        cmds.refresh(force=True)

    @classmethod
    def _pivot_positions(cls, transforms: list[str]) -> list[Vector3]:
        """対象 transform の rotate pivot を Vector3 として集め、中心と範囲計算に渡せる形にする。

        Args:
            transforms: pivot を取得する transform 一覧。

        Returns:
            list[Vector3]: ワールド座標の pivot 一覧。
        """
        pivots: list[Vector3] = []
        for transform in transforms:
            pivots.append(Vector3.from_sequence(PivotFocusViewportResolver.rotate_pivot(transform)))
        return pivots

    @classmethod
    def _camera_axes(cls, camera_transform: str) -> CameraAxes:
        """カメラ transform のワールド行列から、画面上の水平、垂直、視線方向を取得する。

        Args:
            camera_transform: カメラ transform 名。

        Returns:
            CameraAxes: 正規化された画面基準方向。
        """
        matrix = cmds.xform(camera_transform, query=True, worldSpace=True, matrix=True)
        right = Vector3.from_sequence((matrix[0], matrix[1], matrix[2])).normalized()
        up = Vector3.from_sequence((matrix[4], matrix[5], matrix[6])).normalized()
        camera_z = Vector3.from_sequence((matrix[8], matrix[9], matrix[10])).normalized()
        return CameraAxes(right=right, up=up, forward=camera_z.multiply(-1.0))

    @classmethod
    def _pivot_bounds(cls, pivots: list[Vector3], axes: CameraAxes, min_view_size: float) -> PivotBounds:
        """ピボット群の中心と画面基準の広がりを求め、必要なカメラ距離計算の入力を作る。

        Args:
            pivots: 対象 pivot のワールド座標一覧。
            axes: カメラ基準の方向。
            min_view_size: 最低表示サイズ。

        Returns:
            PivotBounds: 中心と半幅、半高、半奥行き。
        """
        center = cls._pivot_center(pivots)
        half_width = 0.0
        half_height = 0.0
        half_depth = 0.0
        for pivot in pivots:
            relative = pivot.subtract(center)
            half_width = max(half_width, abs(relative.dot(axes.right)))
            half_height = max(half_height, abs(relative.dot(axes.up)))
            half_depth = max(half_depth, abs(relative.dot(axes.forward)))
        minimum_half_size = min_view_size * 0.5
        return PivotBounds(center=center, half_width=max(half_width, minimum_half_size), half_height=max(half_height, minimum_half_size), half_depth=half_depth)

    @staticmethod
    def _pivot_center(pivots: list[Vector3]) -> Vector3:
        """複数 pivot の平均点を返し、カメラが注視すべき中心を決める。

        Args:
            pivots: 対象 pivot のワールド座標一覧。

        Returns:
            Vector3: pivot 群の平均座標。
        """
        center = Vector3(0.0, 0.0, 0.0)
        for pivot in pivots:
            center = center.add(pivot)
        return center.multiply(1.0 / len(pivots))

    @classmethod
    def _focus_orthographic_camera(cls, view_camera: ViewCamera, axes: CameraAxes, bounds: PivotBounds, padding: float) -> None:
        """オルソカメラの幅と位置を調整し、ピボット群がビュー内に収まる状態を作る。

        Args:
            view_camera: 対象ビューのカメラ情報。
            axes: カメラ基準の方向。
            bounds: pivot 群の範囲。
            padding: 画面端との余白倍率。
        """
        required_width = max(bounds.half_width * 2.0, bounds.half_height * 2.0 * view_camera.aspect)
        cmds.setAttr(f"{view_camera.shape}.orthographicWidth", required_width * padding)
        current_position = Vector3.from_sequence(cmds.xform(view_camera.transform, query=True, worldSpace=True, translation=True))
        current_to_center = bounds.center.subtract(current_position)
        current_distance = abs(current_to_center.dot(axes.forward))
        if current_distance < cls.minimum_distance:
            current_distance = cls.fallback_distance
        new_position = bounds.center.subtract(axes.forward.multiply(current_distance))
        cmds.xform(view_camera.transform, worldSpace=True, translation=new_position.to_list())
        cls._set_center_of_interest(view_camera.shape, current_distance)

    @classmethod
    def _focus_perspective_camera(cls, view_camera: ViewCamera, axes: CameraAxes, bounds: PivotBounds, padding: float) -> None:
        """パースカメラを必要距離まで引き、選択ピボット群が画角内へ入る状態を作る。

        Args:
            view_camera: 対象ビューのカメラ情報。
            axes: カメラ基準の方向。
            bounds: pivot 群の範囲。
            padding: 画面端との余白倍率。
        """
        horizontal_fov = cmds.camera(view_camera.shape, query=True, horizontalFieldOfView=True)
        horizontal_fov_rad = math.radians(horizontal_fov)
        vertical_fov_rad = 2.0 * math.atan(math.tan(horizontal_fov_rad * 0.5) / view_camera.aspect)
        distance_x = bounds.half_width / math.tan(horizontal_fov_rad * 0.5)
        distance_y = bounds.half_height / math.tan(vertical_fov_rad * 0.5)
        distance = (max(distance_x, distance_y) + bounds.half_depth) * padding
        new_position = bounds.center.subtract(axes.forward.multiply(distance))
        cmds.xform(view_camera.transform, worldSpace=True, translation=new_position.to_list())
        cls._set_center_of_interest(view_camera.shape, distance)

    @staticmethod
    def _set_center_of_interest(camera_shape: str, distance: float) -> None:
        """カメラ操作後のタンブル中心が pivot 群付近になるよう centerOfInterest を更新する。

        Args:
            camera_shape: centerOfInterest を持つ camera shape。
            distance: 設定する注視距離。
        """
        attribute = f"{camera_shape}.centerOfInterest"
        if cmds.objExists(attribute):
            cmds.setAttr(attribute, distance)
