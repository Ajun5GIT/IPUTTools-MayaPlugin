"""USD prim へメタデータを書き込む補助機能を提供する。"""

from __future__ import annotations

from typing import Any


class UsdPrimWriter:
    """USD prim に型付き attribute を作成し、値を書き込む。"""

    def create_attr(self, prim: Any, name: str, type_name: Any, value: Any) -> Any:
        """USD attribute を取得または作成し、指定値を設定して返す。"""
        attr = prim.GetAttribute(name)
        if not attr:
            attr = prim.CreateAttribute(name, type_name)
        attr.Set(value)
        return attr

    def set_string(self, prim: Any, name: str, value: Any) -> None:
        """文字列 attribute として USD prim に値を書き込む。"""
        from pxr import Sdf

        self.create_attr(prim, name, Sdf.ValueTypeNames.String, "" if value is None else str(value))

    def set_int(self, prim: Any, name: str, value: int) -> None:
        """整数 attribute として USD prim に値を書き込む。"""
        from pxr import Sdf

        self.create_attr(prim, name, Sdf.ValueTypeNames.Int, int(value))

    def set_float(self, prim: Any, name: str, value: float) -> None:
        """小数 attribute として USD prim に値を書き込む。"""
        from pxr import Sdf

        self.create_attr(prim, name, Sdf.ValueTypeNames.Float, float(value))

    def set_bool(self, prim: Any, name: str, value: bool) -> None:
        """真偽値 attribute として USD prim に値を書き込む。"""
        from pxr import Sdf

        self.create_attr(prim, name, Sdf.ValueTypeNames.Bool, bool(value))

    def set_color3(self, prim: Any, name: str, value: tuple[float, float, float]) -> None:
        """RGB attribute として USD prim に色値を書き込む。"""
        from pxr import Gf, Sdf

        color = Gf.Vec3f(float(value[0]), float(value[1]), float(value[2]))
        self.create_attr(prim, name, Sdf.ValueTypeNames.Color3f, color)
