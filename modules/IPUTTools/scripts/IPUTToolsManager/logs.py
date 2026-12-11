from __future__ import annotations

import sys
import traceback
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Callable, ClassVar


@dataclass(frozen=True)
class LogEntry:
    """IPUT Tools Manager に蓄積するログ1件。"""

    level: str
    message: str
    details: str
    created_at: datetime

    def format(self) -> str:
        """表示とコピーに使う文字列へ変換する。

        Returns:
            str : 時刻、レベル、本文、詳細を含む文字列。
        """
        text = f"[{self.created_at:%H:%M:%S}] [{self.level}] {self.message}"
        if self.details:
            text = f"{text}\n{self.details}"
        return text


class ManagerLog:
    """IPUT Tools Manager 内で発生したログを保持する。"""

    _entries: ClassVar[tuple[LogEntry, ...]] = ()
    _max_entries: ClassVar[int] = 500
    _warning_hook_installed: ClassVar[bool] = False
    _original_warning: ClassVar[Callable[..., Any] | None] = None
    _exception_hook_installed: ClassVar[bool] = False
    _original_excepthook: ClassVar[Callable[[type[BaseException], BaseException, TracebackType | None], Any] | None] = None
    _python_warning_hook_installed: ClassVar[bool] = False
    _original_showwarning: ClassVar[Callable[..., Any] | None] = None

    @classmethod
    def info(cls, message: str, details: str = "") -> None:
        """情報ログを追加する。

        Args:
            message: ログ本文。
            details: 詳細情報。
        """
        cls.add("INFO", message, details)

    @classmethod
    def warning(cls, message: str, details: str = "") -> None:
        """警告ログを追加する。

        Args:
            message: ログ本文。
            details: 詳細情報。
        """
        cls.add("WARNING", message, details)

    @classmethod
    def error(cls, message: str, details: str = "") -> None:
        """エラーログを追加する。

        Args:
            message: ログ本文。
            details: 詳細情報。
        """
        cls.add("ERROR", message, details)

    @classmethod
    def add(cls, level: str, message: str, details: str = "") -> None:
        """任意レベルのログを追加する。

        Args:
            level: INFO、WARNING、ERROR などのログレベル。
            message: ログ本文。
            details: 詳細情報。
        """
        entry = LogEntry(level=level, message=message, details=details, created_at=datetime.now())
        cls._entries = (*cls._entries, entry)
        if len(cls._entries) > cls._max_entries:
            cls._entries = cls._entries[-cls._max_entries:]

    @classmethod
    def entries(cls) -> list[LogEntry]:
        """保存中のログ一覧を返す。

        Returns:
            list[LogEntry] : 古い順に並んだログ一覧。
        """
        return list(cls._entries)

    @classmethod
    def clear(cls) -> None:
        """保存中のログをすべて削除する。"""
        cls._entries = ()

    @classmethod
    def install_maya_warning_hook(cls) -> None:
        """maya.cmds.warning を監視して Manager ログへ流す。"""
        if cls._warning_hook_installed:
            return

        from maya import cmds

        current_warning = cmds.warning
        original_warning = getattr(current_warning, "_iput_tools_original_warning", None)
        if original_warning is not None:
            cls._original_warning = original_warning
        else:
            cls._original_warning = current_warning

        def warning_proxy(*args: Any, **kwargs: Any) -> Any:
            """Mayaの警告表示を維持しながら、同じ内容を管理ログにも記録する。

            Args:
                *args: Mayaへ表示する警告の引数。
                **kwargs: 元の警告コマンドへ渡すオプション。

            Returns:
                Any: 元の警告コマンドの戻り値。
            """
            message = cls._warning_message(*args)
            if message:
                cls.warning(message)
            if cls._original_warning is None:
                return None
            return cls._original_warning(*args, **kwargs)

        setattr(warning_proxy, "_iput_tools_original_warning", cls._original_warning)
        cmds.warning = warning_proxy
        cls._warning_hook_installed = True

    @classmethod
    def install_exception_hook(cls) -> None:
        """未処理の Python 例外を Manager ログへ流す。"""
        if cls._exception_hook_installed:
            return

        current_hook = sys.excepthook
        original_hook = getattr(current_hook, "_iput_tools_original_excepthook", None)
        if original_hook is not None:
            cls._original_excepthook = original_hook
        else:
            cls._original_excepthook = current_hook

        def exception_proxy(exc_type: type[BaseException], exc: BaseException, exc_traceback: TracebackType | None) -> Any:
            """管理下のQt操作で未処理の例外が発生した場合も、コピー可能な通知を残す。

            Args:
                exc_type: 発生した例外の型。
                exc: 発生した例外。
                exc_traceback: UI操作やタイマーの呼び出し履歴。

            Returns:
                Any: Mayaが設定した元の例外フックの戻り値。
            """
            if cls._is_managed_traceback(exc_traceback):
                from IPUTToolsManager.errors import ErrorReporter
                ErrorReporter.report_exception("IPUT Tools Error", "IPUT Tools の実行中にエラーが発生しました。", exc)
            else:
                details = "".join(traceback.format_exception(exc_type, exc, exc_traceback)).strip()
                cls.error("Unhandled Python exception.", details)
            if cls._original_excepthook is None:
                return None
            return cls._original_excepthook(exc_type, exc, exc_traceback)

        setattr(exception_proxy, "_iput_tools_original_excepthook", cls._original_excepthook)
        sys.excepthook = exception_proxy
        cls._exception_hook_installed = True

    @staticmethod
    def _is_managed_traceback(trace: TracebackType | None) -> bool:
        """他製品の例外へIPUT Toolsのモーダルを割り込ませず、管理下の失敗だけを識別する。

        Args:
            trace: 発生元を確認する例外の呼び出し履歴。

        Returns:
            bool: IPUTToolsの実行ファイルを経由した例外ならTrue。
        """
        root = Path(__file__).resolve().parents[2]
        while trace is not None:
            filename = trace.tb_frame.f_code.co_filename
            if not filename.startswith("<") and Path(filename).resolve().is_relative_to(root):
                return True
            trace = trace.tb_next
        return False

    @classmethod
    def install_python_warning_hook(cls) -> None:
        """warnings.warn の警告を Manager ログへ流す。"""
        if cls._python_warning_hook_installed:
            return

        current_showwarning = warnings.showwarning
        original_showwarning = getattr(current_showwarning, "_iput_tools_original_showwarning", None)
        if original_showwarning is not None:
            cls._original_showwarning = original_showwarning
        else:
            cls._original_showwarning = current_showwarning

        def showwarning_proxy(message: Warning | str, category: type[Warning], filename: str, lineno: int, file: object | None = None, line: str | None = None) -> Any:
            """Python標準の警告を発生元付きで保存し、元の表示先にも転送する。

            Args:
                message: 警告の内容。
                category: 警告の種別。
                filename: 発生したファイル。
                lineno: 発生した行番号。
                file: 元の出力先。
                line: 発生行のソース。

            Returns:
                Any: 元の警告表示処理の戻り値。
            """
            cls.warning(f"{category.__name__}: {message}", f"{filename}:{lineno}")
            if cls._original_showwarning is None:
                return None
            return cls._original_showwarning(message, category, filename, lineno, file, line)

        setattr(showwarning_proxy, "_iput_tools_original_showwarning", cls._original_showwarning)
        warnings.showwarning = showwarning_proxy
        cls._python_warning_hook_installed = True

    @staticmethod
    def _warning_message(*args: Any) -> str:
        """cmds.warning に渡された値をログ用文字列へ変換する。

        Args:
            *args: cmds.warning へ渡された引数。

        Returns:
            str : ログ表示用の警告文。
        """
        parts: list[str] = []
        for value in args:
            parts.append(str(value))
        return " ".join(parts)
