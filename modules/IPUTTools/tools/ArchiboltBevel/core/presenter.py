"""表示とMaya編集を仲介し、入力の確定とドラッグの寿命を管理する。"""
from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from PySide6 import QtCore
from IPUTToolsManager.errors import ErrorReporter

from . import preferences
from .settings import ArchiboltSettings
from .width_input import WidthInputService
from .topology import EdgeSelectionRequired

if TYPE_CHECKING:
    from .archibolt_bevel_tool import ArchiboltBevelTool
    from .preview import ArchiboltPreviewManager


class BevelPresenter(QtCore.QObject):
    """画面を作らず、入力・選択・Undo通知に応じて編集と表示を調整する。"""

    READY: ClassVar[str] = "Editing the original mesh. Changes are immediate; use Maya Undo to revert."
    SELECT_NEW: ClassVar[str] = "Select new edges and press Use Current Selection."
    INPUT_DELAY_MS: ClassVar[int] = 120
    DRAG_DELAY_MS: ClassVar[int] = 50

    def __init__(self, view: ArchiboltBevelTool, model: ArchiboltPreviewManager) -> None:
        """表示とModelを公開APIで接続し、入力の確定を調整する。"""
        super().__init__(view)
        self._view: ArchiboltBevelTool = view
        self.model: ArchiboltPreviewManager = model
        self._widths: WidthInputService = WidthInputService(model)
        self._update_timer: QtCore.QTimer = QtCore.QTimer(self)
        self._update_timer.setSingleShot(True)
        self._update_timer.timeout.connect(self.rebuild)
        self._connect_events()

    def _connect_events(self) -> None:
        """Viewの操作通知とModelの編集通知を一か所で接続する。"""
        self._view.widthChanged.connect(self.width_changed)
        self._view.valueChanged.connect(self.value_changed)
        self._view.widthModeChanged.connect(self.width_mode_changed)
        self._view.multiplierChanged.connect(self.multiplier_changed)
        self._view.dragStarted.connect(self.drag_started)
        self._view.dragUpdated.connect(self.drag_updated)
        self._view.dragFinished.connect(self.drag_finished)
        self._view.selectionRequested.connect(self.refresh_selection)
        self.model.warningsChanged.connect(self._view.show_warnings)
        self.model.sessionInvalidated.connect(self.editing_invalidated)
        self.model.settingsRestored.connect(self.restore_settings)
        self.model.selectionAvailable.connect(self.selection_available)
        self.model.dragInterrupted.connect(self.drag_interrupted)

    def start(self) -> None:
        """保存した倍率を表示し、起動時の選択に合う初期幅を設定する。"""
        self._view.set_multiplier(preferences.drag_multiplier())
        self.refresh_selection()

    def _report_error(self, error: Exception) -> None:
        """未選択は操作案内とし、実際の処理障害は詳細付きのモーダルへ渡す。

        Args:
            error: 編集や選択取得で発生した例外。
        """
        if not self.model.selection:
            self._view.set_editing_enabled(False)
        self._view.set_status(str(error))
        self._view.show_warnings(str(error))
        if not isinstance(error, EdgeSelectionRequired):
            ErrorReporter.report_exception("IPUT Tools Error", "Archibolt Bevel の編集処理に失敗しました。", error)

    def sync_width_ranges(self, edited_side: int | None = None) -> None:
        """Modelの制約を表示へ反映し、実際に作れる幅だけを入力可能にする。"""
        if not self.model.selection:
            return
        state = self._widths.ranges(self._view.current_settings(), edited_side)
        self._view.set_width_ranges(state.values, state.maxima)
        self._sync_drag_scales()

    def _initialize_widths(self) -> None:
        """選択の大きさに応じて視認できる初期幅を設定する。"""
        settings = self._view.current_settings()
        self._view.set_width_values(self._widths.initial_values(settings.uniform_width), settings.uniform_width)

    def _sync_drag_scales(self) -> None:
        """メッシュ寸法と保存倍率からドラッグ感度を表示部品へ渡す。"""
        scales = self._widths.drag_scales(self._view.current_settings().uniform_width, self._view.multiplier())
        self._view.set_drag_scales(scales)

    def width_changed(self, side: int) -> None:
        """変更側だけをクランプして、反対側の値を保ったまま更新を予約する。"""
        try:
            self.model.activate_pending_selection()
            self.sync_width_ranges(side)
            self.value_changed()
        except (RuntimeError, ValueError) as error:
            self._report_error(error)

    def value_changed(self) -> None:
        """入力中の連続変更をまとめ、ドラッグ中は専用更新経路へ任せる。"""
        try:
            self.model.activate_pending_selection()
        except RuntimeError as error:
            self._report_error(error)
            return
        self._view.set_status(self.READY)
        if not self._view.is_dragging():
            self.schedule_update()

    def width_mode_changed(self, uniform: bool) -> None:
        """モード変更を即時反映し、同じ数値の意味が切り替わることを表示する。"""
        self._view.set_width_mode(uniform)
        self._update_timer.stop()
        self.rebuild()

    def multiplier_changed(self, value: float) -> None:
        """操作感度をシーンに依存しないoptionVarへ保存する。"""
        preferences.save_drag_multiplier(value)
        if self.model.selection:
            self._sync_drag_scales()

    def schedule_update(self) -> None:
        """文字入力や矢印キーの連続操作を短い遅延でまとめる。"""
        self._update_timer.start(self.INPUT_DELAY_MS)

    def drag_updated(self) -> None:
        """古い計算を直ちに破棄し、直近の入力だけで途中形状を生成する。"""
        self._view.set_status(self.READY)
        self.model.supersede_preview()
        if not self._update_timer.isActive():
            self._update_timer.start(self.DRAG_DELAY_MS)

    def drag_started(self) -> None:
        """選択変更を確定して、ひとつのUndoにまとめる操作を開始する。"""
        self._update_timer.stop()
        try:
            new_selection = self.model.has_pending_selection
            self.model.activate_pending_selection()
            if new_selection:
                self._initialize_widths()
            self.sync_width_ranges()
            self.model.begin_drag()
        except (RuntimeError, ValueError) as error:
            self._report_error(error)

    def drag_finished(self) -> None:
        """マウスを離した時点の最新値を確定し、途中計算を残さない。"""
        self._update_timer.stop()
        if not self.model.is_dragging:
            return
        try:
            self.sync_width_ranges()
            self.model.finish_drag(self._view.current_settings())
            self._view.set_status(self.READY)
        except (RuntimeError, ValueError) as error:
            self._report_error(error)

    def drag_interrupted(self) -> None:
        """Undoや選択変更後に数値操作が継続しないよう、ラベルを解除する。"""
        self._update_timer.stop()
        self._view.disarm_labels()

    def editing_invalidated(self) -> None:
        """シーンを変更する外部操作の後は、古い対象へ再計算しない。"""
        self._update_timer.stop()
        self._view.set_editing_enabled(False)
        self._view.set_status(self.SELECT_NEW)

    def selection_available(self, available: bool) -> None:
        """有効な辺選択が届いた時に入力を再開できる状態にする。"""
        if available:
            self._view.set_editing_enabled(True)
            self._view.set_status("New edges selected. Change a value to edit this selection.")

    def restore_settings(self, settings: ArchiboltSettings | None) -> None:
        """Undo/Redoで表示した形状と入力値を一致させる。"""
        self._update_timer.stop()
        self._view.set_editing_enabled(True)
        if settings is None:
            self._view.set_status("Original mesh restored. Change a value to edit these edges again.")
            return
        self._view.restore_inputs(settings)
        self.sync_width_ranges()
        self._view.set_status(self.READY)

    def rebuild(self) -> None:
        """現在の入力で生成を依頼し、失敗時も次の修正操作を受け付ける。"""
        try:
            self.model.activate_pending_selection()
            self.sync_width_ranges()
            self.model.rebuild_preview(self._view.current_settings())
            self._view.set_editing_enabled(True)
            self._view.set_status(self.READY)
        except (RuntimeError, ValueError) as error:
            self._report_error(error)

    def refresh_selection(self) -> None:
        """現在の辺を新しい編集の基準にして、寸法に合う幅で開始する。"""
        self._update_timer.stop()
        try:
            self.model.capture_selection()
            self._initialize_widths()
            self.sync_width_ranges()
            self._view.set_editing_enabled(True)
            self._view.set_status(self.READY)
            self.schedule_update()
        except (RuntimeError, ValueError) as error:
            self._report_error(error)

    def close(self) -> None:
        """未確定の入力を反映してから、Mayaのコールバックを必ず解除する。"""
        try:
            self._view.disarm_labels()
            self._view.commit_inputs()
            if self._update_timer.isActive() and self.model.selection:
                self.rebuild()
        finally:
            self._update_timer.stop()
            self.model.dispose()
