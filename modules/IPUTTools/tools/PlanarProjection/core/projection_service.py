"""任意方向の Planar Projection を選択 UV shell 単位で実行する処理を提供する。"""

from __future__ import annotations

from typing import ClassVar

import maya.api.OpenMaya as om
from maya import cmds


class PlanarProjectionService:
    """GUI を使わず、現在選択から対象 UV shell を解決して投影するサービス。"""

    warning_prefix: ClassVar[str] = "Planar Projection"

    @classmethod
    def execute(cls, axis: str = "X", direction: str = "-") -> list[str]:
        """選択 UV shell に指定方向から Planar Projection を適用する。

        Args:
            axis: 投影方向の軸。X、Y、Z のいずれか。
            direction: 投影方向の符号。+ または -。

        Returns:
            list[str]: 投影対象にした face コンポーネント範囲の一覧。
        """
        axis_name = cls._normalized_axis(axis)
        direction_sign = cls._normalized_direction(direction)
        original_selection = cmds.ls(selection=True, flatten=True, long=True) or []
        face_ranges = cls._selected_shell_face_ranges()
        if not face_ranges:
            cmds.warning(f"{cls.warning_prefix}: Select UV shells, components, or mesh objects before running.")
            return []

        cmds.polyProjection(face_ranges, ch=False, type="Planar", ibd=True, kir=True, md=axis_name.lower())
        if direction_sign == "-":
            cmds.polyEditUV(face_ranges, pu=0.5, su=-1)
        cls._restore_selection(original_selection)
        print(f"{cls.warning_prefix}: {axis_name}{direction_sign} direction, {len(face_ranges)} face range(s) processed.")
        return face_ranges

    @staticmethod
    def _normalized_axis(axis: str) -> str:
        """UI から渡された軸名を Maya の projection に使える値へ正規化する。

        Args:
            axis: 入力された軸名。

        Returns:
            str: X、Y、Z のいずれか。
        """
        value = axis.upper()
        if value in ("X", "Y", "Z"):
            return value
        raise ValueError(f"Unsupported projection axis: {axis}")

    @staticmethod
    def _normalized_direction(direction: str) -> str:
        """UI から渡された方向符号を + または - に正規化する。

        Args:
            direction: 入力された方向符号。

        Returns:
            str: + または -。
        """
        if direction in ("+", "-"):
            return direction
        raise ValueError(f"Unsupported projection direction: {direction}")

    @classmethod
    def _selected_shell_face_ranges(cls) -> list[str]:
        """現在選択を UV に変換し、選択 UV が属する shell 全体の face 範囲へ変換する。

        Returns:
            list[str]: shell 全体を表す face コンポーネント範囲の一覧。
        """
        uv_components = cls._selected_uv_components()
        if not uv_components:
            return []

        selected_uvs_by_mesh = cls._selected_uv_indices_by_mesh(uv_components)
        face_ranges: list[str] = []
        for mesh_name, selected_uv_indices in selected_uvs_by_mesh.items():
            ranges = cls._shell_face_ranges_for_mesh(mesh_name, selected_uv_indices)
            for item in ranges:
                face_ranges.append(item)
        return face_ranges

    @staticmethod
    def _selected_uv_components() -> list[str]:
        """現在選択を UV コンポーネントへ変換し、UV shell 判定に使える形へ展開する。

        Returns:
            list[str]: flatten 済み UV コンポーネント一覧。
        """
        selection = cmds.ls(selection=True, flatten=True, long=True) or []
        if not selection:
            return []
        converted = cmds.polyListComponentConversion(selection, tuv=True) or []
        expanded = cmds.filterExpand(converted, sm=35) or []
        return cmds.ls(expanded, flatten=True, long=True) or []

    @classmethod
    def _selected_uv_indices_by_mesh(cls, uv_components: list[str]) -> dict[str, set[int]]:
        """UV コンポーネントを mesh ごとの UV 番号集合へ分け、複数 mesh 選択を処理できる形にする。

        Args:
            uv_components: UV コンポーネント一覧。

        Returns:
            dict[str, set[int]]: mesh transform 名をキーにした UV 番号集合。
        """
        result: dict[str, set[int]] = {}
        for component in uv_components:
            node, uv_index = cls._parse_uv_component(component)
            if node is None or uv_index is None:
                continue
            transform = cls._mesh_transform(node)
            if transform is None:
                continue
            if transform not in result:
                result[transform] = set()
            result[transform].add(uv_index)
        return result

    @classmethod
    def _shell_face_ranges_for_mesh(cls, mesh_name: str, selected_uv_indices: set[int]) -> list[str]:
        """mesh 上の選択 UV から shell ID を求め、その shell に属する face 範囲を返す。

        Args:
            mesh_name: 対象 mesh transform 名。
            selected_uv_indices: 選択された UV 番号集合。

        Returns:
            list[str]: 対象 shell の face コンポーネント範囲一覧。
        """
        mesh_fn = cls._mesh_fn(mesh_name)
        uv_set = cls._current_uv_set(mesh_fn)
        shell_ids, _ = cls._uv_shell_ids(mesh_fn, uv_set)
        target_shell_ids = cls._target_shell_ids(selected_uv_indices, shell_ids)
        face_ids = cls._face_ids_for_shells(mesh_fn, uv_set, shell_ids, target_shell_ids)
        return cls._make_face_ranges(mesh_name, face_ids)

    @staticmethod
    def _mesh_fn(mesh_name: str) -> om.MFnMesh:
        """mesh transform または shape から MFnMesh を取得し、UV shell 情報を読めるようにする。

        Args:
            mesh_name: mesh transform または shape 名。

        Returns:
            om.MFnMesh: 対象 mesh の function set。
        """
        selection = om.MSelectionList()
        selection.add(mesh_name)
        dag = selection.getDagPath(0)
        if dag.node().hasFn(om.MFn.kTransform):
            dag.extendToShape()
        return om.MFnMesh(dag)

    @staticmethod
    def _current_uv_set(mesh_fn: om.MFnMesh) -> str:
        """現在の UV set 名を取得し、未取得時は Maya 標準の map1 を使う。

        Args:
            mesh_fn: 対象 mesh の function set。

        Returns:
            str: UV set 名。
        """
        uv_set = mesh_fn.currentUVSetName()
        if uv_set:
            return uv_set
        return "map1"

    @classmethod
    def _uv_shell_ids(cls, mesh_fn: om.MFnMesh, uv_set: str) -> tuple[list[int], int]:
        """Maya API の戻り値差を吸収し、UV 番号から shell ID への対応を取得する。

        Args:
            mesh_fn: 対象 mesh の function set。
            uv_set: 対象 UV set 名。

        Returns:
            tuple[list[int], int]: UV 番号順の shell ID と shell 数。
        """
        result = mesh_fn.getUvShellsIds(uv_set)
        shell_ids: list[int] | None = None
        shell_count: int | None = None
        if isinstance(result, tuple):
            for item in result:
                if isinstance(item, int):
                    shell_count = int(item)
                    continue
                converted = cls._to_int_list(item)
                if converted is not None:
                    shell_ids = converted
        else:
            shell_ids = cls._to_int_list(result)
        if shell_ids is None:
            raise RuntimeError(f"Could not read UV shell IDs: {result}")
        if shell_count is None:
            shell_count = max(shell_ids) + 1 if shell_ids else 0
        return shell_ids, shell_count

    @staticmethod
    def _target_shell_ids(selected_uv_indices: set[int], shell_ids: list[int]) -> set[int]:
        """選択 UV 番号から投影対象の shell ID 集合を作る。

        Args:
            selected_uv_indices: 選択された UV 番号集合。
            shell_ids: UV 番号順の shell ID。

        Returns:
            set[int]: 投影対象 shell ID 集合。
        """
        target_shell_ids: set[int] = set()
        for uv_index in selected_uv_indices:
            if 0 <= uv_index < len(shell_ids):
                target_shell_ids.add(int(shell_ids[uv_index]))
        return target_shell_ids

    @classmethod
    def _face_ids_for_shells(cls, mesh_fn: om.MFnMesh, uv_set: str, shell_ids: list[int], target_shell_ids: set[int]) -> list[int]:
        """対象 shell に触れている face ID を集め、projection の対象面を決める。

        Args:
            mesh_fn: 対象 mesh の function set。
            uv_set: 対象 UV set 名。
            shell_ids: UV 番号順の shell ID。
            target_shell_ids: 投影対象 shell ID 集合。

        Returns:
            list[int]: 対象 face ID の一覧。
        """
        assigned_uv_ids = cls._assigned_uv_ids_by_face(mesh_fn, uv_set)
        if assigned_uv_ids:
            return cls._face_ids_for_shells_from_assigned_uvs(assigned_uv_ids, shell_ids, target_shell_ids)

        face_ids: list[int] = []
        face_count = int(mesh_fn.numPolygons)
        for face_id in range(face_count):
            if cls._face_touches_shell(mesh_fn, uv_set, shell_ids, target_shell_ids, face_id):
                face_ids.append(face_id)
        return face_ids

    @staticmethod
    def _assigned_uv_ids_by_face(mesh_fn: om.MFnMesh, uv_set: str) -> list[list[int]]:
        """mesh 全体の face と UV ID の対応を一括取得し、大きな mesh でも shell 判定を軽くする。

        Args:
            mesh_fn: 対象 mesh の function set。
            uv_set: 対象 UV set 名。

        Returns:
            list[list[int]]: face ID 順に並んだ UV ID 一覧。
        """
        try:
            uv_counts, uv_ids = mesh_fn.getAssignedUVs(uv_set)
        except RuntimeError:
            return []

        result: list[list[int]] = []
        offset = 0
        for uv_count in uv_counts:
            face_uv_ids: list[int] = []
            count = int(uv_count)
            for index in range(offset, offset + count):
                face_uv_ids.append(int(uv_ids[index]))
            result.append(face_uv_ids)
            offset += count
        return result

    @staticmethod
    def _face_ids_for_shells_from_assigned_uvs(assigned_uv_ids: list[list[int]], shell_ids: list[int], target_shell_ids: set[int]) -> list[int]:
        """一括取得済みの UV 対応から、対象 shell に属する face だけを抽出する。

        Args:
            assigned_uv_ids: face ID 順の UV ID 一覧。
            shell_ids: UV 番号順の shell ID。
            target_shell_ids: 投影対象 shell ID 集合。

        Returns:
            list[int]: 対象 shell を含む face ID 一覧。
        """
        face_ids: list[int] = []
        for face_id, uv_ids in enumerate(assigned_uv_ids):
            for uv_id in uv_ids:
                if 0 <= uv_id < len(shell_ids) and int(shell_ids[uv_id]) in target_shell_ids:
                    face_ids.append(face_id)
                    break
        return face_ids

    @classmethod
    def _face_touches_shell(cls, mesh_fn: om.MFnMesh, uv_set: str, shell_ids: list[int], target_shell_ids: set[int], face_id: int) -> bool:
        """face の UV が対象 shell に属するか判定し、shell 単位の face 抽出に使う。

        Args:
            mesh_fn: 対象 mesh の function set。
            uv_set: 対象 UV set 名。
            shell_ids: UV 番号順の shell ID。
            target_shell_ids: 投影対象 shell ID 集合。
            face_id: 判定対象 face ID。

        Returns:
            bool: 対象 shell に触れている場合は True。
        """
        uv_ids = cls._face_uv_ids(mesh_fn, uv_set, face_id)
        for uv_id in uv_ids:
            if 0 <= uv_id < len(shell_ids) and int(shell_ids[uv_id]) in target_shell_ids:
                return True
        return False

    @staticmethod
    def _face_uv_ids(mesh_fn: om.MFnMesh, uv_set: str, face_id: int) -> list[int]:
        """face を構成する UV ID を Maya API のバージョン差を吸収して取得する。

        Args:
            mesh_fn: 対象 mesh の function set。
            uv_set: 対象 UV set 名。
            face_id: 対象 face ID。

        Returns:
            list[int]: face 頂点順の UV ID 一覧。
        """
        if hasattr(mesh_fn, "getPolygonUVids"):
            values = mesh_fn.getPolygonUVids(face_id, uv_set)
            result: list[int] = []
            for value in values:
                result.append(int(value))
            return result

        vertices = mesh_fn.getPolygonVertices(face_id)
        result: list[int] = []
        for local_vertex_index in range(len(vertices)):
            result.append(int(mesh_fn.getPolygonUVid(face_id, local_vertex_index, uv_set)))
        return result

    @staticmethod
    def _make_face_ranges(mesh_name: str, face_ids: list[int]) -> list[str]:
        """face ID を連続範囲へまとめ、Maya コマンドへ渡しやすいコンポーネント文字列にする。

        Args:
            mesh_name: 対象 mesh transform 名。
            face_ids: 対象 face ID 一覧。

        Returns:
            list[str]: face コンポーネント範囲一覧。
        """
        if not face_ids:
            return []
        sorted_ids = sorted(set(face_ids))
        ranges: list[str] = []
        start = sorted_ids[0]
        previous = sorted_ids[0]
        for face_id in sorted_ids[1:]:
            if face_id == previous + 1:
                previous = face_id
                continue
            ranges.append(PlanarProjectionService._format_face_range(mesh_name, start, previous))
            start = face_id
            previous = face_id
        ranges.append(PlanarProjectionService._format_face_range(mesh_name, start, previous))
        return ranges

    @staticmethod
    def _format_face_range(mesh_name: str, start: int, end: int) -> str:
        """単一または連続 face ID を Maya の face コンポーネント表記へ変換する。

        Args:
            mesh_name: 対象 mesh transform 名。
            start: 開始 face ID。
            end: 終了 face ID。

        Returns:
            str: face コンポーネント文字列。
        """
        if start == end:
            return f"{mesh_name}.f[{start}]"
        return f"{mesh_name}.f[{start}:{end}]"

    @classmethod
    def _mesh_transform(cls, node: str) -> str | None:
        """選択コンポーネントのノードから mesh transform 名を取得する。

        Args:
            node: transform、shape、またはコンポーネントのノード部分。

        Returns:
            str | None: mesh transform 名。取得できない場合は None。
        """
        object_name = node.split(".", 1)[0]
        if cmds.nodeType(object_name) == "mesh":
            parents = cmds.listRelatives(object_name, parent=True, fullPath=True) or []
            if parents:
                return parents[0]
            return object_name

        shapes = cmds.listRelatives(object_name, shapes=True, noIntermediate=True, fullPath=True) or []
        for shape in shapes:
            if cmds.nodeType(shape) == "mesh":
                return object_name
        return None

    @staticmethod
    def _parse_uv_component(component: str) -> tuple[str | None, int | None]:
        """UV コンポーネント文字列からノード名と UV 番号を取り出す。

        Args:
            component: `.map[]` を含む Maya コンポーネント文字列。

        Returns:
            tuple[str | None, int | None]: ノード名と UV 番号。解析できない場合は None。
        """
        head, separator, tail = component.rpartition(".map[")
        if not separator or not tail.endswith("]"):
            return None, None
        try:
            return head, int(tail[:-1])
        except ValueError:
            return None, None

    @staticmethod
    def _to_int_list(value: object) -> list[int] | None:
        """Maya API の配列風戻り値を int list へ変換する。

        Args:
            value: 変換対象の値。

        Returns:
            list[int] | None: 変換できた整数リスト。変換できない場合は None。
        """
        if value is None or isinstance(value, int):
            return None
        result: list[int] = []
        for item in value:
            result.append(int(item))
        return result

    @staticmethod
    def _restore_selection(original_selection: list[str]) -> None:
        """実行前の選択を戻し、GUI なしツールでも作業中の選択状態を保つ。

        Args:
            original_selection: 実行前の選択コンポーネント一覧。
        """
        if original_selection:
            cmds.select(original_selection, replace=True)
