from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from collections.abc import Mapping
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar

import maya.OpenMayaUI as omui
import maya.utils
from maya import cmds
from PySide6 import QtCore, QtWidgets
from shiboken6 import wrapInstance

from IPUTToolsManager.errors import ErrorReporter
from IPUTToolsManager.logs import ManagerLog
from IPUTToolsManager.manager_window import ManagerWindowController
from IPUTToolsManager.reload import ReloadController, ReloadOptionsWindow
from IPUTToolsManager.shelf import ShelfManager
from IPUTToolsManager.tool_base import ToolBase
from IPUTToolsManager.tool_registry import ToolRegistry

MENU_NAME = "IPUTToolsMenu"
MENU_LABEL = "IPUT Tools"
MAIN_WINDOW = "MayaWindow"
SHELF_NAME = ShelfManager.shelf_name
CATEGORY_ORDER = ("Modeling", "UV", "Asset", "Rigging", "USD", "Rendering", "Utilities")
CATEGORY_ICON_CANDIDATES = MappingProxyType({
    "Modeling": ("polyCube.png",),
    "UV": ("UVEditor.png", "textureEditor.png", "polyUVSetEditor.png", "polyTexturePlacement.png", "UVTkEditor.png"),
    "Asset": ("fileOpen.png",),
    "Rigging": ("kinJoint.png",),
    "USD": ("USD_generic.png",),
    "Rendering": ("render_useBackground.png",),
    "Utilities": ("commandButton.png",),
})


class IPUTToolsManager:
    """IPUT Tools 全体の発見、起動、メニュー、シェルフを管理するクラス。"""

    registry: ToolRegistry
    shelf_manager: ShelfManager
    reload_controller: ReloadController

    category_order: ClassVar[tuple[str, ...]] = CATEGORY_ORDER
    category_icon_candidates: ClassVar[Mapping[str, tuple[str, ...]]] = CATEGORY_ICON_CANDIDATES

    def __init__(self, registry: ToolRegistry | None = None) -> None:
        """ツール登録情報とログ監視を初期化し、Maya 起動中の管理窓口として利用できる状態にする。

        Args:
            registry: 利用する ToolRegistry。省略時は新しく作成する。
        """
        self.registry = registry or ToolRegistry()
        self.shelf_manager = ShelfManager()
        self.reload_controller = ReloadController(self)
        self.description_windows: dict[str, _ToolDescriptionWindow] = {}
        ManagerLog.install_maya_warning_hook()
        ManagerLog.install_python_warning_hook()
        ManagerLog.install_exception_hook()

    def discover_tools(self) -> list[type[ToolBase]]:
        """ツールフォルダを読み直し、現在登録できる ToolBase 派生クラスを確定する。

        Returns:
            list[type[ToolBase]]: 発見できたツールクラスのリスト。
        """
        return self.registry.discover()

    def tools(self) -> list[type[ToolBase]]:
        """必要に応じてツールを発見し、メニューやシェルフ作成に使う一覧を返す。

        Returns:
            list[type[ToolBase]]: 登録済みツールクラスのリスト。
        """
        if not self.registry.tools:
            self.registry.discover()
        return self.registry.tools

    def open_tool(self, tool_id: str, *args: object) -> object:
        """指定 ID のツールを Manager の監視下で起動し、起動済み重複や例外を管理する。

        Args:
            tool_id: 起動するツール ID。
            *args: Maya UI から渡される未使用引数。

        Returns:
            object: 起動したツールの Qt ウィジェット。起動できなかった場合は None。
        """
        return self.registry.open_tool(tool_id)

    def create_menu(self, *args: object) -> str | None:
        """Maya メニューバーに IPUT Tools のカテゴリ付きメニューを作成する。

        Args:
            *args: Maya UI から渡される未使用引数。

        Returns:
            str | None: 作成したメニュー名。Maya のメインウィンドウ未生成時は None。
        """
        try:
            if not cmds.window(MAIN_WINDOW, exists=True):
                maya.utils.executeDeferred(self.create_menu)
                return None

            if cmds.menu(MENU_NAME, exists=True):
                cmds.deleteUI(MENU_NAME)

            tools = self.tools()
            by_category = self.registry.by_category()
            menu = cmds.menu(MENU_NAME, label=MENU_LABEL, parent=MAIN_WINDOW, tearOff=True)
            created_any = False

            for category in self._category_labels(by_category):
                if created_any:
                    cmds.menuItem(divider=True, parent=menu)
                self._create_category(menu, category, by_category[category])
                created_any = True

            if created_any:
                cmds.menuItem(divider=True, parent=menu)

            cmds.menuItem(label="IPUT Tools Manager", parent=menu, command=self.show_manager_window)
            cmds.menuItem(label="Quick Tool Reload", parent=menu, command=self.reload_importlib_tools, image="refresh.png")
            cmds.menuItem(label="Reload Options", parent=menu, optionBox=True, command=self.show_reload_options)
            ManagerLog.info(f"Menu created with {len(tools)} tools.")
            print(f"[IPUTTools] Menu created with {len(tools)} tools.")
            return menu
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "IPUT Tools メニューの作成に失敗しました。", exc)
            raise

    def create_shelf(self, *args: object) -> str | None:
        """保存済み shelf の重複を取り除いたうえで IPUT Tools シェルフを作成する。

        Args:
            *args: Maya UI から渡される未使用引数。

        Returns:
            str | None: 作成または更新したシェルフ名。シェルフ親 UI 未生成時は None。
        """
        try:
            tools = self.tools()
            by_category = self.registry.by_category()
            category_labels = self._category_labels(by_category)
            shelf = self.shelf_manager.create_shelf(tools, by_category, category_labels)
            if shelf is None:
                maya.utils.executeDeferred(self.create_shelf)
            return shelf
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "IPUT Tools シェルフの作成に失敗しました。", exc)
            raise


    def reload_importlib_tools(self, *args: object) -> None:
        """登録済みツール配下の読み込み済みモジュールだけを importlib で更新し、発見処理を省いて最短で反映する。

        Args:
            *args: Maya UI から渡される未使用引数。
        """
        self.reload_controller.reload_loaded_modules(*args)

    def reload_all_tools(self, *args: object) -> None:
        """起動済みツールを閉じ、ツール発見、メニュー、シェルフを再構築して開発中の変更を反映する。

        Args:
            *args: Maya UI から渡される未使用引数。
        """
        self.reload_controller.reload_everything(*args)

    def show_reload_options(self, *args: object) -> ReloadOptionsWindow:
        """リロード方法を説明付きで選べるウィンドウを表示し、重い処理を誤って実行しない入口を作る。

        Args:
            *args: Maya UI から渡される未使用引数。

        Returns:
            ReloadOptionsWindow: 表示したリロード選択ウィンドウ。
        """
        return self.reload_controller.show_options(*args)

    def show_manager_window(self, *args: object) -> object:
        """ログ確認とフィルタ操作に使う IPUT Tools Manager ウィンドウを表示する。

        Args:
            *args: Maya UI から渡される未使用引数。

        Returns:
            object: 表示した管理ウィンドウ。
        """
        return ManagerWindowController.show()

    def _category_labels(self, by_category: dict[str, list[type[ToolBase]]]) -> list[str]:
        """固定順と追加カテゴリ名を合わせ、メニューとシェルフで使う表示順を作る。

        Args:
            by_category: カテゴリ名をキーにしたツール一覧。

        Returns:
            list[str]: 表示対象カテゴリ名のリスト。
        """
        labels: list[str] = []
        for category in self.category_order:
            if category in by_category and by_category[category]:
                labels.append(category)

        extra_categories: list[str] = []
        for category in by_category:
            if category not in self.category_order:
                extra_categories.append(category)
        extra_categories.sort()

        for category in extra_categories:
            labels.append(category)
        return labels

    def _create_category(self, parent_menu: str, category_label: str, tools: list[type[ToolBase]]) -> str | None:
        """ひとつのカテゴリサブメニューにツール起動項目と説明項目を配置する。

        Args:
            parent_menu: 親メニュー名。
            category_label: カテゴリ名。
            tools: カテゴリに属するツールクラスのリスト。

        Returns:
            str | None: 作成したカテゴリメニュー名。ツールが空の場合は None。
        """
        if not tools:
            return None

        category_menu = cmds.menuItem(label=category_label, parent=parent_menu, subMenu=True, tearOff=True, image=self._category_icon(category_label))
        for tool_cls in tools:
            cmds.menuItem(
                label=tool_cls.label,
                parent=category_menu,
                command=partial(self.open_tool, tool_cls.tool_id()),
                image=tool_cls.icon_path(),
                annotation=tool_cls.description_text(),
            )
            cmds.menuItem(
                label="?",
                parent=category_menu,
                optionBox=True,
                optionBoxIcon=self._help_icon(),
                command=partial(self.open_tool_pdf_guide, tool_cls),
                annotation=f"{tool_cls.label} の PDF ガイドを開きます。",
            )
        cmds.setParent(parent_menu, menu=True)
        return category_menu

    def open_tool_pdf_guide(self, tool_cls: type[ToolBase], *args: object) -> None:
        """メニュー右側のヘルプボタンから、ツールフォルダ内の PDF ガイドを Chrome 優先で開く。

        Args:
            tool_cls: PDF ガイドを開くツールクラス。
            *args: Maya UI から渡される未使用引数。
        """
        try:
            pdf_path = tool_cls.artist_guide_pdf_path()
            if pdf_path is None:
                self.show_tool_description(tool_cls, *args)
                return
            self._open_pdf_path(pdf_path)
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", f"{tool_cls.label} の PDF ガイドを開けませんでした。", exc)
            raise

    def show_tool_description(self, tool_cls: type[ToolBase], *args: object) -> None:
        """ツール概要を非モーダルの補助ウィンドウで表示し、作業を止めずに内容を確認できるようにする。

        Args:
            tool_cls: 説明を表示するツールクラス。
            *args: Maya UI から渡される未使用引数。
        """
        try:
            text = self._tool_description_text(tool_cls)
            old_window = self.description_windows.get(tool_cls.tool_id())
            if old_window is not None:
                old_window.close()
                old_window.deleteLater()
            window = _ToolDescriptionWindow(tool_cls.label, text, tool_cls.artist_guide_pdf_path(), parent=self._maya_main_window())
            self.description_windows[tool_cls.tool_id()] = window
            window.show()
            window.raise_()
            window.activateWindow()
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", f"{tool_cls.label} の説明表示に失敗しました。", exc)
            raise

    def _tool_description_text(self, tool_cls: type[ToolBase]) -> str:
        """ツールフォルダ内のガイドを優先して読み込み、メニューのヘルプから確認できる本文を作る。

        Args:
            tool_cls: 概要を表示するツールクラス。

        Returns:
            str: 概要ウィンドウへ表示する本文。
        """
        guide_text = tool_cls.artist_guide_text()
        if guide_text:
            lines = [guide_text.rstrip()]
        else:
            lines = [tool_cls.label, "", tool_cls.description_text()]
        extra = self._tool_description_extra(tool_cls)
        if extra:
            lines.append("")
            lines.append(extra)
        return "\n".join(lines)

    @staticmethod
    def _tool_description_extra(tool_cls: type[ToolBase]) -> str:
        """ツール固有の補足説明を返し、マーキングメニュー登録などの運用情報を一箇所に集める。

        Args:
            tool_cls: 補足説明を確認するツールクラス。

        Returns:
            str: 補足説明。不要な場合は空文字。
        """
        if tool_cls.tool_id().startswith("PlanarProjection:"):
            return (
                "Marking Menu Commands:\n"
                "X+ に投影する場合は、この Python コマンドを登録してください。\n"
                "from IPUTToolsManager.planar_projection_api import pp; pp('X', '+')\n\n"
                "X- に投影する場合は、この Python コマンドを登録してください。\n"
                "from IPUTToolsManager.planar_projection_api import pp; pp('X', '-')\n\n"
                "Y+ に投影する場合は、この Python コマンドを登録してください。\n"
                "from IPUTToolsManager.planar_projection_api import pp; pp('Y', '+')\n\n"
                "Y- に投影する場合は、この Python コマンドを登録してください。\n"
                "from IPUTToolsManager.planar_projection_api import pp; pp('Y', '-')\n\n"
                "Z+ に投影する場合は、この Python コマンドを登録してください。\n"
                "from IPUTToolsManager.planar_projection_api import pp; pp('Z', '+')\n\n"
                "Z- に投影する場合は、この Python コマンドを登録してください。\n"
                "from IPUTToolsManager.planar_projection_api import pp; pp('Z', '-')"
            )
        return ""

    @staticmethod
    def _maya_main_window() -> QtWidgets.QWidget | None:
        """Maya のメインウィンドウを取得し、補助ウィンドウを Maya の前面に出しやすくする。

        Returns:
            QtWidgets.QWidget | None: Maya メインウィンドウ。取得できない場合は None。
        """
        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)

    @staticmethod
    def _help_icon() -> str:
        """ツール概要用 optionBox に使う help 系アイコン名を返す。

        Returns:
            str: Maya の menuItem に渡すアイコン名。
        """
        for icon_name in ("help.png", "question.png", "question"):
            if IPUTToolsManager._maya_icon_exists(icon_name):
                return icon_name
        return "help.png"

    @staticmethod
    def _category_icon(category_label: str) -> str:
        """カテゴリに対応する Maya 標準アイコン名を選び、存在しない候補を避ける。

        Args:
            category_label: 対象カテゴリ名。

        Returns:
            str: Maya の menuItem に渡すアイコン名。
        """
        candidates = IPUTToolsManager.category_icon_candidates.get(category_label, ["commandButton.png"])
        for icon_name in candidates:
            if IPUTToolsManager._maya_icon_exists(icon_name):
                return icon_name
        return candidates[0]

    @staticmethod
    def _maya_icon_exists(icon_name: str) -> bool:
        """Maya の resource に指定アイコンが存在するかを確認し、環境差での空アイコンを減らす。

        Args:
            icon_name: 確認する Maya 標準アイコン名。

        Returns:
            bool: resourceManager で見つかった場合は True。
        """
        try:
            matches = cmds.resourceManager(nameFilter=icon_name) or []
        except RuntimeError:
            return True

        for match in matches:
            if match == icon_name:
                return True
        return False

    @classmethod
    def _open_pdf_path(cls, pdf_path: Path) -> None:
        """PDF を Chrome 優先で開き、既定アプリ設定に左右されずガイドを表示する。

        Args:
            pdf_path: 開く PDF ファイルの Path。
        """
        pdf_uri = pdf_path.as_uri()
        if sys.platform == "win32" and cls._open_pdf_with_chrome(pdf_uri):
            return
        if sys.platform == "win32":
            os.startfile(str(pdf_path))
            return
        webbrowser.open(pdf_uri, new=2)

    @staticmethod
    def _open_pdf_with_chrome(pdf_uri: str) -> bool:
        """Windows 上の Chrome 実体を探して PDF を直接開き、既定アプリ設定の影響を避ける。

        Args:
            pdf_uri: 開く PDF の file URI。

        Returns:
            bool: Chrome の起動要求を送れた場合は True。
        """
        chrome_paths = (
            "%ProgramFiles%\\Google\\Chrome\\Application\\chrome.exe",
            "%ProgramFiles(x86)%\\Google\\Chrome\\Application\\chrome.exe",
            "%LocalAppData%\\Google\\Chrome\\Application\\chrome.exe",
        )
        for browser_path in chrome_paths:
            resolved_path = os.path.expandvars(browser_path)
            if not os.path.isfile(resolved_path):
                continue
            subprocess.Popen([resolved_path, pdf_uri], close_fds=True)
            return True
        return False

class _ToolDescriptionWindow(QtWidgets.QDialog):
    """ツール概要を非モーダルで表示し、必要なテキストをコピーできる補助ウィンドウ。"""

    pdf_path: Path | None
    text_edit: QtWidgets.QPlainTextEdit
    copy_button: QtWidgets.QPushButton
    pdf_button: QtWidgets.QPushButton
    close_button: QtWidgets.QPushButton

    def __init__(self, tool_label: str, text: str, pdf_path: Path | None = None, parent: QtWidgets.QWidget | None = None) -> None:
        """概要表示ウィンドウを初期化し、Maya より前面に出しやすい通常ウィンドウとして構成する。

        Args:
            tool_label: 表示対象ツール名。
            text: 表示する概要本文。
            pdf_path: PDF 版ガイドの Path。
            parent: 親にする Qt ウィジェット。
        """
        super().__init__(parent)
        self.pdf_path = pdf_path
        self.setWindowTitle(f"{tool_label} Help")
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowCloseButtonHint)
        self.resize(560, 260)
        self.text_edit = QtWidgets.QPlainTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setPlainText(text)
        self.copy_button = QtWidgets.QPushButton("Copy")
        self.pdf_button = QtWidgets.QPushButton("Open PDF")
        self.close_button = QtWidgets.QPushButton("Close")
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        """本文欄とコピー、閉じるボタンを配置する。"""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)
        self.text_edit.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.text_edit.document().setDocumentMargin(4)
        root.addWidget(self.text_edit, 1)
        button_row = QtWidgets.QHBoxLayout()
        button_row.addStretch(1)
        buttons = [self.copy_button]
        if self.pdf_path is not None:
            buttons.append(self.pdf_button)
        buttons.append(self.close_button)
        for button in buttons:
            button.setMinimumHeight(30)
            button_row.addWidget(button)
        root.addLayout(button_row)

    def _connect_signals(self) -> None:
        """コピーと閉じる操作を接続する。"""
        self.copy_button.clicked.connect(self._copy_text)
        self.pdf_button.clicked.connect(self._open_pdf)
        self.close_button.clicked.connect(self.close)

    def _copy_text(self) -> None:
        """表示している概要本文をクリップボードへコピーする。"""
        QtWidgets.QApplication.clipboard().setText(self.text_edit.toPlainText())

    def _open_pdf(self) -> None:
        """PDF 版ガイドを Chrome 優先で開き、印刷や配布向けの表示へ移れるようにする。"""
        if self.pdf_path is None:
            return
        try:
            IPUTToolsManager._open_pdf_path(self.pdf_path)
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "PDF ガイドを開けませんでした。", exc)
            raise


_MANAGER = IPUTToolsManager()


def manager() -> IPUTToolsManager:
    """共有 Manager インスタンスを返し、外部スクリプトから同じ管理状態を使えるようにする。

    Returns:
        IPUTToolsManager: 共有 IPUTToolsManager インスタンス。
    """
    return _MANAGER


def registry() -> ToolRegistry:
    """共有 Registry インスタンスを返し、メニュー外からもツール登録状態へアクセスできるようにする。

    Returns:
        ToolRegistry: 共有 ToolRegistry インスタンス。
    """
    return manager().registry
