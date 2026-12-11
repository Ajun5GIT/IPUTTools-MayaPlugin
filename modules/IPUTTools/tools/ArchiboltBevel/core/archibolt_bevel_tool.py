"""IPUTToolsの起動口とView。入力表示と操作通知を担当する。"""
from __future__ import annotations

from typing import ClassVar

from PySide6 import QtCore, QtGui, QtWidgets
from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.errors import ErrorReporter
from IPUTToolsManager.numeric_input import widgets as widgets_module

from . import preview as preview_module
from . import presenter as presenter_module
from . import settings as settings_module
from .runtime import ArchiboltRuntime
from .settings import ArchiboltSettings
from .width_input import MAX_DISTANCE, MAX_FRACTION, WIDTH_DECIMALS, WIDTH_QUANTUM


class ArchiboltBevelTool(QtWidgets.QDialog, ToolBase):
    """Viewを構築してPresenterを組み立てる。Mayaの編集処理は持たない。"""
    _face_a: QtWidgets.QDoubleSpinBox
    _face_b: QtWidgets.QDoubleSpinBox
    _strip_count: QtWidgets.QSpinBox
    _uniform_width: QtWidgets.QCheckBox
    _width_mode_description: QtWidgets.QLabel
    _row_face_a: widgets_module.LabelValueRow
    _row_face_b: widgets_module.LabelValueRow
    _row_strip: widgets_module.LabelValueRow
    _extra_settings: QtWidgets.QCheckBox
    _extra_settings_options: QtWidgets.QWidget
    _delete_history: QtWidgets.QCheckBox
    _drag_multiplier: QtWidgets.QDoubleSpinBox
    _refresh_selection_btn: QtWidgets.QPushButton
    _cancel_btn: QtWidgets.QPushButton

    label: ClassVar[str] = "Archibolt Bevel"
    category: ClassVar[str] = "Modeling"
    description: ClassVar[str] = "Create Arched Edge Bevels"
    icon_name: ClassVar[str] = "icon.png"
    shelf_label: ClassVar[str] = "Archibolt"
    shelf_order: ClassVar[int] = 30

    widthChanged: ClassVar[QtCore.Signal] = QtCore.Signal(int)
    valueChanged: ClassVar[QtCore.Signal] = QtCore.Signal()
    widthModeChanged: ClassVar[QtCore.Signal] = QtCore.Signal(bool)
    multiplierChanged: ClassVar[QtCore.Signal] = QtCore.Signal(float)
    dragStarted: ClassVar[QtCore.Signal] = QtCore.Signal()
    dragUpdated: ClassVar[QtCore.Signal] = QtCore.Signal()
    dragFinished: ClassVar[QtCore.Signal] = QtCore.Signal()
    selectionRequested: ClassVar[QtCore.Signal] = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """表示部品と編集セッションを組み立て、現在の辺選択で起動する。

        Args:
            parent: Mayaのメインウィンドウ。省略時は実行環境から取得する。
        """
        super().__init__(parent or ArchiboltRuntime.maya_main_window())
        self.setObjectName(ArchiboltRuntime.WINDOW_OBJECT_NAME)
        self.setWindowTitle(self.label)
        self.setWindowFlags(QtCore.Qt.Window)
        self.resize(430, 250)
        self.setMinimumWidth(420)
        self.last_status: str = ""
        self._build_ui()
        self._connect_ui()
        model = preview_module.ArchiboltPreviewManager(self)
        self.presenter: presenter_module.BevelPresenter = presenter_module.BevelPresenter(self, model)
        self.presenter.start()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """終了時の入力確定と購読解除をPresenterへ依頼する。"""
        try:
            self.presenter.close()
        except RuntimeError as error:
            self.show_warnings(f"Edit session cleanup failed while closing: {error}")
            ErrorReporter.report_exception("IPUT Tools Error", "Archibolt Bevel の終了処理に失敗しました。", error)
        event.accept()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Enterでは数値だけを確定し、ダイアログを閉じない。"""
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self.commit_inputs()
            self.valueChanged.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def accept(self) -> None:
        """Qtの既定Enter操作で編集画面が閉じることを防ぐ。"""
        return

    def reject(self) -> None:
        """Escapeでも編集結果を維持して終了する。"""
        self.close()

    def _build_ui(self) -> None:
        """設定・追加オプション・操作ボタンを組み合わせて配置する。"""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)
        root.addWidget(self._create_bevel_group())
        self._create_extra_settings()
        root.addWidget(self._extra_settings)
        root.addWidget(self._extra_settings_options)
        root.addStretch(1)
        root.addLayout(self._create_button_row())
        self.set_editing_enabled(False)

    def _create_bevel_group(self) -> QtWidgets.QGroupBox:
        """幅・段数・距離モードを同じ領域で編集できるようにする。"""
        settings_group = QtWidgets.QGroupBox("Bevel Settings")
        settings_layout = QtWidgets.QVBoxLayout(settings_group)
        settings_layout.setContentsMargins(8, 12, 8, 8)
        settings_layout.setSpacing(6)

        self._face_a = self._create_width_input()
        self._face_b = self._create_width_input()

        self._strip_count = widgets_module.SelectAllSpinBox()
        self._strip_count.setRange(1, 99)
        self._strip_count.setValue(4)
        self._strip_count.setKeyboardTracking(True)
        self._strip_count.setButtonSymbols(QtWidgets.QAbstractSpinBox.UpDownArrows)

        self._uniform_width = QtWidgets.QCheckBox("Uniform Width (scene units)")
        self._uniform_width.setChecked(True)
        self._uniform_width.setToolTip("On: constant distance in scene units. Off: fraction of each adjacent face. Input limits prevent overlapping bevels.")
        settings_layout.addWidget(self._uniform_width)
        self._width_mode_description = QtWidgets.QLabel("Constant distance in scene units")
        settings_layout.addWidget(self._width_mode_description)
        self._row_face_a = widgets_module.LabelValueRow("Face A Width", self._face_a)
        self._row_face_b = widgets_module.LabelValueRow("Face B Width", self._face_b)
        self._row_strip = widgets_module.LabelValueRow("Strip Count", self._strip_count)
        settings_layout.addWidget(self._row_face_a)
        settings_layout.addWidget(self._row_face_b)
        settings_layout.addWidget(self._row_strip)
        return settings_group


    @staticmethod
    def _create_width_input() -> QtWidgets.QDoubleSpinBox:
        """両側で同じ精度と置換入力を使用する幅入力を作る。"""
        spin = widgets_module.SelectAllDoubleSpinBox()
        spin.setDecimals(WIDTH_DECIMALS)
        spin.setRange(WIDTH_QUANTUM, MAX_DISTANCE)
        spin.setSingleStep(.01)
        spin.setValue(.1)
        spin.setKeyboardTracking(True)
        spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.UpDownArrows)
        return spin

    def _create_extra_settings(self) -> None:
        """ヒストリ削除とドラッグ倍率を折り畳める領域に配置する。"""
        self._extra_settings = QtWidgets.QCheckBox("Extra Settings")
        self._extra_settings.setToolTip("Show additional settings.")
        self._extra_settings_options = QtWidgets.QWidget()
        extra_layout = QtWidgets.QVBoxLayout(self._extra_settings_options)
        extra_layout.setContentsMargins(12, 0, 0, 0)
        self._delete_history = QtWidgets.QCheckBox("Delete selected mesh history before bevel")
        self._delete_history.setChecked(True)
        self._delete_history.setToolTip("Delete construction history when starting the next bevel. Included in the bevel Undo step.")
        extra_layout.addWidget(self._delete_history)
        self._drag_multiplier = widgets_module.SelectAllDoubleSpinBox()
        self._drag_multiplier.setRange(.001, 1000000.0)
        self._drag_multiplier.setDecimals(3)
        self._drag_multiplier.setValue(1.0)
        self._drag_multiplier.setSuffix(" ×")
        self._drag_multiplier.setToolTip("Width label drag speed. Saved in Maya optionVar; reused across scenes and sessions.")
        drag_row = QtWidgets.QHBoxLayout()
        drag_row.addWidget(QtWidgets.QLabel("Drag Multiplier"))
        drag_row.addWidget(self._drag_multiplier)
        extra_layout.addLayout(drag_row)
        self._extra_settings_options.setVisible(False)


    def _create_button_row(self) -> QtWidgets.QHBoxLayout:
        """選択の取り直しと終了操作を画面下部に配置する。"""
        button_row = QtWidgets.QHBoxLayout()
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.setSpacing(6)

        self._refresh_selection_btn = QtWidgets.QPushButton("Use Current Selection")
        self._cancel_btn = QtWidgets.QPushButton("Close")

        for button in (self._refresh_selection_btn, self._cancel_btn):
            button.setDefault(False)
            button.setAutoDefault(False)
            button.setMinimumHeight(34)
            button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        button_row.addWidget(self._refresh_selection_btn, 1)
        button_row.addWidget(self._cancel_btn, 1)
        return button_row
    def _connect_ui(self) -> None:
        """入力操作を値だけのシグナルへ変換し、Presenterへ通知する。"""
        self._face_a.valueChanged.connect(lambda: self.widthChanged.emit(0))
        self._face_b.valueChanged.connect(lambda: self.widthChanged.emit(1))
        self._strip_count.valueChanged.connect(lambda: self.valueChanged.emit())
        self._uniform_width.toggled.connect(self.widthModeChanged)
        self._extra_settings.toggled.connect(self._extra_settings_options.setVisible)
        self._drag_multiplier.valueChanged.connect(self.multiplierChanged)
        for row in (self._row_face_a, self._row_face_b, self._row_strip):
            row.name_label.dragStarted.connect(self.dragStarted)
            row.name_label.dragging.connect(self.dragUpdated)
            row.name_label.dragFinished.connect(self.dragFinished)
        self._refresh_selection_btn.clicked.connect(self.selectionRequested)
        self._cancel_btn.clicked.connect(self.close)

    def current_settings(self) -> ArchiboltSettings:
        """表示中の入力を、再計算に渡す値オブジェクトとして返す。"""
        return settings_module.ArchiboltSettings(
            face_a_offset=self._face_a.value(), face_b_offset=self._face_b.value(),
            strip_count=self._strip_count.value(), uniform_width=self._uniform_width.isChecked(),
            delete_history_before_bevel=self._delete_history.isChecked())

    def set_width_mode(self, uniform: bool) -> None:
        """数値が距離か割合かをラベルと説明で伝える。"""
        self._row_face_a.name_label.setText("Face A Width" if uniform else "Face A Offset")
        self._row_face_b.name_label.setText("Face B Width" if uniform else "Face B Offset")
        self._width_mode_description.setText("Constant distance in scene units" if uniform else "Relative offset (0–1)")

    def set_width_values(self, values: tuple[float, float], uniform: bool) -> None:
        """信号を再送せずに初期幅を表示する。"""
        for spin, value in zip((self._face_a, self._face_b), values):
            with QtCore.QSignalBlocker(spin):
                spin.setRange(WIDTH_QUANTUM, MAX_DISTANCE if uniform else MAX_FRACTION)
                spin.setValue(value)

    def set_width_ranges(self, values: tuple[float, float], maxima: tuple[float, float]) -> None:
        """必要な変更だけを反映し、入力中の小数をQtに再整形させない。

        Args:
            values: 制約内に収まる表示値。
            maxima: 反対側の値を変えずに入力できる上限。
        """
        for spin, value, maximum in zip((self._face_a, self._face_b), values, maxima):
            with QtCore.QSignalBlocker(spin):
                maximum, value = round(maximum, WIDTH_DECIMALS), round(value, WIDTH_DECIMALS)
                if spin.minimum() != WIDTH_QUANTUM or spin.maximum() != maximum:
                    spin.setRange(WIDTH_QUANTUM, maximum)
                if spin.value() != value:
                    spin.setValue(value)
                spin.setToolTip(f"Editable range: {WIDTH_QUANTUM:g} – {maximum:g}")

    def set_editing_enabled(self, enabled: bool) -> None:
        """選択待ちの間は形状編集に関わる入力を無効にする。"""
        for widget in (self._face_a, self._face_b, self._strip_count, self._uniform_width,
                       self._row_face_a, self._row_face_b, self._row_strip):
            widget.setEnabled(enabled)

    def restore_inputs(self, settings: ArchiboltSettings) -> None:
        """Undo/Redoに対応する値を、再生成を起こさず表示する。"""
        self.set_width_values((settings.face_a_offset, settings.face_b_offset), settings.uniform_width)
        for widget, value in ((self._strip_count, settings.strip_count), (self._uniform_width, settings.uniform_width),
                              (self._delete_history, settings.delete_history_before_bevel)):
            with QtCore.QSignalBlocker(widget):
                if isinstance(widget, QtWidgets.QCheckBox):
                    widget.setChecked(value)
                else:
                    widget.setValue(value)
        self.set_width_mode(settings.uniform_width)

    def set_multiplier(self, value: float) -> None:
        """保存値の読み込み時に、保存処理を再実行せず倍率を表示する。"""
        with QtCore.QSignalBlocker(self._drag_multiplier):
            self._drag_multiplier.setValue(value)

    def multiplier(self) -> float:
        """表示中のドラッグ倍率を返す。"""
        return self._drag_multiplier.value()

    def set_drag_scales(self, scales: tuple[float, float]) -> None:
        """両側の幅ラベルへ、メッシュ寸法に合わせた感度を設定する。"""
        for row, scale in zip((self._row_face_a, self._row_face_b), scales):
            row.name_label.drag_scale = scale

    def is_dragging(self) -> bool:
        """ラベルの公開状態から、数値操作が進行中かを返す。"""
        return any(row.name_label.is_dragging() for row in (self._row_face_a, self._row_face_b, self._row_strip))

    def disarm_labels(self) -> None:
        """カメラ操作や外部Undoの後に中ボタン操作を残さない。"""
        for row in (self._row_face_a, self._row_face_b, self._row_strip):
            row.name_label.set_armed(False)

    def commit_inputs(self) -> None:
        """編集中の文字列を確定してから、形状更新や終了へ進める。"""
        for spin in (self._face_a, self._face_b, self._strip_count):
            spin.interpretText()

    def set_status(self, text: str) -> None:
        """診断用の状態を保持する。画面にはStatus欄を作らない。"""
        self.last_status = text

    @staticmethod
    def show_warnings(text: str) -> None:
        """利用者へ伝える警告をMayaの出力へ一行ずつ送る。"""
        for line in text.splitlines():
            if line.strip():
                ArchiboltRuntime.warning(line)

    @classmethod
    def before_open(cls) -> None:
        """既存画面を閉じ、旧セッションの購読を解除してから開き直す。"""
        for widget in QtWidgets.QApplication.topLevelWidgets():
            if widget.objectName() == ArchiboltRuntime.WINDOW_OBJECT_NAME:
                widget.close()
                widget.deleteLater()

    @classmethod
    def create_widget(cls) -> ArchiboltBevelTool:
        """IPUTToolsの起動APIからMayaを親にした画面を返す。"""
        return cls(parent=ArchiboltRuntime.maya_main_window())


if __name__ == "__main__":
    ArchiboltBevelTool.open()
