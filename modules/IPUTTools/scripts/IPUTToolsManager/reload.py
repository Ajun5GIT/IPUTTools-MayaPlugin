from __future__ import annotations

from typing import Any, ClassVar

from PySide6 import QtCore, QtWidgets

from IPUTToolsManager.errors import ErrorReporter
from IPUTToolsManager.logs import ManagerLog


class ReloadController:
    """IPUT Tools の軽量リロード、全体リロード、選択 UI を担当する。"""

    def __init__(self, manager: Any) -> None:
        """Manager からリロードに必要な操作だけを受け取り、UI と処理を分離する。

        Args:
            manager: IPUTToolsManager インスタンス。
        """
        self.manager: Any = manager
        self.options_window: ReloadOptionsWindow | None = None

    def reload_loaded_modules(self, *args: object) -> None:
        """登録済みの入口だけから依存パッケージを組み直し、探索やメニュー再作成を省く。

        Args:
            *args: Maya UI から渡される未使用引数。
        """
        try:
            reloaded_count = self.manager.registry.reload_loaded_tools()
            ManagerLog.info(f"Reloaded tool modules: {reloaded_count} modules.")
            print(f"[IPUTTools] Reloaded tool modules: {reloaded_count} modules.")
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "IPUT Tools importlib リロードに失敗しました。", exc)
            raise

    def reload_everything(self, *args: object) -> None:
        """ツール再発見、メニュー再作成、shelf 再作成まで実行し、追加や表示変更を反映する。

        Args:
            *args: Maya UI から渡される未使用引数。
        """
        try:
            self.manager.registry.reload()
            self.manager.create_menu()
            self.manager.create_shelf()
            ManagerLog.info("Reloaded all tools.")
            print("[IPUTTools] Reloaded all tools.")
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "IPUT Tools メニューの作成に失敗しました。", exc)
            raise

    def show_options(self, *args: object) -> "ReloadOptionsWindow":
        """リロード方法を説明付きで選べるウィンドウを表示する。

        Args:
            *args: Maya UI から渡される未使用引数。

        Returns:
            ReloadOptionsWindow: 表示したリロード選択ウィンドウ。
        """
        window = self.options_window
        if window is None or not window.isVisible():
            window = ReloadOptionsWindow(self, parent=self.manager._maya_main_window())
            self.options_window = window
        window.show()
        window.raise_()
        window.activateWindow()
        return window


class ReloadOptionsWindow(QtWidgets.QDialog):
    """リロード範囲を説明付きで選択するための軽量ウィンドウ。"""

    controller: ReloadController
    fast_button: QtWidgets.QPushButton
    full_button: QtWidgets.QPushButton

    button_width: ClassVar[int] = 210

    def __init__(self, controller: ReloadController, parent: QtWidgets.QWidget | None = None) -> None:
        """リロード操作の重さと用途を見比べて選べるウィンドウを初期化する。

        Args:
            controller: 実行する ReloadController。
            parent: 親にする Qt ウィジェット。
        """
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("Reload Options")
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowCloseButtonHint)
        self.resize(600, 132)
        self.setMinimumWidth(520)
        self.fast_button = QtWidgets.QPushButton("Quick Tool Reload")
        self.full_button = QtWidgets.QPushButton("Rebuild Menu and Shelf")
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        """リロード種別を、Maya の設定ダイアログに近い間隔と高さで配置する。"""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)
        group = QtWidgets.QGroupBox("Reload Type")
        grid = QtWidgets.QGridLayout()
        grid.setContentsMargins(8, 14, 8, 8)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self._add_reload_row(grid, 0, self.fast_button, "既存ツールの Python だけを最短で読み直します。ツール追加は反映しません。")
        self._add_reload_row(grid, 1, self.full_button, "ツール追加やアイコン変更のために、メニューと shelf まで作り直します。")
        group.setLayout(grid)
        root.addWidget(group)

    def _add_reload_row(self, grid: QtWidgets.QGridLayout, row: int, button: QtWidgets.QPushButton, description: str) -> None:
        """1つのリロード操作を、ボタンと説明文の組として追加する。

        Args:
            grid: 追加先のグリッドレイアウト。
            row: 追加する行番号。
            button: 実行ボタン。
            description: ユーザーに見せる処理内容。
        """
        button.setFixedWidth(self.button_width)
        button.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        label = QtWidgets.QLabel(description)
        label.setWordWrap(True)
        label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        grid.addWidget(button, row, 0)
        grid.addWidget(label, row, 1)

    def _connect_signals(self) -> None:
        """各リロードボタンを Controller の処理に接続し、実行後に閉じる。"""
        self.fast_button.clicked.connect(self._run_fast_reload)
        self.full_button.clicked.connect(self._run_full_reload)

    def _run_fast_reload(self) -> None:
        """既存ツール編集を最短で反映する。"""
        self.controller.reload_loaded_modules()
        self.close()

    def _run_full_reload(self) -> None:
        """メニューと shelf まで含めて再構築する。"""
        self.controller.reload_everything()
        self.close()
