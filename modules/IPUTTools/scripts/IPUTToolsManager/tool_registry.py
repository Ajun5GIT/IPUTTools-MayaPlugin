from __future__ import annotations

import importlib.util
import os
import sys
import traceback
from pathlib import Path
from types import ModuleType
from typing import Any

from IPUTToolsManager.errors import ErrorReporter
from IPUTToolsManager.logs import ManagerLog
from IPUTToolsManager.module_reload import ToolModuleReloader
from IPUTToolsManager.tool_base import ToolBase


class ToolRegistry:
    """IPUTToolsManager が管理するツール登録と起動監視の本体。"""

    def __init__(self, root_dir: str | os.PathLike[str] | None = None) -> None:
        """ToolRegistry を初期化する。

        Args:
            root_dir: IPUTTools のルートフォルダ。省略時は Manager の場所から自動判定する。
        """
        self.root_dir: Path = Path(root_dir).resolve() if root_dir else self._default_root_dir()
        self.tools_root: Path = self.root_dir / "tools"
        self._tools: list[type[ToolBase]] = []
        self._by_id: dict[str, type[ToolBase]] = {}
        self._active_widgets: dict[str, Any] = {}
        self._discover_errors: list[str] = []
        self._entry_points: dict[str, Path] = {}

    @property
    def tools(self) -> list[type[ToolBase]]:
        """登録済みツールを複製して返し、呼び出し元から内部リストを直接変更されないようにする。

        Returns:
            list[type[ToolBase]]: ToolBase を継承したツールクラスのリスト。
        """
        return list(self._tools)

    def discover(self) -> list[type[ToolBase]]:
        """tools フォルダから起動可能なツール入口を探し、メニューや shelf が使う登録情報を更新する。

        Returns:
            list[type[ToolBase]]: 発見できたツールクラスのリスト。
        """
        ManagerLog.info("Tool discovery started.")
        self._tools = []
        self._by_id = {}
        self._discover_errors = []
        self._entry_points = {}

        if not self.tools_root.is_dir():
            self._add_structure_error(f"tools フォルダが見つかりません: {self.tools_root}")
            self._show_structure_errors()
            return []

        for tool_dir in self._tool_dirs():
            self._discover_tool_dir(tool_dir)

        self._tools.sort(key=self._tool_sort_key)
        self._by_id = self._build_tool_index()
        self._show_structure_errors()
        ManagerLog.info(f"Discovered {len(self._tools)} tools.")
        print(f"[IPUTTools] Discovered {len(self._tools)} tools.")
        return self.tools

    def by_category(self) -> dict[str, list[type[ToolBase]]]:
        """登録済みツールをカテゴリでまとめ、メニューと shelf が同じ分類を使えるようにする。

        Returns:
            dict[str, list[type[ToolBase]]]: カテゴリ名をキー、ツールクラスのリストを値に持つ辞書。
        """
        result: dict[str, list[type[ToolBase]]] = {}
        for tool_cls in self._tools:
            if tool_cls.category not in result:
                result[tool_cls.category] = []
            result[tool_cls.category].append(tool_cls)
        return result

    def open_tool(self, tool_id: str) -> Any:
        """指定されたツールを多重起動防止とログ記録付きで開く。

        Args:
            tool_id: ToolBase.tool_id が返すツール ID。

        Returns:
            Any: 起動したツールの Qt ウィジェット。起動できなかった場合は None。
        """
        tool_cls = self._find_tool(tool_id)
        if tool_cls is None:
            ManagerLog.warning(f"Tool not found: {tool_id}")
            ErrorReporter.report_message("IPUT Tools Manager Error", f"ツールが見つかりません: {tool_id}")
            return None

        try:
            ManagerLog.info(f"Tool startup started: {tool_cls.label}", tool_cls.tool_id())
            self.close_tool(tool_id)
            widget = ToolBase.open.__func__(tool_cls)
            if widget is not None:
                self._active_widgets[tool_id] = widget
                self._attach_widget_lifecycle_log(tool_id, tool_cls, widget)
            ManagerLog.info(f"Tool startup finished: {tool_cls.label}", tool_cls.tool_id())
            return widget
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Error", f"{tool_cls.label} の起動に失敗しました。", exc)
            raise

    def close_tool(self, tool_id: str) -> None:
        """起動済みの同一ツールを閉じ、リロードや再起動前の UI 重複を避ける。

        Args:
            tool_id: 閉じる対象のツール ID。
        """
        widget = self._active_widgets.pop(tool_id, None)
        if widget is None:
            return

        try:
            ManagerLog.info(f"Tool close requested: {tool_id}")
            self._close_widget(widget)
            ManagerLog.info(f"Tool close finished: {tool_id}")
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", f"起動済みツールを閉じられませんでした: {tool_id}", exc)
            raise

    def _attach_widget_lifecycle_log(self, tool_id: str, tool_cls: type[ToolBase], widget: Any) -> None:
        """Qt ウィジェットの破棄を検知し、Manager の起動中ツール状態とログを同期する。

        Args:
            tool_id: 監視対象ツールの ID。
            tool_cls: 監視対象ツールのクラス。
            widget: 監視対象の Qt ウィジェット。
        """
        destroyed = getattr(widget, "destroyed", None)
        connect = getattr(destroyed, "connect", None)
        if connect is None:
            return

        def on_destroyed(*args: object) -> None:
            """利用者が画面を閉じた場合も、起動中ツールの登録を解放する。

            Args:
                *args: Qtが破棄時に渡す未使用の引数。
            """
            active_widget = self._active_widgets.get(tool_id)
            if active_widget is widget:
                self._active_widgets.pop(tool_id, None)
            ManagerLog.info(f"Tool window destroyed: {tool_cls.label}", tool_cls.tool_id())

        connect(on_destroyed)

    def close_all_tools(self) -> None:
        """Manager が把握している起動済みツールを閉じ、リロード前の UI 状態を空にする。"""
        tool_ids = list(self._active_widgets.keys())
        for tool_id in tool_ids:
            self.close_tool(tool_id)

    def reload(self) -> list[type[ToolBase]]:
        """起動済みツールを閉じたうえでツール入口を再発見し、登録情報を最新化する。

        Returns:
            list[type[ToolBase]]: 再発見できたツールクラスのリスト。
        """
        self.close_all_tools()
        return self.discover()

    def reload_loaded_tools(self) -> int:
        """登録済みの入口だけを更新し、依存クラスやパッケージの旧参照を残さない。

        Returns:
            int: 更新後のツールモジュール数。
        """
        if not self._entry_points:
            raise RuntimeError("登録済みのツール入口がありません。メニューとシェルフを再構築してください。")
        self.close_all_tools()
        return ToolModuleReloader(self.tools_root).reload(self._entry_points, self._accept_reloaded_tools)

    def _accept_reloaded_tools(self, modules: list[ModuleType]) -> None:
        """全ツールが揃った場合だけ登録先を差し替え、途中状態を公開しない。

        Args:
            modules: 読み込みが完了した登録済みローダー。
        """
        expected = set(self._by_id)
        updated: dict[str, type[ToolBase]] = {}
        for module in modules:
            for value in vars(module).values():
                if isinstance(value, type) and value is not ToolBase and issubclass(value, ToolBase) and value.label:
                    updated[value.tool_id()] = value
        if set(updated) != expected:
            raise RuntimeError(f"リロードでツールの登録情報が変わりました。メニューとシェルフを再構築してください。\n変更されたID: {sorted(set(updated) ^ expected)}")
        self._tools = sorted(updated.values(), key=self._tool_sort_key)
        self._by_id = updated

    @classmethod
    def _default_root_dir(cls) -> Path:
        """Manager の位置から IPUTTools ルートを推定し、環境差のある絶対パス依存を避ける。

        Returns:
            Path: IPUTTools ルートフォルダの Path。
        """
        return Path(__file__).resolve().parents[2]

    def _find_tool(self, tool_id: str) -> type[ToolBase] | None:
        """登録済み ID からツールクラスを探し、未発見なら一度だけ再発見して復旧を試す。

        Args:
            tool_id: 探すツール ID。

        Returns:
            type[ToolBase] | None: 見つかったツールクラス。見つからない場合は None。
        """
        tool_cls = self._by_id.get(tool_id)
        if tool_cls is not None:
            return tool_cls
        self.discover()
        return self._by_id.get(tool_id)

    def _tool_dirs(self) -> list[Path]:
        """tools 直下の有効なツールフォルダだけを返し、隠しフォルダや作業用フォルダを除外する。

        Returns:
            list[Path]: ツールフォルダのリスト。
        """
        result: list[Path] = []
        for path in sorted(self.tools_root.iterdir()):
            if not path.is_dir():
                continue
            if path.name.startswith("_") or path.name.startswith("."):
                continue
            result.append(path)
        return result

    def _discover_tool_dir(self, tool_dir: Path) -> None:
        """ひとつのツールフォルダから loader を読み込み、起動可能な ToolBase 派生クラスを登録する。

        Args:
            tool_dir: 検査する tools/<ToolName> フォルダ。
        """
        candidates = self._candidate_loader_files(tool_dir)
        if not candidates:
            self._add_structure_error(f"{tool_dir.name}: *_loader.py が見つかりません。")
            return

        found_tool = False
        for py_file in candidates:
            before_count = len(self._tools)
            try:
                self._load_tool_file(py_file)
            except Exception as exc:
                self._add_structure_error(f"{tool_dir.name}: {py_file.name} の読み込みに失敗しました: {exc}")
                print(f"[IPUTTools] Failed to inspect tool file: {py_file}")
                print("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
                continue
            if len(self._tools) > before_count:
                found_tool = True
                break

        if not found_tool:
            self._add_structure_error(f"{tool_dir.name}: *_loader.py 内に ToolBase 継承クラスが見つかりません。")

    def _candidate_loader_files(self, tool_dir: Path) -> list[Path]:
        """ツール入口として扱う loader ファイルを列挙し、Manager の発見対象を明確にする。

        Args:
            tool_dir: 検査するツールフォルダ。

        Returns:
            list[Path]: *_loader.py のリスト。
        """
        result: list[Path] = []
        for path in sorted(tool_dir.glob("*_loader.py")):
            if self._should_skip(path):
                continue
            result.append(path)
        return result

    def _load_tool_file(self, py_file: Path) -> ModuleType:
        """loader を一意なモジュール名で読み込み、同名 core 衝突を避けながら登録へ進める。

        Args:
            py_file: 読み込む *_loader.py。

        Returns:
            ModuleType: 読み込まれた Python モジュール。
        """
        self._purge_tool_modules(py_file)
        module_name = self._module_name_for(py_file)
        spec = importlib.util.spec_from_file_location(module_name, str(py_file))
        if spec is None or spec.loader is None:
            raise RuntimeError(f"モジュール仕様を作成できません: {py_file}")

        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        self._register_module_tools(module)
        self._entry_points[module_name] = py_file
        return module

    def _register_module_tools(self, module: ModuleType) -> None:
        """読み込み済みモジュールから ToolBase 派生クラスだけを登録候補として取り出す。

        Args:
            module: 読み込み済み Python モジュール。
        """
        for value in vars(module).values():
            if not isinstance(value, type):
                continue
            if value is ToolBase:
                continue
            if not issubclass(value, ToolBase):
                continue
            if not getattr(value, "label", ""):
                continue
            self._tools.append(value)


    def _purge_tool_modules(self, py_file: Path) -> None:
        """再発見対象ツール配下の読み込み済みモジュールを破棄し、古い core 参照の残留を避ける。

        Args:
            py_file: 読み込み直す *_loader.py。
        """
        tool_dir = self._tool_dir_for(py_file)
        if tool_dir is None:
            return

        tool_root = tool_dir.resolve()
        module_names: list[str] = []
        for name, module in list(sys.modules.items()):
            if not ToolModuleReloader(self.tools_root).contains(module):
                continue
            module_file = getattr(module, "__file__", None)
            if not module_file:
                continue
            if not isinstance(module_file, (str, bytes, os.PathLike)):
                continue
            try:
                module_path = Path(module_file).resolve()
                module_path.relative_to(tool_root)
            except (OSError, RuntimeError, ValueError):
                continue
            module_names.append(name)

        for name in module_names:
            sys.modules.pop(name, None)

    def _module_name_for(self, py_file: Path) -> str:
        """loader の実パスから衝突しない仮想モジュール名を作り、各ツールの core 名重複を吸収する。

        Args:
            py_file: 対象の Python ファイル。

        Returns:
            str: importlib で使うモジュール名。
        """
        relative_path = py_file.relative_to(self.tools_root).as_posix()
        stem = relative_path[:-3].replace("/", "_").replace("-", "_")
        return f"_iput_tool_{stem}"

    def _tool_dir_for(self, py_file: Path) -> Path | None:
        """Python ファイルが所属する tools 直下のツールフォルダを返す。

        Args:
            py_file: 判定対象の Python ファイル。

        Returns:
            Path | None: tools/<ToolName> の Path。判定できない場合は None。
        """
        try:
            relative_path = py_file.relative_to(self.tools_root)
        except ValueError:
            return None
        return self.tools_root / relative_path.parts[0]

    def _build_tool_index(self) -> dict[str, type[ToolBase]]:
        """登録済みツールを ID で引ける辞書にし、メニューや shelf からの起動を高速化する。

        Returns:
            dict[str, type[ToolBase]]: tool_id をキー、ツールクラスを値に持つ辞書。
        """
        result: dict[str, type[ToolBase]] = {}
        for tool_cls in self._tools:
            result[tool_cls.tool_id()] = tool_cls
        return result

    def _tool_sort_key(self, tool_cls: type[ToolBase]) -> tuple[int, int, str]:
        """カテゴリ順、ツール順、ラベル順を合わせた安定した表示順キーを返す。

        Args:
            tool_cls: 並び替え対象のツールクラス。

        Returns:
            tuple[int, int, str]: カテゴリ順、ツール順、ラベルを含むタプル。
        """
        return self._category_index(tool_cls.category), tool_cls.sort_order(), tool_cls.label.lower()

    def _category_index(self, category: str) -> int:
        """Manager のカテゴリ定義に基づく表示順を返し、未登録カテゴリは末尾へ送る。

        Args:
            category: 対象カテゴリ名。

        Returns:
            int: CATEGORY_ORDER 内の番号。未登録カテゴリは 999。
        """
        try:
            from IPUTToolsManager.menu import CATEGORY_ORDER
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Manager Error", "カテゴリ順の取得に失敗しました。", exc)
            raise

        try:
            return CATEGORY_ORDER.index(category)
        except ValueError:
            return 999

    def _add_structure_error(self, message: str) -> None:
        """発見時の構造エラーを蓄積し、後でまとめてユーザーへ見せられる状態にする。

        Args:
            message: 構造エラーの内容。
        """
        self._discover_errors.append(message)
        ManagerLog.warning("Tool structure error", message)
        print(f"[IPUTTools] Tool structure error: {message}")

    def _show_structure_errors(self) -> None:
        """発見時に集めた構造エラーをまとめて表示し、登録漏れを見落としにくくする。"""
        if not self._discover_errors:
            return

        details = ""
        for message in self._discover_errors:
            details = f"{details}{message}\n"

        ErrorReporter.report_message("IPUT Tools Structure Error", "一部のツールを登録できませんでした。", details.strip())

    @classmethod
    def _should_skip(cls, py_file: Path) -> bool:
        """発見対象から除外する Python ファイルか判定し、作業用ファイルの誤登録を避ける。

        Args:
            py_file: 判定対象の Python ファイル。

        Returns:
            bool: 除外対象なら True。読み込み対象なら False。
        """
        for part in py_file.parts:
            if part == "__pycache__":
                return True
        return py_file.name.startswith("_")

    def _close_widget(self, widget: Any) -> None:
        """Qt ウィジェットの close と deleteLater を呼び、Maya 側に残る浮遊 UI を減らす。

        Args:
            widget: 閉じる対象の Qt ウィジェット。
        """
        if hasattr(widget, "close"):
            widget.close()
        if hasattr(widget, "deleteLater"):
            widget.deleteLater()
