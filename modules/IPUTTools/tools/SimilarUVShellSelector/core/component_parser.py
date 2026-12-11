"""Maya component 文字列の解析処理を提供する。"""

from __future__ import annotations

import re

import maya.cmds as cmds


class ComponentParser:
    """Maya component 文字列から mesh 名や UV id を取り出す。"""

    @classmethod
    def mesh_name(cls, component: str) -> str | None:
        """component 文字列から node 名を取り出す。

        Args:
            component: pCube1.map[0] のような Maya component 文字列。

        Returns:
            str | None : 最初のドットより前の node 名。取得できない場合は None。
        """
        if "." not in component:
            return None
        return component.split(".", 1)[0]

    @classmethod
    def uv_id(cls, component: str) -> int | None:
        """UV component 文字列から UV id を取り出す。

        Args:
            component: pCube1.map[3] のような Maya UV component 文字列。

        Returns:
            int | None : 取得できた UV id。取得できない場合は None。
        """
        match = re.search(r"\.map\[(\d+)\]", component)
        if not match:
            return None
        return int(match.group(1))

    @classmethod
    def selected_uv_components(cls) -> list[str]:
        """現在選択から UV component 一覧を取得する。

        Returns:
            list[str] : flatten 済みの UV component 文字列。
        """
        selection = cmds.ls(sl=True, fl=True) or []
        if not selection:
            return []
        converted = cmds.polyListComponentConversion(selection, tuv=True)
        if not converted:
            return []
        uv_components = cmds.ls(converted, fl=True) or []
        result: list[str] = []
        for component in uv_components:
            if ".map[" in component:
                result.append(component)
        return result
