"""Maya API 2.0 を使った mesh 情報取得処理を提供する。"""

from __future__ import annotations

import maya.api.OpenMaya as om


class MeshApi:
    """MFnMesh 取得や UV shell id 取得を担当する。"""

    @classmethod
    def dag_path(cls, mesh_name: str) -> om.MDagPath:
        """mesh transform または shape から mesh shape の DAG path を取得する。

        Args:
            mesh_name: mesh shape または transform 名。

        Returns:
            om.MDagPath : mesh shape を指す DAG path。
        """
        selection = om.MSelectionList()
        selection.add(mesh_name)
        dag = selection.getDagPath(0)
        if dag.node().hasFn(om.MFn.kTransform):
            dag.extendToShape()
        return dag

    @classmethod
    def mesh_fn(cls, mesh_name: str) -> tuple[om.MDagPath, om.MFnMesh]:
        """mesh の DAG path と MFnMesh を取得する。

        Args:
            mesh_name: mesh shape または transform 名。

        Returns:
            tuple[om.MDagPath, om.MFnMesh] : DAG path と MFnMesh。
        """
        dag = cls.dag_path(mesh_name)
        return dag, om.MFnMesh(dag)

    @classmethod
    def current_uv_set(cls, mesh_fn: om.MFnMesh) -> str:
        """現在の UV set 名を取得する。

        Args:
            mesh_fn: 対象 mesh の MFnMesh。

        Returns:
            str : 取得できた UV set 名。取得できない場合は map1。
        """
        current_uv_set = mesh_fn.currentUVSetName()
        if current_uv_set:
            return current_uv_set
        return "map1"

    @classmethod
    def uv_shell_ids(cls, mesh_fn: om.MFnMesh, uv_set: str) -> tuple[list[int], int]:
        """UV ごとの shell id と shell 数を取得する。

        Args:
            mesh_fn: 対象 mesh の MFnMesh。
            uv_set: 取得対象の UV set 名。

        Returns:
            tuple[list[int], int] : UV id から shell id への対応表と shell 数。
        """
        result = mesh_fn.getUvShellsIds(uv_set)
        shell_ids: list[int] | None = None
        shell_count: int | None = None
        if isinstance(result, tuple):
            for item in result:
                if isinstance(item, int):
                    shell_count = int(item)
                else:
                    maybe_ids = cls._to_int_list(item)
                    if maybe_ids is not None:
                        shell_ids = maybe_ids
        else:
            shell_ids = cls._to_int_list(result)
        if shell_ids is None:
            raise RuntimeError(f"Could not interpret getUvShellsIds() return value: {result}")
        if shell_count is None:
            shell_count = max(shell_ids) + 1 if shell_ids else 0
        return shell_ids, shell_count

    @classmethod
    def _to_int_list(cls, value: object) -> list[int] | None:
        """iterable を int の list へ変換する。

        Args:
            value: 変換対象。単独の int は拒否する。

        Returns:
            list[int] | None : 変換できた int list。変換できない場合は None。
        """
        if value is None or isinstance(value, int):
            return None
        result: list[int] = []
        for item in value:
            result.append(int(item))
        return result
