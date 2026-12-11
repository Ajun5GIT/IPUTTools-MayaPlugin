"""次回起動や別シーンでも使うドラッグ操作の設定。"""
from __future__ import annotations

import maya.cmds as cmds
import math

DRAG_MULTIPLIER_VAR = "IPUT_ArchiboltBevel_dragMultiplier"


def drag_multiplier() -> float:
    """保存倍率を再利用し、不正なoptionVarは既定値へ修復して通知する。"""
    if not cmds.optionVar(exists=DRAG_MULTIPLIER_VAR):
        return 1.0
    try:
        value = float(cmds.optionVar(query=DRAG_MULTIPLIER_VAR))
        if not math.isfinite(value):
            raise ValueError("The multiplier must be finite.")
        return max(.001, min(1000000.0, value))
    except (TypeError, ValueError) as error:
        cmds.warning(f"[Archibolt Bevel] Invalid saved drag multiplier; reset to 1.0. {error}")
        save_drag_multiplier(1.0)
        return 1.0


def save_drag_multiplier(value: float) -> None:
    """有限の倍率だけを保存し、次回起動で使用不能な値を残さない。"""
    if not math.isfinite(value) or not .001 <= value <= 1000000.0:
        raise ValueError("Drag multiplier must be finite and between 0.001 and 1000000.")
    cmds.optionVar(floatValue=(DRAG_MULTIPLIER_VAR, float(value)))
