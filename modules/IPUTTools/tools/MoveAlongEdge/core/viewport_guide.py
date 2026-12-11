"""ビューポートの専用コンテキストと表示設定だけを管理する。"""

from __future__ import annotations

from maya import cmds
from .runtime import MoveAlongEdgeRuntime


class ViewportGuide:
    """別のMayaツールを妨げず、参照ガイドの表示とサイズを切り替える。"""

    def __init__(self) -> None:
        """ガイドへ切り替える直前のMayaツールを保持できる状態を用意する。"""
        self._previous_context: str | None = None

    def enable(self, size: float) -> None:
        """現在のツールを保存してガイドへ切り替え、指定した大きさを反映する。

        Args:
            size: プラグインへ渡すガイドサイズ。
        """
        name = MoveAlongEdgeRuntime.guide_context_name
        if not cmds.contextInfo(name, exists=True):
            cmds.moveAlongEdgeGuideContext(name)
        current = cmds.currentCtx()
        if current != name:
            self._previous_context = current
            cmds.setToolTo(name)
        self.set_size(size)

    def disable(self) -> None:
        """自身のガイドが使用中の場合だけ、直前のMayaツールへ戻す。"""
        if cmds.currentCtx() != MoveAlongEdgeRuntime.guide_context_name:
            return
        previous = self._previous_context
        if not previous or not cmds.contextInfo(previous, exists=True):
            previous = "selectSuperContext"
        cmds.setToolTo(previous)
        cmds.refresh(force=True)

    def set_size(self, size: float) -> None:
        """ガイドが非表示でも表示設定を保存し、次に表示するときの大きさをそろえる。

        Args:
            size: シーン内の矢印に適用する倍率。
        """
        cmds.moveAlongEdgeGuideSize(size=size)
        cmds.refresh(force=True)

    def refresh_reference(self, size: float) -> None:
        """参照変更後のフィードバックを再構築し、新しい矢印の表示を確実に更新する。

        Args:
            size: 再表示後のガイドサイズ。
        """
        self.disable()
        self.enable(size)
