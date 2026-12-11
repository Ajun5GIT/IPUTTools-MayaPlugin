"""AssetValidationTabFooter モジュール.

Maya Asset Checker における検証タブ下部の
統計・フィルタ・全チェックボタンのみを管理するフッターUI。

Example:
    >>> footer = AssetValidationTabFooter(on_filter_changed, on_validate_all)
    >>> footer.update_statistics(3, 5, 1)
"""
from __future__ import annotations

from enum import Enum, auto
from dataclasses import dataclass
from collections.abc import Callable
from typing import Final
from PySide6 import QtWidgets, QtCore

class FilterMode(Enum):
    """フィルタモードの列挙型."""
    SUCCESS = auto()
    FAIL = auto()
    PENDING = auto()


@dataclass(frozen=True)
class FilterModeDesign:
    """各フィルタモードのUIデザイン設定."""
    label: str


FILTER_MODE_DESIGN: Final[dict[FilterMode, FilterModeDesign]] = {
    FilterMode.SUCCESS: FilterModeDesign(label="成功"),
    FilterMode.FAIL: FilterModeDesign(label="失敗"),
    FilterMode.PENDING: FilterModeDesign(label="未実行"),
}

class AssetValidationTabFooter(QtWidgets.QWidget):
    """検証結果の統計・フィルタ・全チェックを管理するフッター."""

    stats_label: QtWidgets.QLabel
    _mode_checkboxes: dict[FilterMode, QtWidgets.QCheckBox]
    validate_all_btn: QtWidgets.QPushButton

    filter_changed = QtCore.Signal()

    def __init__(self, on_filter_changed: Callable[[int], None], on_validate_all: Callable[[], None], parent: QtWidgets.QWidget | None = None) -> None:
        """初期化.

        Args:
            on_filter_changed: フィルタ変更時のコールバック。
            on_validate_all: 「全チェック」ボタン押下時のコールバック。
            parent: 親ウィジェット。

        """
        super().__init__(parent)
        self._build_ui(on_filter_changed, on_validate_all)

    def _build_ui(self, on_filter_changed: Callable[[int], None], on_validate_all: Callable[[], None]) -> None:
        """フッター全体のUIを構築.

        Args:
            on_filter_changed: フィルタ変更時のコールバック。
            on_validate_all: 「全チェック」ボタン押下時のコールバック。

        """
        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(8, 4, 8, 4)
        root.setSpacing(16)

        root.addWidget(self._create_statistics_label())
        root.addWidget(self._create_separator())
        root.addLayout(self._create_filter_section(on_filter_changed))
        root.addStretch()
        root.addWidget(self._create_separator())
        root.addWidget(self._create_validate_all_button(on_validate_all))

        self.setLayout(root)

    def _create_statistics_label(self) -> QtWidgets.QLabel:
        """統計情報を表示するラベルを生成.

        Returns:
            QtWidgets.QLabel: 統計情報表示用のラベル。
        """
        self.stats_label = QtWidgets.QLabel()
        self.update_statistics(0, 0, 0)
        return self.stats_label

    def _create_filter_section(self, on_filter_changed: Callable[[int], None]) -> QtWidgets.QHBoxLayout:
        """フィルタチェックボックス群を生成.

        Args:
            on_filter_changed: フィルタ変更時のコールバック。

        Returns:
            QtWidgets.QHBoxLayout: フィルタセクションのレイアウト。
        """
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        label = QtWidgets.QLabel("フィルタ:")
        layout.addWidget(label)

        self._mode_checkboxes = {}
        for mode in [FilterMode.PENDING, FilterMode.SUCCESS, FilterMode.FAIL]:
            chk = self._create_filter_checkbox(mode, on_filter_changed)
            layout.addWidget(chk)
        return layout

    def _create_filter_checkbox(self, mode: FilterMode, on_filter_changed: Callable[[int], None]) -> QtWidgets.QCheckBox:
        """フィルタチェックボックスを作成.

        Args:
            mode: フィルタモード。
            on_filter_changed: フィルタ変更時のコールバック。

        Returns:
            QtWidgets.QCheckBox: 作成されたチェックボックス。
        """
        design = FILTER_MODE_DESIGN[mode]
        chk = QtWidgets.QCheckBox(design.label)
        chk.setChecked(True)
        chk.stateChanged.connect(lambda _: on_filter_changed(0))
        chk.stateChanged.connect(self.filter_changed)
        self._mode_checkboxes[mode] = chk
        return chk

    def _create_validate_all_button(self, on_validate_all: Callable[[], None]) -> QtWidgets.QPushButton:
        """「全チェック」ボタンを作成.

        Args:
            on_validate_all: 「全チェック」ボタン押下時のコールバック。

        Returns:
            QtWidgets.QPushButton: 作成されたボタン。
        """
        btn = QtWidgets.QPushButton("全チェック")
        btn.setFixedWidth(100)
        btn.clicked.connect(on_validate_all)
        self.validate_all_btn = btn
        return btn

    def _create_separator(self) -> QtWidgets.QFrame:
        """セパレータ線を生成.

        Returns:
            QtWidgets.QFrame: セパレータ用のフレーム。
        """
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.VLine)
        sep.setFrameShadow(QtWidgets.QFrame.Sunken)
        return sep

    def update_statistics(self, pending: int, success: int, failed: int) -> None:
        """統計情報ラベルを更新.

        Args:
            pending: 未実行の数。
            success: 成功の数。
            failed: 失敗の数。

        """
        self.stats_label.setText(f"結果: 未実行 {pending} | 成功 {success} | 失敗 {failed}")

    def selected_filter_modes(self) -> set[FilterMode]:
        """現在選択中のフィルタモードを返す.

        Returns:
            set[FilterMode]: 選択中のフィルタモードのセット。
        """
        selected_modes: set[FilterMode] = set()
        for mode, checkbox in self._mode_checkboxes.items():
            if checkbox.isChecked():
                selected_modes.add(mode)
        return selected_modes
