"""Mayaアプリ内の中ドラッグを一つの入力先へ配送する。"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar
import weakref

from PySide6 import QtCore, QtGui, QtWidgets
from shiboken6 import isValid

if TYPE_CHECKING:
    from .widgets import DragLabel


class DragController(QtCore.QObject):
    """アプリに一つだけ存在し、複数ツール間の選択とイベント購読を管理する。"""

    OBJECT_NAME: ClassVar[str] = "IPUTNumericDragController"

    def __init__(self, app: QtWidgets.QApplication) -> None:
        """アプリの寿命に合わせた管理元を作り、必要時だけイベントを購読する。

        Args:
            app: Mayaが使用するQtアプリケーション。
        """
        super().__init__(app)
        self.setObjectName(self.OBJECT_NAME)
        self._active: weakref.ReferenceType[DragLabel] | None = None
        self._installed: bool = False

    def label_destroyed(self) -> None:
        """操作中のラベルが直接破棄された場合もカーソルと購読を解放する。"""
        label = self._active() if self._active is not None else None
        if label is not None and not isValid(label):
            if label.cursor_overridden:
                QtWidgets.QApplication.restoreOverrideCursor()
            self.reset()

    @classmethod
    def instance(cls) -> DragController:
        """ツールの再読み込みでも既存の管理元を再利用する。

        Returns:
            DragController: Mayaアプリに属する共通の入力管理元。
        """
        app = QtWidgets.QApplication.instance()
        if app is None:
            raise RuntimeError("数値ドラッグにはQApplicationが必要です。")
        existing = app.findChild(QtCore.QObject, cls.OBJECT_NAME, QtCore.Qt.FindDirectChildrenOnly)
        return existing if existing is not None else cls(app)

    def active_label(self) -> DragLabel | None:
        """破棄済みのQt部品を参照せず、現在の操作対象を返す。

        Returns:
            DragLabel | None: 生存する操作対象。対象がない場合はNone。
        """
        label = self._active() if self._active is not None else None
        return label if label is not None and isValid(label) else None

    def activate(self, label: DragLabel) -> None:
        """前の操作を確定してから新しいラベルへ入力先を切り替える。

        Args:
            label: 中ドラッグを受け取る新しい操作対象。
        """
        previous = self.active_label()
        if previous is not None and previous is not label:
            previous.set_armed(False)
        self._active = weakref.ref(label)
        if not self._installed:
            self.parent().installEventFilter(self)
            self._installed = True

    def release(self, label: DragLabel) -> None:
        """解除対象が現在の入力先の場合だけアプリ全体の購読を止める。

        Args:
            label: 選択またはドラッグを終了したラベル。
        """
        if self.active_label() is label:
            self.reset()

    def reset(self) -> None:
        """外部ツールへマウス操作を残さないよう配送を停止する。"""
        self._active = None
        if self._installed:
            self.parent().removeEventFilter(self)
            self._installed = False

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """Altとモーダルを優先し、選択対象にだけ中ドラッグを届ける。

        Args:
            watched: イベントの配送先となるQtオブジェクト。
            event: Mayaアプリ内で発生した入力イベント。

        Returns:
            bool: 数値編集として処理した場合はTrue。
        """
        if event.type() not in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseMove, QtCore.QEvent.MouseButtonRelease, QtCore.QEvent.KeyPress, QtCore.QEvent.ApplicationDeactivate):
            return False
        label = self.active_label()
        if label is None:
            self.reset()
            return False
        if not label.is_armed() and not label.is_dragging():
            self.reset()
            return False
        if event.type() == QtCore.QEvent.ApplicationDeactivate or QtWidgets.QApplication.activeModalWidget() is not None:
            label.set_armed(False)
            return False
        if not label.isEnabled() or not label.spin_box.isEnabled():
            label.set_armed(False)
            return False
        if label.pass_camera_event(event):
            return False
        if watched is label:
            return False
        kind = event.type()
        if kind == QtCore.QEvent.MouseButtonPress and event.button() == QtCore.Qt.MiddleButton:
            label.begin_drag(event)
        elif kind == QtCore.QEvent.MouseMove and label.is_dragging():
            label.drag_to(event)
        elif kind == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.MiddleButton and label.is_dragging():
            label.end_drag()
        else:
            return False
        event.accept()
        return True
