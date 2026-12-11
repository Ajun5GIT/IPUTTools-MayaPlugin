"""波形生成の要求を最新入力へ置き換え、Mayaのメインスレッドで進める。"""

from __future__ import annotations

from collections.abc import Callable, Generator
from typing import ClassVar

from PySide6 import QtCore

from .mesh_builder import WaveMeshBuilder, WaveResult


class WavePreviewJob(QtCore.QObject):
    """途中の古い要求を捨て、完成した最新形状だけを反映する。"""

    UPDATE_DELAY_MS: ClassVar[int] = 50

    def __init__(self, apply: Callable[[WaveResult], None], failed: Callable[[Exception], None], parent: QtCore.QObject) -> None:
        """生成の結果と失敗の通知先を受け取り、予約処理を親の寿命へ結び付ける。

        Args:
            apply: 完成した形状をシーンへ反映する処理。
            failed: タイマーからの例外をManagerへ報告する処理。
            parent: この予約処理を所有する編集Model。
        """
        super().__init__(parent)
        self._apply: Callable[[WaveResult], None] = apply
        self._failed: Callable[[Exception], None] = failed
        self._steps: Generator[None, None, WaveResult] | None = None
        self._timer: QtCore.QTimer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)

    def request(self, builder: WaveMeshBuilder) -> None:
        """古い分割計算を破棄し、入力が続いても更新予約を先送りし続けない。

        Args:
            builder: 最新値だけを保持する波形生成処理。
        """
        if self._steps is not None:
            self._steps.close()
        self._steps = builder.prepare()
        if not self._timer.isActive():
            self._timer.start(self.UPDATE_DELAY_MS)

    def cancel(self) -> None:
        """Undoや非表示後に形状が書き戻されないよう予約と生成を解放する。"""
        self._timer.stop()
        if self._steps is not None:
            self._steps.close()
            self._steps = None

    def advance(self) -> None:
        """計算を一段だけ進め、完成時は対応する要求だけを反映する。"""
        if self._steps is None:
            return
        try:
            next(self._steps)
        except StopIteration as complete:
            self._steps = None
            self._apply(complete.value)

    def _tick(self) -> None:
        """イベント間で一段だけ計算し、例外をQt内部へ放置しない。"""
        try:
            self.advance()
            if self._steps is not None:
                self._timer.start(0)
        except Exception as exc:
            self.cancel()
            self._failed(exc)

    def finish(self) -> None:
        """中ボタン解放時には最新入力の計算だけを最後まで確定する。"""
        self._timer.stop()
        while self._steps is not None:
            self.advance()
