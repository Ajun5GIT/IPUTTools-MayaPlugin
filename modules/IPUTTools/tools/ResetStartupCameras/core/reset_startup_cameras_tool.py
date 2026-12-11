"""IPUTToolsManager から起動される ResetStartupCameras UI を提供する。"""

from __future__ import annotations

from typing import ClassVar

from functools import partial

from IPUTToolsManager.tool_base import ToolBase

from .camera_service import StartupCameraService
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget
from PySide6.QtCore import Qt
from .runtime import ResetStartupCamerasRuntime


class ResetStartupCamerasTool(QDialog, ToolBase):
    """startup camera の transform を初期値へ戻す UI クラス。"""

    label: ClassVar[str] = 'Reset Startup Cameras'
    category: ClassVar[str] = 'Utilities'
    description: ClassVar[str] = 'Reset Default Startup Cameras'
    icon_name: ClassVar[str] = 'icon.png'
    shelf_label: ClassVar[str] = 'Reset Cameras'
    shelf_order: ClassVar[int] = 10

    def __init__(self, parent: QWidget | None = None) -> None:
        """ResetStartupCamerasTool を初期化する。

        Args:
            parent: 親にする Qt ウィジェット。
        """
        super().__init__(parent or ResetStartupCamerasRuntime.maya_main_window())
        self.setObjectName(ResetStartupCamerasRuntime.window_object_name)
        self.setWindowTitle(self.label)
        self.setMinimumWidth(320)
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint | Qt.WindowMinimizeButtonHint)
        self._info_labels: dict[str, QLabel] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        """ResetStartupCameras の UI を構築する。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)
        for camera_name in StartupCameraService.camera_names():
            self._add_camera_row(root, camera_name)
        root.addSpacing(4)
        reset_all_button = QPushButton("Reset All")
        reset_all_button.clicked.connect(self._on_reset_all)
        root.addWidget(reset_all_button)

    def _add_camera_row(self, root: QVBoxLayout, camera_name: str) -> None:
        """camera 単位の表示行を追加する。

        Args:
            root: 追加先のレイアウト。
            camera_name: 表示する camera 名。
        """
        row = QHBoxLayout()
        row.setSpacing(8)
        name_label = QLabel(camera_name)
        name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        info_label = QLabel(StartupCameraService.current_info(camera_name))
        self._info_labels[camera_name] = info_label
        reset_button = QPushButton("Reset")
        reset_button.clicked.connect(partial(self._on_reset_single, camera_name))
        row.addWidget(name_label)
        row.addWidget(info_label)
        row.addWidget(reset_button)
        root.addLayout(row)

    def _refresh_info(self) -> None:
        """現在の startup camera 情報を UI に反映する。"""
        for camera_name, label in self._info_labels.items():
            label.setText(StartupCameraService.current_info(camera_name))

    def _on_reset_single(self, camera_name: str) -> None:
        """指定 camera のリセットを実行する。

        Args:
            camera_name: リセット対象の camera 名。
        """
        StartupCameraService.reset_camera(camera_name)
        self._refresh_info()

    def _on_reset_all(self) -> None:
        """すべての startup camera のリセットを実行する。"""
        StartupCameraService.reset_all_cameras()
        self._refresh_info()

    @classmethod
    def before_open(cls) -> None:
        """起動前に既存ウィンドウを閉じる。"""
        ResetStartupCamerasRuntime.delete_existing_window()

    @classmethod
    def create_widget(cls) -> "ResetStartupCamerasTool":
        """ResetStartupCamerasTool のウィジェットを作成する。

        Returns:
            ResetStartupCamerasTool : 作成した UI。
        """
        return cls(ResetStartupCamerasRuntime.maya_main_window())
