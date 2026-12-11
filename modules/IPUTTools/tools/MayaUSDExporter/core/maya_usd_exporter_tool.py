"""IPUTToolsManager から起動する Maya USD Exporter UI を提供する。"""

from __future__ import annotations

import traceback
from typing import ClassVar

from maya import cmds
from PySide6 import QtCore, QtWidgets

from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.numeric_input import DragLabel, SelectAllSpinBox

from .exporter import MayaUSDSceneExporter


class MayaUSDExporterTool(QtWidgets.QDialog, ToolBase):
    """Maya シーンを USD と lookdev 情報へ書き出す UI を提供する。"""

    label: ClassVar[str] = "Maya USD Exporter"
    category: ClassVar[str] = "USD"
    description: ClassVar[str] = "Export Maya Scenes to USD"
    icon_name: ClassVar[str] = "icon.png"
    shelf_label: ClassVar[str] = "USD Export"
    shelf_order: ClassVar[int] = 10
    WINDOW_NAME: ClassVar[str] = "mayaUsdExportGui"

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """UI とエクスポータを初期化し、操作可能なダイアログを準備する。"""
        super().__init__(parent)
        self._exporter: MayaUSDSceneExporter = MayaUSDSceneExporter()
        self.btn: QtWidgets.QPushButton
        self.status: QtWidgets.QLabel
        self._timer: QtCore.QTimer
        self.out_dir: QtWidgets.QLineEdit
        self.scope_combo: QtWidgets.QComboBox
        self.sel_label: QtWidgets.QLabel
        self.res_group: QtWidgets.QGroupBox
        self.res_x: QtWidgets.QSpinBox
        self.res_y: QtWidgets.QSpinBox
        self.cb_open: QtWidgets.QCheckBox
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle(self.label)
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowMinimizeButtonHint)
        self.setMinimumWidth(360)
        self._build_ui()

    def _build_ui(self) -> None:
        """書き出し設定を操作するための UI 全体を構築する。"""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self._build_output_group(layout)
        self._build_scope_group(layout)
        self._build_resolution_group(layout)
        self._build_option_group(layout)
        self.btn = QtWidgets.QPushButton("Export USD")
        self.btn.setMinimumHeight(30)
        self.btn.clicked.connect(self._export)
        layout.addWidget(self.btn)
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: gray;")
        layout.addWidget(self.status)
        layout.addStretch(1)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(800)
        self._timer.timeout.connect(self._refresh_sel)
        self._timer.start()

    def _build_output_group(self, parent_layout: QtWidgets.QVBoxLayout) -> None:
        """出力先フォルダを選択する UI を構築する。"""
        output_group = QtWidgets.QGroupBox("Output")
        output_form = QtWidgets.QFormLayout(output_group)
        output_form.setContentsMargins(8, 6, 8, 6)
        output_form.setSpacing(4)
        self.out_dir = QtWidgets.QLineEdit(self._exporter.output_dir)
        browse_button = QtWidgets.QPushButton("...")
        browse_button.setFixedWidth(28)
        browse_button.clicked.connect(self._browse)
        output_row = QtWidgets.QHBoxLayout()
        output_row.setSpacing(4)
        output_row.addWidget(self.out_dir)
        output_row.addWidget(browse_button)
        output_form.addRow("Folder:", self._wrap(output_row))
        parent_layout.addWidget(output_group)

    def _build_scope_group(self, parent_layout: QtWidgets.QVBoxLayout) -> None:
        """書き出し範囲を選択する UI を構築する。"""
        scope_group = QtWidgets.QGroupBox("Scope")
        scope_layout = QtWidgets.QVBoxLayout(scope_group)
        scope_layout.setContentsMargins(8, 6, 8, 6)
        scope_layout.setSpacing(4)
        self.scope_combo = QtWidgets.QComboBox()
        self.scope_combo.addItems(["Auto (selection if any)", "Whole scene", "Selection only"])
        scope_layout.addWidget(self.scope_combo)
        self.sel_label = QtWidgets.QLabel(self._selection_text())
        self.sel_label.setStyleSheet("color: gray;")
        scope_layout.addWidget(self.sel_label)
        parent_layout.addWidget(scope_group)

    def _build_resolution_group(self, parent_layout: QtWidgets.QVBoxLayout) -> None:
        """解像度上書きを指定する UI を構築する。"""
        self.res_group = QtWidgets.QGroupBox("Resolution override (optional)")
        self.res_group.setCheckable(True)
        self.res_group.setChecked(False)
        resolution_form = QtWidgets.QFormLayout(self.res_group)
        resolution_form.setContentsMargins(8, 6, 8, 6)
        resolution_form.setSpacing(4)
        self.res_x = SelectAllSpinBox()
        self.res_x.setRange(16, 16384)
        self.res_x.setValue(1920)
        self.res_y = SelectAllSpinBox()
        self.res_y.setRange(16, 16384)
        self.res_y.setValue(1080)
        resolution_form.addRow(DragLabel("Width:", self.res_x), self.res_x)
        resolution_form.addRow(DragLabel("Height:", self.res_y), self.res_y)
        parent_layout.addWidget(self.res_group)

    def _build_option_group(self, parent_layout: QtWidgets.QVBoxLayout) -> None:
        """書き出し時の追加オプション UI を構築する。"""
        option_group = QtWidgets.QGroupBox("Options")
        option_layout = QtWidgets.QVBoxLayout(option_group)
        option_layout.setContentsMargins(8, 6, 8, 6)
        option_layout.setSpacing(2)
        self.cb_open = QtWidgets.QCheckBox("Open output folder when done")
        self.cb_open.setChecked(True)
        option_layout.addWidget(self.cb_open)
        parent_layout.addWidget(option_group)

    def _wrap(self, layout: QtWidgets.QLayout) -> QtWidgets.QWidget:
        """レイアウトをフォーム行へ配置できる QWidget に包んで返す。"""
        widget = QtWidgets.QWidget()
        widget.setLayout(layout)
        return widget

    def _selection_text(self) -> str:
        """現在の選択状態を UI 表示用の短い文字列へ変換して返す。"""
        selection = cmds.ls(selection=True, long=True) or []
        if not selection:
            return "Selection: (none) -> whole scene"
        return f"Selection: {len(selection)} node(s)"

    def _refresh_sel(self) -> None:
        """選択状態ラベルを最新の Maya 選択に合わせて更新する。"""
        self.sel_label.setText(self._selection_text())

    def _browse(self) -> None:
        """出力先フォルダを選ぶダイアログを開き、選択結果を UI に反映する。"""
        directory = QtWidgets.QFileDialog.getExistingDirectory(self, "Output Folder", self.out_dir.text())
        if directory:
            self.out_dir.setText(directory)

    def _export(self) -> None:
        """UI の設定を読み取り、USD 書き出しを実行する。"""
        output_dir = self.out_dir.text().strip()
        if output_dir:
            self._exporter.output_dir = output_dir
        scope = self.scope_combo.currentIndex()
        previous_selection = cmds.ls(selection=True, long=True) or []
        try:
            self._apply_scope(scope, previous_selection)
            self._set_exporting_state()
            usd_path = self._exporter.export_current_scene_to_usd(open_output_folder=self.cb_open.isChecked())
            if self.res_group.isChecked() and usd_path:
                self._override_resolution(usd_path, self.res_x.value(), self.res_y.value())
            self.status.setStyleSheet("color: #8f8;")
            self.status.setText(f"Done:\n{usd_path}")
        except Exception as exc:
            self._fail(f"Export failed.\n{traceback.format_exc()}")
            print(exc)
            raise
        finally:
            self.btn.setEnabled(True)
            self._restore_selection(previous_selection, scope)

    def _apply_scope(self, scope: int, previous_selection: list[str]) -> None:
        """UI の書き出し範囲設定を Maya の選択状態へ反映する。"""
        if scope == 1:
            cmds.select(clear=True)
        elif scope == 2 and not previous_selection:
            raise RuntimeError("Selection only is enabled, but nothing is selected.")

    def _set_exporting_state(self) -> None:
        """書き出し中であることを UI に表示し、二重実行を防ぐ。"""
        self.btn.setEnabled(False)
        self.status.setStyleSheet("color: #ddd;")
        self.status.setText("Exporting...")
        QtWidgets.QApplication.processEvents()

    def _restore_selection(self, previous_selection: list[str], scope: int) -> None:
        """書き出し前の Maya 選択状態を復元する。"""
        if previous_selection:
            cmds.select(previous_selection, replace=True)
        elif scope == 1:
            cmds.select(clear=True)

    def _override_resolution(self, usd_path: str, width: int, height: int) -> None:
        """書き出し済み USD の lookdev 解像度メタデータを上書きする。"""
        from pxr import Sdf, Usd

        stage = Usd.Stage.Open(usd_path)
        if not stage:
            raise RuntimeError(f"USD を開けません: {usd_path}")
        for prim in stage.Traverse():
            if prim.GetName() != "_lookdevSettings":
                continue
            for name, value in [("userProperties:render:width", int(width)), ("userProperties:render:height", int(height))]:
                attr = prim.GetAttribute(name)
                if not attr:
                    attr = prim.CreateAttribute(name, Sdf.ValueTypeNames.Int)
                attr.Set(int(value))
            break
        stage.GetRootLayer().Save()

    def _fail(self, message: str) -> None:
        """失敗内容を UI と Script Editor の両方へ表示する。"""
        self.status.setStyleSheet("color: #f88;")
        self.status.setText(message)
        print(message)

    @classmethod
    def before_open(cls) -> None:
        """既存の Maya USD Exporter ウィンドウを閉じ、新しい UI を開ける状態にする。"""
        for widget in QtWidgets.QApplication.allWidgets():
            if widget.objectName() == cls.WINDOW_NAME:
                widget.close()
                widget.deleteLater()
        workspace_control = f"{cls.WINDOW_NAME}WorkspaceControl"
        if cmds.workspaceControl(workspace_control, exists=True):
            cmds.deleteUI(workspace_control, control=True)

    @classmethod
    def create_widget(cls) -> MayaUSDExporterTool:
        """Maya USD Exporter のウィジェットを生成して返す。"""
        return cls()
