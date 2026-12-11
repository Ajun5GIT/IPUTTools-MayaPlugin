"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

import re
from typing import ClassVar, Iterable

class ComponentUtil:
    """コンポーネント文字列と数値の範囲表現を相互変換する。
    """

    UV_PATTERN: ClassVar[re.Pattern[str]] = re.compile('^(.+)\\.map\\[(\\d+)\\]$')

    @staticmethod
    def uv_index(component: str) -> int | None:
        """UVコンポーネントの文字列表現から、配列参照に使う番号を取り出す。

        Args:
            component: UVコンポーネントの文字列。

        Returns:
            int | None: UV番号。UVとして解釈できない場合はNone。
        """

        match = ComponentUtil.UV_PATTERN.match(component)
        if match is None:
            return None

        return int(match.group(2))

    @staticmethod
    def uv_node(component: str) -> str | None:
        """UVコンポーネントから所属ノードを分離し、対象メッシュとの照合に使う。

        Args:
            component: UVコンポーネントの文字列。

        Returns:
            str | None: UVが属するノード名。解釈できない場合はNone。
        """

        match = ComponentUtil.UV_PATTERN.match(component)
        if match is None:
            return None

        return match.group(1)

    @staticmethod
    def compress_uv_components(node: str, indices: Iterable[int]) -> list[str]:
        """連続したUV番号を範囲表記へまとめ、Mayaコマンドへ渡す文字列を減らす。

        Args:
            node: 対象コンポーネントの所属ノード名。
            indices: 範囲表記へまとめるコンポーネント番号。

        Returns:
            list[str]: UVの連続範囲を表すコンポーネント文字列。
        """

        sorted_indices = sorted(set(indices))
        if not sorted_indices:
            return []

        components: list[str] = []
        start = sorted_indices[0]
        previous = start

        for index in sorted_indices[1:]:
            if index == previous + 1:
                previous = index
                continue

            components.append(ComponentUtil._format_uv_range(node, start, previous))
            start = index
            previous = index

        components.append(ComponentUtil._format_uv_range(node, start, previous))
        return components

    @staticmethod
    def compress_face_components(node: str, indices: Iterable[int]) -> list[str]:
        """連続した面番号を範囲表記へまとめ、Mayaへの選択指定を短くする。

        Args:
            node: 対象コンポーネントの所属ノード名。
            indices: 範囲表記へまとめるコンポーネント番号。

        Returns:
            list[str]: 面の連続範囲を表すコンポーネント文字列。
        """

        sorted_indices = sorted(set(indices))
        if not sorted_indices:
            return []

        components: list[str] = []
        start = sorted_indices[0]
        previous = start

        for index in sorted_indices[1:]:
            if index == previous + 1:
                previous = index
                continue

            components.append(ComponentUtil._format_face_range(node, start, previous))
            start = index
            previous = index

        components.append(ComponentUtil._format_face_range(node, start, previous))
        return components

    @staticmethod
    def _format_uv_range(node: str, start: int, end: int) -> str:
        """単一UVと連続範囲を、Mayaが受け取れるコンポーネント表記へ変換する。

        Args:
            node: 対象コンポーネントの所属ノード名。
            start: 連続範囲の先頭番号。
            end: 連続範囲の末尾番号。

        Returns:
            str: UVまたはUV範囲の文字列。
        """

        if start == end:
            return f"{node}.map[{start}]"

        return f"{node}.map[{start}:{end}]"

    @staticmethod
    def _format_face_range(node: str, start: int, end: int) -> str:
        """単一面と連続範囲を、Mayaが受け取れるコンポーネント表記へ変換する。

        Args:
            node: 対象コンポーネントの所属ノード名。
            start: 連続範囲の先頭番号。
            end: 連続範囲の末尾番号。

        Returns:
            str: 面または面範囲の文字列。
        """

        if start == end:
            return f"{node}.f[{start}]"

        return f"{node}.f[{start}:{end}]"
