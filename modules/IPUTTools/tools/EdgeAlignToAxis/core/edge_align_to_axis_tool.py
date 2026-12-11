"""IPUTToolsManager から起動される EdgeAlignToAxis ダイアログを扱う。"""

from __future__ import annotations

import re
from typing import ClassVar

from maya import cmds

from IPUTToolsManager.tool_base import ToolBase

from .math_utils import MathUtils
from .maya_utils import MayaUtils
from PySide6 import QtCore, QtWidgets
from .runtime import EdgeAlignRuntime


class EdgeAlignToAxisTool(QtWidgets.QDialog, ToolBase):
    """2 本の隣接エッジを指定したワールド軸へ整列する UI クラス。"""

    label: ClassVar[str] = "Edge Align To Axis"
    category: ClassVar[str] = "Modeling"
    description: ClassVar[str] = "Align Edges to Scene Axes"
    icon_name: ClassVar[str] = "icon.png"
    shelf_label: ClassVar[str] = "Edge Align"
    shelf_order: ClassVar[int] = 20

    WINDOW_NAME: ClassVar[str] = "AJ_EdgeAlignToAxisTool"
    DEFAULT_WIDTH: ClassVar[int] = 600
    DEFAULT_HEIGHT: ClassVar[int] = 270
    MINIMUM_WIDTH: ClassVar[int] = 580
    LABEL_WIDTH: ClassVar[int] = 156
    EDGE_BUTTON_HEIGHT: ClassVar[int] = 36
    CONTROL_HEIGHT: ClassVar[int] = 28
    ALIGN_BUTTON_HEIGHT: ClassVar[int] = 40
    SMALL_BUTTON_WIDTH: ClassVar[int] = 88
    SIGN_COMBO_WIDTH: ClassVar[int] = 54

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """
        Maya の親ウィンドウを基準にダイアログを初期化し、現在選択中のエッジを反映する。

        Args:
            parent: Qt の親ウィジェット。省略時は Maya メインウィンドウ。
        """
        super().__init__(parent or EdgeAlignRuntime.maya_main_window())
        self.primary_edge: str | None = None
        self.secondary_edge: str | None = None
        self.primary_edge_label: QtWidgets.QLabel
        self.secondary_edge_label: QtWidgets.QLabel
        self.load_two_btn: QtWidgets.QPushButton
        self.swap_btn: QtWidgets.QPushButton
        self.clear_btn: QtWidgets.QPushButton
        self.primary_axis_combo: QtWidgets.QComboBox
        self.primary_sign_combo: QtWidgets.QComboBox
        self.secondary_axis_combo: QtWidgets.QComboBox
        self.secondary_sign_combo: QtWidgets.QComboBox
        self.translation_combo: QtWidgets.QComboBox
        self.align_btn: QtWidgets.QPushButton
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle(self.label)
        self.setWindowFlags(QtCore.Qt.Window)
        self.setMinimumWidth(self.MINIMUM_WIDTH)
        self.resize(self.DEFAULT_WIDTH, self.DEFAULT_HEIGHT)
        self._build_ui()
        self._connect_signals()
        self.load_selected_two_edges(silent=True)

    def _build_ui(self) -> None:
        """
        操作に必要なエッジ選択、軸指定、実行ボタンを配置した UI を構築する。
        """
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(8)

        edges_group = QtWidgets.QGroupBox("Required Edges")
        edges_layout = QtWidgets.QVBoxLayout(edges_group)
        edges_layout.setContentsMargins(8, 14, 8, 8)
        edges_layout.setSpacing(8)
        self.primary_edge_label = self._create_edge_value_label()
        self.secondary_edge_label = self._create_edge_value_label()
        edges_layout.addLayout(self._create_labeled_row("Primary Edge:", self.primary_edge_label, self.LABEL_WIDTH))
        edges_layout.addLayout(self._create_labeled_row("Secondary Edge:", self.secondary_edge_label, self.LABEL_WIDTH))
        edges_layout.addLayout(self._create_edge_button_row())
        main_layout.addWidget(edges_group)

        axis_group = QtWidgets.QGroupBox("Target Axes")
        axis_layout = QtWidgets.QVBoxLayout(axis_group)
        axis_layout.setContentsMargins(8, 14, 8, 8)
        axis_layout.setSpacing(8)
        self.primary_axis_combo, self.primary_sign_combo = self._create_axis_controls("X")
        self.secondary_axis_combo, self.secondary_sign_combo = self._create_axis_controls("Y")
        axis_layout.addLayout(self._create_labeled_control_row("Primary Direction:", self.primary_axis_combo, self.primary_sign_combo, self.LABEL_WIDTH))
        axis_layout.addLayout(self._create_labeled_control_row("Secondary Direction:", self.secondary_axis_combo, self.secondary_sign_combo, self.LABEL_WIDTH))
        axis_layout.addLayout(self._create_translation_row())
        main_layout.addWidget(axis_group)

        self.align_btn = QtWidgets.QPushButton("Align 2 Edges To Axes")
        self.align_btn.setMinimumHeight(self.ALIGN_BUTTON_HEIGHT)
        self.align_btn.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        main_layout.addWidget(self.align_btn)

    def _create_edge_button_row(self) -> QtWidgets.QHBoxLayout:
        """
        エッジ読み込み、入れ替え、クリア操作をまとめたボタン行を作成する。

        Returns:
            QtWidgets.QHBoxLayout: 作成したボタン行レイアウト。
        """
        row = QtWidgets.QHBoxLayout()
        self.load_two_btn = QtWidgets.QPushButton("Load Selected 2 Edges")
        self.swap_btn = QtWidgets.QPushButton("Swap")
        self.clear_btn = QtWidgets.QPushButton("Clear")
        for button in (self.load_two_btn, self.swap_btn, self.clear_btn):
            button.setMinimumHeight(self.EDGE_BUTTON_HEIGHT)
            button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.swap_btn.setFixedWidth(self.SMALL_BUTTON_WIDTH)
        self.clear_btn.setFixedWidth(self.SMALL_BUTTON_WIDTH)
        row.addWidget(self.load_two_btn, 1)
        row.addWidget(self.swap_btn)
        row.addWidget(self.clear_btn)
        return row

    def _create_translation_row(self) -> QtWidgets.QHBoxLayout:
        """
        回転後の移動モードを選ぶ UI 行を作成し、整列時の動作を選べるようにする。

        Returns:
            QtWidgets.QHBoxLayout: 作成した移動モード行レイアウト。
        """
        self.translation_combo = QtWidgets.QComboBox()
        self.translation_combo.setMinimumHeight(self.CONTROL_HEIGHT)
        self.translation_combo.addItem("Rotate Only", "rotate_only")
        self.translation_combo.addItem("Move Shared Vertex to Origin", "rotate_and_move")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._create_fixed_label("Translation:", self.LABEL_WIDTH))
        row.addWidget(self.translation_combo, 1)
        return row

    def _create_fixed_label(self, text: str, width: int) -> QtWidgets.QLabel:
        """
        入力行の見出しとして使う固定幅ラベルを作成する。

        Args:
            text: 表示する文字列。
            width: ラベル幅。

        Returns:
            QtWidgets.QLabel: 作成したラベル。
        """
        label = QtWidgets.QLabel(text)
        label.setFixedWidth(width)
        label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        return label

    def _create_labeled_row(self, text: str, value_widget: QtWidgets.QWidget, label_width: int) -> QtWidgets.QHBoxLayout:
        """
        ラベルと値ウィジェットを横並びにし、入力項目として再利用できる行を作成する。

        Args:
            text: ラベル文字列。
            value_widget: 右側に配置する値ウィジェット。
            label_width: ラベル幅。

        Returns:
            QtWidgets.QHBoxLayout: 作成した行レイアウト。
        """
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._create_fixed_label(text, label_width))
        row.addWidget(value_widget, 1)
        return row

    def _create_labeled_control_row(self, text: str, axis_combo: QtWidgets.QComboBox, sign_combo: QtWidgets.QComboBox, label_width: int) -> QtWidgets.QHBoxLayout:
        """
        軸コンボと符号コンボを同じ行に配置し、方向指定として扱える UI を作る。

        Args:
            text: ラベル文字列。
            axis_combo: 軸選択コンボ。
            sign_combo: 符号選択コンボ。
            label_width: ラベル幅。

        Returns:
            QtWidgets.QHBoxLayout: 作成した行レイアウト。
        """
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._create_fixed_label(text, label_width))
        row.addWidget(axis_combo, 1)
        row.addWidget(sign_combo)
        return row

    def _create_axis_controls(self, default_axis: str) -> tuple[QtWidgets.QComboBox, QtWidgets.QComboBox]:
        """
        軸名と符号を選択するコンボボックスを作成し、既定軸を設定する。

        Args:
            default_axis: 初期選択する軸名。

        Returns:
            tuple[QtWidgets.QComboBox, QtWidgets.QComboBox]: 軸コンボと符号コンボ。
        """
        axis_combo = QtWidgets.QComboBox()
        axis_combo.setMinimumHeight(self.CONTROL_HEIGHT)
        axis_combo.addItems(["X", "Y", "Z"])
        axis_combo.setCurrentText(default_axis)
        sign_combo = QtWidgets.QComboBox()
        sign_combo.setMinimumHeight(self.CONTROL_HEIGHT)
        sign_combo.addItems(["+", "-"])
        sign_combo.setFixedWidth(self.SIGN_COMBO_WIDTH)
        return axis_combo, sign_combo

    def _create_edge_value_label(self) -> QtWidgets.QLabel:
        """
        読み込んだエッジ名を見やすく表示し、長いパスも選択できるラベルを作成する。

        Returns:
            QtWidgets.QLabel: 作成したラベル。
        """
        label = QtWidgets.QLabel("---")
        label.setMinimumHeight(30)
        label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        label.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        label.setStyleSheet("QLabel {background-color: #3f3f3f;color: #e6e6e6;padding-left: 8px;padding-right: 8px;border: 1px solid #565656;border-radius: 2px;}")
        return label

    def _connect_signals(self) -> None:
        """
        UI 操作と処理を接続し、ボタン操作だけで選択更新と整列を実行できるようにする。
        """
        self.load_two_btn.clicked.connect(lambda: self.load_selected_two_edges(silent=False))
        self.swap_btn.clicked.connect(self.swap_edges)
        self.clear_btn.clicked.connect(self.clear_edges)
        self.align_btn.clicked.connect(self.align_edges)

    def load_selected_two_edges(self, silent: bool = False) -> None:
        """
        現在選択中の 2 エッジを UI に読み込み、整列対象として保持する。

        Args:
            silent: 選択不足時に警告を出さない場合は True。
        """
        edges = MayaUtils.get_selected_edges(limit=2)
        if len(edges) >= 2:
            self.primary_edge = edges[0]
            self.secondary_edge = edges[1]
        elif not silent:
            cmds.warning("Edge Align To Axis: Select two adjacent mesh edges.")
        self._refresh_edge_fields()

    def swap_edges(self) -> None:
        """
        主エッジと副エッジを入れ替え、軸指定に対する基準方向を切り替える。
        """
        self.primary_edge, self.secondary_edge = self.secondary_edge, self.primary_edge
        self._refresh_edge_fields()

    def clear_edges(self) -> None:
        """
        読み込んだエッジを消去し、誤った対象への整列実行を避ける。
        """
        self.primary_edge = None
        self.secondary_edge = None
        self._refresh_edge_fields()

    def _refresh_edge_fields(self) -> None:
        """
        保持中のエッジ情報をラベルとツールチップへ反映し、現在の対象を確認できるようにする。
        """
        self.primary_edge_label.setText(self._edge_display_text(self.primary_edge))
        self.secondary_edge_label.setText(self._edge_display_text(self.secondary_edge))
        self.primary_edge_label.setToolTip(self.primary_edge or "")
        self.secondary_edge_label.setToolTip(self.secondary_edge or "")

    def _edge_display_text(self, edge: str | None) -> str:
        """
        Maya edge component を短い表示名へ変換し、UI 上で対象を読み取りやすくする。

        Args:
            edge: pCube1.e[4] のような Maya edge component 文字列。

        Returns:
            str: 表示用の文字列。無効値の場合は ---。
        """
        if not edge:
            return "---"
        match = re.match(r"(.+)\.e\[(\d+)\]$", edge)
        if match is None:
            return edge
        node_name = match.group(1).split("|")[-1]
        edge_index = match.group(2)
        return f"{node_name} Edge {edge_index}"

    def _primary_axis(self) -> tuple[str, bool]:
        """
        主エッジの整列先となる軸名と符号を UI から取得する。

        Returns:
            tuple[str, bool]: 軸名と負方向フラグ。
        """
        return self.primary_axis_combo.currentText(), self.primary_sign_combo.currentText() == "-"

    def _secondary_axis(self) -> tuple[str, bool]:
        """
        副エッジの整列先となる軸名と符号を UI から取得する。

        Returns:
            tuple[str, bool]: 軸名と負方向フラグ。
        """
        return self.secondary_axis_combo.currentText(), self.secondary_sign_combo.currentText() == "-"

    def _translation_mode(self) -> str:
        """
        UI で選択された移動モード ID を取得し、整列後の移動有無を決定する。

        Returns:
            str: 移動モード ID。
        """
        return str(self.translation_combo.currentData())

    def align_edges(self) -> None:
        """
        読み込んだ 2 エッジを指定軸へ整列し、Maya の undo チャンクとして記録する。
        """
        if not self.primary_edge or not self.secondary_edge:
            cmds.warning("Edge Align To Axis: Primary and Secondary edges are required.")
            return

        primary_axis, primary_negative = self._primary_axis()
        secondary_axis, secondary_negative = self._secondary_axis()
        cmds.undoInfo(openChunk=True, chunkName="Edge Align To Axis - 2 Edges")
        try:
            primary_info = MayaUtils.get_edge_info(self.primary_edge)
            secondary_info = MayaUtils.get_edge_info(self.secondary_edge)
            primary_error, plane_error = MayaUtils.align_two_edges_to_world_axes(
                primary_info=primary_info,
                primary_axis=primary_axis,
                primary_negative=primary_negative,
                secondary_info=secondary_info,
                secondary_axis=secondary_axis,
                secondary_negative=secondary_negative,
                translation_mode=self._translation_mode(),
            )
            print(f"Edge Align To Axis: done. Primary error={primary_error:.6f} deg, Plane error={plane_error:.6f} deg")
            if plane_error > MathUtils.ANGLE_EPSILON_DEG:
                cmds.warning("Edge Align To Axis: Selected edge plane did not become parallel to the target axis plane.")
        except (RuntimeError, ValueError) as exc:
            cmds.warning(f"Edge Align To Axis failed: {exc}")
            raise
        finally:
            cmds.undoInfo(closeChunk=True)

    @classmethod
    def before_open(cls) -> None:
        """
        既存の EdgeAlignToAxis ウィンドウを閉じ、常に 1 つの操作対象だけを表示する。
        """
        EdgeAlignRuntime.close_window(cls.WINDOW_NAME)

    @classmethod
    def create_widget(cls) -> EdgeAlignToAxisTool:
        """
        IPUTToolsManager から表示できるダイアログインスタンスを生成する。

        Returns:
            EdgeAlignToAxisTool: 作成したダイアログ。
        """
        return cls(parent=EdgeAlignRuntime.maya_main_window())
