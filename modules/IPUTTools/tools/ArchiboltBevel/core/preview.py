"""メッシュの編集開始時点を保持し、元shapeへ直接反映する。"""
from __future__ import annotations

from typing import ClassVar
from contextlib import contextmanager
from collections.abc import Generator
from dataclasses import replace

import maya.api.OpenMaya as om
import maya.cmds as cmds
from PySide6 import QtCore

from .archibolt_direct_edit import DragCommand, edit_mesh, ensure_plugin_loaded, start_drag_edit, update_drag_edit
from .mesh_builder import ArchiboltMeshBuilder
from .settings import ArchiboltSettings
from .topology import MeshSelection, get_selected_mesh_edges
from .width_limits import clamp_widths
from .mesh_cache import MeshCache
from .live_preview import LatestPreview, PreparedMeshes, PreviewSteps
from .steps import finish_steps
from .materials import read_materials, mapped_materials, assign_materials
from .undo_transaction import EditTransaction, undo_transaction
from .mesh_signature import mesh_signature


class ArchiboltPreviewManager(QtCore.QObject):
    """同じ編集開始形状から再計算する。結果は即座にUndo可能な編集として確定する。"""
    _sources: dict[str, tuple[om.MObject, om.MObject]]
    _materials: dict[str, tuple[str, ...]]
    _last_settings: ArchiboltSettings | None
    _constraint_cache: dict[tuple, list[tuple[float, float]]]
    _internal_undo: bool
    _applying: bool
    _known_states: dict[bytes, ArchiboltSettings | None]
    _pending_selection: list[MeshSelection] | None
    _history_prepared: bool
    _mesh_caches: dict[str, MeshCache]
    _material_layouts: dict[str, tuple[int | None, ...]]
    _dragging: bool
    _drag_finishing: bool
    _drag_command: DragCommand | None
    _drag_prepared: tuple[ArchiboltSettings, PreparedMeshes] | None
    _live: LatestPreview
    _callbacks: list[int]

    warningsChanged: ClassVar[QtCore.Signal] = QtCore.Signal(str)
    sessionInvalidated: ClassVar[QtCore.Signal] = QtCore.Signal()
    settingsRestored: ClassVar[QtCore.Signal] = QtCore.Signal(object)
    selectionAvailable: ClassVar[QtCore.Signal] = QtCore.Signal(bool)
    dragInterrupted: ClassVar[QtCore.Signal] = QtCore.Signal()
    previewUpdated: ClassVar[QtCore.Signal] = QtCore.Signal(object)

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        """編集状態とMayaの通知を管理し、UIに依存しない編集セッションを開始する。"""
        super().__init__(parent)
        self.selection: list[MeshSelection] = []
        self._sources = {}
        self._materials = {}
        self._last_settings = None
        self._constraint_cache = {}
        self._internal_undo = False
        self._applying = False
        self._known_states = {}
        self._pending_selection = None
        self._history_prepared = False
        self._mesh_caches = {}
        self._material_layouts = {}
        self._dragging = False
        self._drag_finishing = False
        self._drag_command = None
        self._drag_prepared = None
        self._live = LatestPreview(self._prepare_steps, self._apply_prepared, self._preview_failed, self)
        self._callbacks = []
        for event in ("Undo", "Redo"):
            self._callbacks.append(om.MEventMessage.addEventCallback(event, self._history_changed))
        self._callbacks.extend(om.MEventMessage.addEventCallback(event, self._invalidate)
                               for event in ("SceneOpened", "NewSceneOpened"))
        self._callbacks.append(om.MEventMessage.addEventCallback("SelectionChanged", self._selection_changed))

    def _invalidate(self, *args: object) -> None:
        """古いシーン参照・計算・キャッシュを破棄して、新しい選択を待つ状態にする。"""
        if self._internal_undo:
            return
        interrupted = self._dragging
        self._live.cancel()
        self._dragging = False
        self._drag_command = self._drag_prepared = None
        if interrupted:
            self.dragInterrupted.emit()
        self.selection = []
        self._sources.clear()
        self._materials.clear()
        self._last_settings = None
        self._constraint_cache.clear()
        self._known_states.clear()
        self._pending_selection = None
        self._history_prepared = False
        self._mesh_caches.clear()
        self._material_layouts.clear()
        self.sessionInvalidated.emit()

    def _scene_signature(self) -> bytes:
        """Undo後に、元の形状か、このセッションで作った形状かを判別する。"""
        entries = []
        for item in self.selection:
            node = item.dag_path.node()
            if not om.MObjectHandle(node).isValid():
                raise RuntimeError("The edited mesh was deleted.")
            fn = om.MFnDependencyNode(node)
            entries.append((fn.uuid().asString(), fn.findPlug("outMesh", False).asMObject()))
        return mesh_signature(entries)

    def _history_changed(self, *args: object) -> None:
        """Undo/Redo後の形状を照合し、このセッションの入力値だけを復元する。"""
        if self._internal_undo or self._applying or not self.selection:
            return
        try:
            if self._dragging:
                self._stop_drag()
                self.dragInterrupted.emit()
            signature = self._scene_signature()
            if signature not in self._known_states:
                self._invalidate()
                return
            self._last_settings = self._known_states[signature]
            self._material_layouts.clear()
            self._history_prepared = self._last_settings is not None
            self.settingsRestored.emit(self._last_settings)
        except RuntimeError:
            self._invalidate()

    @staticmethod
    def _selection_key(selection: list[MeshSelection]) -> list[tuple[str, tuple[int, ...]]]:
        """UUIDと辺IDで選択を比較し、名前や列挙順による誤判定を避ける。

        Args:
            selection: 比較するメッシュと辺ID。

        Returns:
            UUIDと並べ替え済み辺IDを組にした比較用の一覧。
        """
        return sorted((om.MFnDependencyNode(item.dag_path.node()).uuid().asString(),
                       tuple(sorted(item.edge_ids))) for item in selection)

    def _selection_changed(self, *args: object) -> None:
        """外部の選択変更でドラッグを終了し、新しい辺選択を次の入力まで保留する。"""
        if self._applying or self._internal_undo:
            return
        if self._dragging:
            self._stop_drag()
            self.dragInterrupted.emit()
        try:
            current = get_selected_mesh_edges()
            try:
                previous_key = self._selection_key(self.selection)
            except RuntimeError:
                self._invalidate()
                previous_key = []
            if self.selection and self._selection_key(current) == previous_key:
                self._pending_selection = None
                return
            self._pending_selection = current
            self.selectionAvailable.emit(True)
        except RuntimeError:
            self._pending_selection = None

    def activate_pending_selection(self) -> None:
        """次の数値操作に先立って、新しい選択を基準メッシュとして確定する。"""
        if self._pending_selection is not None:
            self.capture_selection()

    def dispose(self) -> None:
        """UI終了後にMayaから呼ばれるコールバックを残さない。"""
        try:
            if self._dragging:
                self._stop_drag()
        finally:
            for callback in self._callbacks:
                om.MMessage.removeCallback(callback)
            self._callbacks.clear()
            self._invalidate()

    @property
    def is_dragging(self) -> bool:
        """Presenterが内部状態を直接参照せず、操作の終了を判断できるようにする。"""
        return self._dragging

    @property
    def has_pending_selection(self) -> bool:
        """現在の入力を新しい辺選択へ適用する必要があるかを返す。"""
        return self._pending_selection is not None

    def capture_selection(self) -> list[MeshSelection]:
        """辺・形状・UV・マテリアルを固定し、以後の更新を同じ基準から計算できるようにする。

        Returns:
            新しい編集基準として保存した、メッシュ別の辺選択。
        """
        if self._dragging:
            self._stop_drag()
            self.dragInterrupted.emit()
        selection = get_selected_mesh_edges()
        sources, materials = {}, {}
        for item in selection:
            path = item.dag_path
            shape = path.fullPathName()
            if path.isInstanced():
                raise RuntimeError("Make the mesh instance unique before editing its edges.")
            if cmds.referenceQuery(shape, isNodeReferenced=True):
                raise RuntimeError("Referenced meshes cannot be edited directly.")
            if cmds.getAttr(shape + ".inMesh", lock=True):
                raise RuntimeError("Unlock the mesh input before editing its edges.")
            data = om.MFnMeshData().create()
            mesh_object = om.MFnMesh().copy(path.node(), data)
            sources[shape] = (data, mesh_object)
            materials[shape] = read_materials(shape)
        ensure_plugin_loaded()
        self.selection = selection
        self._sources, self._materials = sources, materials
        self._mesh_caches = {shape: MeshCache(data[1]) for shape, data in sources.items()}
        self._material_layouts.clear()
        self._last_settings = None
        self._constraint_cache.clear()
        self._pending_selection = None
        self._known_states = {self._scene_signature(): None}
        self._history_prepared = False
        return selection

    def width_constraints(self, settings: ArchiboltSettings) -> list[tuple[float, float]]:
        """生成と入力欄で共用する制約を、選択エッジの隣接面から求める。

        Args:
            settings: 生成する幅・段数・距離モード。

        Returns:
            両側の幅に掛ける係数の組。係数と幅の積の和で重なりを判定する。
        """
        if not self.selection:
            return []
        if any(not om.MObjectHandle(item.dag_path.node()).isValid() for item in self.selection):
            self._invalidate()
            raise RuntimeError("The edited mesh was deleted. Select new edges to continue.")
        key = (settings.uniform_width, om.MDistance.uiUnit(),
               tuple(tuple(item.dag_path.inclusiveMatrix()) for item in self.selection))
        if key not in self._constraint_cache:
            constraints = []
            for item in self.selection:
                shape = item.dag_path.fullPathName()
                builder = ArchiboltMeshBuilder(item.dag_path, item.edge_ids, settings,
                                               mesh_data=self._sources[shape][1], source_cache=self._mesh_caches[shape])
                constraints.extend(builder.width_constraints())
            self._constraint_cache[key] = constraints
        return self._constraint_cache[key]

    def clamp_settings(self, settings: ArchiboltSettings, edited_side: int | None = None) -> ArchiboltSettings:
        """変更側を指定した場合は反対側を保ち、衝突しない幅の設定を返す。

        Args:
            settings: 生成する幅・段数・距離モード。
            edited_side: 反対側を固定する場合の変更側。0がA、1がB。

        Returns:
            制約内に調整した設定。
        """
        a, b = clamp_widths(settings.face_a_offset, settings.face_b_offset,
                            self.width_constraints(settings),
                            1000000.0 if settings.uniform_width else .99, edited_side)
        return replace(settings, face_a_offset=a, face_b_offset=b)

    def relative_spans_cm(self) -> list[tuple[float, float]]:
        """割合1.0が表す実距離の範囲を、各側の全エッジ・端点から返す。"""
        matrix_key = tuple(tuple(item.dag_path.inclusiveMatrix()) for item in self.selection)
        key = ("centimeter_spans", matrix_key, om.MDistance.uiUnit())
        if key not in self._constraint_cache:
            distances = [[], []]
            for item in self.selection:
                shape = item.dag_path.fullPathName()
                builder = ArchiboltMeshBuilder(item.dag_path, item.edge_ids, ArchiboltSettings(uniform_width=True),
                                               mesh_data=self._sources[shape][1], source_cache=self._mesh_caches[shape])
                spans = builder.relative_spans_cm()
                for side, values in enumerate(spans):
                    distances[side].extend(values)
            spans = []
            for values in distances:
                spans.append((min(values), max(values)))
            self._constraint_cache[key] = spans
        return self._constraint_cache[key]

    def rebuild_preview(self, settings: ArchiboltSettings) -> list[str]:
        """全対象を先に計算・検証してから、1つのUndo操作で直接編集する。"""
        if self._dragging and not self._drag_finishing:
            self._live.request(replace(settings))
            return []
        return self._apply_prepared(*finish_steps(self._prepare_steps(settings)))

    def _prepare_steps(self, settings: ArchiboltSettings) -> PreviewSteps:
        """すべての対象を反映前に生成・検証し、途中で破棄してもシーンを変更しない。

        Args:
            settings: 生成する幅・段数・距離モード。

        Returns:
            各区切りではNone、完成時には設定と全対象の生成結果を返す分割計算。
        """
        if not self.selection:
            raise RuntimeError("Select new edges and press Use Current Selection.")
        settings = self.clamp_settings(settings)
        if settings == self._last_settings:
            return settings, []
        prepared = []
        for item in self.selection:
            shape = item.dag_path.fullPathName()
            if not cmds.objExists(shape):
                raise RuntimeError("The edited mesh no longer exists. Select new edges.")
            builder = ArchiboltMeshBuilder(item.dag_path, item.edge_ids, settings,
                                          mesh_data=self._sources[shape][1], source_cache=self._mesh_caches[shape])
            result = yield from builder.build_mesh_data_steps()
            prepared.append((shape, result))
            yield
        return settings, prepared

    def _apply_prepared(self, settings: ArchiboltSettings, prepared: PreparedMeshes) -> list[str]:
        """検証済みデータを一つのUndoとして反映し、途中失敗時は変更分を戻す。

        Args:
            settings: 生成する幅・段数・距離モード。
            prepared: 全対象の検証を終えたメッシュデータ。

        Returns:
            直接編集した対象のtransformパス。
        """
        if not prepared:
            return []
        if self._dragging:
            return self._apply_drag_prepared(settings, prepared)
        warnings, transforms = [], []
        with self._edit_chunk("Archibolt Bevel") as transaction:
            self._prepare_history(settings, prepared, transaction)
            for shape, result in prepared:
                edit_mesh(shape, result.mesh_data)
                transaction.changed = True
                self._assign_materials(shape, result.face_sources)
                warnings.extend(result.warnings)
                transforms.extend(cmds.listRelatives(shape, parent=True, fullPath=True) or [])
            cmds.select(transforms, replace=True)
        self._last_settings = settings
        self._history_prepared = True
        self._known_states[self._scene_signature()] = settings
        self.warningsChanged.emit("\n".join(warnings))
        self.previewUpdated.emit(settings)
        return transforms

    def begin_drag(self) -> None:
        """開始前と最後の形だけをUndoに残す、新しい数値ドラッグを開始する。"""
        if self._dragging:
            self._stop_drag()
        self._live.cancel()
        self._dragging = True
        self._drag_command = self._drag_prepared = None

    def supersede_preview(self) -> None:
        """新しい入力が届いた時点で、未完成の古い計算を破棄する。"""
        self._live.cancel()

    def finish_drag(self, settings: ArchiboltSettings) -> list[str]:
        """最新入力を同期確定してから、途中計算とドラッグ状態を解放する。

        Args:
            settings: 生成する幅・段数・距離モード。

        Returns:
            直接編集した対象のtransformパス。
        """
        self._live.cancel()
        self._drag_finishing = True
        try:
            return self.rebuild_preview(settings)
        finally:
            self._drag_finishing = False
            self._stop_drag()

    def _stop_drag(self) -> None:
        """最終データをRedo用に照合し、対象削除後でも操作状態を必ず解放する。"""
        self._live.cancel()
        prepared_drag = self._drag_prepared
        self._dragging = False
        self._drag_command = self._drag_prepared = None
        if prepared_drag is not None:
            settings, prepared = prepared_drag
            entries = []
            for shape, result in prepared:
                if not cmds.objExists(shape):
                    self._invalidate()
                    return
                selection = om.MSelectionList()
                selection.add(shape)
                identity = om.MFnDependencyNode(selection.getDependNode(0)).uuid().asString()
                entries.append((identity, result.mesh_data))
            self._known_states[mesh_signature(entries)] = settings

    def _preview_failed(self, error: Exception) -> None:
        """分割計算で起きた失敗を、UIが受け取れる警告として通知する。

        Args:
            error: 分割計算または反映で発生した例外。
        """
        self.warningsChanged.emit(str(error))

    def _apply_drag_prepared(self, settings: ArchiboltSettings, prepared: PreparedMeshes) -> list[str]:
        """最初の更新だけUndoコマンドを作り、以後は最新形状とマテリアルを差し替える。

        Args:
            settings: 生成する幅・段数・距離モード。
            prepared: 全対象の検証を終えたメッシュデータ。

        Returns:
            直接編集した対象のtransformパス。
        """
        items, transforms = [], []
        for shape, result in prepared:
            layout = mapped_materials(self._materials[shape], result.face_sources)
            items.append((shape, result.mesh_data, layout))
            transforms.extend(cmds.listRelatives(shape, parent=True, fullPath=True) or [])
        self._applying = True
        try:
            if self._drag_command is None:
                try:
                    with self._edit_chunk("Archibolt Bevel Drag") as transaction:
                        self._prepare_history(settings, prepared, transaction)
                        self._drag_command = start_drag_edit(items)
                        transaction.changed = True
                        cmds.select(transforms, replace=True)
                except Exception:
                    self._drag_command = None
                    raise
            else:
                update_drag_edit(self._drag_command, items)
        finally:
            self._applying = False
        for shape, result in prepared:
            self._material_layouts[shape] = tuple(result.face_sources)
        self._last_settings = settings
        self._history_prepared = True
        self._drag_prepared = (settings, prepared)
        self.warningsChanged.emit("\n".join(warning for _shape, result in prepared for warning in result.warnings))
        self.previewUpdated.emit(settings)
        return transforms

    def _assign_materials(self, shape: str, face_sources: list[int | None]) -> None:
        """元面の対応から割り当てを戻し、生成面の対応を次の更新用に保持する。

        Args:
            shape: 編集するshapeのフルパス。
            face_sources: 出力面に対応する元面IDの並び。
        """
        assign_materials(shape, mapped_materials(self._materials[shape], face_sources))
        self._material_layouts[shape] = tuple(face_sources)

    def _prepare_history(self, settings: ArchiboltSettings, prepared: PreparedMeshes, transaction: EditTransaction) -> None:
        """選択ごとの初回だけヒストリを削除し、ベベルと同じUndoへ含める。"""
        if self._history_prepared or not settings.delete_history_before_bevel:
            return
        for shape, _result in prepared:
            if cmds.listConnections(shape + ".inMesh", source=True, destination=False):
                cmds.delete(shape, constructionHistory=True)
                transaction.changed = True

    @contextmanager
    def _edit_chunk(self, name: str) -> Generator[EditTransaction, None, None]:
        """同期反映中の外部通知を抑制し、失敗後も入力を再開できる状態へ戻す。"""
        self._applying = True
        try:
            with undo_transaction(name, self._undo_internal) as transaction:
                yield transaction
        except Exception:
            self._material_layouts.clear()
            raise
        finally:
            self._applying = False

    def _undo_internal(self) -> None:
        """失敗の巻き戻し中に選択・Undo通知でセッションを失わないようにする。"""
        self._internal_undo = True
        try:
            cmds.undo()
        finally:
            self._internal_undo = False
