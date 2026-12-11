"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

import math
from typing import Sequence

import maya.cmds as cmds
import maya.mel as mel

from .component_util import ComponentUtil
from .mesh_accessor import MeshAccessor
from .models import ShellRecord, ToolSettings


class UVCommand:
    """シェル単位の移動・回転・選択をMayaコマンドへ変換する。
    """

    @staticmethod
    def move_shell(accessor: MeshAccessor, record: ShellRecord, delta_u: float, delta_v: float, settings: ToolSettings) -> None:
        """対象シェルだけをUV平面内で平行移動し、他のシェルを変更しない。

        Args:
            accessor: 対象メッシュとUVセットの参照。
            record: 処理対象の一つのシェルの集計情報。
            delta_u: U方向の移動量。
            delta_v: V方向の移動量。
            settings: 描画制御や数値許容値などの実行設定。
        """

        if abs(delta_u) <= settings.command_epsilon and abs(delta_v) <= settings.command_epsilon:
            return

        components = ComponentUtil.compress_uv_components(accessor.transform_path, record.uv_indices)
        if not components:
            return

        cmds.polyEditUV(
            components,
            relative=True,
            uValue=delta_u,
            vValue=delta_v,
            uvs=accessor.uv_set,
        )

    @staticmethod
    def rotate_shell(accessor: MeshAccessor, record: ShellRecord, angle_rad: float, settings: ToolSettings) -> None:
        """対象シェルの中心を維持したまま、指定角度で向きを整える。

        Args:
            accessor: 対象メッシュとUVセットの参照。
            record: 処理対象の一つのシェルの集計情報。
            angle_rad: 回転量。単位はラジアン。
            settings: 描画制御や数値許容値などの実行設定。
        """

        if abs(angle_rad) <= settings.orient_epsilon:
            return

        components = ComponentUtil.compress_uv_components(accessor.transform_path, record.uv_indices)
        if not components:
            return

        cmds.polyEditUV(
            components,
            relative=True,
            pivotU=record.pivot_u,
            pivotV=record.pivot_v,
            angle=math.degrees(angle_rad),
            uvs=accessor.uv_set,
        )

    @staticmethod
    @staticmethod
    def select_shells(accessor: MeshAccessor, records: Sequence[ShellRecord]) -> None:
        """処理したシェルへ選択を戻し、利用者が結果を確認できるようにする。

        Args:
            accessor: 対象メッシュとUVセットの参照。
            records: 処理対象のシェルの集計情報。
        """
        face_components: list[str] = []
        uv_components: list[str] = []
        for record in records:
            if record.face_indices:
                face_components.extend(ComponentUtil.compress_face_components(accessor.transform_path, record.face_indices))
            else:
                uv_comps = ComponentUtil.compress_uv_components(accessor.transform_path, record.uv_indices)
                converted = cmds.polyListComponentConversion(uv_comps, tf=True) or []
                expanded = cmds.filterExpand(converted, sm=34) or []
                face_components.extend(expanded)
            uv_components.extend(ComponentUtil.compress_uv_components(accessor.transform_path, record.uv_indices))
        mel.eval('textureWindowUpdatePopup("polyTexturePlacementPanel1popupMenus", "polyTexturePlacementPanel1", "textureWindow");')
        mel.eval('changeSelectMode -component; setComponentPickMask "Facet" true; selectType -ocm -alc false; selectType -msh true; selectType -sf false -se false -suv false -cv false;')
        if face_components:
            cmds.select(face_components, replace=True)
        elif uv_components:
            cmds.select(uv_components, replace=True)
        else:
            cmds.select(clear=True)
        mel.eval("CBselectionChanged;")
        mel.eval("uvTkSelectionChanged;")
        mel.eval('dR_selTypeChanged("");')
        mel.eval("updateComponentSelectionMasks;")
        mel.eval("uvTkUpdateSelectionCompInfo;")
