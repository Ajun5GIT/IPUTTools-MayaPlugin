"""Qtのイベント間で計算を進め、新しい入力で古い計算を破棄する。"""
from __future__ import annotations

from collections.abc import Callable, Generator
from PySide6 import QtCore
from .settings import ArchiboltSettings, MeshBuildResult

PreparedMeshes = list[tuple[str, MeshBuildResult]]
PreviewSteps = Generator[None, None, tuple[ArchiboltSettings, PreparedMeshes]]


class LatestPreview(QtCore.QObject):
    """Maya APIを別スレッドへ渡さず、完成した最新の結果だけを反映する。"""

    def __init__(self, prepare: Callable[[ArchiboltSettings], PreviewSteps], apply: Callable[[ArchiboltSettings, PreparedMeshes], object], failed: Callable[[Exception], None], parent: QtCore.QObject | None = None) -> None:
        """分割生成・反映・失敗通知を受け取り、メインスレッドで更新を調整する。"""
        super().__init__(parent)
        self._prepare: Callable[[ArchiboltSettings], PreviewSteps] = prepare
        self._apply: Callable[[ArchiboltSettings, PreparedMeshes], object] = apply
        self._failed: Callable[[Exception], None] = failed
        self._revision: int = 0
        self._settings: ArchiboltSettings | None = None
        self._steps: PreviewSteps | None = None
        self._advancing: bool = False
        self._timer: QtCore.QTimer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)

    def cancel(self) -> None:
        """進行中の版を無効にし、次のyieldを過ぎた古い結果を反映させない。"""
        self._revision += 1
        self._timer.stop()
        self._settings = None
        if self._steps is not None and not self._advancing:
            self._steps.close()
            self._steps = None

    def request(self, settings: ArchiboltSettings) -> None:
        """待ち行列を作らず、未完成の仕事を直近の入力に置き換える。"""
        self.cancel()
        self._settings = settings
        self._timer.start(0)

    def _advance(self) -> None:
        """一つの計算区間だけを実行し、生成・反映の失敗を通知する。"""
        if self._settings is None:
            return
        revision = self._revision
        steps = self._steps
        self._advancing = True
        try:
            if steps is None:
                steps = self._prepare(self._settings)
                self._steps = steps
            self._advance_steps(steps, revision)
        except Exception as error:
            if revision == self._revision:
                self._settings = None
                self._steps = None
                self._failed(error)
        finally:
            self._advancing = False
            if revision != self._revision and steps is not None:
                steps.close()
                if self._steps is steps:
                    self._steps = None
            if self._settings is not None:
                self._timer.start(0)

    def _advance_steps(self, steps: PreviewSteps, revision: int) -> None:
        """完成した時だけ反映へ進み、キャンセルされた版の結果は破棄する。"""
        try:
            next(steps)
        except StopIteration as complete:
            self._steps = None
            if revision == self._revision:
                self._settings = None
                self._apply(*complete.value)
