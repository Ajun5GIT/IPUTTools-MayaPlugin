"""書き出し済み USD に Maya lookdev 情報を注入する。"""

from __future__ import annotations

from typing import Any, ClassVar
from typing import ClassVar

from maya import cmds

from .logging_utils import ExportLog
from .maya_utils import MayaAttributeReader, MayaPathMapper
from .usd_utils import UsdPrimWriter


class LookdevSettingsInjector:
    """Maya のレンダー設定と Arnold 情報を USD prim へ書き込む。"""

    exporter_version: ClassVar[str] = "v005"

    def __init__(self, log: ExportLog) -> None:
        """USD への注入処理で利用する読み取りと書き込みの補助機能を準備する。"""
        self.log: ExportLog = log
        self.reader: MayaAttributeReader = MayaAttributeReader(log)
        self.path_mapper: MayaPathMapper = MayaPathMapper()
        self.writer: UsdPrimWriter = UsdPrimWriter()

    def inject_to_usd(self, usd_path: str, root_prim_name: str = "Scene") -> None:
        """USD ファイルへ lookdev 設定を注入し、再構築に必要な情報を残す。"""
        from pxr import Usd

        stage = Usd.Stage.Open(usd_path)
        if not stage:
            raise RuntimeError(f"USD を開けません: {usd_path}")

        default_prim = stage.GetDefaultPrim()
        root_path = str(default_prim.GetPath()) if default_prim else f"/{root_prim_name}"
        settings_path = f"{root_path}/_lookdevSettings"
        settings = stage.DefinePrim(settings_path, "Scope")

        self.writer.set_string(settings, "userProperties:sourceDCC", "Maya")
        self.writer.set_string(settings, "userProperties:rendererSource", "Arnold")
        self.writer.set_string(settings, "userProperties:exporterVersion", self.exporter_version)
        self.writer.set_string(settings, "userProperties:purpose", "Lookdev transfer settings for Solaris/Karma reconstruction")

        self._inject_render_globals(settings)
        self._inject_color_management(settings)
        self._inject_renderable_camera(settings, root_path)
        self._inject_arnold_options(settings)
        self._inject_karma_sample_conversions(settings)
        self._inject_driver_filter(settings)
        self._inject_atmosphere(settings)
        self._inject_special_connection_summary(settings)
        self._inject_lights(stage, settings_path)
        self._fix_usd_camera_aperture(stage, settings)

        stage.GetRootLayer().Save()
        self.log.add("Injected lookdev settings:", settings_path)

    def _inject_render_globals(self, settings: Any) -> None:
        """Maya の共通レンダー設定を USD に書き込む。"""
        self.writer.set_string(settings, "userProperties:render:currentRenderer", self.reader.string("defaultRenderGlobals", "currentRenderer", ""))
        self.writer.set_string(settings, "userProperties:render:imageFilePrefix", self.reader.string("defaultRenderGlobals", "imageFilePrefix", ""))
        self.writer.set_bool(settings, "userProperties:render:animation", self.reader.boolean("defaultRenderGlobals", "animation", False))
        self.writer.set_float(settings, "userProperties:render:startFrame", self.reader.floating("defaultRenderGlobals", "startFrame", cmds.playbackOptions(q=True, minTime=True)))
        self.writer.set_float(settings, "userProperties:render:endFrame", self.reader.floating("defaultRenderGlobals", "endFrame", cmds.playbackOptions(q=True, maxTime=True)))
        self.writer.set_float(settings, "userProperties:render:byFrameStep", self.reader.floating("defaultRenderGlobals", "byFrameStep", 1.0))
        self.writer.set_int(settings, "userProperties:render:extensionPadding", self.reader.integer("defaultRenderGlobals", "extensionPadding", 4))
        self.writer.set_int(settings, "userProperties:render:imageFormat", self.reader.integer("defaultRenderGlobals", "imageFormat", 51))
        self.writer.set_int(settings, "userProperties:render:width", self.reader.integer("defaultResolution", "width", 1920))
        self.writer.set_int(settings, "userProperties:render:height", self.reader.integer("defaultResolution", "height", 1080))
        self.writer.set_float(settings, "userProperties:render:deviceAspectRatio", self.reader.floating("defaultResolution", "deviceAspectRatio", 1.7777778))
        self.writer.set_float(settings, "userProperties:render:pixelAspect", self.reader.floating("defaultResolution", "pixelAspect", 1.0))

    def _inject_color_management(self, settings: Any) -> None:
        """Maya のカラーマネジメント設定を USD に書き込む。"""
        node = "defaultColorMgtGlobals"
        attrs = ["cmEnabled", "configFileEnabled", "configFilePath", "workingSpaceName", "viewTransformName", "displayName", "viewName", "outputTransformName"]
        for attr in attrs:
            value = self.reader.value_or_none(node, attr)
            if value is None:
                continue
            name = f"userProperties:colorManagement:{attr}"
            if isinstance(value, bool):
                self.writer.set_bool(settings, name, value)
            else:
                self.writer.set_string(settings, name, value)

    def _inject_renderable_camera(self, settings: Any, root_path: str) -> None:
        """レンダリング対象カメラの情報を USD に書き込む。"""
        shape, transform = self._find_renderable_camera()
        self.writer.set_string(settings, "userProperties:camera:renderableShape", shape)
        self.writer.set_string(settings, "userProperties:camera:renderableTransform", transform)
        self.writer.set_string(settings, "userProperties:camera:renderableShapeName", self.path_mapper.sanitize_name(shape) if shape else "")
        self.writer.set_string(settings, "userProperties:camera:renderableTransformName", self.path_mapper.sanitize_name(transform) if transform else "")
        self.writer.set_string(settings, "userProperties:camera:renderableUsdPath", self.path_mapper.dag_to_usd_path(transform, root_path))
        if not shape:
            return

        attrs = ["renderable", "focalLength", "cameraScale", "horizontalFilmAperture", "verticalFilmAperture", "filmFit", "nearClipPlane", "farClipPlane", "depthOfField", "focusDistance", "fStop", "shutterAngle", "aiEnableDOF", "aiApertureSize", "aiApertureAspectRatio", "aiApertureBlades", "aiApertureBladeCurvature", "aiApertureRotation", "aiRollingShutter", "aiRollingShutterDuration"]
        for attr in attrs:
            value = self.reader.value_or_none(shape, attr)
            if value is None:
                continue
            self._set_dynamic_value(settings, f"userProperties:camera:{attr}", value)

        device_aspect = self.reader.floating("defaultResolution", "deviceAspectRatio", 1.7777778)
        effective_h, effective_v, fit_name = self._compute_effective_aperture_mm(shape, device_aspect)
        self.writer.set_float(settings, "userProperties:camera:deviceAspectRatio", device_aspect)
        self.writer.set_string(settings, "userProperties:camera:filmFitName", fit_name)
        self.writer.set_float(settings, "userProperties:camera:effectiveHApertureMM", effective_h)
        self.writer.set_float(settings, "userProperties:camera:effectiveVApertureMM", effective_v)

    def _find_renderable_camera(self) -> tuple[str, str]:
        """レンダリングに使うカメラを Maya シーンから選び出して返す。"""
        cameras = cmds.ls(type="camera", long=True) or []
        for shape in cameras:
            if self.reader.boolean(shape, "renderable", False):
                return shape, self._parent_or_self(shape)
        for shape in cameras:
            transform = self._parent_or_self(shape)
            if self.path_mapper.sanitize_name(transform).lower() not in ["persp", "front", "side", "top"]:
                return shape, transform
        if cameras:
            shape = cameras[0]
            return shape, self._parent_or_self(shape)
        return "", ""

    def _parent_or_self(self, shape: str) -> str:
        """shape の親 transform を返し、親がない場合は shape 自身を返す。"""
        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if parents:
            return parents[0]
        return shape

    def _compute_effective_aperture_mm(self, shape: str, device_aspect: float) -> tuple[float, float, str]:
        """Maya の filmFit を考慮した USD 用の有効カメラアパーチャを計算して返す。"""
        horizontal_inch = self.reader.floating(shape, "horizontalFilmAperture", 1.41732)
        vertical_inch = self.reader.floating(shape, "verticalFilmAperture", 0.94488)
        film_fit = self.reader.integer(shape, "filmFit", 0)
        camera_scale = self.reader.floating(shape, "cameraScale", 1.0) or 1.0
        horizontal = horizontal_inch * 25.4
        vertical = vertical_inch * 25.4
        aperture_aspect = horizontal / vertical if vertical else device_aspect or 1.0
        fit_names = {0: "Fill", 1: "Horizontal", 2: "Vertical", 3: "Overscan"}
        fit_name = fit_names.get(int(film_fit), "Fill")
        effective_h = horizontal
        effective_v = vertical

        if film_fit == 1:
            effective_v = horizontal / device_aspect if device_aspect else vertical
        elif film_fit == 2:
            effective_h = vertical * device_aspect
        elif film_fit == 0:
            if device_aspect > aperture_aspect:
                effective_h = vertical * device_aspect
            else:
                effective_v = horizontal / device_aspect if device_aspect else vertical
        elif film_fit == 3:
            if device_aspect > aperture_aspect:
                effective_v = horizontal / device_aspect if device_aspect else vertical
            else:
                effective_h = vertical * device_aspect

        if camera_scale and camera_scale != 1.0:
            effective_h /= camera_scale
            effective_v /= camera_scale
        return effective_h, effective_v, fit_name

    def _fix_usd_camera_aperture(self, stage: Any, settings: Any) -> None:
        """USD camera の aperture を Maya の有効値に合わせて補正する。"""
        from pxr import Sdf

        usd_path = str(self._usd_attr(settings, "userProperties:camera:renderableUsdPath", "") or "")
        camera_prim = self._find_usd_camera(stage, usd_path)
        if not camera_prim:
            raise RuntimeError("USD 内に camera prim が見つかりません。")

        effective_h = self._usd_attr(settings, "userProperties:camera:effectiveHApertureMM")
        effective_v = self._usd_attr(settings, "userProperties:camera:effectiveVApertureMM")
        if effective_h is None or effective_v is None:
            raise RuntimeError("USD camera の有効 aperture 情報が見つかりません。")

        for name, value in [("horizontalAperture", float(effective_h)), ("verticalAperture", float(effective_v))]:
            attr = camera_prim.GetAttribute(name)
            if not attr:
                attr = camera_prim.CreateAttribute(name, Sdf.ValueTypeNames.Float)
            old_value = attr.Get()
            attr.Set(value)
            self.log.add("CAMERA FIX", camera_prim.GetPath(), name, old_value, "->", round(value, 4))

    def _find_usd_camera(self, stage: Any, usd_path: str) -> Any | None:
        """USD stage から補正対象の camera prim を探して返す。"""
        if usd_path:
            prim = stage.GetPrimAtPath(usd_path)
            if prim and prim.IsValid() and prim.GetTypeName() == "Camera":
                return prim
        for prim in stage.Traverse():
            if prim.GetTypeName() == "Camera":
                return prim
        return None

    def _usd_attr(self, prim: Any, name: str, default: Any = None) -> Any:
        """USD attribute の値を取得し、未設定時は既定値を返す。"""
        attr = prim.GetAttribute(name)
        if not attr:
            return default
        value = attr.Get()
        if value is None:
            return default
        return value

    def _inject_arnold_options(self, settings: Any) -> None:
        """Arnold render options を USD に書き込む。"""
        node = "defaultArnoldRenderOptions"
        if not cmds.objExists(node):
            return
        int_attrs = ["AASamples", "AASamplesMax", "GIDiffuseSamples", "GISpecularSamples", "GITransmissionSamples", "GISssSamples", "GIVolumeSamples", "lightSamples", "GITotalDepth", "GIDiffuseDepth", "GISpecularDepth", "GITransmissionDepth", "GIVolumeDepth", "autoTransparencyDepth", "motion_steps", "bucketSize", "textureMaxOpenFiles", "renderDevice", "render_device_fallback", "log_verbosity"]
        float_attrs = ["AAAdaptiveThreshold", "AASampleClamp", "indirectSampleClamp", "motion_frames", "motion_start", "motion_end", "textureMaxMemoryMB"]
        bool_attrs = ["enableAdaptiveSampling", "use_sample_clamp", "autotx", "use_existing_tiled_textures", "absoluteTexturePaths", "abortOnError", "ignoreTextures", "ignoreShaders", "ignoreAtmosphere", "ignoreMotionBlur", "ignoreImagers", "ignoreLights", "ignoreShadows", "ignoreBump", "ignoreDisplacement", "ignoreDof", "ignoreSmoothing", "ignoreSubdivision", "motion_blur_enable"]
        string_attrs = ["texture_searchpath", "textureAutoTxPath", "displayAOV", "filterType"]
        for attr in int_attrs:
            if self.reader.exists(node, attr):
                self.writer.set_int(settings, f"userProperties:arnold:{attr}", self.reader.integer(node, attr, 0))
        for attr in float_attrs:
            if self.reader.exists(node, attr):
                self.writer.set_float(settings, f"userProperties:arnold:{attr}", self.reader.floating(node, attr, 0.0))
        for attr in bool_attrs:
            if self.reader.exists(node, attr):
                self.writer.set_bool(settings, f"userProperties:arnold:{attr}", self.reader.boolean(node, attr, False))
        for attr in string_attrs:
            if self.reader.exists(node, attr):
                self.writer.set_string(settings, f"userProperties:arnold:{attr}", self.reader.string(node, attr, ""))

    def _inject_karma_sample_conversions(self, settings: Any) -> None:
        """Arnold samples から Karma 用の参考サンプル値を算出して USD に残す。"""
        aa = max(1, self.reader.integer("defaultArnoldRenderOptions", "AASamples", 3))
        diffuse = self.reader.integer("defaultArnoldRenderOptions", "GIDiffuseSamples", 2)
        specular = self.reader.integer("defaultArnoldRenderOptions", "GISpecularSamples", 2)
        volume = self.reader.integer("defaultArnoldRenderOptions", "GIVolumeSamples", 2)
        gi_max = max(1, int(diffuse), int(specular), int(volume))
        primary = max(1, min(4096, aa * aa))
        path = max(16, min(512, gi_max * gi_max * 4))
        self.writer.set_int(settings, "userProperties:arnold:convertedKarmaPrimarySamples", primary)
        self.writer.set_int(settings, "userProperties:arnold:convertedKarmaPathSamples", path)
        self.writer.set_string(settings, "userProperties:arnold:karmaSampleConversionNote", "primary=AASamples^2; path=clamp(max(GIDiffuseSamples,GISpecularSamples,GIVolumeSamples)^2*4,16,512)")

    def _inject_driver_filter(self, settings: Any) -> None:
        """Arnold driver と filter の設定を USD に書き込む。"""
        driver = "defaultArnoldDriver"
        if cmds.objExists(driver):
            for attr in ["aiTranslator", "outputMode", "mergeAOVs", "colorManagement", "halfPrecision", "tiled", "append", "autocrop", "exrCompression", "pngFormat", "quality"]:
                value = self.reader.value_or_none(driver, attr)
                if value is not None:
                    self._set_dynamic_value(settings, f"userProperties:arnoldDriver:{attr}", value)

        filter_node = "defaultArnoldFilter"
        if cmds.objExists(filter_node):
            for attr in ["aiTranslator", "filterWeights", "aiFilterWeights", "width", "aiWidth"]:
                value = self.reader.value_or_none(filter_node, attr)
                if value is not None:
                    self._set_dynamic_value(settings, f"userProperties:arnoldFilter:{attr}", value)

    def _inject_atmosphere(self, settings: Any) -> None:
        """Arnold atmosphere の設定と接続情報を USD に書き込む。"""
        atmosphere_enabled = False
        atmosphere_node = ""
        connections = cmds.listConnections("defaultArnoldRenderOptions.atmosphere", source=True, destination=False) or []
        if connections:
            atmosphere_node = connections[0]
            atmosphere_enabled = True
            self.writer.set_string(settings, "userProperties:atmosphere:mayaNode", atmosphere_node)
            for attr in ["density", "attenuation", "samples", "eccentricity", "affectCamera", "affectDiffuse", "affectSpecular"]:
                value = self.reader.value_or_none(atmosphere_node, attr)
                if value is None:
                    continue
                if attr == "samples":
                    self.writer.set_int(settings, f"userProperties:atmosphere:{attr}", int(value))
                else:
                    self.writer.set_float(settings, f"userProperties:atmosphere:{attr}", float(value))
            self.writer.set_color3(settings, "userProperties:atmosphere:rgbDensity", self.reader.color3(atmosphere_node, "rgbDensity", (1.0, 1.0, 1.0)))
            self.writer.set_color3(settings, "userProperties:atmosphere:rgbAttenuation", self.reader.color3(atmosphere_node, "rgbAttenuation", (1.0, 1.0, 1.0)))

        self.writer.set_bool(settings, "userProperties:atmosphere:enabled", atmosphere_enabled)
        if not atmosphere_node:
            self.writer.set_string(settings, "userProperties:atmosphere:mayaNode", "")
            self.writer.set_float(settings, "userProperties:atmosphere:density", 0.0)
            self.writer.set_color3(settings, "userProperties:atmosphere:rgbDensity", (1.0, 1.0, 1.0))

    def _inject_special_connection_summary(self, settings: Any) -> None:
        """Arnold の特殊接続ノード名を USD に記録する。"""
        for attr in ["background", "operator", "imagers", "aovList", "aovShaders"]:
            plug = f"defaultArnoldRenderOptions.{attr}"
            nodes: list[str] = []
            if cmds.objExists(plug):
                nodes = cmds.listConnections(plug, source=True, destination=False) or []
            self.writer.set_string(settings, f"userProperties:arnoldConnections:{attr}", ";".join(nodes))

    def _inject_lights(self, stage: Any, settings_path: str) -> None:
        """ライト情報を USD の lookdev settings 配下に書き込む。"""
        from pxr import Gf, Sdf

        lights_scope_path = f"{settings_path}/lights"
        stage.DefinePrim(lights_scope_path, "Scope")
        light_types = ["areaLight", "directionalLight", "pointLight", "spotLight", "aiAreaLight", "aiSkyDomeLight", "aiPhotometricLight", "aiMeshLight"]
        light_shapes = cmds.ls(type=light_types, long=True) or []
        for shape in light_shapes:
            transform = self._parent_or_self(shape)
            clean_name = self.path_mapper.sanitize_name(transform)
            node_type = cmds.nodeType(shape)
            light_prim = stage.DefinePrim(f"{lights_scope_path}/{clean_name}", "Scope")
            self.writer.set_string(light_prim, "userProperties:mayaPath", transform)
            self.writer.set_string(light_prim, "userProperties:mayaShapePath", shape)
            self.writer.set_string(light_prim, "userProperties:mayaNodeType", node_type)
            self._set_light_float(light_prim, shape, "intensity", "userProperties:arnold:intensity")
            exposure_attr = "aiExposure" if self.reader.value_or_none(shape, "aiExposure") is not None else "exposure"
            self._set_light_float(light_prim, shape, exposure_attr, "userProperties:arnold:exposure")
            color = self.reader.color3(shape, "color", None)
            if color is not None:
                self.writer.create_attr(light_prim, "userProperties:arnold:color", Sdf.ValueTypeNames.Color3f, Gf.Vec3f(float(color[0]), float(color[1]), float(color[2])))
            normalize_attr = "aiNormalize" if self.reader.value_or_none(shape, "aiNormalize") is not None else "normalize"
            self._set_light_bool(light_prim, shape, normalize_attr, "userProperties:arnold:normalize")
            for attr, usd_name in [("aiSamples", "samples"), ("aiCastShadows", "castShadows"), ("aiShadowDensity", "shadowDensity"), ("aiDiffuse", "diffuse"), ("aiSpecular", "specular"), ("aiVolume", "volume"), ("aiSss", "sss"), ("aiIndirect", "indirect"), ("aiSpread", "spread"), ("aiRoundness", "roundness"), ("aiSoftEdge", "softEdge")]:
                if usd_name == "castShadows":
                    self._set_light_bool(light_prim, shape, attr, f"userProperties:arnold:{usd_name}")
                else:
                    self._set_light_float(light_prim, shape, attr, f"userProperties:arnold:{usd_name}")
            if node_type == "aiMeshLight":
                target = self._find_mesh_light_target(shape)
                self.writer.set_string(light_prim, "userProperties:arnold:meshLightTargetMayaPath", target)
                self.writer.set_string(light_prim, "userProperties:arnold:meshLightTargetUsdPath", self.path_mapper.dag_to_usd_path(target, "/Scene"))
                self.log.add("MESHLIGHT", clean_name, "-> target:", target)

    def _set_light_float(self, light_prim: Any, shape: str, attr_name: str, usd_name: str) -> None:
        """ライトの小数属性を USD に書き込む。"""
        value = self.reader.value_or_none(shape, attr_name)
        if value is not None:
            from pxr import Sdf

            self.writer.create_attr(light_prim, usd_name, Sdf.ValueTypeNames.Float, float(value))

    def _set_light_bool(self, light_prim: Any, shape: str, attr_name: str, usd_name: str) -> None:
        """ライトの真偽値属性を USD に書き込む。"""
        value = self.reader.value_or_none(shape, attr_name)
        if value is not None:
            from pxr import Sdf

            self.writer.create_attr(light_prim, usd_name, Sdf.ValueTypeNames.Bool, bool(value))

    def _find_mesh_light_target(self, shape: str) -> str:
        """aiMeshLight が参照する mesh shape を探して返す。"""
        for plug in [f"{shape}.inMesh", shape]:
            connections = cmds.listConnections(plug, source=True, destination=False, shapes=True) or []
            for connection in connections:
                if cmds.nodeType(connection) == "mesh":
                    full_paths = cmds.ls(connection, long=True) or []
                    if full_paths:
                        return full_paths[0]

        parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
        if not parents:
            return ""
        search_roots: list[str] = []
        grandparents = cmds.listRelatives(parents[0], parent=True, fullPath=True) or []
        if grandparents:
            search_roots.append(grandparents[0])
        search_roots.append(parents[0])
        for root in search_roots:
            meshes = cmds.listRelatives(root, children=True, type="mesh", fullPath=True) or []
            for mesh in meshes:
                if mesh != shape:
                    return mesh
        return ""

    def _set_dynamic_value(self, prim: Any, name: str, value: Any) -> None:
        """Python 値の型に応じて USD attribute として書き込む。"""
        if isinstance(value, bool):
            self.writer.set_bool(prim, name, value)
        elif isinstance(value, int):
            self.writer.set_int(prim, name, value)
        elif isinstance(value, float):
            self.writer.set_float(prim, name, value)
        else:
            self.writer.set_string(prim, name, value)
