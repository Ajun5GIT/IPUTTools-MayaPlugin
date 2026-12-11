from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import ClassVar

from IPUTToolsManager.errors import ErrorReporter


class PlanarProjectionApi:
    """UI 外から Planar Projection を実行するための公開 API。"""

    loader_module_name: ClassVar[str] = "_iput_planar_projection_direct_loader"

    @classmethod
    def run(cls, axis: str = "X", direction: str = "-") -> list[str]:
        """マーキングメニューなどから Planar Projection を直接実行する。

        Args:
            axis: 投影方向の軸。X、Y、Z のいずれか。
            direction: 投影方向の符号。+ または -。

        Returns:
            list[str]: 投影対象にした face コンポーネント範囲の一覧。
        """
        try:
            loader_path = cls._loader_path()
            spec = importlib.util.spec_from_file_location(cls.loader_module_name, str(loader_path))
            if spec is None or spec.loader is None:
                raise RuntimeError(f"Planar Projection loader could not be loaded: {loader_path}")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            service = module.PlanarProjectionPackageLoader.load_attribute("projection_service", "PlanarProjectionService")
            return service.execute(axis, direction)
        except Exception as exc:
            ErrorReporter.report_exception("IPUT Tools Error", "Planar Projectionの直接実行に失敗しました。", exc)
            raise

    @classmethod
    def _loader_path(cls) -> Path:
        """現在の Manager 位置から Planar Projection の loader を解決し、PC ごとの絶対パス差を避ける。

        Returns:
            Path: Planar Projection loader の Path。
        """
        root = Path(__file__).resolve().parents[2]
        return root / "tools" / "PlanarProjection" / "planar_projection_loader.py"


def pp(axis: str = "X", direction: str = "-") -> list[str]:
    """マーキングメニューへ短く登録するための Planar Projection 実行関数。

    Args:
        axis: 投影方向の軸。X、Y、Z のいずれか。
        direction: 投影方向の符号。+ または -。

    Returns:
        list[str]: 投影対象にした face コンポーネント範囲の一覧。
    """
    return PlanarProjectionApi.run(axis, direction)
