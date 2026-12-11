"""入力精度・シーン単位・初期寸法を幅制約へ変換する。Qtには依存しない。"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import TYPE_CHECKING

import maya.api.OpenMaya as om

from .settings import ArchiboltSettings
from .width_limits import maximum_width

if TYPE_CHECKING:
    from .preview import ArchiboltPreviewManager

WIDTH_DECIMALS = 6
WIDTH_QUANTUM = 10.0 ** -WIDTH_DECIMALS
MAX_DISTANCE = 1000000.0
MAX_FRACTION = .99
INITIAL_FRACTION = .1


@dataclass(frozen=True)
class WidthRanges:
    """入力の表示値と、互いの幅を保って編集できる上限を保持する。"""
    values: tuple[float, float]
    maxima: tuple[float, float]


class WidthInputService:
    """数値ウィジェットを知らずに、メッシュ寸法から入力範囲を決める。"""

    def __init__(self, model: ArchiboltPreviewManager) -> None:
        """幅制約を提供するModelを受け取り、入力単位への変換に使用する。"""
        self._model: ArchiboltPreviewManager = model

    @staticmethod
    def _floor(value: float) -> float:
        """小数6桁の丸めで上限を超えない値に切り下げる。"""
        return math.floor(value * 10 ** WIDTH_DECIMALS + 1.e-7) * WIDTH_QUANTUM

    @staticmethod
    def _unit_cm() -> float:
        """現在のUIの長さ単位をMaya内部のcmへ変換する倍率を返す。"""
        return om.MDistance(1.0, om.MDistance.uiUnit()).asCentimeters()

    def ranges(self, settings: ArchiboltSettings, edited_side: int | None = None) -> WidthRanges:
        """精度内で安全な幅と上限を返す。作成できない極小面は通知する。

        Args:
            settings: 現在の入力値と距離モード。
            edited_side: 反対側を固定する場合の変更側。未指定なら両幅を制限する。

        Returns:
            表示に使用できる幅と、それぞれの可動上限。

        Raises:
            RuntimeError: 入力精度では表現できない狭い面の場合。
        """
        safe = self._model.clamp_settings(settings, edited_side)
        constraints = self._model.width_constraints(settings)
        ceiling = MAX_DISTANCE if settings.uniform_width else MAX_FRACTION
        a, b = self._floor(safe.face_a_offset), self._floor(safe.face_b_offset)
        if min(a, b) < WIDTH_QUANTUM:
            raise RuntimeError("The selected faces are too narrow for the input precision.")
        maxima = (self._floor(maximum_width(0, b, constraints, ceiling)), self._floor(maximum_width(1, a, constraints, ceiling)))
        return WidthRanges((a, b), maxima)

    def initial_values(self, uniform: bool) -> tuple[float, float]:
        """初期値だけを隣接面の寸法の10%にし、以後は実距離で編集できるようにする。"""
        spans = self._model.relative_spans_cm()
        values = []
        for minimum, _maximum in spans:
            values.append(INITIAL_FRACTION * minimum / self._unit_cm() if uniform else INITIAL_FRACTION)
        return values[0], values[1]

    def drag_scales(self, uniform: bool, multiplier: float) -> tuple[float, float]:
        """異なる大きさのメッシュでも同じ操作量で変化が見える倍率を返す。"""
        spans = self._model.relative_spans_cm()
        scales = []
        for minimum, _maximum in spans:
            scales.append((minimum / self._unit_cm() if uniform else 1.0) * multiplier)
        return scales[0], scales[1]
