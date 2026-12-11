from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.errors import ErrorReporter


class PivotFocusApi:
    """UI 外から Pivot Focus を実行するための公開 API。"""

    loader_module_name: ClassVar[str] = "_iput_pivot_focus_direct_loader"

    @classmethod
    def run(cls) -> None:
        """マーキングメニューなどから Pivot Focus を直接実行し、現在の選択 pivot へビューを寄せる。"""
        try:
            loader_path = cls._loader_path()
            spec = importlib.util.spec_from_file_location(cls.loader_module_name, str(loader_path))
            if spec is None or spec.loader is None:
                raise RuntimeError(f"Pivot Focus loader could not be loaded: {loader_path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            service = module.PivotFocusPackageLoader.load_attribute("pivot_focus_service", "PivotFocusService")
            service.execute()
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Error", "Pivot Focusの直接実行に失敗しました。", exc)
            raise

    @classmethod
    def _loader_path(cls) -> Path:
        """現在の Manager 位置から Pivot Focus の loader を解決し、PC ごとの絶対パス差を避ける。

        Returns:
            Path: Pivot Focus loader の Path。
        """
        root = Path(__file__).resolve().parents[2]
        return root / "tools" / "PivotFocus" / "pivot_focus_loader.py"


def pf() -> None:
    """マーキングメニューへ短く登録するための Pivot Focus 実行関数。"""
    PivotFocusApi.run()
