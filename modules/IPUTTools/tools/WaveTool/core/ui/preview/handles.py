"""波形上の操作点と入力値の対応を、描画やマウスイベントから独立させる。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from PySide6 import QtCore

from ...base_shape import WaveShape


@dataclass(frozen=True)
class PreviewHandle:
    """波形上の位置とドラッグ方向を共有する、変更されない操作点。"""

    handle_id: str
    x: float
    y: float
    cursor: QtCore.Qt.CursorShape


class WaveHandleLayout:
    """波形の現在値から操作点を定義し、移動結果を入力値へ変換する。"""

    MIN_DISTANCE: ClassVar[float] = 0.01
    CENTER_SNAP_RATIO: ClassVar[float] = 0.035
    FLAT_START_RATIO: ClassVar[float] = 0.05

    def __init__(self, shape: WaveShape | None, params: dict[str, float | int | bool]) -> None:
        """描画とヒット判定が同じ波形の入力値を参照できるようにする。

        Args:
            shape: プレビュー中の波形。未設定の場合はNone。
            params: 操作点の位置を決める現在の入力値。
        """
        self.shape: WaveShape | None = shape
        self.params: dict[str, float | int | bool] = params

    def parameters(self, handle_id: str, x: float, y: float) -> dict[str, float]:
        """移動した操作点から変更項目だけを返し、他の入力値を維持する。

        Args:
            handle_id: 操作した点の識別子。
            x: 波形座標系の横位置。
            y: 波形座標系の縦位置。

        Returns:
            dict[str, float]: 変更する項目と値。対象がなければ空の辞書。
        """
        if self.shape is None:
            return {}
        if self.shape.name == "rect":
            return self._rect_params_from_handle(handle_id, x, y)
        if self.shape.name == "saw":
            return self._saw_params_from_handle(handle_id, x, y)
        if self.shape.name == "sin":
            return self._sin_params_from_handle(handle_id, x, y)
        return {}

    def points(self) -> list[PreviewHandle]:
        """波形種別と現在値から、移動できる編集点だけを構成する。

        Returns:
            list[PreviewHandle]: 現在の波形で操作できる編集点。
        """
        shape_name = self.shape.name if self.shape is not None else ""
        if shape_name == "rect":
            width_top = float(self.params.get("width_top", 1.0))
            width_bottom = float(self.params.get("width_bottom", 1.0))
            height = float(self.params.get("height", 1.0))
            return [
                PreviewHandle("rect_height", 0.0, height, QtCore.Qt.SizeVerCursor),
                PreviewHandle("rect_top", width_top, height, QtCore.Qt.SizeAllCursor),
                PreviewHandle("rect_bottom", width_top + width_bottom, 0.0, QtCore.Qt.SizeHorCursor),
            ]

        if shape_name == "saw":
            left_slope = float(self.params.get("left_slope", 1.0))
            right_slope = float(self.params.get("right_slope", 1.0))
            height = float(self.params.get("height", 1.0))
            return [
                PreviewHandle("saw_peak", left_slope, height, QtCore.Qt.SizeAllCursor),
                PreviewHandle("saw_end", left_slope + right_slope, 0.0, QtCore.Qt.SizeHorCursor),
            ]

        if shape_name == "sin":
            width = float(self.params.get("width", 3.0))
            height = float(self.params.get("height", 1.0))
            flat_top_width = float(self.params.get("flat_top_width", 0.0))
            handles = [
                PreviewHandle("sin_height", width * 0.5, height, QtCore.Qt.SizeAllCursor),
                PreviewHandle("sin_width", width, 0.0, QtCore.Qt.SizeHorCursor),
            ]
            if flat_top_width > 0.0:
                flat = width * flat_top_width
                handles.append(PreviewHandle("sin_flat_left", (width - flat) * 0.5, height, QtCore.Qt.SizeHorCursor))
                handles.append(PreviewHandle("sin_flat_right", (width + flat) * 0.5, height, QtCore.Qt.SizeHorCursor))
            return handles

        return []

    def _rect_params_from_handle(self, handle_id: str, x: float, y: float) -> dict[str, float]:
        """矩形波の編集点を移動した結果を、正の幅と高さへ制限して返す。

        Args:
            handle_id: 移動した編集点。
            x: 波形座標系の横位置。
            y: 波形座標系の縦位置。

        Returns:
            dict[str, float]: 更新が必要な矩形波の入力値。
        """
        width_top = float(self.params.get("width_top", 1.0))
        min_value = self.MIN_DISTANCE
        if handle_id == "rect_height":
            return {"height": max(min_value, y)}
        if handle_id == "rect_top":
            return {"width_top": max(min_value, x), "height": max(min_value, y)}
        if handle_id == "rect_bottom":
            return {"width_bottom": max(min_value, x - width_top)}
        return {}

    def _saw_params_from_handle(self, handle_id: str, x: float, y: float) -> dict[str, float]:
        """のこぎり波の頂点移動を、左右の幅と高さの更新へ変換する。

        Args:
            handle_id: 移動した編集点。
            x: 波形座標系の横位置。
            y: 波形座標系の縦位置。

        Returns:
            dict[str, float]: 更新が必要なのこぎり波の入力値。
        """
        left_slope = float(self.params.get("left_slope", 1.0))
        min_value = self.MIN_DISTANCE
        if handle_id == "saw_peak":
            return {"left_slope": max(min_value, x), "height": max(min_value, y)}
        if handle_id == "saw_end":
            return {"right_slope": max(min_value, x - left_slope)}
        return {}

    def _sin_params_from_handle(self, handle_id: str, x: float, y: float) -> dict[str, float]:
        """正弦波の編集点を、波幅・高さ・平坦部比率の更新へ変換する。

        Args:
            handle_id: 移動した編集点。
            x: 波形座標系の横位置。
            y: 波形座標系の縦位置。

        Returns:
            dict[str, float]: 更新が必要な正弦波の入力値。
        """
        width = float(self.params.get("width", 3.0))
        min_value = self.MIN_DISTANCE
        if handle_id == "sin_height":
            params = {"height": max(min_value, y)}
            distance_from_center = abs(x - width * 0.5)
            if float(self.params.get("flat_top_width", 0.0)) > 0.0 or distance_from_center > width * self.FLAT_START_RATIO:
                params["flat_top_width"] = self._flat_top_width_from_center_distance(distance_from_center, width)
            return params
        if handle_id == "sin_width":
            return {"width": max(min_value, x)}
        if handle_id in ("sin_flat_left", "sin_flat_right"):
            distance_from_center = abs(x - width * 0.5)
            return {"flat_top_width": self._flat_top_width_from_center_distance(distance_from_center, width)}
        return {}

    @classmethod
    def _flat_top_width_from_center_distance(cls, distance_from_center: float, width: float) -> float:
        """中央近傍では平坦部をゼロにスナップし、離れた位置を波幅に対する比率へ変換する。

        Args:
            distance_from_center: 中央からの横方向距離。
            width: 波形全体の横幅。

        Returns:
            float: 0から1に制限した平坦部の比率。
        """
        min_value = cls.MIN_DISTANCE
        snap_distance = width * cls.CENTER_SNAP_RATIO
        if distance_from_center <= snap_distance:
            return 0.0
        return max(0.0, min(1.0, (distance_from_center * 2.0) / max(min_value, width)))
