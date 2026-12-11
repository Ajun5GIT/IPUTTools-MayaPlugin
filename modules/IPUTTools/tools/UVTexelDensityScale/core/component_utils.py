"""Mayaコンポーネント文字列の変換と解析を扱う。"""

from __future__ import annotations

import maya.cmds as cmds


class MayaComponentUtils:
    """MayaのUVとフェースコンポーネントを扱う補助クラス。"""

    @staticmethod
    def filter_uv_components(components: list[str] | tuple[str, ...] | None) -> list[str]:
        """入力コンポーネントをUVコンポーネントへ展開する。

        Args:
            components: Mayaコンポーネント文字列のリスト。

        Returns:
            list[str] : long名でフラット化したUVコンポーネント。
        """
        if not components:
            return []

        expanded = cmds.filterExpand(components, sm=35) or []
        return cmds.ls(expanded, fl=True, long=True) or []

    @staticmethod
    def filter_face_components(components: list[str] | tuple[str, ...] | None) -> list[str]:
        """入力コンポーネントをフェースコンポーネントへ展開する。

        Args:
            components: Mayaコンポーネント文字列のリスト。

        Returns:
            list[str] : long名でフラット化したフェースコンポーネント。
        """
        if not components:
            return []

        expanded = cmds.filterExpand(components, sm=34) or []
        return cmds.ls(expanded, fl=True, long=True) or []

    @classmethod
    def to_uvs(cls, components: list[str] | tuple[str, ...] | None) -> list[str]:
        """任意の選択コンポーネントをUVへ変換する。

        Args:
            components: Mayaコンポーネント文字列のリスト。

        Returns:
            list[str] : 変換後のUVコンポーネント。
        """
        if not components:
            return []

        converted = cmds.polyListComponentConversion(components, tuv=True)
        return cls.filter_uv_components(converted)

    @classmethod
    def to_faces(cls, components: list[str] | tuple[str, ...] | None) -> list[str]:
        """任意の選択コンポーネントをフェースへ変換する。

        Args:
            components: Mayaコンポーネント文字列のリスト。

        Returns:
            list[str] : 変換後のフェースコンポーネント。
        """
        if not components:
            return []

        converted = cmds.polyListComponentConversion(components, tf=True)
        return cls.filter_face_components(converted)

    @staticmethod
    def parse_uv_component(component: str) -> tuple[str | None, int | None]:
        """UVコンポーネント文字列からメッシュ名とUV番号を取り出す。

        Args:
            component: `.map[]` を含むMayaコンポーネント文字列。

        Returns:
            tuple[str | None, int | None] : 解析できたメッシュ名とUV番号。形式外なら両方None。
        """
        head, sep, tail = component.rpartition(".map[")
        if not sep or not tail.endswith("]"):
            return None, None

        try:
            return head, int(tail[:-1])
        except ValueError:
            return None, None

    @staticmethod
    def parse_face_component(component: str) -> tuple[str | None, int | None]:
        """フェースコンポーネント文字列からメッシュ名とフェース番号を取り出す。

        Args:
            component: `.f[]` を含むMayaコンポーネント文字列。

        Returns:
            tuple[str | None, int | None] : 解析できたメッシュ名とフェース番号。形式外なら両方None。
        """
        head, sep, tail = component.rpartition(".f[")
        if not sep or not tail.endswith("]"):
            return None, None

        try:
            return head, int(tail[:-1])
        except ValueError:
            return None, None

    @staticmethod
    def make_uv_ranges(mesh_name: str, uv_indices: list[int] | set[int]) -> list[str]:
        """UV番号の集合をMayaの範囲コンポーネント文字列へまとめる。

        Args:
            mesh_name: コンポーネントの親になるメッシュ名。
            uv_indices: UV番号のリストまたはセット。

        Returns:
            list[str] : 連続番号を範囲表記にまとめたUVコンポーネント。
        """
        if not uv_indices:
            return []

        index_set: set[int] = set()
        for index in uv_indices:
            index_set.add(int(index))

        indices = sorted(index_set)
        ranges: list[str] = []
        start = indices[0]
        prev = indices[0]

        for index in indices[1:]:
            if index == prev + 1:
                prev = index
                continue

            ranges.append(f"{mesh_name}.map[{start}]" if start == prev else f"{mesh_name}.map[{start}:{prev}]")
            start = index
            prev = index

        ranges.append(f"{mesh_name}.map[{start}]" if start == prev else f"{mesh_name}.map[{start}:{prev}]")
        return ranges
