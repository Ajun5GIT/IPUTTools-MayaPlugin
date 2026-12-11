"""波形の座標を分割計算し、シーンに触れず完成したメッシュデータを作る。"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import ClassVar

import maya.api.OpenMaya as om

from .base_shape import WaveShape


@dataclass(frozen=True)
class WaveResult:
    """形状と対応する入力値を一緒に反映するための完成データ。"""

    data: om.MObject
    params: dict[str, float | int | bool]
    kind: str


class WaveMeshBuilder:
    """ユニット数や分割数が変わっても一つのshapeへ反映できる形状を作る。"""

    BATCH_SIZE: ClassVar[int] = 256

    def __init__(self, shape: WaveShape, params: dict[str, float | int | bool]) -> None:
        """生成中に入力値が変化しないよう要求を複製する。

        Args:
            shape: 座標計算だけを担当する波形クラス。
            params: この要求で使用する入力値。
        """
        self._shape: WaveShape = shape
        self._params: dict[str, float | int | bool] = dict(params)

    def prepare(self) -> Generator[None, None, WaveResult]:
        """処理の区切りで入力へ制御を返し、完成データだけを返す。

        Returns:
            Generator[None, None, WaveResult]: 途中で中止できるメッシュ生成処理。
        """
        profile = self._profile()
        count = len(profile)
        depth = float(self._params.get("depth", 1.0))
        rows = max(1, int(self._params.get("sy_divisions", 1)))
        points = om.MPointArray()
        us: list[float] = []
        vs: list[float] = []
        for row in range(rows + 1):
            for column, (x, y) in enumerate(profile):
                points.append(om.MPoint(x, y, depth * (0.5 - row / rows)))
                us.append(column / (count - 1))
                vs.append(1.0 - row / rows)
                if len(points) % self.BATCH_SIZE == 0:
                    yield
        counts: list[int] = []
        connects: list[int] = []
        for row in range(rows):
            for column in range(count - 1):
                index = row * count + column
                counts.append(4)
                connects.extend((index, index + 1, index + count + 1, index + count))
                if len(counts) % self.BATCH_SIZE == 0:
                    yield
        data = om.MFnMeshData().create()
        mesh = om.MFnMesh()
        mesh.create(points, counts, connects, parent=data)
        mesh.setUVs(us, vs)
        mesh.assignUVs(counts, connects)
        smooth = self._shape.name == "sin"
        for edge in range(mesh.numEdges):
            mesh.setEdgeSmoothing(edge, smooth)
            if edge % self.BATCH_SIZE == 0:
                yield
        mesh.cleanupEdgeSmoothing()
        return WaveResult(data, self._params, self._shape.name)

    def _profile(self) -> list[tuple[float, float]]:
        """従来の矩形波終端と中央配置を維持して全ユニットの座標を展開する。

        Returns:
            list[tuple[float, float]]: メッシュの一辺を構成するX・Y座標。
        """
        unit = self._shape.unit_points(self._params)
        length = self._shape.unit_length(self._params)
        units = int(self._params.get("units", 1))
        left = -length * units * 0.5
        bottom = -float(self._params.get("height", 1.0)) * 0.5
        points: list[tuple[float, float]] = []
        for index in range(units):
            for offset, (x, y) in enumerate(unit):
                if index < units - 1 and offset == len(unit) - 1:
                    continue
                points.append((left + index * length + x, bottom + y))
        if self._shape.name == "rect" and bool(self._params.get("close_end", True)):
            points.pop()
        if len(points) < 2:
            raise ValueError("波形を生成するための頂点が不足しています。")
        return points
