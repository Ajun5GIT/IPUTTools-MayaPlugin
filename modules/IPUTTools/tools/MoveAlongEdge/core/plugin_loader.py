"""配布物内の正式なMoveAlongEdgeプラグインとコマンド構成を検証する。"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from maya import cmds
from IPUTToolsManager.plugin_loader import ManagedPluginLoader


class MoveAlongEdgePluginLoader:
    """外部のビルド成果物を探索せず、同梱版だけを使用する。"""

    plugin_name: ClassVar[str] = "MoveAlongEdge"
    required_commands: ClassVar[tuple[str, ...]] = ("moveAlongEdgeMove", "moveAlongEdgeDrag", "moveAlongEdgeQuery", "moveAlongEdgeLoadReference", "moveAlongEdgeClearReference", "moveAlongEdgeGuideSize")

    def __init__(self, tool_root: Path) -> None:
        """PC固有の絶対パスを持たず、配布フォルダから正式な配置先を決める。

        Args:
            tool_root: MoveAlongEdgeのツールフォルダ。
        """
        self.tool_root: Path = tool_root.resolve()

    def ensure_loaded(self) -> None:
        """必要な編集コマンドを確認し、旧版を検出した場合は再起動を案内する。"""
        path = self.tool_root / "plug-ins" / "Release" / "MoveAlongEdge.mll"
        ManagedPluginLoader.ensure_loaded(self.plugin_name, path)
        commands = cmds.pluginInfo(self.plugin_name, query=True, command=True) or []
        for command in self.required_commands:
            if command not in commands or not hasattr(cmds, command):
                raise RuntimeError(f"MoveAlongEdgeの旧版が読み込まれています。Mayaを再起動してください。\n不足しているコマンド: {command}")
        if not hasattr(cmds, "moveAlongEdgeGuideContext"):
            raise RuntimeError("MoveAlongEdgeのガイド用コンテキストが登録されていません。Mayaを再起動してください。")
