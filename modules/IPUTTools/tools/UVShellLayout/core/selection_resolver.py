"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

import maya.cmds as cmds

from .component_util import ComponentUtil
from .mesh_accessor import MeshAccessor


class SelectionResolver:
    """アーティストの選択を、対象メッシュとUV番号へ正規化する。
    """

    @staticmethod
    def resolve_mesh_name(explicit_mesh: str | None = None) -> str | None:
        """明示された対象または現在の選択から、処理するメッシュを一つ決める。

        Args:
            explicit_mesh: 選択より優先するメッシュ名。省略時は選択から取得する。

        Returns:
            str | None: 処理対象のメッシュ名。見つからない場合はNone。
        """

        if explicit_mesh:
            try:
                return MeshAccessor._to_mesh_shape_path(explicit_mesh)
            except RuntimeError:
                return None

        meshes = cmds.ls(selection=True, dag=True, type="mesh", long=True) or []
        if meshes:
            return meshes[0]

        selection = cmds.ls(selection=True, flatten=True) or []
        for item in selection:
            node = item.split(".", 1)[0]
            try:
                return MeshAccessor._to_mesh_shape_path(node)
            except RuntimeError:
                continue

        highlighted = cmds.ls(hilite=True, long=True) or []
        for node in highlighted:
            try:
                return MeshAccessor._to_mesh_shape_path(node)
            except RuntimeError:
                continue

        return None

    @staticmethod
    def selected_uv_indices(accessor: MeshAccessor) -> set[int]:
        """他のメッシュの選択を除外し、対象メッシュ内のUV番号へ選択を正規化する。

        Args:
            accessor: 対象メッシュとUVセットの参照。

        Returns:
            set[int]: 対象メッシュ上で選択されたUV番号。
        """

        uv_components = SelectionResolver._selected_uv_components()
        if not uv_components:
            selection = cmds.ls(selection=True, flatten=True) or []
            converted = cmds.polyListComponentConversion(selection, toUV=True) or []
            uv_components = SelectionResolver._filter_uv_components(converted)

        valid_nodes = SelectionResolver._valid_component_nodes(accessor)
        node_match_cache: dict[str, bool] = {}
        indices: set[int] = set()

        for component in uv_components:
            node = ComponentUtil.uv_node(component)
            index = ComponentUtil.uv_index(component)
            if node is None or index is None:
                continue

            if node not in node_match_cache:
                node_match_cache[node] = SelectionResolver._node_matches(node, valid_nodes)

            if node_match_cache[node]:
                indices.add(index)

        return indices

    @staticmethod
    def _selected_uv_components() -> list[str]:
        """選択の表現にかかわらず、シェル判定に使えるUVコンポーネントへ変換する。

        Returns:
            list[str]: 選択に対応するUVコンポーネント。
        """

        selection = cmds.ls(selection=True, flatten=True) or []
        return SelectionResolver._filter_uv_components(selection)

    @staticmethod
    def _filter_uv_components(components: Sequence[str]) -> list[str]:
        """UV以外の要素を除き、範囲指定を展開したUV一覧を返す。

        Args:
            components: Mayaのコンポーネント文字列。

        Returns:
            list[str]: 有効なUVコンポーネント。
        """

        if not components:
            return []

        expanded = cmds.filterExpand(components, sm=35) or []
        return cmds.ls(expanded, flatten=True) or []

    @staticmethod
    def _valid_component_nodes(accessor: MeshAccessor) -> set[str]:
        """メッシュと親Transformの名前を揃え、選択の所属を比較できるようにする。

        Args:
            accessor: 対象メッシュとUVセットの参照。

        Returns:
            set[str]: 選択文字列の照合に使用するノード名。
        """

        return {
            accessor.mesh_path,
            accessor.transform_path,
            accessor.mesh_path.split("|")[-1],
            accessor.transform_path.split("|")[-1],
        }

    @staticmethod
    def _node_matches(node: str, valid_nodes: set[str]) -> bool:
        """短い名前と完全パスの違いを吸収し、選択が対象メッシュに属するか確認する。

        Args:
            node: 対象コンポーネントの所属ノード名。
            valid_nodes: 同じ処理対象を表す照合用ノード名。

        Returns:
            bool: 選択が対象ノードに属する場合はTrue。
        """

        if node in valid_nodes or node.split("|")[-1] in valid_nodes:
            return True

        long_names = cmds.ls(node, long=True) or []
        for long_name in long_names:
            if long_name in valid_nodes:
                return True
        return False
