from __future__ import annotations

from typing import ClassVar

from IPUTToolsManager.tool_base import ToolBase

from .pivot_focus_service import PivotFocusService


class PivotFocusTool(ToolBase):
    """選択 transform の pivot 群へ現在のビューポートカメラをフォーカスするツール。"""

    label: ClassVar[str] = "Pivot Focus"
    category: ClassVar[str] = "Utilities"
    description: ClassVar[str] = "Focus View on Selected Pivots"
    icon_name: ClassVar[str] = "icon.png"
    shelf_label: ClassVar[str] = "Pivot Focus"
    shelf_order: ClassVar[int] = 20

    @classmethod
    def create_widget(cls) -> None:
        """UI を作らずに pivot focus を実行し、メニューや shelf から即座に視点を調整する。"""
        PivotFocusService.execute()
        return None
