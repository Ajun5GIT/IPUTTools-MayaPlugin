"""波形のshapeを保ち、形状と入力値を一つのUndoで復元する。"""

from __future__ import annotations

import json
from typing import ClassVar

import maya.api.OpenMaya as om
import maya.api.OpenMayaRender as omr

from .mesh_builder import WaveResult


class WaveMeshEdit:
    """開始前と最後に完成したメッシュだけを保持する波形編集。"""

    INPUT_ATTRIBUTE: ClassVar[str] = "iputWaveInputs"

    def __init__(self, target: om.MObjectHandle | None, result: WaveResult) -> None:
        """既存shapeの入力と頂点調整を保存し、新規作成ならUndo可能なノードを準備する。

        Args:
            target: 編集先のshape。未作成の場合はNone。
            result: 最初に反映する完成形状と入力値。
        """
        self.after: WaveResult = result
        self.applied: bool = False
        self._created: bool = target is None
        self._has_geometry: bool = target is not None
        self._nodes: om.MDagModifier = om.MDagModifier()
        self._modifier: om.MDGModifier = om.MDGModifier()
        self._prepared: bool = False
        self._before: om.MObject | None = None
        self._before_inputs: str = ""
        if target is None:
            transform = self._nodes.createNode("transform")
            self._node: om.MObject = self._nodes.createNode("mesh", transform)
            self._nodes.renameNode(transform, f"{result.kind}_WavePolygon")
            self._nodes.renameNode(self._node, f"{result.kind}_WavePolygonShape")
        else:
            if not target.isValid() or not target.isAlive():
                raise RuntimeError("波形メッシュが削除されています。")
            self._node = target.object()

    @property
    def target(self) -> om.MObjectHandle:
        """名前の変更に影響されない編集先の参照を返す。

        Returns:
            om.MObjectHandle: 波形のshapeへの参照。
        """
        return om.MObjectHandle(self._node)

    def _prepare(self) -> None:
        """初回だけ開始形状と属性を保存し、途中更新のスナップショット増加を防ぐ。"""
        dependency = om.MFnDependencyNode(self._node)
        input_plug = dependency.findPlug("inMesh", False)
        if input_plug.isDestination:
            raise RuntimeError("波形メッシュに外部ヒストリがあります。数値編集の前にヒストリを整理してください。")
        if not self._created:
            self._before = om.MFnMeshData().create()
            copied = om.MFnMesh().copy(self._node, self._before)
            self._prepare_tweaks(dependency, om.MFnMesh(copied))
        if dependency.hasAttribute(self.INPUT_ATTRIBUTE):
            self._before_inputs = dependency.findPlug(self.INPUT_ATTRIBUTE, False).asString()
        else:
            attribute = om.MFnTypedAttribute().create(self.INPUT_ATTRIBUTE, self.INPUT_ATTRIBUTE, om.MFnData.kString)
            self._modifier.addAttribute(self._node, attribute)
        self._prepared = True

    def _prepare_tweaks(self, dependency: om.MFnDependencyNode, before: om.MFnMesh) -> None:
        """開始形状の頂点調整を二重加算せず、Undoで元どおり戻せるよう保存する。

        Args:
            dependency: 編集先shapeの属性への窓口。
            before: 保存した開始形状のコピー。
        """
        points = before.getPoints()
        tweaks = dependency.findPlug("pnts", False)
        for index in tweaks.getExistingArrayAttributeIndices():
            element = tweaks.elementByLogicalIndex(index)
            point = om.MPoint(points[index])
            for axis in range(3):
                child = element.child(axis)
                if child.isLocked or child.isConnected:
                    raise RuntimeError("波形の頂点調整がロックまたは接続されています。")
                point[axis] -= child.asDouble()
            points[index] = point
            self._modifier.removeMultiInstance(element, True)
        before.setPoints(points)

    def _write(self, data: om.MObject, inputs: str) -> None:
        """完成形状をキャッシュへ反映し、表示と保存入力を同時に更新する。

        Args:
            data: 開始形状または最終形状のメッシュデータ。
            inputs: その形状に対応する入力値のJSON文字列。
        """
        dependency = om.MFnDependencyNode(self._node)
        working = om.MFnMeshData().create()
        om.MFnMesh().copy(data, working)
        if self._has_geometry:
            current = dependency.findPlug("outMesh", False).asMObject()
            om.MFnMeshData(working).copyObjectGroups(current)
        dependency.findPlug("cachedInMesh", False).setMObject(working)
        self._has_geometry = True
        dependency.findPlug("outMesh", False).asMObject()
        dependency.findPlug(self.INPUT_ATTRIBUTE, False).setString(inputs)
        om.MFnMesh(self._node).updateSurface()
        omr.MRenderer.setGeometryDrawDirty(self._node, True)

    def _after_inputs(self) -> str:
        """Undo後にUIを復元できる最終入力をシーンに保存する。

        Returns:
            str: 波形種別と入力値を含むJSON文字列。
        """
        return json.dumps({"kind": self.after.kind, "params": self.after.params}, ensure_ascii=True)

    def redo(self) -> None:
        """同じノードへ最終結果を戻し、失敗時は実行前まで巻き戻す。"""
        modified = False
        if self._created:
            self._nodes.doIt()
        try:
            if not self._prepared:
                self._prepare()
            self._modifier.doIt()
            modified = True
            self._write(self.after.data, self._after_inputs())
            if self._created:
                selection = om.MSelectionList()
                selection.add("initialShadingGroup")
                om.MFnSet(selection.getDependNode(0)).addMember(self._node)
        except Exception:
            if modified:
                if self._before is not None:
                    self._write(self._before, self._before_inputs)
                self._modifier.undoIt()
            if self._created:
                self._nodes.undoIt()
            raise
        self.applied = True

    def undo(self) -> None:
        """ドラッグ開始前の形状と入力値へ戻し、新規作成ならノードを除去する。"""
        self.applied = False
        if self._before is not None:
            self._write(self._before, self._before_inputs)
        self._modifier.undoIt()
        if self._created:
            self._nodes.undoIt()

    def update(self, payload: object) -> None:
        """成功した最新形状へ置換し、失敗時は直前の有効な結果を維持する。

        Args:
            payload: 最新要求で完成したWaveResult。
        """
        if not self.applied or not isinstance(payload, WaveResult):
            raise RuntimeError("波形の連続編集が中断されています。")
        previous = self.after
        try:
            self.after = payload
            self._write(payload.data, self._after_inputs())
        except Exception:
            self.after = previous
            self._write(previous.data, self._after_inputs())
            raise
