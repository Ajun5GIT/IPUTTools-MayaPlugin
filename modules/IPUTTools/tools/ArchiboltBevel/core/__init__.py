"""Archibolt Bevelの表示・操作制御・Maya編集をまとめるパッケージ。

archibolt_bevel_toolはIPUTToolsの起動口とView、presenterは入力とModelの仲介を担う。
previewは選択・基準形状・Undoを管理し、width_inputが単位と入力精度を扱う。
mesh_builderは面を組み立て、断面・UV・検証はprofiles、mesh_uv、mesh_validationへ任せる。
plug-ins側はMayaのUndoコマンドとshapeへの反映を担当する。

幾何計算はQtから独立させる。Maya APIはメインスレッドで実行し、分割計算のyield間で
新しい入力を受け付ける。検証済みの最新結果だけを反映し、一回のドラッグでUndo
コマンドが保持する形状は開始前と最新の二つに限定する。
"""
from __future__ import annotations

__all__: list[str] = []
