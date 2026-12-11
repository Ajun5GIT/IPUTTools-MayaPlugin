from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from maya import cmds


@dataclass(frozen=True)
class ViewCamera:
    """フォーカス対象の modelPanel と、その表示カメラ情報をまとめる値オブジェクト。"""

    panel: str
    transform: str
    shape: str
    aspect: float


class PivotFocusViewportResolver:
    """現在の選択とビューポート状態から、ピボットフォーカスに必要な Maya 情報を取得する。"""

    default_aspect: ClassVar[float] = 16.0 / 9.0

    @classmethod
    def selected_transforms(cls) -> list[str]:
        """現在の選択から transform を抽出し、コンポーネント選択時も親 transform を対象にする。

        Returns:
            list[str]: 重複を除いた transform の long name 一覧。
        """
        selected = cmds.ls(selection=True, long=True) or []
        result: list[str] = []
        seen: set[str] = set()
        for item in selected:
            transform = cls._transform_from_selection(item)
            if transform is None:
                continue
            if transform in seen:
                continue
            seen.add(transform)
            result.append(transform)
        return result

    @classmethod
    def active_view_camera(cls) -> ViewCamera | None:
        """現在作業している modelPanel と表示カメラを取得し、カメラ移動の入力として返す。

        Returns:
            ViewCamera | None: modelPanel とカメラ情報。見つからない場合は None。
        """
        panel = cls._active_model_panel()
        if panel is None:
            return None
        camera = cls._camera_transform_and_shape(panel)
        if camera is None:
            return None
        transform, shape = camera
        return ViewCamera(panel=panel, transform=transform, shape=shape, aspect=cls._panel_aspect(panel))

    @classmethod
    def rotate_pivot(cls, transform: str) -> list[float]:
        """transform のワールド rotate pivot を取得し、視点移動の対象点として使う。

        Args:
            transform: pivot を取得する transform。

        Returns:
            list[float]: ワールド座標の rotate pivot。
        """
        return cmds.xform(transform, query=True, worldSpace=True, rotatePivot=True)

    @classmethod
    def _transform_from_selection(cls, item: str) -> str | None:
        """選択要素から transform を解決し、shape や component 選択でも同じ処理へ渡せるようにする。

        Args:
            item: Maya の選択文字列。

        Returns:
            str | None: transform の long name。解決できない場合は None。
        """
        node = item.split(".", 1)[0]
        if not cmds.objExists(node):
            return None
        if cmds.objectType(node, isType="transform"):
            return node
        parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
        for parent in parents:
            if cmds.objectType(parent, isType="transform"):
                return parent
        return None

    @classmethod
    def _active_model_panel(cls) -> str | None:
        """フォーカス中または表示中の modelPanel を探し、操作対象ビューを決める。

        Returns:
            str | None: modelPanel 名。見つからない場合は None。
        """
        focused_panel = cmds.getPanel(withFocus=True)
        if focused_panel and cmds.getPanel(typeOf=focused_panel) == "modelPanel":
            return focused_panel
        visible_panels = cmds.getPanel(visiblePanels=True) or []
        for panel in visible_panels:
            if cmds.getPanel(typeOf=panel) == "modelPanel":
                return panel
        return None

    @classmethod
    def _camera_transform_and_shape(cls, panel: str) -> tuple[str, str] | None:
        """modelPanel のカメラ transform と camera shape を取得し、移動対象を明確にする。

        Args:
            panel: 対象の modelPanel 名。

        Returns:
            tuple[str, str] | None: camera transform と camera shape。見つからない場合は None。
        """
        camera = cmds.modelEditor(panel, query=True, camera=True)
        if cmds.objectType(camera) == "camera":
            parents = cmds.listRelatives(camera, parent=True, fullPath=True) or []
            if not parents:
                return None
            return parents[0], camera

        shapes = cmds.listRelatives(camera, shapes=True, type="camera", fullPath=True) or []
        if not shapes:
            return None
        return camera, shapes[0]

    @classmethod
    def _panel_aspect(cls, panel: str) -> float:
        """modelPanel の表示比率を取得し、パースカメラの縦方向 FOV 計算に使う。

        Args:
            panel: 対象の modelPanel 名。

        Returns:
            float: 横幅 ÷ 高さ。サイズが取れない場合は既定比率。
        """
        control = cmds.panel(panel, query=True, control=True)
        if not control:
            return cls.default_aspect
        width = cmds.control(control, query=True, width=True)
        height = cmds.control(control, query=True, height=True)
        if width > 0 and height > 0:
            return float(width) / float(height)
        return cls.default_aspect
