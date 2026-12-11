"""数値全体の置換入力と部分編集を両立する入力欄を提供する。"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets


class NumberEdit(QtWidgets.QLineEdit):
    """初回クリックとダブルクリックで接頭辞・接尾辞を除く数値を選択する。"""

    def __init__(self, spin_box: QtWidgets.QAbstractSpinBox) -> None:
        """スピンボックスの検証と表示形式を保ったまま編集操作を統一する。

        Args:
            spin_box: この入力欄を所有する整数または小数の入力部品。
        """
        super().__init__(spin_box)
        self._spin_box: QtWidgets.QAbstractSpinBox = spin_box
        self._select_on_release: bool = False
        self._press_position: QtCore.QPointF | None = None

    def focusInEvent(self, event: QtGui.QFocusEvent) -> None:
        """フォーカス移動直後に値全体を置換できるよう準備する。

        Args:
            event: フォーカスを取得した理由を含むイベント。
        """
        super().focusInEvent(event)
        self._select_on_release = event.reason() == QtCore.Qt.MouseFocusReason
        self._spin_box.selectAll()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        """クリックと文字選択ドラッグを区別するために押下位置を保持する。

        Args:
            event: 入力欄上のマウス押下。
        """
        self._press_position = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        """初回クリックだけ全選択し、二度目以降の部分編集を許可する。

        Args:
            event: 入力欄上のマウス解放。
        """
        super().mouseReleaseEvent(event)
        if self._select_on_release and event.button() == QtCore.Qt.LeftButton and self._press_position is not None:
            if (event.position() - self._press_position).manhattanLength() < QtWidgets.QApplication.startDragDistance():
                self._spin_box.selectAll()
        self._select_on_release = False

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:
        """小数点を含む数値全体を選び、単語単位の選択を防ぐ。

        Args:
            event: 入力欄上のダブルクリック。
        """
        super().mouseDoubleClickEvent(event)
        if event.button() == QtCore.Qt.LeftButton:
            self._spin_box.selectAll()
            self._select_on_release = False


class SelectAllDoubleSpinBox(QtWidgets.QDoubleSpinBox):
    """小数点と接尾辞を含む表示でも値全体を置換できる小数入力。"""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """Qtの数値検証を維持して共通の文字編集を組み込む。

        Args:
            parent: 入力欄を所有するウィジェット。
        """
        super().__init__(parent)
        self.setLineEdit(NumberEdit(self))


class SelectAllSpinBox(QtWidgets.QSpinBox):
    """初回クリックで整数全体を置換できる数値入力。"""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """整数の検証を維持して共通の文字編集を組み込む。

        Args:
            parent: 入力欄を所有するウィジェット。
        """
        super().__init__(parent)
        self.setLineEdit(NumberEdit(self))
