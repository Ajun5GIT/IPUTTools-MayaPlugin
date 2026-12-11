"""UV Texel Density Scaleで共有するデータ構造を定義する。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ToolSettings:
    """UIとスケーリング処理で共有する固定設定。"""

    window_object_name: str = "AJ_UVTexelDensityScaleTool"
    default_map_size: int = 2048
    default_target_density: float = 32.0
    combine_scale_and_translate: bool = True
    suspend_refresh_during_apply: bool = True
    verbose_per_shell_log: bool = False
    epsilon: float = 1.0e-12


@dataclass
class ShellInfo:
    """適用対象になるUVシェルの計算済み情報。"""

    mesh_name: str
    shell_id: int
    components: list[str]
    uv_count: int
    shell_density: float
    center_u: float
    center_v: float
    world_area: float
    uv_area: float
    scale_factor: float = 1.0
    rel_u: float = 0.0
    rel_v: float = 0.0


@dataclass
class ShellBuildData:
    """UVシェル情報を構築する途中で蓄積する値。"""

    uv_indices: list[int] = field(default_factory=list)
    min_u: float = float("inf")
    max_u: float = float("-inf")
    min_v: float = float("inf")
    max_v: float = float("-inf")
    world_area: float = 0.0
    uv_area: float = 0.0
    components: list[str] = field(default_factory=list)

    def add_uv(self, uv_index: int, u: float, v: float) -> None:
        """UV番号と座標をシェル構築データへ追加する。

        Args:
            uv_index: 追加するUV番号。
            u: UVのU座標。
            v: UVのV座標。
        """
        self.uv_indices.append(uv_index)
        self.min_u = min(self.min_u, u)
        self.max_u = max(self.max_u, u)
        self.min_v = min(self.min_v, v)
        self.max_v = max(self.max_v, v)

    @property
    def center(self) -> tuple[float, float]:
        """シェルのUV境界から中心座標を返す。

        Returns:
            tuple[float, float] : U方向とV方向の中心座標。
        """
        return (self.min_u + self.max_u) * 0.5, (self.min_v + self.max_v) * 0.5


@dataclass
class ShellContext:
    """選択されたUVシェル全体に対する実行コンテキスト。"""

    shell_infos: list[ShellInfo]
    global_center: tuple[float, float]
    before_density_combined: float | None
    selected_shell_count: int
    invalid_shell_count: int
    selection_components: list[str]
    combined_world_area: float
    combined_uv_area: float
