"""Maya の startup camera を初期値へ戻す処理を提供する。"""

from __future__ import annotations

from typing import ClassVar
from collections.abc import Mapping
from types import MappingProxyType

import maya.cmds as cmds


class StartupCameraService:
    """top/front/side の startup camera を管理するサービス。"""

    camera_defaults: ClassVar[Mapping[str, Mapping[str, tuple[float, float, float]]]] = MappingProxyType({
        "top": MappingProxyType({
            "translate": (0.0, 1000.1, 0.0),
            "rotate": (-90.0, 0.0, 0.0),
            "scale": (1.0, 1.0, 1.0),
        }),
        "front": MappingProxyType({
            "translate": (0.0, 0.0, 1000.1),
            "rotate": (0.0, 0.0, 0.0),
            "scale": (1.0, 1.0, 1.0),
        }),
        "side": MappingProxyType({
            "translate": (1000.1, 0.0, 0.0),
            "rotate": (0.0, 90.0, 0.0),
            "scale": (1.0, 1.0, 1.0),
        }),
    })

    @classmethod
    def camera_names(cls) -> tuple[str, ...]:
        """startup camera 名を固定順で返す。

        Returns:
            tuple[str, ...] : UI とリセット処理で扱う camera 名。
        """
        names: list[str] = []
        for camera_name in cls.camera_defaults:
            names.append(camera_name)
        return tuple(names)

    @classmethod
    def reset_camera(cls, camera_name: str) -> bool:
        """指定した startup camera を初期値へ戻す。

        Args:
            camera_name: リセット対象の transform node 名。

        Returns:
            bool : リセットできた場合は True。
        """
        defaults = cls.camera_defaults.get(camera_name)
        if defaults is None:
            raise ValueError(f"Unknown camera: {camera_name}")
        if not cmds.objExists(camera_name):
            cmds.warning(f"Camera node '{camera_name}' does not exist in the scene.")
            return False
        for attr, value in defaults.items():
            cls._unlock_and_set(camera_name, attr, value)
        cls._set_orthographic(camera_name)
        print(f"[ResetCam] '{camera_name}' reset to startup defaults.")
        return True

    @classmethod
    def reset_all_cameras(cls) -> None:
        """すべての startup camera を初期値へ戻す。"""
        for camera_name in cls.camera_names():
            cls.reset_camera(camera_name)
        print("[ResetCam] All startup cameras were reset.")

    @classmethod
    def current_info(cls, camera_name: str) -> str:
        """現在の camera 回転情報を UI 表示用文字列にする。

        Args:
            camera_name: 情報を取得する transform node 名。

        Returns:
            str : camera が存在しない場合は missing、存在する場合は回転値。
        """
        if not cmds.objExists(camera_name):
            return "(missing)"
        rotate = cmds.getAttr(f"{camera_name}.rotate")[0]
        return f"rot({rotate[0]:.0f}, {rotate[1]:.0f}, {rotate[2]:.0f})"

    @classmethod
    def _unlock_and_set(cls, node: str, attr: str, value: tuple[float, float, float]) -> None:
        """ロックを解除して transform 属性を設定する。

        Args:
            node: 対象 transform node 名。
            attr: translate、rotate、scale のいずれか。
            value: XYZ に設定する値。
        """
        axes = ("x", "y", "z")
        for axis, axis_value in zip(axes, value):
            channel = f"{node}.{attr}{axis.upper()}"
            if not cmds.objExists(channel):
                continue
            if cmds.getAttr(channel, lock=True):
                cmds.setAttr(channel, lock=False)
            cmds.setAttr(channel, axis_value)

    @classmethod
    def _set_orthographic(cls, camera_name: str) -> None:
        """camera shape を orthographic に設定する。

        Args:
            camera_name: 対象 transform node 名。
        """
        shapes = cmds.listRelatives(camera_name, shapes=True, type="camera") or []
        if not shapes:
            return
        orthographic_attr = f"{shapes[0]}.orthographic"
        if cmds.getAttr(orthographic_attr, lock=True):
            cmds.setAttr(orthographic_attr, lock=False)
        cmds.setAttr(orthographic_attr, True)
