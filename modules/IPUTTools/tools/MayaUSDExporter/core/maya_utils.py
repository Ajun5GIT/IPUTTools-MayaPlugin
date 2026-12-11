"""Maya ノード情報の読み取りと USD パス変換を提供する。"""

from __future__ import annotations

from typing import Any

from maya import cmds

from .logging_utils import ExportLog


class MayaAttributeReader:
    """Maya ノード属性を存在確認付きで読み取る。"""

    def __init__(self, log: ExportLog) -> None:
        """属性読み取りで利用するログ出力先を受け取る。"""
        self.log: ExportLog = log

    def exists(self, node: str, attr: str) -> bool:
        """指定した Maya 属性が存在するかを確認し、利用可否を返す。"""
        return bool(cmds.objExists(f"{node}.{attr}"))

    def value_or_none(self, node: str, attr: str) -> Any | None:
        """属性値を取得し、存在しない場合は None を返す。"""
        plug = f"{node}.{attr}"
        if not cmds.objExists(plug):
            return None
        try:
            return cmds.getAttr(plug)
        except Exception as exc:
            raise RuntimeError(f"Maya 属性を読み取れません: {plug}") from exc

    def string(self, node: str, attr: str, default: str = "") -> str:
        """属性値を文字列として取得し、欠落時は既定値で補う。"""
        value = self.value_or_none(node, attr)
        if value is None:
            return default
        return str(value)

    def integer(self, node: str, attr: str, default: int = 0) -> int:
        """属性値を整数として取得し、欠落時は既定値で補う。"""
        value = self.value_or_none(node, attr)
        if value is None:
            return int(default)
        return int(value)

    def floating(self, node: str, attr: str, default: float = 0.0) -> float:
        """属性値を小数として取得し、欠落時は既定値で補う。"""
        value = self.value_or_none(node, attr)
        if value is None:
            return float(default)
        return float(value)

    def boolean(self, node: str, attr: str, default: bool = False) -> bool:
        """属性値を真偽値として取得し、欠落時は既定値で補う。"""
        value = self.value_or_none(node, attr)
        if value is None:
            return bool(default)
        return bool(value)

    def color3(self, node: str, attr: str, default: tuple[float, float, float] | None = None) -> tuple[float, float, float] | None:
        """Maya のカラー属性を RGB タプルとして取得する。"""
        value = self.value_or_none(node, attr)
        if not value:
            return default
        return float(value[0][0]), float(value[0][1]), float(value[0][2])


class MayaPathMapper:
    """Maya DAG パスを USD prim パス向けの安全な文字列へ変換する。"""

    @classmethod
    def sanitize_name(cls, name: str) -> str:
        """Maya ノード名を USD で扱いやすい名前へ変換して返す。"""
        return str(name).split("|")[-1].replace(":", "_").replace(" ", "_")

    @classmethod
    def dag_to_usd_path(cls, maya_path: str, root_path: str = "/Scene") -> str:
        """Maya DAG パスを USD prim パスへ変換して返す。"""
        if not maya_path:
            return ""
        clean: list[str] = []
        for part in str(maya_path).split("|"):
            if not part:
                continue
            converted = part.replace(":", "_").replace(" ", "_")
            if converted:
                clean.append(converted)
        if not clean:
            return ""
        return f"{str(root_path or '/Scene').rstrip('/')}/{'/'.join(clean)}"
