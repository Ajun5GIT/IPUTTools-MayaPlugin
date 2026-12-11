# IPUTTools-MayaPlugin

Autodesk Maya向けの制作支援ツール集です。アーキボルトベベルによる階段状の装飾の作成のほか、モデリング、UV編集、アセットチェック、USD書き出しを支援します。

## 動作環境

Windows 64ビット版 Autodesk Maya 2026。MoveAlongEdgeは同梱のMaya 2026向けプラグインを使用します。

## インストール

1. Mayaを終了します。
2. このリポジトリの `modules` フォルダを `Documents/maya` の直下に配置します。既存の `modules` フォルダがある場合は、その中に `IPUTTools.mod` と `IPUTTools` を配置してください。
3. Maya 2026を起動し、メニューバーの［IPUT Tools］または同名のシェルフからツールを開きます。

すでにIPUTToolsを導入している場合は、古い `IPUTTools.mod` と `IPUTTools` フォルダをセットで退避してから配置してください。

## ソースコード

ツールは `modules/IPUTTools/tools/` にあります。アーキボルトベベルの起動処理は `ArchiboltBevel/archibolt_bevel_loader.py`、造形処理は同じフォルダの `core/` にあります。MoveAlongEdgeのC++ソースとCMake設定は `MoveAlongEdge/` にあります。
