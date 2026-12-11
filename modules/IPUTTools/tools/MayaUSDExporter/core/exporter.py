"""Maya シーンを USD と lookdev 情報へ書き出す処理を提供する。"""

from __future__ import annotations

import datetime
import os
from pathlib import Path
import traceback
from typing import Any, ClassVar
from typing import ClassVar

from maya import cmds

from .logging_utils import ExportLog
from .lookdev_injector import LookdevSettingsInjector


class MayaUSDSceneExporter:
    """Maya シーンの USD 書き出しと付随情報の追加を担当する。"""

    default_output_dir: ClassVar[Path] = Path.home() / "Documents" / "MayaUSD_Scene_Export"

    def __init__(self, output_dir: str | Path | None = None) -> None:
        """書き出し先と補助サービスを準備する。"""
        self.output_dir: str = str(Path(output_dir) if output_dir else self.default_output_dir)
        self.log: ExportLog = ExportLog()
        self.lookdev_injector: LookdevSettingsInjector = LookdevSettingsInjector(self.log)

    def export_current_scene_to_usd(self, open_output_folder: bool = True) -> str:
        """現在の Maya シーンを USD に書き出し、生成したファイルパスを返す。"""
        self.log = ExportLog()
        self.lookdev_injector = LookdevSettingsInjector(self.log)
        self._ensure_plugins()
        run_dir = self._create_run_dir()
        usd_path = self._usd_path_for_run(run_dir)

        try:
            cmds.mayaUSDExport(**self._export_kwargs(usd_path))
            self.lookdev_injector.inject_to_usd(str(usd_path), root_prim_name="Scene")
            self.log.add("\nFinished.")
            self.log.add(usd_path)
        except Exception as exc:
            self.log.add("EXPORT FAILED")
            self.log.add(exc)
            self.log.add(traceback.format_exc())
            raise
        finally:
            self.log.write(run_dir)

        if open_output_folder:
            self._open_output_folder(run_dir)
        return str(usd_path).replace("\\", "/")

    def _ensure_plugins(self) -> None:
        """USD 書き出しに必要な Maya プラグインと Arnold 設定を利用可能にする。"""
        for plugin_name in ["mayaUsdPlugin", "mtoa"]:
            try:
                if not cmds.pluginInfo(plugin_name, q=True, loaded=True):
                    cmds.loadPlugin(plugin_name)
                self.log.add("PLUGIN", plugin_name, "loaded =", cmds.pluginInfo(plugin_name, q=True, loaded=True))
            except Exception as exc:
                raise RuntimeError(f"Maya プラグインをロードできません: {plugin_name}") from exc

        try:
            cmds.setAttr("defaultRenderGlobals.currentRenderer", "arnold", type="string")
        except Exception as exc:
            raise RuntimeError("currentRenderer を arnold に設定できません。") from exc

        try:
            import mtoa.core

            mtoa.core.createOptions()
            self.log.add("mtoa.core.createOptions() OK")
        except Exception as exc:
            raise RuntimeError("Arnold render options を作成できません。") from exc

    def _create_run_dir(self) -> Path:
        """今回の書き出し結果をまとめる専用フォルダを作成して返す。"""
        output_root = Path(self.output_dir).expanduser()
        output_root.mkdir(parents=True, exist_ok=True)
        now = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = output_root / f"{self._scene_base_name()}_{now}"
        run_dir.mkdir(parents=True, exist_ok=False)
        return run_dir

    def _scene_base_name(self) -> str:
        """現在のシーン名から出力ファイル名に使える安全なベース名を返す。"""
        scene_name = cmds.file(q=True, sceneName=True)
        if not scene_name:
            return "untitled_scene"
        return Path(scene_name).stem.replace(" ", "_")

    def _usd_path_for_run(self, run_dir: Path) -> Path:
        """実行フォルダ内の USD ファイルパスを組み立てて返す。"""
        return run_dir / f"{self._scene_base_name()}.usda"

    def _export_kwargs(self, usd_path: Path) -> dict[str, Any]:
        """mayaUSDExport に渡す設定を現在の選択状態から構築して返す。"""
        selected = cmds.ls(selection=True, long=True) or []
        export_selected = bool(selected)
        if export_selected:
            self.log.add("Export mode: selected")
            self.log.add(selected)
        else:
            self.log.add("Export mode: whole scene")

        kwargs: dict[str, Any] = {
            "file": str(usd_path).replace("\\", "/"),
            "defaultUSDFormat": "usda",
            "rootPrim": "Scene",
            "rootPrimType": "xform",
            "defaultPrim": "Scene",
            "kind": "component",
            "mergeTransformAndShape": True,
            "includeEmptyTransforms": True,
            "worldspace": False,
            "exportUVs": True,
            "preserveUVSetNames": True,
            "exportColorSets": True,
            "exportComponentTags": True,
            "defaultMeshScheme": "none",
            "geomSidedness": "derived",
            "exportMaterials": True,
            "exportAssignedMaterials": True,
            "shadingMode": "useRegistry",
            "convertMaterialsTo": ["MaterialX"],
            "materialsScopeName": "mtl",
            "exportRelativeTextures": "absolute",
            "exportDisplayColor": False,
            "exportInstances": True,
            "referenceObjectMode": "defaultToMesh",
            "frameRange": (cmds.playbackOptions(q=True, minTime=True), cmds.playbackOptions(q=True, maxTime=True)),
            "frameStride": 1.0,
            "eulerFilter": True,
            "staticSingleSample": True,
            "writeDefaults": False,
            "exportSkels": "auto",
            "exportSkin": "auto",
            "exportBlendShapes": True,
            "unit": "cm",
            "upAxis": "y",
            "defaultCameras": False,
            "renderableOnly": False,
            "renderLayerMode": "defaultLayer",
            "ignoreWarnings": False,
            "verbose": True,
        }
        if export_selected:
            kwargs["selection"] = True
        return kwargs

    def _open_output_folder(self, run_dir: Path) -> None:
        """書き出し結果を確認できるように出力フォルダを OS で開く。"""
        if not hasattr(os, "startfile"):
            raise RuntimeError("この OS では出力フォルダを自動で開けません。")
        try:
            os.startfile(run_dir)
        except Exception as exc:
            raise RuntimeError(f"出力フォルダを開けません: {run_dir}") from exc
