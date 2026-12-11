"""共通ToolBaseの起動契約で、画面・移動・ガイドの操作を接続する。"""

from __future__ import annotations

from pathlib import Path
import re
from typing import ClassVar

from maya import cmds
from PySide6 import QtCore, QtGui, QtWidgets

from IPUTToolsManager.errors import ErrorReporter
from IPUTToolsManager.numeric_input.preferences import DragPreferences
from IPUTToolsManager.tool_base import ToolBase

from .amount_edit import AmountEdit
from .plugin_loader import MoveAlongEdgePluginLoader
from .runtime import MoveAlongEdgeRuntime
from .state_parser import MoveAlongEdgeStateParser
from .view import MoveAlongEdgeView
from .viewport_guide import ViewportGuide


class MoveAlongEdgeTool(QtWidgets.QDialog, ToolBase):
    """参照方向に沿った移動を、共通の入力と一回のUndoへ接続する。"""

    label: ClassVar[str] = "Move Along Edge"
    category: ClassVar[str] = "Modeling"
    description: ClassVar[str] = "Move Selection Along an Edge"
    icon_name: ClassVar[str] = "icon.png"
    shelf_label: ClassVar[str] = "Move Along Edge"
    shelf_order: ClassVar[int] = 15

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """プラグイン検証後に画面を作り、起動失敗時にも購読を残さない。

        Args:
            parent: 親ウィジェット。省略時はMayaのメインウィンドウ。
        """
        super().__init__(parent if parent is not None else MoveAlongEdgeRuntime.maya_main_window())
        root = self.tool_root() or Path(__file__).resolve().parents[1]
        self.plugin_loader: MoveAlongEdgePluginLoader = MoveAlongEdgePluginLoader(root)
        self.plugin_loader.ensure_loaded()
        self.setWindowTitle(self.label)
        self.setObjectName(MoveAlongEdgeRuntime.window_object_name)
        self.setMinimumWidth(340)
        main = QtWidgets.QVBoxLayout(self)
        main.setContentsMargins(6, 6, 6, 6)
        self._last_amount: float = 0.0
        self._drag_preferences: DragPreferences = DragPreferences("MoveAlongEdge")
        self.view: MoveAlongEdgeView = MoveAlongEdgeView(self, self._drag_preferences.read())
        main.addWidget(self.view)
        self._guide: ViewportGuide = ViewportGuide()
        self._amount_edit: AmountEdit = AmountEdit(self)
        self.destroyed.connect(self._amount_edit.dispose)
        self.destroyed.connect(self._guide.disable)
        self._connect_signals()
        try:
            self.reset_amount()
            if cmds.filterExpand(selectionMask=32):
                self.load_reference_edge()
            self._guide.enable(self.view.guide_size_spin.value())
        except Exception:
            self._amount_edit.dispose()
            self._guide.disable()
            raise
        self.resize(340, self.sizeHint().height())

    def _connect_signals(self) -> None:
        """確定入力・連続ドラッグ・シーン通知をそれぞれ同じ更新経路へ接続する。"""
        view = self.view
        view.load_btn.clicked.connect(self.load_reference_edge)
        view.reset_btn.clicked.connect(self.reset_amount)
        view.guide_chk.toggled.connect(self.set_viewport_guide)
        view.amount_spin.valueChanged.connect(self._on_amount_edited)
        view.amount_spin.editingFinished.connect(self._on_amount_edited)
        view.guide_size_spin.valueChanged.connect(self._apply_current_guide_size)
        view.drag_multiplier.valueChanged.connect(self._drag_preferences.save)
        view.amount_row.name_label.dragStarted.connect(self._begin_amount_drag)
        view.amount_row.name_label.dragging.connect(self._on_amount_drag)
        view.amount_row.name_label.dragFinished.connect(self._amount_edit.finish)
        self._amount_edit.restored.connect(self._restore_amount)
        self._amount_edit.interrupted.connect(self._disarm_labels)
        self._amount_edit.selectionChanged.connect(self._selection_changed)
        self._amount_edit.sceneChanged.connect(self.reset_amount)

    @staticmethod
    def _edge_display_text(edge: str | None) -> str:
        """Mayaの辺番号を維持し、ノードの長いパスだけを読みやすく省略する。

        Args:
            edge: Mayaが返す参照辺。未設定の場合はNone。

        Returns:
            str: メッシュ名と辺番号。未設定の場合は---。
        """
        if edge is None:
            return "---"
        match = re.fullmatch(r"(.+)\.e\[(\d+)\]", edge)
        if match is None:
            raise ValueError(f"参照辺の形式が不正です: {edge}")
        return f"{match[1].rsplit('|', 1)[-1]} 辺 {match[2]}"

    def refresh_state(self) -> None:
        """現在のプラグイン状態から、参照名と方向を同時に更新する。"""
        edge, x, y, z = MoveAlongEdgeStateParser.parse(cmds.moveAlongEdgeQuery())
        self.view.edge_value.setText(self._edge_display_text(edge))
        self.view.edge_value.setToolTip(edge or "")
        self.view.direction_value.setText(f"X {x:.3f}   Y {y:.3f}   Z {z:.3f}".replace("-0.000", "0.000"))

    def load_reference_edge(self) -> None:
        """選択した辺を次の移動の方向として登録し、ガイドも新しい参照へ更新する。"""
        self._disarm_labels()
        self._amount_edit.reset()
        try:
            cmds.moveAlongEdgeLoadReference()
            self._restore_amount(0.0)
            self.refresh_state()
            if self.view.guide_chk.isChecked():
                self._guide.refresh_reference(self.view.guide_size_spin.value())
        except (RuntimeError, ValueError) as error:
            ErrorReporter.report_exception("IPUT Tools Error", "Move Along Edgeの参照辺を取得できませんでした。", error)
            raise

    def _selection_changed(self) -> None:
        """参照方向を維持したまま、新しい選択対象の移動量を0から開始する。"""
        self._disarm_labels()
        self._restore_amount(0.0)

    def _disarm_labels(self) -> None:
        """終了や履歴操作のあと、非表示の数値欄が中ドラッグを受け取らないようにする。"""
        self.view.amount_row.name_label.set_armed(False)
        self.view.guide_size_row.name_label.set_armed(False)

    def _begin_amount_drag(self) -> None:
        """選択対象の寸法と保存倍率を使い、細かな連続移動を開始する。"""
        try:
            label = self.view.amount_row.name_label
            label.base_sensitivity = self._amount_edit.distance_sensitivity()
            label.drag_scale = self.view.drag_multiplier.value()
            self._amount_edit.begin(self._last_amount)
        except (RuntimeError, ValueError) as error:
            self._disarm_labels()
            ErrorReporter.report_exception("IPUT Tools Error", "Move Along Edgeの連続移動を開始できませんでした。", error)
            raise

    def _on_amount_drag(self) -> None:
        """一回のUndoに含まれる最終移動量を更新し、失敗時は未適用の数値を戻す。"""
        current = self.view.amount_spin.value()
        try:
            self._amount_edit.update(current)
            self._last_amount = current
        except RuntimeError as error:
            self._disarm_labels()
            self._restore_amount(self._last_amount)
            ErrorReporter.report_exception("IPUT Tools Error", "Move Along Edgeの連続移動に失敗しました。", error)
            raise

    def _on_amount_edited(self) -> None:
        """Qtのロケールに従った確定値を適用し、矢印操作もフォーカス移動なしで反映する。"""
        if self._amount_edit.active:
            return
        with QtCore.QSignalBlocker(self.view.amount_spin):
            self.view.amount_spin.interpretText()
        current = self.view.amount_spin.value()
        try:
            self._amount_edit.move(current, self._last_amount)
            self._last_amount = current
        except RuntimeError as error:
            self._restore_amount(self._last_amount)
            ErrorReporter.report_exception("IPUT Tools Error", "Move Along Edgeの移動に失敗しました。", error)
            raise

    def _restore_amount(self, value: float) -> None:
        """シーンに反映済みの値だけを表示し、次の入力の差分基準をそろえる。

        Args:
            value: 確定済み、またはUndoで復元された移動量。
        """
        self._last_amount = value
        with QtCore.QSignalBlocker(self.view.amount_spin):
            self.view.amount_spin.setValue(value)

    def reset_amount(self) -> None:
        """メッシュの位置は変えず、移動量の表示と参照方向を解除する。"""
        self._disarm_labels()
        self._amount_edit.reset()
        cmds.moveAlongEdgeClearReference()
        self._restore_amount(0.0)
        self.refresh_state()

    def set_viewport_guide(self, checked: bool) -> None:
        """チェック状態に従って、元のMayaツールを保持しながらガイドを切り替える。

        Args:
            checked: ガイドを有効にする場合はTrue。
        """
        if checked:
            self._guide.enable(self.view.guide_size_spin.value())
        else:
            self._guide.disable()

    def _apply_current_guide_size(self) -> None:
        """非表示中の変更もプラグインへ渡し、表示値と矢印サイズの不一致を防ぐ。"""
        self._guide.set_size(self.view.guide_size_spin.value())

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        """非表示後に入力が続かないよう、編集中の値を確定して操作対象を解除する。

        Args:
            event: Qtの非表示通知。
        """
        if hasattr(self, "_amount_edit"):
            self._disarm_labels()
            self._amount_edit.finish()
        super().hideEvent(event)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """終了やリロードの際に、購読とガイドを解放してから画面を閉じる。

        Args:
            event: Qtの終了通知。
        """
        try:
            self._disarm_labels()
            self._amount_edit.dispose()
        finally:
            try:
                self._guide.disable()
            finally:
                super().closeEvent(event)

    @classmethod
    def before_open(cls) -> None:
        """既存画面を正規の終了経路で閉じ、多重起動による購読の重複を防ぐ。"""
        MoveAlongEdgeRuntime.delete_existing_window()

    @classmethod
    def create_widget(cls) -> MoveAlongEdgeTool:
        """Managerの共通起動処理へ、未表示の現行ツールを渡す。

        Returns:
            MoveAlongEdgeTool: プラグイン検証とイベント購読が完了したツール。
        """
        return cls()
