"""登録済みの入口を再利用し、ツール内のPython参照を一括更新する。"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType


class ToolModuleReloader:
    """ツールの名前空間だけを再構築し、Managerとロード済みプラグインを保持する。"""

    def __init__(self, tools_root: Path) -> None:
        """対象範囲を固定し、Mayaや他製品のモジュールを更新対象から除外する。

        Args:
            tools_root: 配布物のtoolsフォルダ。
        """
        self.tools_root: Path = tools_root.resolve()

    def contains(self, module: object) -> bool:
        """再実行可能なツールのPythonファイルか、配置先から判定する。

        Args:
            module: sys.modulesに登録された値。

        Returns:
            bool: プラグインやテストを除いたツールのモジュールならTrue。
        """
        path = getattr(module, "__file__", None)
        if not isinstance(path, (str, Path)):
            return False
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(self.tools_root):
            return False
        relative = resolved.relative_to(self.tools_root)
        if "plug-ins" in relative.parts or "tests" in relative.parts or "build" in relative.parts:
            return False
        return resolved.suffix in (".py", ".pyc")

    def reload(self, entries: dict[str, Path], accept: Callable[[list[ModuleType]], None]) -> int:
        """古い参照を外して入口を再読込し、検証失敗時は元の名前空間へ戻す。

        Args:
            entries: 発見時に記録したモジュール名とローダーの配置先。
            accept: 全入口の読み込み成功後に登録情報を検証・更新する処理。

        Returns:
            int: 更新後に読み込まれたツールモジュール数。
        """
        previous = self._remove_modules()
        importlib.invalidate_caches()
        modules: list[ModuleType] = []
        try:
            for name, path in entries.items():
                modules.append(self._load_entry(name, path))
            accept(modules)
        except Exception:
            self._remove_modules()
            sys.modules.update(previous)
            raise
        count = 0
        for module in tuple(sys.modules.values()):
            if self.contains(module):
                count += 1
        return count

    def _remove_modules(self) -> dict[str, ModuleType]:
        """ツールの既存モジュールを回収し、次のimportで依存関係を組み直せるようにする。

        Returns:
            dict[str, ModuleType]: 失敗時の復元に使う取り外し済みモジュール。
        """
        removed: dict[str, ModuleType] = {}
        for name, module in tuple(sys.modules.items()):
            if self.contains(module):
                removed[name] = module
                del sys.modules[name]
        return removed

    @staticmethod
    def _load_entry(name: str, path: Path) -> ModuleType:
        """記録済みの入口だけを読み込み、フォルダの再探索を行わない。

        Args:
            name: 発見時に割り当てた一意な実行時モジュール名。
            path: 登録済みローダーの配置先。

        Returns:
            ModuleType: 新しく実行したローダーモジュール。
        """
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"ツールの入口を読み込めません: {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
