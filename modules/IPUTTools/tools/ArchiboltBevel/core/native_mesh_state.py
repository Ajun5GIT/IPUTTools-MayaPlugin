"""元shapeの接続・頂点調整・UV・スムージングをUndo可能な状態として保持する。"""
from __future__ import annotations

import maya.api.OpenMaya as om
import maya.api.OpenMayaRender as omr


class MeshEditState:
    """開始形状・接続・頂点調整をまとめ、一回の編集をUndo可能にする。"""
    after: om.MObject
    before: om.MObject
    node: om.MObject
    modifier: om.MDGModifier
    input: om.MPlug
    current_uv_set: str

    def __init__(self, shape: str, after: om.MObject) -> None:
        """評価済みの開始形状を保持し、頂点調整の二重加算をUndo可能な変更で防ぐ。

        pntsの値のゼロ化だけでは古い頂点・UVキャッシュが残るため、要素自体を
        MDGModifierで除く。Undo時には値と要素が復元され、元のヒストリとも整合する。
        """
        self.after = after
        self.modifier = om.MDGModifier()
        selection = om.MSelectionList()
        selection.add(shape)
        node = selection.getDependNode(0)
        self.node = node
        fn = om.MFnDependencyNode(node)
        self.current_uv_set = om.MFnMesh(node).currentUVSetName()
        self.input = fn.findPlug("inMesh", False)
        sources = self.input.connectedTo(True, False)
        self.before = om.MFnMeshData().create()
        before_object = om.MFnMesh().copy(node, self.before)
        before_fn = om.MFnMesh(before_object)
        before_points = None
        for source in sources:
            self.modifier.disconnect(source, self.input)

        tweaks = fn.findPlug("pnts", False)
        for index in tweaks.getExistingArrayAttributeIndices():
            tweak = tweaks.elementByLogicalIndex(index)
            for axis in range(3):
                child = tweak.child(axis)
                if child.isConnected or child.isLocked:
                    raise RuntimeError("Unlock or disconnect driven vertex tweaks before editing this mesh.")
                if child.asDouble() != 0.0:
                    if before_points is None:
                        before_points = before_fn.getPoints()
                    point = om.MPoint(before_points[index])
                    point[axis] -= child.asDouble()
                    before_points[index] = point
            self.modifier.removeMultiInstance(tweak, True)
        if before_points is not None:
            before_fn.setPoints(before_points)

    def redoIt(self) -> None:
        """保持した最終形状へ戻し、複数対象の途中失敗は開始状態へ巻き戻す。"""
        self.modifier.doIt()
        try:
            self._replace_geometry(self.after)
        except Exception:
            try:
                self._replace_geometry(self.before)
            finally:
                self.modifier.undoIt()
            raise

    def undoIt(self) -> None:
        """開始形状と接続を復元し、次のRedoに必要な最終データを維持する。"""
        self._replace_geometry(self.before)
        self.modifier.undoIt()

    def _replace_geometry(self, data: om.MObject) -> None:
        """入力を切り離したshapeの実体を置き換え、Mayaへ再評価を要求する。

        未接続のshapeはcachedInMeshを参照する。完成したデータをここへ設定すると、
        UV名・UVへの外部接続・スムージングを保ったまま、頂点数と座標のキャッシュも
        更新される。inMeshだけの設定やcopyInPlaceだけの変更では古い形状が残るため、
        outMeshを明示評価してから後続のモデリング操作へ渡す。

        Args:
            data: 反映するメッシュデータ。
        """
        dependency = om.MFnDependencyNode(self.node)
        dependency.findPlug("cachedInMesh", False).setMObject(data)
        dependency.findPlug("outMesh", False).asMObject()
        mesh = om.MFnMesh(self.node)
        if self.current_uv_set in mesh.getUVSetNames():
            mesh.setCurrentUVSetName(self.current_uv_set)
        mesh.updateSurface()
        omr.MRenderer.setGeometryDrawDirty(self.node, True)

    def replace_drag_geometry(self, data: om.MObject) -> None:
        """最新形状へ置き換えつつ、元shapeのシェーディンググループ対応を保つ。

        現在のmesh内部のgroupIdを完成品へ引き継いでから置き換える。
        割り当てだけの再実行では、連続ドラッグの二回目以降で対応が失われる。

        Args:
            data: 反映するメッシュデータ。
        """
        dependency = om.MFnDependencyNode(self.node)
        working = om.MFnMeshData().create()
        om.MFnMesh().copy(data, working)
        om.MFnMeshData(working).copyObjectGroups(dependency.findPlug("outMesh", False).asMObject())
        self._replace_geometry(working)
