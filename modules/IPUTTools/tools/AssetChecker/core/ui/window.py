from __future__ import annotations

from typing import ClassVar

from dataclasses import dataclass, field
import maya.OpenMayaUI as omui
from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.logs import ManagerLog
from PySide6 import QtGui, QtWidgets
from shiboken6 import wrapInstance

from ..checker_base import CheckerBase
from .asset_validation_tab import AssetValidationTab


@dataclass
class CreateTabRequest:
    """検証タブの分類名と、その分類に適用するチェッカーをまとめる。"""
    object_name: str
    validation_list: list[CheckerBase] = field(default_factory=list)


class AssetCheckerTool(QtWidgets.QDialog, ToolBase):
    """共通の起動契約に従い、検証結果とマネージャー通知を結び付ける。"""
    label: ClassVar[str] = 'Asset Checker'
    category: ClassVar[str] = 'Asset'
    description: ClassVar[str] = 'Validate Scene Assets'
    icon_name: ClassVar[str] = 'icon.png'
    shelf_label: ClassVar[str] = 'Asset Checker'
    shelf_order: ClassVar[int] = 10

    @staticmethod
    def _get_maya_main_window() -> QtWidgets.QWidget | None:
        """Maya画面を親にし、UIのない実行環境では親を設定しない。

        Returns:
            QtWidgets.QWidget | None: Maya画面。バッチ実行時はNone。
        """
        ptr = omui.MQtUtil.mainWindow()
        if ptr is None:
            return None
        return wrapInstance(int(ptr), QtWidgets.QWidget)

    def __init__(self, create_tab_requests: list[CreateTabRequest], parent: QtWidgets.QWidget | None = None) -> None:
        """分類ごとの検証画面を作り、結果の通知をマネージャーへ接続する。

        Args:
            create_tab_requests: 表示する分類と検証項目。
            parent: Mayaの親画面。省略時は自動取得する。
        """
        super().__init__(parent or AssetCheckerTool._get_maya_main_window())
        self.setWindowTitle(self.label)
        self.setMinimumSize(800, 600)
        self._build_ui(create_tab_requests)
        self._send_manager_log("Asset Checker started.", "info")

    def _build_ui(self, create_tab_requests: list[CreateTabRequest]) -> None:
        """検証項目を分類別のタブへ配置する。

        Args:
            create_tab_requests: 表示する分類と検証項目。
        """
        self.tab_widget: QtWidgets.QTabWidget = QtWidgets.QTabWidget()
        self.tab_widget.setTabsClosable(False)
        self.tab_widget.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tab_widget)

        for req in create_tab_requests or []:
            self._create_tab(req)

        if self.tab_widget.count() > 0:
            self.tab_widget.setCurrentIndex(0)

    def _create_tab(self, req: CreateTabRequest) -> None:
        """検証結果を共通ログへ送信するタブを追加する。

        Args:
            req: タブ名と検証項目。
        """
        new_tab = AssetValidationTab(
            validators=req.validation_list,
            parent=self.tab_widget,
            log_callback=self._send_manager_log,
        )
        self.tab_widget.addTab(new_tab, req.object_name)
        self.tab_widget.setCurrentWidget(new_tab)

    def _send_manager_log(self, text: str, level: str = "info") -> None:
        """動的な旧API探索を行わず、検証結果を共通ログへ送る。

        Args:
            text: 検証結果や操作の説明。
            level: info、warning、errorのいずれか。
        """
        if not text:
            return
        ManagerLog.add(level.upper(), text, self.tool_id())

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """利用者による終了もマネージャーへ記録する。

        Args:
            event: Qtの終了イベント。
        """
        self._send_manager_log("Asset Checker closed.", "info")
        super().closeEvent(event)

    @classmethod
    def create_widget(cls) -> "AssetCheckerTool":
        """共通の起動手順へ、分類済みの検証画面を渡す。

        Returns:
            AssetCheckerTool: 検証画面。
        """
        return cls(cls._create_tab_requests())

    @classmethod
    def icon_path(cls) -> str:
        """ツール専用のウィンドウアイコンを配置先から解決する。

        Returns:
            str: アイコンの絶対パス。
        """
        return str(cls.tool_root() / "icon_window.png")

    @classmethod
    def _create_tab_requests(cls) -> list[CreateTabRequest]:
        """検証を作業目的ごとに分類し、画面側に個別チェッカーの構築を分散させない。

        Returns:
            list[CreateTabRequest]: 表示順に並んだ分類と検証項目。
        """
        from ..checkers import (
            CenterPivotChecker,
            ConcaveFaceChecker,
            DuplicateNameChecker,
            EmptyGroupChecker,
            HistoryChecker,
            HistoryDepthChecker,
            IsolatedVertexChecker,
            LaminaFaceChecker,
            LockedNormalChecker,
            MultipleColorSetChecker,
            NameLengthChecker,
            NamespaceChecker,
            NamingChecker,
            NegativeScaleChecker,
            NgonChecker,
            NonPlanarFaceChecker,
            NonDeformerHistoryChecker,
            NonManifoldEdgeChecker,
            NonManifoldGeometryChecker,
            OpenEdgeChecker,
            ParentGeometryChecker,
            PoleChecker,
            ReferenceNodeChecker,
            FreezeTransformChecker,
            ShearChecker,
            TVertexChecker,
            UnassignedMaterialChecker,
            UnknownNodeChecker,
            UdimShellChecker,
            UvFlippedChecker,
            UvMultiSetChecker,
            UvOverlapChecker,
            UvRangeChecker,
            UvUnassignedChecker,
            ZeroAreaFaceChecker,
            ZeroLengthEdgeChecker,
        )

        name_validators = [NamingChecker(), DuplicateNameChecker(), NamespaceChecker(), NameLengthChecker()]
        transform_validators = [
            FreezeTransformChecker(),
            NegativeScaleChecker(),
            ShearChecker(),
            CenterPivotChecker(),
            ParentGeometryChecker(),
            EmptyGroupChecker(),
        ]
        topology_validators = [
            NgonChecker(),
            ConcaveFaceChecker(),
            NonPlanarFaceChecker(),
            LaminaFaceChecker(),
            NonManifoldGeometryChecker(),
            NonManifoldEdgeChecker(),
            OpenEdgeChecker(),
            ZeroLengthEdgeChecker(),
            ZeroAreaFaceChecker(),
            PoleChecker(),
            TVertexChecker(),
            IsolatedVertexChecker(),
        ]
        uv_validators = [
            UvRangeChecker(),
            UdimShellChecker(),
            UvUnassignedChecker(),
            UvMultiSetChecker(),
            UvOverlapChecker(),
            UvFlippedChecker(),
        ]
        history_validators = [HistoryChecker(), NonDeformerHistoryChecker(), HistoryDepthChecker()]
        appearance_validators = [UnassignedMaterialChecker(), MultipleColorSetChecker()]
        export_validators = [LockedNormalChecker(), UnknownNodeChecker(), ReferenceNodeChecker()]

        return [
            CreateTabRequest("名前", name_validators),
            CreateTabRequest("トランスフォーム", transform_validators),
            CreateTabRequest("トポロジー", topology_validators),
            CreateTabRequest("UV", uv_validators),
            CreateTabRequest("外観", appearance_validators),
            CreateTabRequest("書き出し", export_validators),
            CreateTabRequest("履歴", history_validators),
        ]
