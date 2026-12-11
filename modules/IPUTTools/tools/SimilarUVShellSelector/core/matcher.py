"""UV shell の類似判定処理を提供する。"""

from __future__ import annotations

from .models import MatchSettings, ShellFeatures


class ShellMatcher:
    """参照 shell と候補 shell の類似判定を担当する。"""

    @classmethod
    def find_matches(cls, reference: ShellFeatures, all_features: dict[int, ShellFeatures], settings: MatchSettings) -> list[ShellFeatures]:
        """条件に合う UV shell を返す。

        Args:
            reference: 参照 shell の特徴量。
            all_features: shell id をキーにした全 shell 特徴量。
            settings: 類似判定の条件。

        Returns:
            list[ShellFeatures] : 参照 shell を除いた一致 shell 一覧。
        """
        matches: list[ShellFeatures] = []
        for feature in all_features.values():
            if cls.matches(reference, feature, settings):
                matches.append(feature)
        return matches

    @classmethod
    def matches(cls, reference: ShellFeatures, candidate: ShellFeatures, settings: MatchSettings) -> bool:
        """候補 shell が参照 shell と類似しているかを返す。

        Args:
            reference: 参照 shell の特徴量。
            candidate: 判定対象 shell の特徴量。
            settings: 類似判定の条件。

        Returns:
            bool : 有効な条件をすべて満たす場合は True。
        """
        if candidate.shell_id == reference.shell_id:
            return False
        if settings.use_face_count and not cls._within_int(candidate.face_count, reference.face_count, settings.face_count_tol):
            return False
        if settings.use_vertex_count and not cls._within_int(candidate.vertex_count, reference.vertex_count, settings.vertex_count_tol):
            return False
        if settings.use_edge_count and not cls._within_int(candidate.edge_count, reference.edge_count, settings.edge_count_tol):
            return False
        if settings.use_area and not cls._within_percent(candidate.area, reference.area, settings.area_tol_percent):
            return False
        return True

    @classmethod
    def _within_int(cls, value: int, reference: int, tolerance: int) -> bool:
        """整数値が許容差内かを返す。

        Args:
            value: 判定する値。
            reference: 参照値。
            tolerance: 許容する絶対差。

        Returns:
            bool : 許容差内なら True。
        """
        return abs(value - reference) <= tolerance

    @classmethod
    def _within_percent(cls, value: float, reference: float, percent: float) -> bool:
        """float 値が percentage 許容差内かを返す。

        Args:
            value: 判定する値。
            reference: 参照値。
            percent: 許容する割合。

        Returns:
            bool : 許容差内なら True。
        """
        if abs(reference) < 1.0e-12:
            return abs(value - reference) < 1.0e-12
        return abs(value - reference) <= abs(reference) * (percent / 100.0)
