"""現在選択から参照 UV shell を解決する処理を提供する。"""

from __future__ import annotations

from .component_parser import ComponentParser
from .mesh_api import MeshApi
from .models import ShellFeatures
from .shell_feature_builder import ShellFeatureBuilder


class ReferenceShellResolver:
    """現在選択されている component から参照 shell を特定する。"""

    @classmethod
    def resolve(cls) -> tuple[str, int, ShellFeatures, dict[int, ShellFeatures]]:
        """現在選択から参照 shell と特徴量を取得する。

        Returns:
            tuple[str, int, ShellFeatures, dict[int, ShellFeatures]] : mesh full path、参照 shell id、参照特徴量、全 shell 特徴量。
        """
        uv_components = ComponentParser.selected_uv_components()
        if not uv_components:
            raise RuntimeError("No selection found. Select a UV, face, edge, or vertex to identify a UV shell.")
        first_uv = uv_components[0]
        mesh_name = ComponentParser.mesh_name(first_uv)
        if not mesh_name:
            raise RuntimeError("Could not extract a mesh name from the selected component.")
        selected_uv_id = ComponentParser.uv_id(first_uv)
        if selected_uv_id is None:
            raise RuntimeError("Could not extract a UV id from the selected component.")
        dag, mesh_fn = MeshApi.mesh_fn(mesh_name)
        mesh_full = dag.fullPathName()
        uv_set = MeshApi.current_uv_set(mesh_fn)
        shell_ids_per_uv, _ = MeshApi.uv_shell_ids(mesh_fn, uv_set)
        if selected_uv_id < 0 or selected_uv_id >= len(shell_ids_per_uv):
            raise RuntimeError("Selected UV id is out of range for this mesh.")
        reference_shell_id = int(shell_ids_per_uv[selected_uv_id])
        all_features = ShellFeatureBuilder.build_all(mesh_full)
        if reference_shell_id not in all_features:
            raise RuntimeError("Could not build features for the reference UV shell.")
        return mesh_full, reference_shell_id, all_features[reference_shell_id], all_features
