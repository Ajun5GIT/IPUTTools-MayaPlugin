"""移動セッション、Mayaイベント購読、Undo後の表示復元をまとめて管理する。"""

from __future__ import annotations

from typing import ClassVar

import maya.api.OpenMaya as om
from maya import cmds
from PySide6 import QtCore


class AmountEdit(QtCore.QObject):
    """開始時と最終時だけを一回のUndoへ接続し、無関係な履歴を表示へ戻さない。"""

    restored: ClassVar[QtCore.Signal] = QtCore.Signal(float)
    interrupted: ClassVar[QtCore.Signal] = QtCore.Signal()
    selectionChanged: ClassVar[QtCore.Signal] = QtCore.Signal()
    sceneChanged: ClassVar[QtCore.Signal] = QtCore.Signal()
    MIN_DELTA: ClassVar[float] = 1.0e-8
    DEFAULT_SENSITIVITY: ClassVar[float] = 0.05
    MIN_SENSITIVITY: ClassVar[float] = 0.001
    SENSITIVITY_RATIO: ClassVar[float] = 0.005

    def __init__(self, parent: QtCore.QObject) -> None:
        """所有ウィンドウと同じ寿命で、履歴・選択・シーンの変更を購読する。

        Args:
            parent: 編集とイベント購読を所有するツール。
        """
        super().__init__(parent)
        self.active: bool = False
        self._started: bool = False
        self._initial: float = 0.0
        self._tracked_selection: tuple[str, ...] | None = None
        self._callbacks: list[int] = []
        for event in ("Undo", "Redo"):
            self._callbacks.append(om.MEventMessage.addEventCallback(event, self._history_changed))
        self._callbacks.append(om.MEventMessage.addEventCallback("SelectionChanged", self._selection_changed))
        for event in (om.MSceneMessage.kAfterNew, om.MSceneMessage.kAfterOpen):
            self._callbacks.append(om.MSceneMessage.addCallback(event, self._scene_changed))

    def begin(self, value: float) -> None:
        """値が変わるまでUndoを作らず、開始時のAmountと対象を固定する。

        Args:
            value: ドラッグ開始前の移動量。
        """
        self.finish()
        self._initial = value
        self._tracked_selection = self._selection()
        self.active = True

    def distance_sensitivity(self) -> float:
        """選択対象の寸法から、距離ドラッグの一ピクセル当たりの感度を求める。

        Returns:
            float: 現在のシーン単位による距離感度。
        """
        selection = self._selection()
        if not selection:
            return self.DEFAULT_SENSITIVITY
        bounds = cmds.exactWorldBoundingBox(selection)
        maximum = max(bounds[3] - bounds[0], bounds[4] - bounds[1], bounds[5] - bounds[2])
        return max(self.MIN_SENSITIVITY, maximum * self.SENSITIVITY_RATIO)

    def move(self, value: float, previous: float) -> None:
        """確定入力や矢印操作を一回の移動として登録し、対象と表示を対応付ける。

        Args:
            value: 今回確定した移動量。
            previous: シーンに適用済みの移動量。
        """
        delta = value - previous
        if abs(delta) < self.MIN_DELTA:
            return
        cmds.moveAlongEdgeMove(delta=delta, startingAmount=previous)
        self._tracked_selection = self._selection()

    def update(self, value: float) -> None:
        """最初の有効な変更でUndoを登録し、以降は同じ編集の最終位置を更新する。

        Args:
            value: 現在表示されている移動量。
        """
        delta = value - self._initial
        if not self.active or (not self._started and abs(delta) < self.MIN_DELTA):
            return
        if not self._started:
            cmds.moveAlongEdgeMove(delta=delta, drag=True, startingAmount=self._initial)
            self._started = True
        else:
            cmds.moveAlongEdgeDrag(amount=delta)

    def finish(self) -> None:
        """現在の最終位置を確定し、次の操作で同じUndo項目を更新しない。"""
        if self._started:
            cmds.moveAlongEdgeDrag(finish=True)
        self.active = False
        self._started = False

    def reset(self) -> None:
        """選択変更や参照解除後に、過去の移動量を画面へ復活させない。"""
        self.finish()
        self._tracked_selection = None

    @staticmethod
    def _selection() -> tuple[str, ...]:
        """履歴の対象と現在の選択を、長いノード名で比較できる形にする。

        Returns:
            tuple[str, ...]: 現在の選択対象。未選択なら空のタプル。
        """
        return tuple(cmds.ls(selection=True, long=True) or [])

    def _history_changed(self, *args: object) -> None:
        """編集中の履歴操作を確定し、同じ対象の移動量だけを表示へ戻す。

        Args:
            *args: Mayaが通知する未使用の引数。
        """
        self.finish()
        self.interrupted.emit()
        if self._tracked_selection is None or self._tracked_selection != self._selection():
            return
        self.restored.emit(float(cmds.moveAlongEdgeDrag(query=True)))

    def _selection_changed(self, *args: object) -> None:
        """以前の対象への連続移動を止め、新しい対象の基準を0へ戻す。

        Args:
            *args: Mayaが通知する未使用の引数。
        """
        self.reset()
        self.selectionChanged.emit()

    def _scene_changed(self, *args: object) -> None:
        """シーンをまたいだ参照や遅延した編集を破棄する。

        Args:
            *args: Mayaが通知する未使用の引数。
        """
        self.reset()
        self.sceneChanged.emit()

    def dispose(self) -> None:
        """全購読の解除を試み、解除できなかった処理も例外として呼び出し元へ伝える。"""
        errors: list[Exception] = []
        try:
            self.finish()
        except RuntimeError as error:
            errors.append(error)
        for callback in self._callbacks:
            try:
                om.MMessage.removeCallback(callback)
            except RuntimeError as error:
                errors.append(error)
        self._callbacks.clear()
        if errors:
            raise ExceptionGroup("Move Along Edgeのイベント購読を解除できませんでした。", errors)
