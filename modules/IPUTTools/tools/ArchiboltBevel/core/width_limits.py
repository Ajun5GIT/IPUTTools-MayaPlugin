"""Face A/Bの可動範囲。入力値と生成時の幅に同じ制約を使う。"""
from __future__ import annotations

import math

OVERLAP_LIMIT = 0.98


def validate_widths(a: float, b: float) -> None:
    """非有限値やゼロ幅を反映前に拒否し、無効な座標を作らない。"""
    if not math.isfinite(a) or not math.isfinite(b):
        raise ValueError("Bevel widths must be finite.")
    if a <= 0.0 or b <= 0.0:
        raise RuntimeError("Bevel widths must be greater than zero.")


def maximum_width(side: int, other: float, constraints: list[tuple[float, float]], ceiling: float) -> float:
    """反対側の幅を固定したまま、すべての隣接面で作成できる最大値を返す。

    Args:
        side: 上限を求める側。0がA、1がB。
        other: 固定する反対側の幅。
        constraints: 両側の幅に掛ける衝突制約の係数。
        ceiling: 距離モードに応じた数値上限。

    Returns:
        制約内の最大幅。余裕がない場合は0。
    """
    maximum = ceiling
    for a, b in constraints:
        coefficient, opposite = (a, b) if side == 0 else (b, a)
        if coefficient > 0.0:
            maximum = min(maximum, (OVERLAP_LIMIT - opposite * other) / coefficient)
    return max(0.0, maximum)


def clamp_widths(a: float, b: float, constraints: list[tuple[float, float]], ceiling: float, edited_side: int | None = None) -> tuple[float, float]:
    """制約に収まる幅を返し、変更側未指定の場合は両幅の比率を保って縮める。

    Args:
        a: Face Aの入力幅。
        b: Face Bの入力幅。
        constraints: 両側の幅に掛ける衝突制約の係数。
        ceiling: 距離モードに応じた数値上限。
        edited_side: 反対側を固定する場合の変更側。0がA、1がB。

    Returns:
        制約内に収まるFace A/Bの幅。
    """
    validate_widths(a, b)
    a, b = min(a, ceiling), min(b, ceiling)
    if edited_side == 0:
        return min(a, maximum_width(0, b, constraints, ceiling)), b
    if edited_side == 1:
        return a, min(b, maximum_width(1, a, constraints, ceiling))
    scale = 1.0
    for ca, cb in constraints:
        total = ca * a + cb * b
        if total > 0.0:
            scale = min(scale, OVERLAP_LIMIT / total)
    return a * scale, b * scale
