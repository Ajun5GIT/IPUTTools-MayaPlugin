"""波形の表示と編集Modelを接続し、Qt操作の境界で失敗を通知する。"""

from __future__ import annotations

from typing import TYPE_CHECKING
from PySide6 import QtCore

from IPUTToolsManager.errors import ErrorReporter
from . import model as model_module

if TYPE_CHECKING:
    from .wave_tool import WaveTool


class WavePresenter(QtCore.QObject):
    """入力変更とドラッグの開始・終了を形状編集へ接続する。"""

    def __init__(self, view: WaveTool) -> None:
        """Modelからの中断と復元を表示側の公開操作へ接続する。

        Args:
            view: 波形の入力とプレビューを表示するウィンドウ。
        """
        super().__init__(view)
        self._view: WaveTool = view
        self.model: model_module.WaveModel = model_module.WaveModel(self)
        self.model.geometryChanged.connect(view.update_preview)
        self.model.editingInterrupted.connect(view.disarm_labels)
        self.model.inputsRestored.connect(view.restore_inputs)
        self.model.failed.connect(self.report_failure)

    def value_changed(self) -> None:
        """表示を即時更新し、生成済みメッシュには最新の入力だけを予約する。"""
        self._view.update_preview()
        self.model.request(self._view.current_shape(), self._view.current_params())

    def drag_started(self) -> None:
        """数値の変更前に一回の連続編集を開始する。"""
        try:
            self._view.configure_drag_sensitivity()
            self.model.begin_drag()
        except Exception as exc:
            self.report_failure(exc)
            raise

    def drag_finished(self) -> None:
        """中ボタン解放時の入力を確定し、古い計算を残さない。"""
        try:
            self.model.finish_drag()
        except Exception as exc:
            self.report_failure(exc)
            raise

    def create(self) -> None:
        """明示的な作成操作を一回のUndoとして実行する。"""
        try:
            self.model.create(self._view.current_shape(), self._view.current_params())
        except Exception as exc:
            self.report_failure(exc)
            raise

    def tab_changed(self) -> None:
        """非表示のタブへの保留更新を終了してから新しい波形を表示する。"""
        self.drag_finished()
        self._view.disarm_labels()
        self.model.activate(self._view.current_shape().name)
        self._view.update_preview()

    def report_failure(self, exc: Exception) -> None:
        """有効な結果を維持し、タイマーの例外もManagerのログとモーダルへ渡す。

        Args:
            exc: 生成または形状反映で発生した例外。
        """
        failures: list[Exception] = [exc]
        try:
            self.model.cancel()
            self._view.disarm_labels()
            self.model.sync_inputs()
            self._view.update_preview()
        except Exception as recovery_error:
            failures.append(recovery_error)
        reported = exc if len(failures) == 1 else ExceptionGroup("波形の更新と入力値の復元に失敗しました。", failures)
        ErrorReporter.report_exception("IPUT Tools Error", "Wave Tool の形状更新に失敗しました。", reported)

    def close(self) -> None:
        """終了時は最後の入力を確定し、失敗時も購読と予約を解放する。"""
        try:
            self.drag_finished()
        finally:
            self._view.disarm_labels()
            self.model.dispose()
