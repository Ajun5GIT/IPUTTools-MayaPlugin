"""同梱プラグインの配置検証と読み込みを、セキュリティ設定を変えずに統一する。"""

from __future__ import annotations

import os
from pathlib import Path

from maya import cmds


class ManagedPluginLoader:
    """モジュール登録済みの正式なファイルだけを読み込む共通窓口。"""

    @staticmethod
    def registered_path(path: Path) -> Path:
        """未登録の場所をloadPluginへ渡さず、配布と起動の不足を明示する。

        Args:
            path: ツールが指定した同梱プラグインの配置先。

        Returns:
            Path: 実在し、Mayaの検索パスに登録された絶対パス。
        """
        resolved = path.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"同梱プラグインが見つかりません。IPUTToolsを再配置してください。\n{resolved}")
        for entry in os.environ.get("MAYA_PLUG_IN_PATH", "").split(os.pathsep):
            if entry and Path(entry).resolve() == resolved.parent:
                return resolved
        raise RuntimeError(f"プラグインの配置先がMayaに登録されていません。IPUTTools.modとIPUTToolsフォルダの配置を確認し、Mayaを再起動してください。\n{resolved.parent}")

    @classmethod
    def ensure_loaded(cls, name: str, path: Path) -> None:
        """正式な配置先を読み込み、別のコピーや旧版を黙って使用しない。

        Args:
            name: Mayaが識別するプラグイン名。
            path: 配布物内の正式なファイル。
        """
        expected = cls.registered_path(path)
        if not cmds.pluginInfo(name, query=True, loaded=True):
            cmds.loadPlugin(str(expected), quiet=True)
        if not cmds.pluginInfo(name, query=True, loaded=True):
            raise RuntimeError(f"プラグインを読み込めませんでした: {expected}")
        actual = Path(cmds.pluginInfo(name, query=True, path=True)).resolve()
        if actual != expected:
            raise RuntimeError(f"異なる配置先のプラグインが読み込み済みです。Mayaを再起動してください。\n読み込み済み: {actual}\n正しい配置先: {expected}")
