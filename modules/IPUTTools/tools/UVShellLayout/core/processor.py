"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

import math
import time
from typing import Sequence

import maya.cmds as cmds

from .mesh_accessor import MeshAccessor
from .models import GeometryUtil, LayoutOptions, ShellRecord, ToolSettings
from .selection_resolver import SelectionResolver
from .uv_command import UVCommand


class UVShellLayoutProcessor:
    """選択の解決から配置までを統括し、Undoと描画の状態を管理する。
    """

    settings: ToolSettings

    def __init__(self, settings: ToolSettings | None = None) -> None:
        """配置処理の描画制御や数値許容値を、実行オプションから分離して保持する。

        Args:
            settings: 描画制御や数値許容値などの実行設定。
        """

        self.settings = settings or ToolSettings()

    def execute(self, options: LayoutOptions) -> None:
        """シェルの抽出・向き調整・並べ替え・移動を、一回のUndo操作として実行する。

        Args:
            options: 並び順、視線方向、向き調整、間隔の実行条件。
        """

        mesh_name = SelectionResolver.resolve_mesh_name(options.mesh_name)
        if not mesh_name:
            cmds.warning("Select a mesh or UV component before running layout.")
            return

        accessor = MeshAccessor(mesh_name, options.uv_set)
        selected_uv_indices = SelectionResolver.selected_uv_indices(accessor)
        if not selected_uv_indices:
            cmds.warning("Select one or more UV shells before running layout.")
            return

        target_shell_ids = accessor.shell_ids_from_uv_indices(selected_uv_indices)
        if not target_shell_ids:
            cmds.warning("Could not resolve selected UV shells.")
            return

        start_time = time.perf_counter()
        records: list[ShellRecord] = []
        should_select_records = False
        suspended_refresh = False

        cmds.undoInfo(openChunk=True)
        try:
            suspended_refresh = self._suspend_refresh()
            records = self._collect_records(accessor, target_shell_ids, options)
            if not records:
                cmds.warning("No valid UV shell data found.")
                return
            should_select_records = True
            if options.orient:
                self._orient_records_with_pca(accessor, records)
                accessor.reload_uv_positions()
                refreshed_records: list[ShellRecord] = []
                for record in records:
                    if record.refresh_uv_stats(accessor.uv_positions):
                        refreshed_records.append(record)
                records = refreshed_records
            self._sort_records(records, options)
            self._layout_records(accessor, records, options.padding)
        finally:
            if suspended_refresh:
                self._resume_refresh()
            cmds.undoInfo(closeChunk=True)

        if should_select_records:
            UVCommand.select_shells(accessor, records)
            self._refresh_texture_editors()

        if self.settings.verbose and records:
            elapsed = time.perf_counter() - start_time
            print(
                f"[UV Shell Layout] Done: shells={len(records)}, "
                f"uvSet={accessor.uv_set}, elapsed={elapsed:.4f}s"
            )

    def _collect_records(self, accessor: MeshAccessor, target_shell_ids: set[int], options: LayoutOptions) -> list[ShellRecord]:
        """対象シェルの範囲と必要なワールド情報をまとめ、後続処理の再集計を減らす。

        Args:
            accessor: 対象メッシュとUVセットの参照。
            target_shell_ids: 処理対象にするシェルID。
            options: 並び順、視線方向、向き調整、間隔の実行条件。

        Returns:
            list[ShellRecord]: 処理可能なシェルの集計情報。
        """

        return accessor.collect_shell_records(
            target_shell_ids=target_shell_ids,
            include_world=options.world_order,
        )

    def _orient_records_with_pca(self, accessor: MeshAccessor, records: Sequence[ShellRecord]) -> None:
        """各シェルの主成分をV方向へ揃え、細長いシェルの向きを統一する。

        Args:
            accessor: 対象メッシュとUVセットの参照。
            records: 処理対象のシェルの集計情報。
        """

        for record in records:
            angle = self._pca_major_axis_to_v_angle(record, accessor.uv_positions)
            UVCommand.rotate_shell(accessor, record, angle, self.settings)

    def _pca_major_axis_to_v_angle(self, record: ShellRecord, uv_positions: Sequence[tuple[float, float]]) -> float:
        """UV座標の共分散から長手方向を求め、V方向へ揃える最小の回転量を算出する。

        Args:
            record: 処理対象の一つのシェルの集計情報。
            uv_positions: UV番号順のU・V座標。

        Returns:
            float: V方向へ揃える回転角度。単位はラジアン。
        """

        valid_uvs: list[tuple[float, float]] = []
        for index in record.uv_indices:
            if 0 <= index < len(uv_positions):
                valid_uvs.append(uv_positions[index])
        count = len(valid_uvs)
        if count < 2:
            return 0.0

        total_u = 0.0
        total_v = 0.0
        for u, v in valid_uvs:
            total_u += u
            total_v += v
        mean_u = total_u / count
        mean_v = total_v / count

        cov_uu = 0.0
        cov_uv = 0.0
        cov_vv = 0.0
        for u, v in valid_uvs:
            du = u - mean_u
            dv = v - mean_v
            cov_uu += du * du
            cov_uv += du * dv
            cov_vv += dv * dv

        if cov_uu + cov_vv <= self.settings.orient_epsilon:
            return 0.0

        axis_angle = 0.5 * math.atan2(2.0 * cov_uv, cov_uu - cov_vv)
        target_angle = math.pi * 0.5
        angle = self._normalize_angle(target_angle - axis_angle)
        if angle > math.pi * 0.5:
            angle -= math.pi
        elif angle < -math.pi * 0.5:
            angle += math.pi

        if abs(angle) <= self.settings.orient_epsilon:
            return 0.0
        return angle

    @staticmethod
    def _normalize_angle(angle: float) -> float:
        """同じ向きを表す角度を標準範囲へ戻し、不要な大回転を避ける。

        Args:
            angle: 正規化するラジアン角度。

        Returns:
            float: -piからpiまでに収まるラジアン角度。
        """

        while angle > math.pi:
            angle -= math.tau
        while angle < -math.pi:
            angle += math.tau
        return angle

    @staticmethod
    def _sort_records(records: list[ShellRecord], options: LayoutOptions) -> None:
        """現在のUV位置、または指定視線から見た左右順でシェルを並べ替える。

        Args:
            records: 処理対象のシェルの集計情報。
            options: 並び順、視線方向、向き調整、間隔の実行条件。
        """

        if options.world_order:
            right_axis, right_sign = GeometryUtil.view_right_direction(options.view_axis, options.view_sign)
            axis_index = GeometryUtil.AXIS_INDEX.get(right_axis, 0)
            reverse = right_sign == "-"
            records.sort(key=lambda record: record.world_centroid()[axis_index], reverse=reverse)
            return

        records.sort(key=lambda record: record.average_u)

    def _layout_records(self, accessor: MeshAccessor, records: Sequence[ShellRecord], padding: float) -> None:
        """シェルの大きさを変えず、中心の高さと指定間隔を揃えて横一列に配置する。

        Args:
            accessor: 対象メッシュとUVセットの参照。
            records: 処理対象のシェルの集計情報。
            padding: 隣り合うシェルの間隔。UV座標の単位。
        """

        valid_records: list[ShellRecord] = []
        for record in records:
            if record.bounds is not None:
                valid_records.append(record)
        if not valid_records:
            return

        total_center_v = 0.0
        for record in valid_records:
            if record.bounds is not None:
                total_center_v += record.bounds.center_v
        target_center_v = total_center_v / len(valid_records)
        cursor_u = padding

        for record in valid_records:
            if record.bounds is None:
                continue

            delta_u = cursor_u - record.bounds.min_u
            delta_v = target_center_v - record.bounds.center_v
            UVCommand.move_shell(accessor, record, delta_u, delta_v, self.settings)
            cursor_u += record.bounds.width + padding

    def _suspend_refresh(self) -> bool:
        """連続したUV操作の途中描画を止め、計算中の表示負荷を減らす。

        Returns:
            bool: この処理で描画を停止した場合はTrue。
        """

        if not self.settings.suspend_refresh:
            return False

        cmds.refresh(suspend=True)
        return True

    @staticmethod
    def _resume_refresh() -> None:
        """処理終了後の描画を再開し、失敗時にも表示停止を残さない。
        """

        cmds.refresh(suspend=False)

    def _refresh_texture_editors(self) -> None:
        """開いているUV Editorへ配置結果の再描画を依頼する。
        """

        if not self.settings.refresh_texture_editor:
            return

        panels = cmds.getPanel(scriptType="polyTexturePlacementPanel") or []
        for panel in panels:
            cmds.textureWindow(panel, edit=True, refresh=True)

        cmds.refresh(force=True)
