"""Wave Toolの入力復元、操作点、生成形状をMayaの実APIで検証する。"""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import maya.standalone
import maya.api.OpenMaya as om
from maya import cmds
from PySide6 import QtCore, QtWidgets


class WaveToolTests(unittest.TestCase):
    """各試験を独立したシーンで実行し、購読や保留処理の持ち越しも防ぐ。"""

    @classmethod
    def setUpClass(cls) -> None:
        """配布用ローダーの公開クラスを使い、開発専用の入口に依存しない。"""
        from IPUTToolsManager.tool_registry import ToolRegistry
        registry = ToolRegistry()
        cls.tool_class: type = next(tool for tool in registry.discover() if tool.tool_root().name == "WaveTool")
        cls.package: str = cls.tool_class.__module__.rsplit(".", 1)[0]

    def setUp(self) -> None:
        """未選択のシーンと実際のツール画面から各操作を開始する。"""
        cmds.file(new=True, force=True)
        self.window: QtWidgets.QDialog = self.tool_class.create_widget()
        self.window.show()
        QtWidgets.QApplication.processEvents()

    def tearDown(self) -> None:
        """編集を確定してから画面を破棄し、次の試験へ古い通知を残さない。"""
        self.window.close()
        self.window.deleteLater()
        QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        cmds.file(new=True, force=True)
        cmds.flushUndo()

    def test_generation_is_explicit_for_each_kind(self) -> None:
        """作成前の入力変更はシーンへ影響せず、三種類を独立して編集できる。"""
        self.window.depth_spin.setValue(2.0)
        self.assertEqual(cmds.ls(type="mesh"), [])
        for index, kind in enumerate(("rect", "saw", "sin")):
            with self.subTest(kind=kind):
                self.window.tabs.setCurrentIndex(index)
                self.window.presenter.create()
                handle = self.window.presenter.model.target(kind)
                mesh = om.MFnMesh(handle.object())
                self.assertGreater(mesh.numPolygons, 0)
                self.assertEqual(mesh.numUVs(), mesh.numVertices)
                self.assertEqual(cmds.ls(selection=True, long=True), [self.window.presenter.model.target_name(kind)])

    def test_create_again_updates_instead_of_duplicating(self) -> None:
        """同じタブで作成を繰り返しても、現在の編集対象を増殖させない。"""
        self.window.presenter.create()
        handle = self.window.presenter.model.target("rect")
        self.window.presenter.create()
        self.assertEqual(handle, self.window.presenter.model.target("rect"))
        self.assertEqual(len(cmds.ls(type="mesh")), 1)

    def test_blocked_input_remains_blocked_after_restore(self) -> None:
        """外側の更新停止を、タブ内部の値復元で勝手に解除しない。"""
        tabs = ((self.window.rect_tab, "height_spin", "height"), (self.window.saw_tab, "height_spin", "height"), (self.window.sin_tab, "divisions_spin", "divisions_per_unit"))
        for tab, field, key in tabs:
            widget = getattr(tab, field)
            with self.subTest(tab=type(tab).__name__), QtCore.QSignalBlocker(widget):
                tab.set_params({key: 4})
                self.assertTrue(widget.signalsBlocked())
            self.assertFalse(widget.signalsBlocked())
        checkbox = self.window.rect_tab.close_end_check
        with QtCore.QSignalBlocker(checkbox):
            self.window.rect_tab.set_params({"close_end": False})
            self.assertTrue(checkbox.signalsBlocked())

    def test_inputs_do_not_hide_qwidget_size_methods(self) -> None:
        """入力部品の名前でQt標準の寸法取得を上書きしない。"""
        for tab in (self.window.rect_tab, self.window.saw_tab, self.window.sin_tab):
            self.assertGreater(tab.width(), 0)
            self.assertGreater(tab.height(), 0)
        self.assertTrue(self.window.preview.hasMouseTracking())

    def test_each_restore_emits_one_tab_change(self) -> None:
        """複数入力の一括復元でも中間状態を何度も生成しない。"""
        for tab in (self.window.rect_tab, self.window.saw_tab, self.window.sin_tab):
            changes: list[bool] = []
            tab.changed.connect(lambda: changes.append(True))
            tab.set_params(tab.params())
            self.assertEqual(changes, [True])

    def test_recovery_failure_keeps_original_exception(self) -> None:
        """復元にも失敗した場合、最初の障害を失わず一つのモーダルへ渡す。"""
        from IPUTToolsManager.errors import ErrorReporter
        original = RuntimeError("generation failed")
        recovery = ValueError("invalid stored input")
        with patch.object(self.window.presenter.model, "sync_inputs", side_effect=recovery), patch.object(ErrorReporter, "report_exception") as reported:
            self.window.presenter.report_failure(original)
        reported.assert_called_once()
        group = reported.call_args.args[2]
        self.assertIsInstance(group, ExceptionGroup)
        self.assertEqual(group.exceptions, (original, recovery))

    def test_handle_positions_match_shape_parameters(self) -> None:
        """描画と操作結果が同じ座標規則を使い、制御点が入力からずれない。"""
        handles = importlib.import_module(f"{self.package}.ui.preview.handles")
        for index in range(3):
            self.window.tabs.setCurrentIndex(index)
            layout = handles.WaveHandleLayout(self.window.current_shape(), self.window.current_params())
            for handle in layout.points():
                updated = layout.parameters(handle.handle_id, handle.x, handle.y)
                for key, value in updated.items():
                    self.assertAlmostEqual(value, self.window.current_params()[key])
        self.assertEqual(handles.WaveHandleLayout(None, {}).points(), [])

    def test_rect_end_option_only_removes_final_segment(self) -> None:
        """終端設定を、立体の穴を塞ぐ機能と誤認しないよう実際の差を固定する。"""
        self.window.presenter.create()
        before = om.MFnMesh(self.window.presenter.model.target("rect").object()).numPolygons
        self.window.rect_tab.close_end_check.setChecked(False)
        self.window.presenter.drag_finished()
        mesh = om.MFnMesh(self.window.presenter.model.target("rect").object())
        self.assertEqual(mesh.numPolygons, before + 1)

    def test_delete_then_create_uses_new_target(self) -> None:
        """削除した編集対象を復活させず、次の明示操作で新規作成する。"""
        self.window.presenter.create()
        target = self.window.presenter.model.target_name("rect")
        cmds.delete(target)
        self.window.depth_spin.setValue(3.0)
        self.window.presenter.drag_finished()
        self.assertEqual(cmds.ls(type="mesh"), [])
        self.window.presenter.create()
        self.assertEqual(len(cmds.ls(type="mesh")), 1)

    def test_undo_restores_visible_tab_after_switch(self) -> None:
        """別の波形を経由しても、Undoの入力値を現在のタブへ正しく復元する。"""
        self.window.presenter.create()
        self.window.rect_tab.height_spin.setValue(2.0)
        self.window.presenter.drag_finished()
        self.window.tabs.setCurrentIndex(1)
        self.window.presenter.create()
        self.window.tabs.setCurrentIndex(0)
        cmds.undo()
        self.assertEqual(self.window.rect_tab.height_spin.value(), 2.0)
        cmds.undo()
        self.assertEqual(self.window.rect_tab.height_spin.value(), 1.0)
        cmds.redo()
        self.assertEqual(self.window.rect_tab.height_spin.value(), 2.0)

    def test_new_scene_drops_targets_and_pending_updates(self) -> None:
        """シーンを切り替えた後に、旧メッシュ名や保留した編集を表示し続けない。"""
        self.window.presenter.create()
        self.window.depth_spin.setValue(2.0)
        cmds.file(new=True, force=True)
        self.assertIsNone(self.window.presenter.model.target("rect"))
        self.assertIn("未作成", self.window.name_label.text())
        self.window.presenter.drag_finished()
        self.assertEqual(cmds.ls(type="mesh"), [])


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    maya.standalone.initialize(name="python")
    try:
        result = unittest.main(verbosity=2, exit=False).result
    finally:
        cmds.file(new=True, force=True)
        cmds.flushUndo()
        maya.standalone.uninitialize()
    sys.exit(0 if result.wasSuccessful() else 1)
