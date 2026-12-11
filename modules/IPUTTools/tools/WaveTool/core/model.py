"""波形編集の対象、最新要求、Undoと入力値の復元を管理する。"""

from __future__ import annotations

import json
from typing import ClassVar

import maya.api.OpenMaya as om
from PySide6 import QtCore

from IPUTToolsManager.editing.command_bridge import EditCommandBridge
from .base_shape import WaveShape
from .mesh_builder import WaveMeshBuilder, WaveResult
from .mesh_edit import WaveMeshEdit
from . import preview_job


class WaveModel(QtCore.QObject):
    """波形種別ごとのshapeを保持し、連続編集の履歴を一項目へまとめる。"""

    geometryChanged: ClassVar[QtCore.Signal] = QtCore.Signal()
    editingInterrupted: ClassVar[QtCore.Signal] = QtCore.Signal()
    inputsRestored: ClassVar[QtCore.Signal] = QtCore.Signal(dict)
    failed: ClassVar[QtCore.Signal] = QtCore.Signal(object)

    def __init__(self, parent: QtCore.QObject) -> None:
        """ツールの寿命内だけUndo・選択変更の購読を保持する。

        Args:
            parent: この編集を所有するPresenter。
        """
        super().__init__(parent)
        self._targets: dict[str, om.MObjectHandle] = {}
        self._drag_edit: WaveMeshEdit | None = None
        self._dragging: bool = False
        self._kind: str = "rect"
        self._allow_create: bool = False
        self._callbacks: list[int] = []
        self._job: preview_job.WavePreviewJob = preview_job.WavePreviewJob(self._apply, self.failed.emit, self)
        for event in ("Undo", "Redo"):
            self._callbacks.append(om.MEventMessage.addEventCallback(event, self._history_changed))
        self._callbacks.append(om.MEventMessage.addEventCallback("SelectionChanged", self._selection_changed))
        for event in (om.MSceneMessage.kAfterNew, om.MSceneMessage.kAfterOpen):
            self._callbacks.append(om.MSceneMessage.addCallback(event, self._scene_changed))

    def activate(self, kind: str) -> None:
        """Undoで復元する入力を表示中のタブへ結び付け、以前のタブの値を読まない。

        Args:
            kind: 現在表示している波形の識別子。
        """
        self._kind = kind
        self.sync_inputs()

    def target(self, kind: str) -> om.MObjectHandle | None:
        """削除済みのshapeを編集せず、Undoで復帰したshapeも再利用する。

        Args:
            kind: 矩形・のこぎり・サイン風の識別子。

        Returns:
            om.MObjectHandle | None: 生存するshapeへの参照。未作成ならNone。
        """
        handle = self._targets.get(kind)
        return handle if handle is not None and handle.isValid() and handle.isAlive() else None

    def target_name(self, kind: str) -> str | None:
        """リネーム後も現在の対象名を表示できるよう実体から名前を取得する。

        Args:
            kind: 表示する波形の識別子。

        Returns:
            str | None: 生成済みtransformのパス。未作成ならNone。
        """
        handle = self.target(kind)
        if handle is None:
            return None
        path = om.MDagPath.getAPathTo(handle.object())
        path.pop()
        return path.fullPathName()

    def request(self, shape: WaveShape, params: dict[str, float | int | bool]) -> None:
        """対象が存在する場合だけ最新値の生成を予約する。

        Args:
            shape: 選択中の波形計算クラス。
            params: 最新のUI入力。
        """
        self._kind = shape.name
        self._allow_create = False
        if self.target(shape.name) is not None:
            self._job.request(WaveMeshBuilder(shape, params))

    def create(self, shape: WaveShape, params: dict[str, float | int | bool]) -> None:
        """作成ボタンから要求された形状だけを新規作成または更新する。

        Args:
            shape: 作成する波形の計算クラス。
            params: 作成時に確定した入力。
        """
        self.finish_drag()
        self._job.cancel()
        self._kind = shape.name
        self._allow_create = True
        self._job.request(WaveMeshBuilder(shape, params))
        self._job.finish()
        target = self.target(shape.name)
        if target is None:
            raise RuntimeError("波形の生成結果を取得できませんでした。")
        path = om.MDagPath.getAPathTo(target.object())
        path.pop()
        selection = om.MSelectionList()
        selection.add(path)
        om.MGlobal.setSelectionMode(om.MGlobal.kSelectObjectMode)
        om.MGlobal.setActiveSelectionList(selection)

    def begin_drag(self) -> None:
        """前の入力を確定し、新しいドラッグのUndoをまだ作らず準備する。"""
        self._job.finish()
        self._drag_edit = None
        self._dragging = True

    def finish_drag(self) -> None:
        """最新入力を確定してから連続編集の更新権を解放する。"""
        try:
            self._job.finish()
        finally:
            self._dragging = False
            self._drag_edit = None

    def cancel(self) -> None:
        """外部操作後に古い計算やドラッグから再反映されることを防ぐ。"""
        self._job.cancel()
        self._dragging = False
        self._drag_edit = None
        self._allow_create = False

    def _apply(self, result: WaveResult) -> None:
        """最初の完成形状だけをUndoへ登録し、以降は同じ最終データを更新する。

        Args:
            result: 最新要求で完成した形状と入力値。
        """
        if not self._allow_create and self.target(result.kind) is None:
            raise RuntimeError("更新待ちの波形メッシュが削除されています。")
        if self._dragging and self._drag_edit is not None:
            EditCommandBridge.update(self._drag_edit, result)
        else:
            edit = WaveMeshEdit(self.target(result.kind), result)
            EditCommandBridge.start(edit)
            self._targets[result.kind] = edit.target
            if self._dragging:
                self._drag_edit = edit
        self.geometryChanged.emit()

    def _history_changed(self, *args: object) -> None:
        """Undo中の保留計算を中止し、復元形状に保存された入力を表示へ戻す。

        Args:
            *args: Mayaイベントからの未使用引数。
        """
        self.cancel()
        self.editingInterrupted.emit()
        self.sync_inputs()
        self.geometryChanged.emit()

    def sync_inputs(self) -> None:
        """シーン内に保存された最後の有効な入力値と表示を一致させる。"""
        handle = self.target(self._kind)
        if handle is not None:
            node = om.MFnDependencyNode(handle.object())
            if node.hasAttribute(WaveMeshEdit.INPUT_ATTRIBUTE):
                text = node.findPlug(WaveMeshEdit.INPUT_ATTRIBUTE, False).asString()
                if text:
                    self.inputsRestored.emit(json.loads(text))

    def _selection_changed(self, *args: object) -> None:
        """ドラッグ中の選択変更を新しい対象への編集として扱わず終了する。

        Args:
            *args: Mayaイベントからの未使用引数。
        """
        if self._dragging:
            self.cancel()
            self.editingInterrupted.emit()

    def _scene_changed(self, *args: object) -> None:
        """シーン切替前の対象と更新要求を破棄し、未作成の表示へ切り替える。

        Args:
            *args: Mayaのシーン切替通知が渡す未使用引数。
        """
        self.cancel()
        self._targets.clear()
        self.editingInterrupted.emit()
        self.geometryChanged.emit()

    def dispose(self) -> None:
        """終了・リロード後にタイマーとMayaイベント購読を残さない。"""
        self.cancel()
        for callback in self._callbacks:
            om.MMessage.removeCallback(callback)
        self._callbacks.clear()
