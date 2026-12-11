"""形状やUndoに依存せず、共通操作で整数・小数を編集する部品を提供する。"""

from __future__ import annotations

from typing import ClassVar

from PySide6 import QtCore, QtGui, QtWidgets

from .drag_controller import DragController
from .number_edit import SelectAllDoubleSpinBox, SelectAllSpinBox


class DragLabel(QtWidgets.QLabel):
    """左クリックで選択し、中ドラッグを数値と操作通知へ変換する。"""

    FINE_MULTIPLIER: ClassVar[float] = 0.1
    PIXEL_STEP_FACTOR: ClassVar[float] = 0.5
    dragging: ClassVar[QtCore.Signal] = QtCore.Signal()
    dragStarted: ClassVar[QtCore.Signal] = QtCore.Signal()
    dragFinished: ClassVar[QtCore.Signal] = QtCore.Signal()
    armedChanged: ClassVar[QtCore.Signal] = QtCore.Signal(bool)

    def __init__(self, text: str, spin_box: QtWidgets.QDoubleSpinBox | QtWidgets.QSpinBox, parent: QtWidgets.QWidget | None = None) -> None:
        """入力精度と矢印の刻み幅を独立させ、細かい移動量を保持する。

        Args:
            text: 数値の意味を示すラベル。
            spin_box: このラベルが変更する数値入力欄。
            parent: ラベルを所有するウィジェット。
        """
        super().__init__(text, parent)
        self.spin_box: QtWidgets.QDoubleSpinBox | QtWidgets.QSpinBox = spin_box
        self.drag_scale: float = 1.0
        self.base_sensitivity: float | None = None
        self.click_increment: bool = True
        self._armed: bool = False
        self._drag_button: QtCore.Qt.MouseButton | None = None
        self._drag_last_x: float = 0.0
        self._drag_accum: float = 0.0
        self._drag_changed: bool = False
        self._middle_passthrough: bool = False
        self._drag_cursor_overridden: bool = False
        self.spin_box.installEventFilter(self)
        self.destroyed.connect(DragController.instance().label_destroyed)
        self.setCursor(QtCore.Qt.SizeHorCursor)
        self.setToolTip("Left click: select value. Middle drag in Maya: adjust. Ctrl or Shift: fine adjustment. Alt: camera controls.")

    @property
    def cursor_overridden(self) -> bool:
        """直接破棄された場合に管理元がカーソルだけを復元できる状態を返す。

        Returns:
            bool: この入力がアプリのカーソルを変更している場合はTrue。
        """
        return self._drag_cursor_overridden

    def set_armed(self, armed: bool) -> None:
        """全ツールで一つだけラベルを選択し、解除時は編集中の入力を確定する。

        Args:
            armed: 中ドラッグの操作対象として選ぶ場合はTrue。
        """
        armed = bool(armed and self.isEnabled() and self.spin_box.isEnabled())
        if armed == self._armed:
            if not armed:
                self.end_drag(False)
                DragController.instance().release(self)
            return
        controller = DragController.instance()
        if armed:
            controller.activate(self)
        self._armed = armed
        if not armed:
            self.end_drag(False)
            self._middle_passthrough = False
            controller.release(self)
        self.setStyleSheet("QLabel { color: #ffd84d; }" if armed else "")
        self.armedChanged.emit(armed)

    def is_armed(self) -> bool:
        """別ウィンドウからの中ドラッグをこの入力が受け取るか確認する。

        Returns:
            bool: 操作対象として選択中ならTrue。
        """
        return self._armed

    def is_dragging(self) -> bool:
        """編集側が通常入力と連続操作を区別できる状態を返す。

        Returns:
            bool: 中ボタンによる数値編集が進行中ならTrue。
        """
        return self._drag_button is not None

    def begin_drag(self, event: QtGui.QMouseEvent) -> None:
        """他の入力を解除して、変更前に編集セッションの開始を通知する。

        Args:
            event: 中ボタンの押下位置を含むイベント。
        """
        if self.is_dragging():
            return
        DragController.instance().activate(self)
        self._drag_button = QtCore.Qt.MiddleButton
        self._drag_last_x = event.globalPosition().x()
        self._drag_accum = 0.0
        self._drag_changed = False
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.SizeHorCursor)
        self._drag_cursor_overridden = True
        self.dragStarted.emit()

    def drag_to(self, event: QtGui.QMouseEvent) -> None:
        """移動ごとに感度を判定し、整数でも微小移動の端数を蓄積する。

        Args:
            event: 横移動量と現在の修飾キーを含むイベント。
        """
        current_x = event.globalPosition().x()
        delta = current_x - self._drag_last_x
        self._drag_last_x = current_x
        if delta:
            self._drag_changed = True
        sensitivity = self.base_sensitivity
        if sensitivity is None:
            sensitivity = self.spin_box.singleStep() * self.PIXEL_STEP_FACTOR
        fine = self.FINE_MULTIPLIER if event.modifiers() & (QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier) else 1.0
        self._drag_accum += delta * sensitivity * self.drag_scale * fine
        quantum = 10.0 ** -self.spin_box.decimals() if isinstance(self.spin_box, QtWidgets.QDoubleSpinBox) else 1.0
        units = int(round(self._drag_accum / quantum, 8))
        if units:
            self._drag_accum -= units * quantum
            self._apply_delta(units * quantum)

    def end_drag(self, click_increment: bool = True) -> None:
        """カーソルを戻してから最終入力を確定する通知を送る。

        Args:
            click_increment: 通常の中クリックを一段階の加算として扱うか。
        """
        if not self.is_dragging():
            return
        try:
            if click_increment and self.click_increment and not self._drag_changed:
                self._apply_delta(self.spin_box.singleStep())
        finally:
            self._drag_button = None
            if self._drag_cursor_overridden:
                QtWidgets.QApplication.restoreOverrideCursor()
                self._drag_cursor_overridden = False
            if not self._armed:
                DragController.instance().release(self)
            self.dragFinished.emit()

    def _apply_delta(self, delta: float) -> None:
        """表示精度と許容範囲に合わせ、実際に変化した場合だけ更新を通知する。

        Args:
            delta: 現在値へ加える数値。
        """
        spin = self.spin_box
        previous = spin.value()
        value = round(previous + delta, spin.decimals()) if isinstance(spin, QtWidgets.QDoubleSpinBox) else int(previous + delta)
        spin.setValue(max(spin.minimum(), min(spin.maximum(), value)))
        if spin.value() != previous:
            self.dragging.emit()

    def pass_camera_event(self, event: QtCore.QEvent) -> bool:
        """Altへ渡した操作は中ボタン解放まで数値編集へ戻さない。

        Args:
            event: キー入力またはマウス入力イベント。

        Returns:
            bool: Mayaの通常操作へ配送する必要がある場合はTrue。
        """
        kind = event.type()
        mouse = isinstance(event, QtGui.QMouseEvent)
        alt = bool(event.modifiers() & QtCore.Qt.AltModifier) if mouse else False
        alt = alt or (kind == QtCore.QEvent.KeyPress and event.key() == QtCore.Qt.Key_Alt)
        if alt:
            if self.is_dragging() or (mouse and (event.button() == QtCore.Qt.MiddleButton or event.buttons() & QtCore.Qt.MiddleButton)):
                self._middle_passthrough = True
            self.end_drag(False)
        passthrough = alt or (mouse and self._middle_passthrough)
        if mouse and kind == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.MiddleButton:
            self._middle_passthrough = False
        return passthrough

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        """左クリックを対象選択、中ボタンを値編集として処理する。

        Args:
            event: ラベル上で発生したマウス押下。
        """
        if self.pass_camera_event(event):
            super().mousePressEvent(event)
        elif event.button() == QtCore.Qt.LeftButton:
            self.set_armed(not self._armed)
            event.accept()
        elif event.button() == QtCore.Qt.MiddleButton:
            self.begin_drag(event)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        """ラベル上でもラベル外と同じ感度でドラッグを継続する。

        Args:
            event: ラベル上のマウス移動。
        """
        if self.pass_camera_event(event) or not self.is_dragging():
            super().mouseMoveEvent(event)
            return
        self.drag_to(event)
        event.accept()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        """カメラ操作を妨げず、中ボタン編集の完了を通知する。

        Args:
            event: ラベル上のマウス解放。
        """
        if self.pass_camera_event(event):
            super().mouseReleaseEvent(event)
        elif event.button() == QtCore.Qt.MiddleButton and self.is_dragging():
            self.end_drag()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """数値欄だけが無効化・非表示になった場合も操作対象を解除する。

        Args:
            watched: このラベルに対応する数値入力欄。
            event: 入力欄の状態変更イベント。

        Returns:
            bool: 数値欄の通常処理へ渡すため常にFalse。
        """
        if event.type() == QtCore.QEvent.Hide or (event.type() == QtCore.QEvent.EnabledChange and not self.spin_box.isEnabled()):
            self.set_armed(False)
        return False

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        """閉じた画面や隠れたタブが中ボタン入力を取得し続けることを防ぐ。

        Args:
            event: ラベルの非表示通知。
        """
        self.set_armed(False)
        super().hideEvent(event)

    def changeEvent(self, event: QtCore.QEvent) -> None:
        """ラベル無効化時にカーソルと選択状態を解放する。

        Args:
            event: ラベルの有効状態などの変更通知。
        """
        if event.type() == QtCore.QEvent.EnabledChange and not self.isEnabled():
            self.set_armed(False)
        super().changeEvent(event)


class LabelValueRow(QtWidgets.QWidget):
    """既存の行高を維持してラベル・区切り・入力欄を横に並べる。"""

    def __init__(self, label: str, value_widget: QtWidgets.QWidget, label_width: int = 110, parent: QtWidgets.QWidget | None = None, drag_spin_box: QtWidgets.QDoubleSpinBox | QtWidgets.QSpinBox | None = None) -> None:
        """数値には共通ドラッグを付け、状態表示には通常ラベルを使用する。

        Args:
            label: 左側に表示する項目名。
            value_widget: 右側に配置する入力欄または状態表示。
            label_width: 項目名に確保する幅。
            parent: 行を所有するウィジェット。
            drag_spin_box: 表示部品と操作対象の数値欄が異なる場合の入力先。
        """
        super().__init__(parent)
        spin = drag_spin_box if drag_spin_box is not None else value_widget
        self.name_label: QtWidgets.QLabel = DragLabel(label, spin) if isinstance(spin, (QtWidgets.QDoubleSpinBox, QtWidgets.QSpinBox)) else QtWidgets.QLabel(label)
        self.name_label.setFixedWidth(label_width)
        self.name_label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.colon_label: QtWidgets.QLabel = QtWidgets.QLabel(":")
        self.colon_label.setFixedWidth(10)
        self.colon_label.setAlignment(QtCore.Qt.AlignCenter)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.name_label)
        layout.addWidget(self.colon_label)
        layout.addWidget(value_widget, 1)
