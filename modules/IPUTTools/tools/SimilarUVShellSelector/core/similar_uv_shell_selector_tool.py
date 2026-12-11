"""IPUTToolsManager から起動される SimilarUVShellSelector UI を提供する。"""

from __future__ import annotations

from typing import ClassVar

import maya.cmds as cmds
import maya.mel as mel

from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.numeric_input import SelectAllDoubleSpinBox, SelectAllSpinBox

from .matcher import ShellMatcher
from .models import MatchSettings, ShellFeatures
from PySide6 import QtCore, QtWidgets
from .reference_resolver import ReferenceShellResolver
from .runtime import SimilarUVShellSelectorRuntime
from .widgets import CriteriaRow


class SimilarUVShellSelectorTool(QtWidgets.QDialog, ToolBase):
    """参照 UV shell に似た shell を選択する UI クラス。"""

    select_btn: QtWidgets.QPushButton
    status_label: QtWidgets.QLabel
    row_face: CriteriaRow
    row_vertex: CriteriaRow
    row_edge: CriteriaRow
    row_area: CriteriaRow

    label: ClassVar[str] = 'Similar UV Shell Selector'
    category: ClassVar[str] = 'UV'
    description: ClassVar[str] = 'Select Similar UV Shells'
    icon_name: ClassVar[str] = 'icon.png'
    shelf_label: ClassVar[str] = 'Similar UV'
    shelf_order: ClassVar[int] = 30

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """SimilarUVShellSelectorTool を初期化する。

        Args:
            parent: 親にする Qt widget。
        """
        super().__init__(parent or SimilarUVShellSelectorRuntime.maya_main_window())
        self.setWindowTitle(self.label)
        self.setObjectName(SimilarUVShellSelectorRuntime.window_object_name)
        self.setWindowFlags(QtCore.Qt.Window)
        self.setMinimumWidth(400)
        self.reference: ShellFeatures | None = None
        self.all_features: dict[int, ShellFeatures] = {}
        self.matches: list[ShellFeatures] = []
        self._all_rows: list[CriteriaRow] = []
        self._build_ui()
        self._connect_signals()
        self._apply_default_values()

    def _make_int_spin(self, tooltip: str = "") -> QtWidgets.QSpinBox:
        """整数 tolerance 用 spinbox を作成する。

        Args:
            tooltip: tooltip 文字列。

        Returns:
            QtWidgets.QSpinBox : 設定済み spinbox。
        """
        spin = SelectAllSpinBox()
        spin.setRange(0, 9999)
        spin.setFixedWidth(90)
        spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.UpDownArrows)
        spin.setKeyboardTracking(False)
        if tooltip:
            spin.setToolTip(tooltip)
        return spin

    def _make_pct_spin(self, tooltip: str = "") -> QtWidgets.QDoubleSpinBox:
        """percentage tolerance 用 spinbox を作成する。

        Args:
            tooltip: tooltip 文字列。

        Returns:
            QtWidgets.QDoubleSpinBox : 設定済み spinbox。
        """
        spin = SelectAllDoubleSpinBox()
        spin.setRange(0.0, 9999.0)
        spin.setDecimals(2)
        spin.setSuffix(" %")
        spin.setFixedWidth(90)
        spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.UpDownArrows)
        spin.setKeyboardTracking(False)
        if tooltip:
            spin.setToolTip(tooltip)
        return spin

    def _build_ui(self) -> None:
        """SimilarUVShellSelector の UI を構築する。"""
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)
        filter_group = QtWidgets.QGroupBox("Filter")
        filter_layout = QtWidgets.QVBoxLayout(filter_group)
        filter_layout.setContentsMargins(8, 12, 8, 8)
        filter_layout.setSpacing(2)
        self._add_filter_header(filter_layout)
        self._add_filter_rows(filter_layout)
        main_layout.addWidget(filter_group)
        self.select_btn = QtWidgets.QPushButton("Select Similar UV Shells")
        self.select_btn.setToolTip("Select all UV shells similar to the currently selected shell.\nSelect one shell in the UV Editor before clicking.")
        main_layout.addWidget(self.select_btn)
        self.status_label = QtWidgets.QLabel("")
        self.status_label.setWordWrap(True)
        main_layout.addWidget(self.status_label)

    def _add_filter_header(self, filter_layout: QtWidgets.QVBoxLayout) -> None:
        """Filter group の header を追加する。

        Args:
            filter_layout: 追加先 layout。
        """
        header_row = QtWidgets.QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.addStretch(1)
        tolerance_label = QtWidgets.QLabel("Tolerance")
        font = tolerance_label.font()
        font.setPointSize(8)
        tolerance_label.setFont(font)
        header_row.addWidget(tolerance_label)
        filter_layout.addLayout(header_row)

    def _add_filter_rows(self, filter_layout: QtWidgets.QVBoxLayout) -> None:
        """Filter group に条件行を追加する。

        Args:
            filter_layout: 追加先 layout。
        """
        self.row_face = CriteriaRow("Face Count", self._make_int_spin("Maximum allowed face count difference"))
        self.row_vertex = CriteriaRow("Vertex Count", self._make_int_spin("Maximum allowed vertex count difference"))
        self.row_edge = CriteriaRow("Edge Count", self._make_int_spin("Maximum allowed edge count difference"))
        self.row_area = CriteriaRow("Shell Area", self._make_pct_spin("Maximum allowed area deviation (%)"))
        self._all_rows = [self.row_face, self.row_vertex, self.row_edge, self.row_area]
        for row in self._all_rows:
            filter_layout.addWidget(row)

    def _connect_signals(self) -> None:
        """UI signal を接続する。"""
        self.select_btn.clicked.connect(self.select_similar_shells)

    def _apply_default_values(self) -> None:
        """条件行を初期値へ戻す。"""
        self.row_face.apply_state(True, 0)
        self.row_vertex.apply_state(True, 0)
        self.row_edge.apply_state(True, 0)
        self.row_area.apply_state(True, 5.0)
        self.status_label.setText("")

    def _settings(self) -> MatchSettings:
        """現在の UI 状態を MatchSettings に変換する。

        Returns:
            MatchSettings : 現在の UI 状態。
        """
        return MatchSettings(
            use_face_count=self.row_face.is_checked(),
            use_vertex_count=self.row_vertex.is_checked(),
            use_edge_count=self.row_edge.is_checked(),
            use_area=self.row_area.is_checked(),
            face_count_tol=int(self.row_face.value()),
            vertex_count_tol=int(self.row_vertex.value()),
            edge_count_tol=int(self.row_edge.value()),
            area_tol_percent=self.row_area.value(),
        )

    def _collect_uv_components(self, include_reference: bool = True) -> list[str]:
        """一致 shell の UV component を重複なしで集める。

        Args:
            include_reference: 参照 shell を含める場合は True。

        Returns:
            list[str] : 重複除去済み UV component 一覧。
        """
        components: list[str] = []
        if include_reference and self.reference is not None:
            components.extend(self.reference.uv_components())
        for match in self.matches:
            components.extend(match.uv_components())
        seen: set[str] = set()
        result: list[str] = []
        for component in components:
            if component not in seen:
                seen.add(component)
                result.append(component)
        return result

    def select_similar_shells(self) -> None:
        """現在選択に似た UV shell を探して選択する。"""
        self.select_btn.setEnabled(False)
        self.select_btn.setText("Searching...")
        QtWidgets.QApplication.processEvents()
        try:
            _, shell_id, reference, all_features = ReferenceShellResolver.resolve()
            self.reference = reference
            self.all_features = all_features
            self.matches = ShellMatcher.find_matches(reference, all_features, self._settings())
            components = self._collect_uv_components(include_reference=True)
            if not components:
                self.status_label.setText("No matching shell found.")
                cmds.warning("No matching UV shell found.")
                return
            self._select_as_uv_shells(components)
            total = len(self.matches) + 1
            self.status_label.setText(f"Selected {total} shell(s)  (ref: {shell_id} + {len(self.matches)} matches)")
            print(f"Similar UV Shell Selector: selected {total} shell(s). Reference: {shell_id} / Matches: {len(self.matches)}")
        except Exception as exc:
            self.status_label.setText(f"Error: {exc}")
            cmds.warning(f"Select failed: {exc}")
            raise
        finally:
            self.select_btn.setEnabled(True)
            self.select_btn.setText("Select Similar UV Shells")

    @staticmethod
    def _select_as_uv_shells(uv_components: list[str]) -> None:
        """UV component を選択し、UV shell 選択表示へ切り替える。

        Args:
            uv_components: 選択対象の UV component 文字列。
        """
        face_components: list[str] = []
        converted = cmds.polyListComponentConversion(uv_components, tf=True)
        face_components = cmds.ls(converted, fl=True) or []
        select_targets = face_components or uv_components
        mel.eval('changeSelectMode -component; setComponentPickMask "Facet" true; selectType -ocm -alc false; selectType -msh true; selectType -sf false -se false -suv false -cv false;')
        cmds.select(select_targets, replace=True)
        for command in ("CBselectionChanged;", "uvTkSelectionChanged;", "updateComponentSelectionMasks;", "uvTkUpdateSelectionCompInfo;"):
            mel.eval(command)

    @classmethod
    def before_open(cls) -> None:
        """起動前に既存ウィンドウを閉じる。"""
        SimilarUVShellSelectorRuntime.delete_existing_window()

    @classmethod
    def create_widget(cls) -> "SimilarUVShellSelectorTool":
        """SimilarUVShellSelectorTool の widget を作成する。

        Returns:
            SimilarUVShellSelectorTool : 作成した UI。
        """
        return cls(SimilarUVShellSelectorRuntime.maya_main_window())
