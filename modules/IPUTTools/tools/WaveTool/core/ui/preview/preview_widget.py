"""Wave Toolの2DプレビューWidgetを定義する。"""

from __future__ import annotations

from typing import ClassVar

from ...base_shape import WaveShape
from .handles import PreviewHandle, WaveHandleLayout

from PySide6 import QtCore, QtGui, QtWidgets


class WavePreview(QtWidgets.QWidget):
    """波形の2D形状を表示し、ズームとパンを扱うプレビューWidget。"""

    PIXELS_PER_UNIT: ClassVar[float] = 40.0

    base_zoom: float
    zoom: float
    offset_x: float
    offset_y: float
    _handle_radius: float
    _default_view_applied: bool

    requestParamUpdate: ClassVar[QtCore.Signal] = QtCore.Signal(dict)
    dragStarted: ClassVar[QtCore.Signal] = QtCore.Signal()
    dragFinished: ClassVar[QtCore.Signal] = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """波形座標と画面位置を分離し、形状を変えずに拡大縮小やパンを行えるようにする。

        Args:
            parent: 親ウィジェット。
        """
        super().__init__(parent)
        self.setMinimumHeight(250)
        self.shape: WaveShape | None = None
        self.params: dict[str, float | int | bool] = {}
        self.base_zoom = 1.77
        self.zoom = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.last_mouse_pos: QtCore.QPoint | None = None
        self._drag_handle: str | None = None
        self._handles: list[PreviewHandle] = []
        self._handle_radius = 8.0
        self._default_view_applied = False
        self.setMouseTracking(True)

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """初回リサイズ時に既定ビューを適用する。

        Args:
            event: Qtのリサイズイベント。
        """
        super().resizeEvent(event)
        if not self._default_view_applied and self.width() > 0:
            self._default_view_applied = True
            self._apply_default_view()

    def set_data(self, shape: WaveShape, params: dict[str, float | int | bool]) -> None:
        """描画対象の波形とパラメータを設定する。

        Args:
            shape: `unit_points` を持つ波形オブジェクト。
            params: 波形へ渡す描画パラメータ。
        """
        self.shape = shape
        self.params = params
        self._handles = []
        self.update()

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        """ホイール操作でプレビューを拡大縮小する。

        Args:
            event: Qtのホイールイベント。
        """
        delta = event.angleDelta().y()
        zoom_factor = 1.1 if delta > 0 else 0.9
        new_zoom = self.zoom * zoom_factor
        if 0.1 <= new_zoom <= 10.0:
            self.zoom = new_zoom
            self.update()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        """操作点では形状編集、それ以外の中ボタンでは表示移動を開始する。

        Args:
            event: Qtのマウスイベント。
        """
        if event.button() == QtCore.Qt.LeftButton:
            handle = self._handle_at(event.pos())
            if handle is not None:
                self._drag_handle = handle.handle_id
                self.dragStarted.emit()
                self.setCursor(handle.cursor)
                event.accept()
                return

        if event.button() == QtCore.Qt.MiddleButton:
            self.last_mouse_pos = event.pos()
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        """ドラッグ中の形状または表示範囲を更新し、未操作時は操作点を示す。

        Args:
            event: Qtのマウスイベント。
        """
        if self._drag_handle is not None:
            self._update_param_from_handle(self._drag_handle, event.pos())
            event.accept()
            return

        if self.last_mouse_pos is None:
            handle = self._handle_at(event.pos())
            if handle is None:
                self.unsetCursor()
            else:
                self.setCursor(handle.cursor)
            return

        delta = event.pos() - self.last_mouse_pos
        self.offset_x += delta.x()
        self.offset_y += delta.y()
        self.last_mouse_pos = event.pos()
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        """左ボタンの編集を一回の履歴へ確定し、中ボタンの表示移動を終了する。

        Args:
            event: Qtのマウスイベント。
        """
        if event.button() == QtCore.Qt.LeftButton and self._drag_handle is not None:
            self._drag_handle = None
            self.dragFinished.emit()
            handle = self._handle_at(event.pos())
            if handle is None:
                self.unsetCursor()
            else:
                self.setCursor(handle.cursor)
            event.accept()
            return

        if event.button() == QtCore.Qt.MiddleButton:
            self.last_mouse_pos = None
            self.unsetCursor()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def cancel_drag(self) -> None:
        """外部Undo後に古いプレビューハンドルから入力が再送されることを防ぐ。"""
        self._drag_handle = None
        self.last_mouse_pos = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event: QtGui.QMouseEvent) -> None:
        """左ダブルクリックで既定ビューへ戻す。

        Args:
            event: Qtのマウスイベント。
        """
        if event.button() == QtCore.Qt.LeftButton:
            self._apply_default_view()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        """プレビュー背景、グリッド、波形を描画する。

        Args:
            event: Qtの描画イベント。
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(28, 28, 30))
        center_x, center_y = self._view_center()
        effective_zoom = self.base_zoom * self.zoom
        self._draw_grid(painter, center_x, center_y, effective_zoom)
        self._draw_axes(painter, center_x, center_y)
        self._draw_ticks(painter, center_x, center_y, effective_zoom)
        self._draw_wave(painter, center_x, center_y, effective_zoom)
        self._draw_handles(painter, center_x, center_y, effective_zoom)
        self._draw_status(painter)

    def _apply_default_view(self) -> None:
        """原点を左下付近に置く既定ビューへ戻す。"""
        left_margin = 20
        bottom_margin = 20
        self.zoom = 1.0
        self.offset_x = left_margin - (self.width() / 2.0)
        self.offset_y = (self.height() - bottom_margin) - (self.height() / 2.0)
        self.update()

    def _view_center(self) -> tuple[float, float]:
        """現在の画面中心座標を返す。

        Returns:
            tuple[float, float]: X方向とY方向の画面中心。
        """
        return self.width() / 2.0 + self.offset_x, self.height() / 2.0 + self.offset_y

    def _draw_grid(self, painter: QtGui.QPainter, center_x: float, center_y: float, effective_zoom: float) -> None:
        """背景グリッドを描画する。

        Args:
            painter: 描画に使うQPainter。
            center_x: 原点の画面X座標。
            center_y: 原点の画面Y座標。
            effective_zoom: ピクセル換算に使う実効ズーム。
        """
        spacing = self.PIXELS_PER_UNIT * effective_zoom
        painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 65), 1))
        x = center_x % spacing
        while x < self.width():
            painter.drawLine(int(x), 0, int(x), self.height())
            x += spacing

        y = center_y % spacing
        while y < self.height():
            painter.drawLine(0, int(y), self.width(), int(y))
            y += spacing

    def _draw_axes(self, painter: QtGui.QPainter, center_x: float, center_y: float) -> None:
        """原点軸を描画する。

        Args:
            painter: 描画に使うQPainter。
            center_x: 原点の画面X座標。
            center_y: 原点の画面Y座標。
        """
        painter.setPen(QtGui.QPen(QtGui.QColor(100, 100, 110), 2))
        painter.drawLine(int(center_x), 0, int(center_x), self.height())
        painter.drawLine(0, int(center_y), self.width(), int(center_y))

    def _draw_ticks(self, painter: QtGui.QPainter, center_x: float, center_y: float, effective_zoom: float) -> None:
        """5単位ごとの目盛り数値を描画する。

        Args:
            painter: 描画に使うQPainter。
            center_x: 原点の画面X座標。
            center_y: 原点の画面Y座標。
            effective_zoom: ピクセル換算に使う実効ズーム。
        """
        painter.setPen(QtGui.QPen(QtGui.QColor(180, 180, 180), 1))
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        unit_size = self.PIXELS_PER_UNIT * effective_zoom
        self._draw_x_ticks(painter, center_x, center_y, unit_size)
        self._draw_y_ticks(painter, center_x, center_y, unit_size)

    def _draw_x_ticks(self, painter: QtGui.QPainter, center_x: float, center_y: float, unit_size: float) -> None:
        """X軸の目盛り数値を描画する。

        Args:
            painter: 描画に使うQPainter。
            center_x: 原点の画面X座標。
            center_y: 原点の画面Y座標。
            unit_size: 1単位あたりのピクセル数。
        """
        x = center_x
        counter = 0
        while x < self.width():
            if counter % 5 == 0 and counter != 0:
                painter.drawText(int(x) + 2, int(center_y) - 5, f"{counter}")
            x += unit_size
            counter += 1

        x = center_x - unit_size
        counter = -1
        while x > 0:
            if counter % 5 == 0:
                painter.drawText(int(x) + 2, int(center_y) - 5, f"{counter}")
            x -= unit_size
            counter -= 1

    def _draw_y_ticks(self, painter: QtGui.QPainter, center_x: float, center_y: float, unit_size: float) -> None:
        """Y軸の目盛り数値を描画する。

        Args:
            painter: 描画に使うQPainter。
            center_x: 原点の画面X座標。
            center_y: 原点の画面Y座標。
            unit_size: 1単位あたりのピクセル数。
        """
        y = center_y - unit_size
        counter = 1
        while y > 0:
            if counter % 5 == 0:
                painter.drawText(int(center_x) + 5, int(y) + 4, f"{counter}")
            y -= unit_size
            counter += 1

        y = center_y + unit_size
        counter = -1
        while y < self.height():
            if counter % 5 == 0 and counter != 0:
                painter.drawText(int(center_x) + 5, int(y) + 4, f"{counter}")
            y += unit_size
            counter -= 1

    def _draw_wave(self, painter: QtGui.QPainter, center_x: float, center_y: float, effective_zoom: float) -> None:
        """現在の波形を描画する。

        Args:
            painter: 描画に使うQPainter。
            center_x: 原点の画面X座標。
            center_y: 原点の画面Y座標。
            effective_zoom: ピクセル換算に使う実効ズーム。
        """
        if self.shape is None:
            return

        points = self.shape.unit_points(self.params)
        if not points:
            return

        scale = self.PIXELS_PER_UNIT * effective_zoom
        screen_points: list[QtCore.QPointF] = []
        for x, y in points:
            screen_x = center_x + x * scale
            screen_y = center_y - y * scale
            screen_points.append(QtCore.QPointF(screen_x, screen_y))

        painter.setPen(QtGui.QPen(QtGui.QColor(0, 220, 200), 3))
        painter.drawPolyline(QtGui.QPolygonF(screen_points))

    def _draw_handles(self, painter: QtGui.QPainter, center_x: float, center_y: float, effective_zoom: float) -> None:
        """現在の波形に対応した編集点を描き、ドラッグ可能な位置を明示する。

        Args:
            painter: 描画先。
            center_x: 画面上の原点の横位置。
            center_y: 画面上の原点の縦位置。
            effective_zoom: 波形座標からピクセルへの倍率。
        """
        self._handles = WaveHandleLayout(self.shape, self.params).points()
        if not self._handles:
            return

        painter.setPen(QtGui.QPen(QtGui.QColor(235, 215, 215), 2))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(198, 126, 126)))
        for handle in self._handles:
            point = self._world_to_screen(handle.x, handle.y, center_x, center_y, effective_zoom)
            painter.drawEllipse(point, self._handle_radius, self._handle_radius)


    def _handle_at(self, pos: QtCore.QPoint) -> PreviewHandle | None:
        """画面上のマウス位置を編集点と照合し、操作対象を決める。

        Args:
            pos: マウスの画面座標。

        Returns:
            PreviewHandle | None: ヒットした編集点。何もなければNone。
        """
        center_x, center_y = self._view_center()
        effective_zoom = self.base_zoom * self.zoom
        if not self._handles:
            self._handles = WaveHandleLayout(self.shape, self.params).points()
        hit_radius = self._handle_radius + 4.0
        for handle in self._handles:
            point = self._world_to_screen(handle.x, handle.y, center_x, center_y, effective_zoom)
            if QtCore.QLineF(pos, point).length() <= hit_radius:
                return handle
        return None

    def _update_param_from_handle(self, handle_id: str, pos: QtCore.QPoint) -> None:
        """編集点の移動を波形パラメータへ変換し、モデルへ更新を依頼する。

        Args:
            handle_id: ドラッグ中の編集点。
            pos: 移動後の画面座標。
        """
        center_x, center_y = self._view_center()
        effective_zoom = self.base_zoom * self.zoom
        x, y = self._screen_to_world(pos, center_x, center_y, effective_zoom)
        new_params = WaveHandleLayout(self.shape, self.params).parameters(handle_id, x, y)

        if new_params:
            self.requestParamUpdate.emit(new_params)


    @classmethod
    def _world_to_screen(cls, x: float, y: float, center_x: float, center_y: float, effective_zoom: float) -> QtCore.QPointF:
        """波形上の編集点を、描画とヒット判定で同じ画面位置へ変換する。

        Args:
            x: 波形座標系の横位置。
            y: 波形座標系の縦位置。
            center_x: 画面上の原点の横位置。
            center_y: 画面上の原点の縦位置。
            effective_zoom: 座標変換に使う拡大率。

        Returns:
            QtCore.QPointF: 対応する画面座標。
        """
        scale = cls.PIXELS_PER_UNIT * effective_zoom
        return QtCore.QPointF(center_x + x * scale, center_y - y * scale)

    @classmethod
    def _screen_to_world(cls, pos: QtCore.QPoint, center_x: float, center_y: float, effective_zoom: float) -> tuple[float, float]:
        """マウス位置を、波形パラメータの更新に使える波形座標へ戻す。

        Args:
            pos: マウスの画面座標。
            center_x: 画面上の原点の横位置。
            center_y: 画面上の原点の縦位置。
            effective_zoom: 座標変換に使う拡大率。

        Returns:
            tuple[float, float]: 波形座標系の横位置と縦位置。
        """
        scale = cls.PIXELS_PER_UNIT * effective_zoom
        return (pos.x() - center_x) / scale, (center_y - pos.y()) / scale

    def _draw_status(self, painter: QtGui.QPainter) -> None:
        """現在の表示倍率を示し、リセット前後の拡大率を確認できるようにする。

        Args:
            painter: 描画に使うQPainter。
        """
        painter.setPen(QtGui.QPen(QtGui.QColor(200, 200, 200), 1))
        painter.drawText(10, 20, f"Zoom: {self.zoom:.2f}x")
