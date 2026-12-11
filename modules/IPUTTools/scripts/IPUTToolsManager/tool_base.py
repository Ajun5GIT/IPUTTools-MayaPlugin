from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, ClassVar
from shiboken6 import isValid

from IPUTToolsManager.icons import IconManager


class ToolBase:
    """IPUT Tools の各 UI クラスが継承するミックスイン。

    Qt クラスとの多重継承を前提にしているため、抽象基底クラスにはせず、
    メニュー登録に必要な情報と起動処理だけを提供する。
    """

    label: ClassVar[str] = ""
    category: ClassVar[str] = "Utilities"
    icon_name: ClassVar[str] = "commandButton.png"
    shelf_label: ClassVar[str | None] = None
    shelf_order: ClassVar[int] = 50
    menu_order: ClassVar[int | None] = None
    description: ClassVar[str] = ""
    window_stack_level: ClassVar[str] = "tool"
    doc_folder_name: ClassVar[str] = "doc"
    artist_guide_name: ClassVar[str] = "artist_guide.md"
    artist_guide_pdf_name: ClassVar[str] = "artist_guide.pdf"

    @classmethod
    def open(cls, *args: Any) -> Any:
        """ツールを開いてウィンドウアイコンを適用する。

        Args:
            *args: Maya の menuItem や shelfButton から渡される未使用引数。

        Returns:
            ツールが生成した Qt ウィジェット。ツールが何も返さない場合は None。
        """
        cls.before_open()
        widget = cls.create_widget()
        cls.show_widget(widget)
        return cls._apply_icon(widget)


    @classmethod
    def before_open(cls) -> None:
        """ウィジェット作成前に必要な処理を実行する。
        """

    @classmethod
    def create_widget(cls) -> Any:
        """ツールの Qt ウィジェットを作成する。

        Returns:
            作成した Qt ウィジェット。
        """
        return cls()

    @classmethod
    def show_widget(cls, widget: Any) -> None:
        """作成済みウィジェットを表示する。

        Args:
            widget: 表示する Qt ウィジェット。
        """
        if widget is None:
            return
        cls._set_delete_on_close(widget)
        cls._promote_stack_order(widget)
        if hasattr(widget, "show"):
            widget.show()
        cls._raise_widget(widget)

    @classmethod
    def icon_path(cls) -> str:
        """ツールのアイコンパスを解決する。

        Returns:
            Qt や Maya に渡せるアイコンパス。
        """
        icon_name = cls.icon_name or "commandButton.png"
        if os.path.isabs(icon_name):
            return icon_name

        module_file = cls._module_file()
        if module_file:
            local_path = module_file.parent / icon_name
            if local_path.exists():
                return str(local_path)

            tool_root = cls.tool_root()
            if tool_root:
                tool_icon = tool_root / icon_name
                if tool_icon.exists():
                    return str(tool_icon)

        return icon_name

    @classmethod
    def tool_root(cls) -> Path | None:
        """ツールフォルダのルートを返す。

        Returns:
            tools/<ToolName> の Path。判定できない場合は None。
        """
        module_file = cls._module_file()
        if not module_file:
            return None

        for parent in module_file.parents:
            if parent.parent.name == "tools":
                return parent
        return None

    @classmethod
    def shelf_command(cls) -> str:
        """シェルフボタンに設定する Python コマンドを返す。

        Returns:
            IPUTToolsManager.menu.manager からツールを開く Python コマンド文字列。
        """
        return f"from IPUTToolsManager.menu import manager; manager().open_tool({cls.tool_id()!r})"

    @classmethod
    def shelf_text(cls) -> str:
        """シェルフに表示するラベルを返す。

        Returns:
            shelf_label があればその値。なければ label。
        """
        return cls.shelf_label or cls.label

    @classmethod
    def description_text(cls) -> str:
        """ツール説明文を返す。

        Returns:
            str: ツール説明文。未設定ならラベルから作成した説明文。
        """
        if cls.description:
            return cls.description
        return f"{cls.label} を実行します。"

    @classmethod
    def artist_guide_path(cls) -> Path | None:
        """ツールフォルダ内のアーティスト向けドキュメントを探し、ヘルプ表示に使えるパスを返す。

        Returns:
            Path | None: 正式なアーティストガイドのMarkdown。見つからない場合はNone。
        """
        root = cls.tool_root()
        if root is None:
            return None
        path = root / cls.doc_folder_name / cls.artist_guide_name
        if not path.is_file():
            return None
        return path

    @classmethod
    def artist_guide_text(cls) -> str:
        """ツールフォルダ内のアーティスト向けドキュメント本文を読み込む。

        Returns:
            str: Markdown ドキュメント本文。存在しない場合は空文字。
        """
        path = cls.artist_guide_path()
        if path is None:
            return ""
        return path.read_text(encoding="utf-8")

    @classmethod
    def artist_guide_pdf_path(cls) -> Path | None:
        """ツールフォルダ内の PDF 版アーティストガイドを探し、外部表示に使えるパスを返す。

        Returns:
            Path | None: 正式なアーティストガイドのPDF。見つからない場合はNone。
        """
        root = cls.tool_root()
        if root is None:
            return None
        path = root / cls.doc_folder_name / cls.artist_guide_pdf_name
        if not path.is_file():
            return None
        return path

    @classmethod
    def sort_order(cls) -> int:
        """メニューとシェルフの並び順を返す。

        Returns:
            menu_order があればその値。なければ shelf_order。
        """
        if cls.menu_order is not None:
            return cls.menu_order
        return cls.shelf_order

    @classmethod
    def tool_id(cls) -> str:
        """ツールを一意に識別する ID を返す。

        Returns:
            ToolFolder:ClassName 形式の ID。ツールフォルダが判定できない場合はモジュール名を含む ID。
        """
        root = cls.tool_root()
        if root:
            return f"{root.name}:{cls.__name__}"
        module_file = cls._module_file()
        if module_file:
            return f"{module_file}:{cls.__name__}"
        return f"{cls.__module__}:{cls.__name__}"

    @classmethod
    def _apply_icon(cls, widget: Any) -> Any:
        """ウィンドウにツールアイコンを適用する。

        Args:
            widget: アイコンを適用する Qt ウィジェット。

        Returns:
            受け取った widget。widget が None の場合は None。
        """
        if widget is None:
            return None
        return IconManager.apply_window_icon(widget, cls.icon_path())

    @classmethod
    def _set_delete_on_close(cls, widget: Any) -> None:
        """ウィンドウを閉じた時に破棄シグナルが届くように設定する。

        Args:
            widget: 設定対象の Qt ウィジェット。
        """
        if not hasattr(widget, "setAttribute"):
            return

        QtCore = cls._qt_core()
        widget.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

    @classmethod
    def _promote_stack_order(cls, widget: Any) -> None:
        """ツールごとの表示順位設定を Qt ウィンドウ属性へ反映する。

        Args:
            widget: 表示対象の Qt ウィジェット。
        """
        if cls.window_stack_level == "default":
            return

        set_window_flag = getattr(widget, "setWindowFlag", None)
        if set_window_flag is None:
            return

        QtCore = cls._qt_core()
        if cls.window_stack_level in ("tool", "topmost"):
            set_window_flag(QtCore.Qt.Window, True)
            set_window_flag(QtCore.Qt.WindowStaysOnTopHint, True)

    @classmethod
    def _raise_widget(cls, widget: Any) -> None:
        """表示直後と遅延タイミングでウィンドウを前面へ移動する。

        Args:
            widget: 前面へ移動する Qt ウィジェット。
        """
        def raise_once() -> None:
            """閉じた画面を再表示せず、生存している表示中の画面だけを前面へ移す。"""
            if not isValid(widget) or not widget.isVisible():
                return
            if hasattr(widget, "show"):
                widget.show()
            if hasattr(widget, "raise_"):
                widget.raise_()
            if hasattr(widget, "activateWindow"):
                widget.activateWindow()

        raise_once()
        QtCore = cls._qt_core()
        QtCore.QTimer.singleShot(0, raise_once)
        QtCore.QTimer.singleShot(80, raise_once)
        QtCore.QTimer.singleShot(200, raise_once)

    @classmethod
    def _qt_core(cls) -> Any:
        """利用可能な PySide の QtCore を返す。

        Returns:
            Any: Maya 2026で使用するPySide6のQtCoreモジュール。
        """
        from PySide6 import QtCore
        return QtCore

    @classmethod
    def _module_file(cls) -> Path | None:
        """クラスが定義されたモジュールファイルを返す。

        Returns:
            モジュールファイルの Path。取得できない場合は None。
        """
        module = sys.modules.get(cls.__module__)
        module_file = getattr(module, "__file__", None)
        if not module_file:
            return None
        return Path(module_file).resolve()

