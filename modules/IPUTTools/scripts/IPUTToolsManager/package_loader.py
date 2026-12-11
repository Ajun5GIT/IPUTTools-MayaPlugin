from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import ClassVar


class PackageLoaderBase:
    """ツールの core パッケージを一意な実行時名で読み込む基底クラス。"""

    package_name: ClassVar[str] = ""
    package_root: ClassVar[Path]

    @classmethod
    def load_attribute(cls, module_name: str, attribute_name: str) -> object:
        """core 配下のモジュールから指定属性を読み込む。

        Args:
            module_name: core パッケージ内のモジュール名。
            attribute_name: 読み込む属性名。

        Returns:
            object: 読み込まれた属性。
        """
        cls.ensure_package_loaded()
        module = importlib.import_module(f"{cls.package_name}.{module_name}")
        return getattr(module, attribute_name)

    @classmethod
    def load_tool_class(cls, module_name: str, class_name: str) -> type:
        """ToolBase 継承クラスを読み込む。

        Args:
            module_name: ToolBase 継承クラスを含む core 内モジュール名。
            class_name: ToolBase 継承クラス名。

        Returns:
            type: 読み込まれたツールクラス。
        """
        tool_class = cls.load_attribute(module_name, class_name)
        if not isinstance(tool_class, type):
            raise TypeError(f"{class_name} はクラスではありません: {module_name}")
        return tool_class

    @classmethod
    def ensure_package_loaded(cls) -> ModuleType:
        """core パッケージを一意な名前で sys.modules に登録する。

        Returns:
            ModuleType: 読み込まれた core パッケージモジュール。
        """
        cls._validate_config()
        module = sys.modules.get(cls.package_name)
        if isinstance(module, ModuleType):
            return module

        spec = importlib.util.spec_from_file_location(cls.package_name, str(cls.package_root / "__init__.py"), submodule_search_locations=[str(cls.package_root)])
        if spec is None or spec.loader is None:
            raise RuntimeError(f"core パッケージを読み込めません: {cls.package_root}")

        loaded_module = importlib.util.module_from_spec(spec)
        sys.modules[cls.package_name] = loaded_module
        try:
            spec.loader.exec_module(loaded_module)
        except Exception:
            sys.modules.pop(cls.package_name, None)
            raise
        return loaded_module

    @classmethod
    def _validate_config(cls) -> None:
        """ローダー設定が揃っているか検証する。"""
        if not cls.package_name:
            raise RuntimeError(f"{cls.__name__}.package_name が未設定です。")
        if not hasattr(cls, "package_root"):
            raise RuntimeError(f"{cls.__name__}.package_root が未設定です。")
