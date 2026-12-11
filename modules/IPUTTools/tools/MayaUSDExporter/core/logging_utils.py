"""Maya USD Exporter の実行ログを扱う。"""

from __future__ import annotations

from pathlib import Path
from typing import Any


class ExportLog:
    """USD 書き出し中のログを保持し、ファイルへ保存する。"""

    def __init__(self) -> None:
        """ログ行を蓄積できる空の状態を用意する。"""
        self.lines: list[str] = []

    def add(self, *values: Any) -> None:
        """ログ行を追加し、Maya Script Editor にも同じ内容を出力する。"""
        parts: list[str] = []
        for value in values:
            parts.append(str(value))
        message = " ".join(parts)
        self.lines.append(message)
        print(message)

    def write(self, run_dir: Path) -> Path:
        """蓄積したログを実行フォルダへ保存し、ログファイルのパスを返す。"""
        path = run_dir / "maya_usd_export_v005_log.txt"
        path.write_text("\n".join(self.lines), encoding="utf-8")
        self.add("Log written:", path)
        return path
