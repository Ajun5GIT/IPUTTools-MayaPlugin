"""段の断面座標を計算する。面の構築やシーンへの反映は担当しない。"""
from __future__ import annotations

import maya.api.OpenMaya as om
from .geometry import safe_normal, project_orthogonal_to_axis, project_onto_plane, solve_two_vector_coeffs
from .settings import ArchiboltSettings


class ProfileSampler:
    """同じ角の断面を再利用しながら、各段の両端座標を返す。"""

    def __init__(self, settings: ArchiboltSettings) -> None:
        """一回の生成に使う断面設定と角ごとのキャッシュを用意する。"""
        self.settings: ArchiboltSettings = settings
        self._corner_profiles: dict[tuple, list[om.MPoint]] = {}

    def strip_lines(self, q_a0: om.MPoint, q_a1: om.MPoint, q_b0: om.MPoint, q_b1: om.MPoint, face_a_normal: om.MVector, face_b_normal: om.MVector, start_corner: om.MPoint | None = None, end_corner: om.MPoint | None = None) -> list[tuple[om.MPoint, om.MPoint]]:
        """face A 側と face B 側のオフセット点をつなぐ曲線状プロファイル線を作る。

        Args:
            q_a0: face A 側の開始点。
            q_a1: face A 側の終了点。
            q_b0: face B 側の開始点。
            q_b1: face B 側の終了点。
            face_a_normal: face A 側の参照法線。
            face_b_normal: face B 側の参照法線。

        Returns:
            list[tuple[om.MPoint, om.MPoint]]: ストリップ各レベルの両端点。
        """
        if start_corner is not None and end_corner is not None:
            return list(zip(self.corner_profile(q_a0, q_b0, start_corner),
                            self.corner_profile(q_a1, q_b1, end_corner)))
        strip_count = max(1, int(self.settings.strip_count))
        intensity = max(0.0, float(self.settings.profile_intensity))

        q_a0 = om.MVector(q_a0)
        q_a1 = om.MVector(q_a1)
        q_b0 = om.MVector(q_b0)
        q_b1 = om.MVector(q_b1)

        cross0 = q_b0 - q_a0
        w_a = w_b = None
        if start_corner is None or end_corner is None:
            edge_dir = safe_normal((q_a1 - q_a0) + (q_b1 - q_b0))
            w_a = safe_normal(project_orthogonal_to_axis(project_onto_plane(cross0, face_a_normal), edge_dir))
            w_b = safe_normal(project_orthogonal_to_axis(project_onto_plane(cross0, face_b_normal), edge_dir))
            if w_a * cross0 < 0.0:
                w_a = -w_a
            if w_b * cross0 < 0.0:
                w_b = -w_b

        if intensity < 1.0:
            straight0 = cross0 / float(strip_count * 2)
            straight1 = (q_b1 - q_a1) / float(strip_count * 2)
        else:
            straight0 = om.MVector()
            straight1 = om.MVector()


        wa0, wb0 = (w_a, w_b) if start_corner is None else (
            safe_normal(q_a0 - om.MVector(start_corner)), safe_normal(q_b0 - om.MVector(start_corner)))
        wa1, wb1 = (w_a, w_b) if end_corner is None else (
            safe_normal(q_a1 - om.MVector(end_corner)), safe_normal(q_b1 - om.MVector(end_corner)))
        a0, b0 = solve_two_vector_coeffs(cross0 / float(strip_count), wa0, wb0)
        a1, b1 = solve_two_vector_coeffs((q_b1 - q_a1) / float(strip_count), wa1, wb1)
        a0 *= intensity
        b0 *= intensity
        a1 *= intensity
        b1 *= intensity

        start_points = [om.MPoint(q_a0)]
        end_points = [om.MPoint(q_a1)]
        cur0 = om.MVector(q_a0)
        cur1 = om.MVector(q_a1)
        step_a0 = wa0 * a0 if intensity > 0.0 else om.MVector()
        step_a1 = wa1 * a1 if intensity > 0.0 else om.MVector()
        step_b0 = wb0 * b0 if intensity > 0.0 else om.MVector()
        step_b1 = wb1 * b1 if intensity > 0.0 else om.MVector()

        for _ in range(strip_count):
            cur0 = cur0 + step_a0 + straight0
            cur1 = cur1 + step_a1 + straight1
            start_points.append(om.MPoint(cur0))
            end_points.append(om.MPoint(cur1))

            cur0 = cur0 + step_b0 + straight0
            cur1 = cur1 + step_b1 + straight1
            start_points.append(om.MPoint(cur0))
            end_points.append(om.MPoint(cur1))

        start_points[-1] = om.MPoint(q_b0)
        end_points[-1] = om.MPoint(q_b1)
        return list(zip(start_points, end_points))

    def corner_profile(self, q_a: om.MPoint, q_b: om.MPoint, corner: om.MPoint) -> list[om.MPoint]:
        """同じ端点を共有する直線チェーンでは、段の座標を一度だけ計算する。"""
        key = (tuple(q_a), tuple(q_b), tuple(corner))
        cached = self._corner_profiles.get(key)
        if cached is not None:
            return cached
        count = max(1, int(self.settings.strip_count))
        intensity = max(0.0, float(self.settings.profile_intensity))
        q_a, q_b = om.MVector(q_a), om.MVector(q_b)
        cross = q_b - q_a
        straight = cross / float(count * 2) if intensity < 1.0 else om.MVector()
        wa = safe_normal(q_a - om.MVector(corner))
        wb = safe_normal(q_b - om.MVector(corner))
        a, b = solve_two_vector_coeffs(cross / float(count), wa, wb)
        a *= intensity
        b *= intensity
        step_a = wa * a if intensity > 0.0 else om.MVector()
        step_b = wb * b if intensity > 0.0 else om.MVector()
        points = [om.MPoint(q_a)]
        current = om.MVector(q_a)
        for _ in range(count):
            current = current + step_a + straight
            points.append(om.MPoint(current))
            current = current + step_b + straight
            points.append(om.MPoint(current))
        points[-1] = om.MPoint(q_b)
        self._corner_profiles[key] = points
        return points
