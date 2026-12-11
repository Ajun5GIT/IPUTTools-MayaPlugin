"""UVShellLayout の処理を提供する。"""

from __future__ import annotations

from typing import Iterable, Sequence

import maya.api.OpenMaya as om
import maya.cmds as cmds

from .models import AxisName, DirectionSign, GeometryUtil, ShellRecord


class MeshAccessor:
    """一つのメッシュのUV所属・座標・ワールド情報を一括集計する。
    """

    mesh_path: str
    transform_path: str
    dag_path: om.MDagPath
    mesh_fn: om.MFnMesh
    uv_set: str
    shell_ids: list[int]
    uv_positions: list[tuple[float, float]]

    def __init__(self, mesh_name: str, requested_uv_set: str = "map1") -> None:
        """対象メッシュとUVセットを確定し、UV座標とシェル所属を一括取得する。

        Args:
            mesh_name: 処理対象のメッシュまたはそのコンポーネント。
            requested_uv_set: 優先するUVセット名。
        """

        self.mesh_path = self._to_mesh_shape_path(mesh_name)
        self.transform_path = self._to_transform_path(self.mesh_path)
        self.dag_path = self._dag_path(self.mesh_path)
        self.mesh_fn = om.MFnMesh(self.dag_path)
        self.uv_set = self._resolve_uv_set(requested_uv_set)
        self.shell_ids = self._get_uv_shell_ids()
        self.uv_positions = self._get_uv_positions()

    @staticmethod
    def _to_mesh_shape_path(node_name: str) -> str:
        """Transformやコンポーネント名を、処理に使うメッシュshapeの完全パスへ解決する。

        Args:
            node_name: メッシュ、Transform、またはコンポーネントの名前。

        Returns:
            str: 対象メッシュshapeの完全パス。
        """

        node = node_name.split(".", 1)[0]
        long_names = cmds.ls(node, long=True) or []
        node = long_names[0] if long_names else node

        if cmds.objExists(node) and cmds.objectType(node, isType="mesh"):
            return node

        shapes = cmds.listRelatives(
            node,
            shapes=True,
            type="mesh",
            fullPath=True,
            noIntermediate=True,
        ) or []
        if shapes:
            return shapes[0]

        all_shapes = cmds.listRelatives(node, shapes=True, type="mesh", fullPath=True) or []
        if all_shapes:
            return all_shapes[0]

        raise RuntimeError(f"No mesh shape found from: {node_name}")

    @staticmethod
    def _to_transform_path(mesh_path: str) -> str:
        """メッシュshapeの親を取得し、Transform名で表された選択とも照合可能にする。

        Args:
            mesh_path: 対象メッシュshapeのパス。

        Returns:
            str: 親Transformの完全パス。親がない場合は入力パス。
        """

        parents = cmds.listRelatives(mesh_path, parent=True, fullPath=True) or []
        return parents[0] if parents else mesh_path

    @staticmethod
    def _dag_path(mesh_path: str) -> om.MDagPath:
        """名前で特定したメッシュを、Maya APIで操作できるDAG参照へ変換する。

        Args:
            mesh_path: 対象メッシュshapeのパス。

        Returns:
            om.MDagPath: 対象メッシュのDAG参照。
        """

        selection = om.MSelectionList()
        selection.add(mesh_path)
        dag_path = selection.getDagPath(0)
        if dag_path.node().hasFn(om.MFn.kTransform):
            dag_path.extendToShape()
        return dag_path

    def _resolve_uv_set(self, requested_uv_set: str) -> str:
        """指定UVセットの有無を確認し、計算と編集に同じUVセット名を使わせる。

        Args:
            requested_uv_set: 優先するUVセット名。

        Returns:
            str: 処理に使用するUVセット名。
        """

        uv_sets = list(self.mesh_fn.getUVSetNames())

        if requested_uv_set and requested_uv_set in uv_sets:
            return requested_uv_set

        current = self.mesh_fn.currentUVSetName()
        if current:
            return current

        return uv_sets[0] if uv_sets else requested_uv_set

    def _get_uv_shell_ids(self) -> list[int]:
        """各UVのシェル所属を一括取得し、シェル単位の処理対象を判定できるようにする。

        Returns:
            list[int]: UV番号順に並んだシェルID。
        """

        try:
            result = self.mesh_fn.getUvShellsIds(self.uv_set)
        except TypeError:
            result = self.mesh_fn.getUvShellsIds()

        if not isinstance(result, (list, tuple)) or len(result) != 2:
            raise RuntimeError(f"Unexpected getUvShellsIds result: {result}")

        first, second = result
        if isinstance(first, int):
            shell_ids: list[int] = []
            for value in second:
                shell_ids.append(int(value))
            return shell_ids

        shell_ids: list[int] = []
        for value in first:
            shell_ids.append(int(value))
        return shell_ids

    def _get_uv_positions(self) -> list[tuple[float, float]]:
        """対象UVセットの座標を取得し、繰り返しのMaya呼び出しを避ける。

        Returns:
            list[tuple[float, float]]: UV番号順に並んだU・V座標。
        """

        try:
            u_array, v_array = self.mesh_fn.getUVs(self.uv_set)
        except TypeError:
            u_array, v_array = self.mesh_fn.getUVs()

        positions: list[tuple[float, float]] = []
        for index in range(len(u_array)):
            positions.append((float(u_array[index]), float(v_array[index])))
        return positions

    def reload_uv_positions(self) -> None:
        """UVの回転・移動後に座標キャッシュを更新し、後続計算へ最新位置を渡す。
        """

        self.uv_positions = self._get_uv_positions()

    def shell_ids_from_uv_indices(self, uv_indices: Iterable[int]) -> set[int]:
        """選択UVから所属シェルを重複なく求め、シェル全体を処理対象にする。

        Args:
            uv_indices: 処理対象のUV番号。

        Returns:
            set[int]: 選択UVが属するシェルID。
        """

        shell_ids: set[int] = set()
        for index in uv_indices:
            if 0 <= index < len(self.shell_ids):
                shell_ids.add(self.shell_ids[index])
        return shell_ids

    def collect_shell_records(self, target_shell_ids: set[int], include_world: bool = False, u_align_axis: AxisName | None = None, u_align_sign: DirectionSign = "+", v_align_axis: AxisName | None = None, v_align_sign: DirectionSign = "+") -> list[ShellRecord]:
        """シェルごとのUV範囲と面を集計し、指定された場合だけ位置・方向情報も計算する。

        Args:
            target_shell_ids: 処理対象にするシェルID。
            include_world: ワールド位置を集計する場合はTrue。
            u_align_axis: UVのU方向へ揃えるワールド軸。未指定なら集計しない。
            u_align_sign: U方向へ揃える軸の正負方向。
            v_align_axis: UVのV方向へ揃えるワールド軸。未指定なら集計しない。
            v_align_sign: V方向へ揃える軸の正負方向。

        Returns:
            list[ShellRecord]: 対象シェルのUV範囲・所属面・方向の集計情報。
        """

        records: dict[int, ShellRecord] = {}
        for shell_id in target_shell_ids:
            records[shell_id] = ShellRecord(shell_id=shell_id)

        for uv_index, shell_id in enumerate(self.shell_ids):
            record = records.get(shell_id)
            if record is not None:
                record.uv_indices.add(uv_index)

        need_face_pass = include_world or u_align_axis is not None or v_align_axis is not None
        if need_face_pass:
            self._populate_face_data(records, include_world, u_align_axis, u_align_sign, v_align_axis, v_align_sign)

        valid_records: list[ShellRecord] = []
        for record in records.values():
            if record.refresh_uv_stats(self.uv_positions):
                valid_records.append(record)
        return valid_records

    def _populate_face_data(self, records: dict[int, ShellRecord], include_world: bool, u_align_axis: AxisName | None, u_align_sign: DirectionSign, v_align_axis: AxisName | None, v_align_sign: DirectionSign) -> None:
        """各面を所属シェルへ結び付け、配置と向き調整に必要な情報を蓄積する。

        Args:
            records: 処理対象のシェルの集計情報。
            include_world: ワールド位置を集計する場合はTrue。
            u_align_axis: UVのU方向へ揃えるワールド軸。未指定なら集計しない。
            u_align_sign: U方向へ揃える軸の正負方向。
            v_align_axis: UVのV方向へ揃えるワールド軸。未指定なら集計しない。
            v_align_sign: V方向へ揃える軸の正負方向。
        """

        face_iter = om.MItMeshPolygon(self.dag_path)
        while not face_iter.isDone():
            if not self._polygon_has_uvs(face_iter):
                face_iter.next()
                continue

            uv_indices = self._polygon_uv_indices(face_iter)
            if not uv_indices:
                face_iter.next()
                continue

            shell_ids: set[int] = set()
            for index in uv_indices:
                if 0 <= index < len(self.shell_ids) and self.shell_ids[index] in records:
                    shell_ids.add(self.shell_ids[index])
            if not shell_ids:
                face_iter.next()
                continue

            face_id = int(face_iter.index())
            for shell_id in shell_ids:
                records[shell_id].face_indices.add(face_id)

            if include_world or u_align_axis is not None or v_align_axis is not None:
                self._accumulate_polygon_triangles(
                    face_iter=face_iter,
                    uv_indices=uv_indices,
                    shell_ids=shell_ids,
                    records=records,
                    include_world=include_world,
                    u_align_axis=u_align_axis,
                    u_align_sign=u_align_sign,
                    v_align_axis=v_align_axis,
                    v_align_sign=v_align_sign,
                )

            face_iter.next()

    def _polygon_has_uvs(self, face_iter: om.MItMeshPolygon) -> bool:
        """UV未割り当ての面を集計から除外し、不正なUV番号へのアクセスを防ぐ。

        Args:
            face_iter: 対象面を参照中のMaya面イテレータ。

        Returns:
            bool: 対象面に処理可能なUVがある場合はTrue。
        """

        try:
            return bool(face_iter.hasUVs(self.uv_set))
        except TypeError:
            return bool(face_iter.hasUVs())

    def _polygon_uv_indices(self, face_iter: om.MItMeshPolygon) -> list[int]:
        """面の各コーナーに対応するUV番号を取得し、シェルの所属を照合する。

        Args:
            face_iter: 対象面を参照中のMaya面イテレータ。

        Returns:
            list[int]: 対象面のコーナー順に並んだUV番号。
        """

        uv_indices: list[int] = []
        for local_index in range(face_iter.polygonVertexCount()):
            try:
                uv_index = face_iter.getUVIndex(local_index, self.uv_set)
            except TypeError:
                uv_index = face_iter.getUVIndex(local_index)
            except RuntimeError:
                continue

            uv_indices.append(int(uv_index))

        return uv_indices

    def _accumulate_polygon_triangles(self, face_iter: om.MItMeshPolygon, uv_indices: Sequence[int], shell_ids: set[int], records: dict[int, ShellRecord], include_world: bool, u_align_axis: AxisName | None, u_align_sign: DirectionSign, v_align_axis: AxisName | None, v_align_sign: DirectionSign) -> None:
        """面を三角形単位で集計し、重心とUV上のワールド方向を安定して求める。

        Args:
            face_iter: 対象面を参照中のMaya面イテレータ。
            uv_indices: 処理対象のUV番号。
            shell_ids: 対象面に接するシェルID。
            records: 処理対象のシェルの集計情報。
            include_world: ワールド位置を集計する場合はTrue。
            u_align_axis: UVのU方向へ揃えるワールド軸。未指定なら集計しない。
            u_align_sign: U方向へ揃える軸の正負方向。
            v_align_axis: UVのV方向へ揃えるワールド軸。未指定なら集計しない。
            v_align_sign: V方向へ揃える軸の正負方向。
        """

        vertex_count = face_iter.polygonVertexCount()
        if vertex_count < 3 or len(uv_indices) < vertex_count:
            return

        points: list[om.MPoint] = []
        for local_index in range(vertex_count):
            try:
                points.append(face_iter.point(local_index, om.MSpace.kWorld))
            except RuntimeError:
                return

        uv_coords: list[tuple[float, float]] = []
        for index in uv_indices:
            uv_coords.append(self.uv_positions[index])

        if u_align_axis is not None or v_align_axis is not None:
            for local_index, uv_index in enumerate(uv_indices):
                if uv_index < 0 or uv_index >= len(self.shell_ids):
                    continue

                shell_id = self.shell_ids[uv_index]
                record = records.get(shell_id)
                if record is None:
                    continue

                if u_align_axis is not None:
                    record.add_height_sample(uv_index, points[local_index], uv_coords[local_index], u_align_axis, u_align_sign, "U")
                if v_align_axis is not None:
                    record.add_height_sample(uv_index, points[local_index], uv_coords[local_index], v_align_axis, v_align_sign, "V")

        for local_index in range(1, vertex_count - 1):
            p0 = points[0]
            p1 = points[local_index]
            p2 = points[local_index + 1]
            uv0 = uv_coords[0]
            uv1 = uv_coords[local_index]
            uv2 = uv_coords[local_index + 1]

            for shell_id in shell_ids:
                record = records[shell_id]
                if include_world:
                    record.add_world_triangle(p0, p1, p2)
