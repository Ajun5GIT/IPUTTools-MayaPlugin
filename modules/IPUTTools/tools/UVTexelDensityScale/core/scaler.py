"""UV Texel Density Scaleの解析と適用処理を提供する。"""

from __future__ import annotations

import math
import time
from typing import Any

import maya.api.OpenMaya as om
import maya.cmds as cmds
import maya.mel as mel

from .component_utils import MayaComponentUtils
from .mesh_api import MayaMeshApi
from .models import ShellBuildData, ShellContext, ShellInfo, ToolSettings


class UVTexelDensityScaler:
    """選択UVシェルを解析し、指定Texel Densityへスケールする実行クラス。"""

    settings: ToolSettings

    def __init__(self, settings: ToolSettings | None = None) -> None:
        """スケーラーを初期化する。

        Args:
            settings: 実行時の固定設定。Noneなら標準設定を使う。
        """
        self.settings = settings or ToolSettings()

    @staticmethod
    def density_from_area(world_area: float, uv_area: float, map_size: int) -> float | None:
        """ワールド面積とUV面積からTexel Densityを計算する。

        Args:
            world_area: ワールド空間上の面積。
            uv_area: UV空間上の面積。
            map_size: Texel Density計算に使うテクスチャサイズ。

        Returns:
            float | None : 計算できたTexel Density。面積が無効な場合はNone。
        """
        if world_area <= 0.0 or uv_area <= 0.0:
            return None

        return (math.sqrt(uv_area) / math.sqrt(world_area)) * float(map_size)

    def collect_context(self, map_size: int) -> ShellContext | None:
        """現在選択から適用対象UVシェルの情報を集める。

        Args:
            map_size: Texel Density計算に使うテクスチャサイズ。

        Returns:
            ShellContext | None : 適用に必要なシェル情報。選択が無効な場合はNone。
        """
        original_selection = cmds.ls(sl=True, fl=True) or []
        uv_selection = MayaComponentUtils.to_uvs(original_selection)

        if not uv_selection:
            cmds.warning("No UVs selected.")
            return None

        selected_uvs_by_mesh = self._group_selected_uvs_by_mesh(uv_selection)
        if not selected_uvs_by_mesh:
            cmds.warning("No valid UV selection.")
            return None

        shell_infos: list[ShellInfo] = []
        selection_components: list[str] = []
        selected_shell_count = 0
        invalid_shell_count = 0
        combined_world_area = 0.0
        combined_uv_area = 0.0
        global_min_u = float("inf")
        global_max_u = float("-inf")
        global_min_v = float("inf")
        global_max_v = float("-inf")

        for mesh_name, selected_uv_indices in selected_uvs_by_mesh.items():
            mesh_result = self._collect_mesh_shells(mesh_name, selected_uv_indices, map_size)
            shell_infos.extend(mesh_result["shell_infos"])
            selection_components.extend(mesh_result["selection_components"])
            selected_shell_count += mesh_result["selected_shell_count"]
            invalid_shell_count += mesh_result["invalid_shell_count"]
            combined_world_area += mesh_result["combined_world_area"]
            combined_uv_area += mesh_result["combined_uv_area"]

            bbox = mesh_result["bbox"]
            if bbox is not None:
                global_min_u = min(global_min_u, bbox[0])
                global_max_u = max(global_max_u, bbox[1])
                global_min_v = min(global_min_v, bbox[2])
                global_max_v = max(global_max_v, bbox[3])

        if selected_shell_count <= 0:
            cmds.warning("Could not expand selected UVs to UV shells.")
            return None

        if not shell_infos:
            cmds.warning("No valid UV shell area was found.")
            return None

        if not self._all_finite(global_min_u, global_max_u, global_min_v, global_max_v):
            cmds.warning("Could not calculate global UV pivot.")
            return None

        global_center = (global_min_u + global_max_u) * 0.5, (global_min_v + global_max_v) * 0.5
        before_density = self.density_from_area(combined_world_area, combined_uv_area, map_size)
        return ShellContext(
            shell_infos=shell_infos,
            global_center=global_center,
            before_density_combined=before_density,
            selected_shell_count=selected_shell_count,
            invalid_shell_count=invalid_shell_count,
            selection_components=selection_components,
            combined_world_area=combined_world_area,
            combined_uv_area=combined_uv_area,
        )

    def apply(self, target_density: float, map_size: int) -> None:
        """指定Texel Densityを現在選択のUVシェルへ適用する。

        Args:
            target_density: 目標Texel Density。
            map_size: Texel Density計算に使うテクスチャサイズ。
        """
        started_at = time.perf_counter()

        if target_density <= 0.0:
            cmds.warning("Target Texel Density must be greater than 0.")
            return

        context = self.collect_context(map_size)
        if context is None:
            return

        global_u, global_v = context.global_center
        for info in context.shell_infos:
            info.scale_factor = float(target_density) / float(info.shell_density)
            info.rel_u = info.center_u - global_u
            info.rel_v = info.center_v - global_v

        representative_scale = self._representative_scale(context, target_density)
        refresh_suspended = False
        cmds.undoInfo(openChunk=True)

        try:
            refresh_suspended = self._suspend_refresh_if_enabled()
            after_world_area, after_uv_area = self._apply_shells(context, target_density, representative_scale)
            self._print_result(context, target_density, map_size, representative_scale, after_world_area, after_uv_area, time.perf_counter() - started_at)
        finally:
            if refresh_suspended:
                self._resume_refresh()
            self._restore_uv_shell_selection(context.selection_components)
            cmds.undoInfo(closeChunk=True)

    def _collect_mesh_shells(self, mesh_name: str, selected_uv_indices: set[int], map_size: int) -> dict[str, Any]:
        """1つのメッシュ上で選択UVが属するシェル情報を集める。

        Args:
            mesh_name: 対象メッシュ名。
            selected_uv_indices: 選択されているUV番号の集合。
            map_size: Texel Density計算に使うテクスチャサイズ。

        Returns:
            dict[str, Any] : メッシュ単位で集計したシェル情報。
        """
        dag_path = MayaMeshApi.dag_path(mesh_name)
        mesh_fn = om.MFnMesh(dag_path)
        uv_set_name = MayaMeshApi.current_uv_set_name(mesh_fn)
        shell_ids, _ = MayaMeshApi.uv_shell_ids(mesh_fn, uv_set_name)

        if not shell_ids:
            return self._empty_mesh_result()

        target_shell_ids = self._target_shell_ids(selected_uv_indices, shell_ids)
        if not target_shell_ids:
            return self._empty_mesh_result()

        shell_data = self._build_shell_uv_data(mesh_fn, mesh_name, shell_ids, target_shell_ids, uv_set_name)
        self._accumulate_shell_areas(dag_path, uv_set_name, shell_ids, target_shell_ids, shell_data)
        return self._build_mesh_result(mesh_name, shell_data, map_size)

    def _build_shell_uv_data(self, mesh_fn: om.MFnMesh, mesh_name: str, shell_ids: list[int], target_shell_ids: set[int], uv_set_name: str) -> dict[int, ShellBuildData]:
        """対象シェルのUV座標とコンポーネント範囲を構築する。

        Args:
            mesh_fn: 対象メッシュのMFnMesh。
            mesh_name: 対象メッシュ名。
            shell_ids: UV番号順のシェルID配列。
            target_shell_ids: 適用対象のシェルID集合。
            uv_set_name: 調査するUVセット名。

        Returns:
            dict[int, ShellBuildData] : シェルIDをキーにした構築データ。
        """
        us, vs = MayaMeshApi.uvs(mesh_fn, uv_set_name)
        uv_count = min(len(us), len(vs), len(shell_ids))
        shell_data: dict[int, ShellBuildData] = {}
        for shell_id in target_shell_ids:
            shell_data[shell_id] = ShellBuildData()

        for uv_index in range(uv_count):
            shell_id = shell_ids[uv_index]
            data = shell_data.get(shell_id)
            if data is None:
                continue

            data.add_uv(uv_index, float(us[uv_index]), float(vs[uv_index]))

        for data in shell_data.values():
            data.components = MayaComponentUtils.make_uv_ranges(mesh_name, data.uv_indices)

        return shell_data

    def _accumulate_shell_areas(self, dag_path: om.MDagPath, uv_set_name: str, shell_ids: list[int], target_shell_ids: set[int], shell_data: dict[int, ShellBuildData]) -> None:
        """対象シェルごとのワールド面積とUV面積を集計する。

        Args:
            dag_path: 対象メッシュshapeのDAGパス。
            uv_set_name: 調査するUVセット名。
            shell_ids: UV番号順のシェルID配列。
            target_shell_ids: 適用対象のシェルID集合。
            shell_data: 面積を追記するシェル構築データ。
        """
        all_components: list[str] = []
        for data in shell_data.values():
            for component in data.components:
                all_components.append(component)

        target_face_ids = self._target_face_ids(all_components)
        poly_iter = om.MItMeshPolygon(dag_path)
        use_indexed_faces = self._should_use_indexed_faces(poly_iter, target_face_ids)

        if use_indexed_faces:
            for face_id in target_face_ids:
                poly_iter.setIndex(face_id)
                self._accumulate_current_polygon(poly_iter, uv_set_name, shell_ids, target_shell_ids, shell_data)
            return

        while not poly_iter.isDone():
            try:
                self._accumulate_current_polygon(poly_iter, uv_set_name, shell_ids, target_shell_ids, shell_data)
            finally:
                poly_iter.next()

    def _accumulate_current_polygon(self, poly_iter: om.MItMeshPolygon, uv_set_name: str, shell_ids: list[int], target_shell_ids: set[int], shell_data: dict[int, ShellBuildData]) -> None:
        """現在フェースが触れている対象シェルへ面積を加算する。

        Args:
            poly_iter: 対象フェースを指しているMItMeshPolygon。
            uv_set_name: 調査するUVセット名。
            shell_ids: UV番号順のシェルID配列。
            target_shell_ids: 適用対象のシェルID集合。
            shell_data: 面積を追記するシェル構築データ。
        """
        if not MayaMeshApi.polygon_has_uvs(poly_iter, uv_set_name):
            return

        touched_shell_ids: list[int] = []
        vertex_count = poly_iter.polygonVertexCount()
        for local_vertex_index in range(vertex_count):
            uv_index = MayaMeshApi.polygon_uv_index(poly_iter, local_vertex_index, uv_set_name)
            if 0 <= uv_index < len(shell_ids):
                shell_id = shell_ids[uv_index]
                if shell_id in target_shell_ids and shell_id not in touched_shell_ids:
                    touched_shell_ids.append(shell_id)

        if not touched_shell_ids:
            return

        world_area = MayaMeshApi.polygon_world_area(poly_iter)
        uv_area = MayaMeshApi.polygon_uv_area(poly_iter, uv_set_name)
        for shell_id in touched_shell_ids:
            data = shell_data.get(shell_id)
            if data is not None:
                data.world_area += world_area
                data.uv_area += uv_area

    def _build_mesh_result(self, mesh_name: str, shell_data: dict[int, ShellBuildData], map_size: int) -> dict[str, Any]:
        """シェル構築データを適用用の集計結果へ変換する。

        Args:
            mesh_name: 対象メッシュ名。
            shell_data: シェルIDをキーにした構築データ。
            map_size: Texel Density計算に使うテクスチャサイズ。

        Returns:
            dict[str, Any] : ShellContext作成に使うメッシュ単位の集計結果。
        """
        shell_infos: list[ShellInfo] = []
        selection_components: list[str] = []
        selected_shell_count = 0
        invalid_shell_count = 0
        combined_world_area = 0.0
        combined_uv_area = 0.0
        bbox: tuple[float, float, float, float] | None = None

        for shell_id in sorted(shell_data.keys()):
            data = shell_data[shell_id]
            if not data.uv_indices:
                continue

            selected_shell_count += 1
            selection_components.extend(data.components)
            combined_world_area += data.world_area
            combined_uv_area += data.uv_area
            bbox = self._expand_bbox(bbox, data)
            density = self.density_from_area(data.world_area, data.uv_area, map_size)

            if density is None or density <= 0.0:
                invalid_shell_count += 1
                continue

            center_u, center_v = data.center
            shell_infos.append(
                ShellInfo(
                    mesh_name=mesh_name,
                    shell_id=shell_id,
                    components=data.components,
                    uv_count=len(data.uv_indices),
                    shell_density=density,
                    center_u=center_u,
                    center_v=center_v,
                    world_area=data.world_area,
                    uv_area=data.uv_area,
                )
            )

        return {
            "shell_infos": shell_infos,
            "selection_components": selection_components,
            "selected_shell_count": selected_shell_count,
            "invalid_shell_count": invalid_shell_count,
            "combined_world_area": combined_world_area,
            "combined_uv_area": combined_uv_area,
            "bbox": bbox,
        }

    def _apply_shells(self, context: ShellContext, target_density: float, representative_scale: float) -> tuple[float, float]:
        """集計済みシェルへUVスケールと移動を適用する。

        Args:
            context: 適用対象全体の実行コンテキスト。
            target_density: 目標Texel Density。
            representative_scale: シェル同士の相対位置を動かす代表スケール。

        Returns:
            tuple[float, float] : 適用後推定に使うワールド面積とUV面積。
        """
        global_u, global_v = context.global_center
        after_world_area = 0.0
        after_uv_area = 0.0

        for shell_index, info in enumerate(context.shell_infos):
            target_u = global_u + info.rel_u * representative_scale
            target_v = global_v + info.rel_v * representative_scale
            delta_u = target_u - info.center_u
            delta_v = target_v - info.center_v
            self._poly_edit_uv_transform(info.components, info.center_u, info.center_v, info.scale_factor, delta_u, delta_v)
            after_world_area += info.world_area
            after_uv_area += info.uv_area * info.scale_factor * info.scale_factor

            if self.settings.verbose_per_shell_log:
                print(
                    f"[UV Texel Density Scale] Shell {shell_index} : "
                    f"density {info.shell_density:.4f} -> {target_density:.4f}, "
                    f"scale {info.scale_factor:.6f}, move ({delta_u:.6f}, {delta_v:.6f}), "
                    f"uvs {info.uv_count}, ranges {len(info.components)}"
                )

        return after_world_area, after_uv_area

    def _poly_edit_uv_transform(self, components: list[str], pivot_u: float, pivot_v: float, scale_factor: float, delta_u: float, delta_v: float) -> None:
        """polyEditUVで1シェル分のスケールと移動を実行する。

        Args:
            components: 対象UVコンポーネント。
            pivot_u: スケール基準のU座標。
            pivot_v: スケール基準のV座標。
            scale_factor: 適用するスケール倍率。
            delta_u: 移動するU量。
            delta_v: 移動するV量。
        """
        if not components:
            return

        needs_scale = abs(scale_factor - 1.0) > self.settings.epsilon
        needs_translate = abs(delta_u) > self.settings.epsilon or abs(delta_v) > self.settings.epsilon

        if not needs_scale and not needs_translate:
            return

        if self.settings.combine_scale_and_translate:
            kwargs: dict[str, Any] = {"relative": True}
            if needs_scale:
                kwargs.update({"scale": True, "scaleU": scale_factor, "scaleV": scale_factor, "pivotU": pivot_u, "pivotV": pivot_v})
            if needs_translate:
                kwargs.update({"uValue": delta_u, "vValue": delta_v})
            cmds.polyEditUV(components, **kwargs)
            return

        if needs_scale:
            cmds.polyEditUV(components, relative=True, scale=True, scaleU=scale_factor, scaleV=scale_factor, pivotU=pivot_u, pivotV=pivot_v)

        if needs_translate:
            cmds.polyEditUV(components, relative=True, uValue=delta_u, vValue=delta_v)

    def _representative_scale(self, context: ShellContext, target_density: float) -> float:
        """全体配置に使う代表スケール倍率を求める。

        Args:
            context: 適用対象全体の実行コンテキスト。
            target_density: 目標Texel Density。

        Returns:
            float : 全シェルの相対位置へ使う代表スケール。
        """
        before_density = context.before_density_combined
        if before_density is not None and before_density > 0.0:
            return float(target_density) / float(before_density)

        scales: list[float] = []
        for info in context.shell_infos:
            scales.append(info.scale_factor)

        if scales:
            return sum(scales) / len(scales)
        return 1.0

    def _print_result(self, context: ShellContext, target_density: float, map_size: int, representative_scale: float, after_world_area: float, after_uv_area: float, elapsed: float) -> None:
        """適用結果をScript Editorへ出力する。

        Args:
            context: 適用対象全体の実行コンテキスト。
            target_density: 目標Texel Density。
            map_size: Texel Density計算に使うテクスチャサイズ。
            representative_scale: シェル配置に使った代表スケール。
            after_world_area: 適用後推定に使うワールド面積。
            after_uv_area: 適用後推定に使うUV面積。
            elapsed: 処理にかかった秒数。
        """
        after_density = self.density_from_area(after_world_area, after_uv_area, map_size)
        print("[UV Texel Density Scale] Done")
        print(f"  targetDensity  : {float(target_density):.6f}")

        if context.before_density_combined is not None:
            print(f"  beforeDensity  : {float(context.before_density_combined):.6f} (combined)")

        if after_density is not None:
            print(f"  afterDensity   : {float(after_density):.6f} (combined, estimated)")

        print(f"  mapSize        : {int(map_size)}")
        print(
            "  shellCount     : "
            f"{int(context.selected_shell_count)} selected / "
            f"{len(context.shell_infos)} applied / "
            f"{int(context.invalid_shell_count)} skipped"
        )
        print(f"  reprScale      : {float(representative_scale):.6f}")
        print(f"  elapsed        : {float(elapsed):.4f} sec")

    def _group_selected_uvs_by_mesh(self, uv_selection: list[str]) -> dict[str, set[int]]:
        """選択UVをメッシュごとにまとめる。

        Args:
            uv_selection: 選択されているUVコンポーネント。

        Returns:
            dict[str, set[int]] : メッシュ名ごとのUV番号集合。
        """
        selected_uvs_by_mesh: dict[str, set[int]] = {}
        for uv in uv_selection:
            mesh_name, uv_index = MayaComponentUtils.parse_uv_component(uv)
            if mesh_name is not None and uv_index is not None:
                selected_uvs_by_mesh.setdefault(mesh_name, set()).add(uv_index)
        return selected_uvs_by_mesh

    @staticmethod
    def _target_shell_ids(selected_uv_indices: set[int], shell_ids: list[int]) -> set[int]:
        """選択UV番号から対象シェルID集合を作る。

        Args:
            selected_uv_indices: 選択されているUV番号の集合。
            shell_ids: UV番号順のシェルID配列。

        Returns:
            set[int] : 適用対象になるシェルID集合。
        """
        target_shell_ids: set[int] = set()
        for index in selected_uv_indices:
            if 0 <= index < len(shell_ids):
                target_shell_ids.add(shell_ids[index])
        return target_shell_ids

    @staticmethod
    def _target_face_ids(components: list[str]) -> list[int]:
        """UVコンポーネントから関連フェース番号を取得する。

        Args:
            components: 対象UVコンポーネント。

        Returns:
            list[int] : 重複を除いて昇順にしたフェース番号。
        """
        face_components = MayaComponentUtils.to_faces(components)
        face_ids: set[int] = set()
        for face_component in face_components:
            _, face_index = MayaComponentUtils.parse_face_component(face_component)
            if face_index is not None:
                face_ids.add(face_index)
        return sorted(face_ids)

    @staticmethod
    def _should_use_indexed_faces(poly_iter: om.MItMeshPolygon, target_face_ids: list[int]) -> bool:
        """対象フェースだけを走査するか全フェースを走査するか判定する。

        Args:
            poly_iter: 対象メッシュのフェースイテレータ。
            target_face_ids: 対象候補のフェース番号。

        Returns:
            bool : 対象フェース走査を使う場合はTrue。
        """
        if not target_face_ids:
            return False

        full_face_count = poly_iter.count()
        return not (full_face_count and len(target_face_ids) > int(full_face_count * 0.75))

    @staticmethod
    def _expand_bbox(bbox: tuple[float, float, float, float] | None, data: ShellBuildData) -> tuple[float, float, float, float]:
        """既存のUV境界をシェル構築データで拡張する。

        Args:
            bbox: 現在のUV境界。未作成ならNone。
            data: 追加するシェル構築データ。

        Returns:
            tuple[float, float, float, float] : 拡張後のminU、maxU、minV、maxV。
        """
        if bbox is None:
            return data.min_u, data.max_u, data.min_v, data.max_v

        return min(bbox[0], data.min_u), max(bbox[1], data.max_u), min(bbox[2], data.min_v), max(bbox[3], data.max_v)

    @staticmethod
    def _empty_mesh_result() -> dict[str, Any]:
        """対象シェルがない場合の空集計結果を作る。

        Returns:
            dict[str, Any] : ShellContext作成処理で扱える空のメッシュ集計結果。
        """
        return {
            "shell_infos": [],
            "selection_components": [],
            "selected_shell_count": 0,
            "invalid_shell_count": 0,
            "combined_world_area": 0.0,
            "combined_uv_area": 0.0,
            "bbox": None,
        }

    def _suspend_refresh_if_enabled(self) -> bool:
        """設定が有効な場合にMayaのリフレッシュを一時停止する。

        Returns:
            bool : リフレッシュを停止した場合はTrue。
        """
        if not self.settings.suspend_refresh_during_apply:
            return False

        cmds.refresh(suspend=True)
        return True

    @staticmethod
    def _resume_refresh() -> None:
        """一時停止したMayaのリフレッシュを再開する。"""
        cmds.refresh(suspend=False)

    @staticmethod
    def _restore_uv_shell_selection(components: list[str]) -> None:
        """適用後に処理対象シェルをフェース選択として復元する。

        Args:
            components: 復元対象のUVコンポーネント。
        """
        if not components:
            cmds.select(clear=True)
            return

        face_components = MayaComponentUtils.to_faces(components)
        select_targets = face_components or components
        mel.eval(
            'changeSelectMode -component; '
            'setComponentPickMask "Facet" true; '
            'selectType -ocm -alc false; '
            'selectType -msh true; '
            'selectType -sf false -se false -suv false -cv false;'
        )
        cmds.select(select_targets, replace=True)
        mel.eval("CBselectionChanged;")
        mel.eval("uvTkSelectionChanged;")
        mel.eval("updateComponentSelectionMasks;")
        mel.eval("uvTkUpdateSelectionCompInfo;")

    @staticmethod
    def _all_finite(*values: float) -> bool:
        """すべての値が有限数か調べる。

        Args:
            *values: 検査する浮動小数点値。

        Returns:
            bool : すべて有限ならTrue。
        """
        for value in values:
            if not math.isfinite(value):
                return False
        return True
