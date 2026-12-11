from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from maya import cmds, mel

from IPUTToolsManager.logs import ManagerLog
from IPUTToolsManager.tool_base import ToolBase


class ShelfManager:
    """IPUT Tools shelf の作成、保存、旧 UI 掃除を担当する。"""

    shelf_name: ClassVar[str] = "IPUTToolsShelf"
    shelf_label: ClassVar[str] = "IPUT Tools"
    managed_shelf_tokens: ClassVar[tuple[str, ...]] = ("iput_tools_menu", "IPUTToolsManager", "IPUT Tools", "IPUTTools")
    legacy_shelf_names: ClassVar[tuple[str, ...]] = ("IPUTTools", "IPUT_Tools", "IPUT Tools", "IPUTToolsShelf")
    shelf_button_width: ClassVar[int] = 56

    def create_shelf(self, tools: list[type[ToolBase]], by_category: dict[str, list[type[ToolBase]]], category_labels: list[str]) -> str | None:
        """現在の登録ツールから shelf を作り直し、旧版の残骸や保存済み重複を取り除く。

        Args:
            tools: 登録済みツールクラス一覧。
            by_category: カテゴリごとにまとめたツールクラス一覧。
            category_labels: 表示順に並んだカテゴリ名。

        Returns:
            str | None: 作成した shelf 名。Maya の shelf 親 UI が未生成の場合は None。
        """
        top = self.shelf_top_level()
        if not top:
            return None

        self._reset_managed_shelf(top)
        self._remove_legacy_shelf_items(top)
        shelf = self._create_empty_managed_shelf(top)
        cmds.shelfTabLayout(top, edit=True, tabLabel=(shelf, self.shelf_label))
        cmds.shelfTabLayout(top, edit=True, selectTab=shelf)
        self._clear_restored_shelf_controls(shelf)

        expected_controls = self._expected_shelf_control_count(by_category, category_labels)
        created_any = False
        for category in category_labels:
            if created_any:
                self._create_shelf_separator(shelf)
            for tool_cls in by_category[category]:
                self._create_tool_button(shelf, tool_cls)
            created_any = True

        children = cmds.shelfLayout(shelf, query=True, childArray=True) or []
        ManagerLog.info(f"Shelf created with {len(tools)} tools and {len(children)} controls.")
        print(f"[IPUTTools] Shelf created with {len(tools)} tools and {len(children)} controls.")
        if len(children) == expected_controls:
            self._save_all_shelves()
            return shelf

        message = f"Shelf save skipped because controls are duplicated. expected={expected_controls}, actual={len(children)}"
        ManagerLog.warning(message)
        print(f"[IPUTTools] {message}")
        return shelf

    @staticmethod
    def shelf_top_level() -> str:
        """Maya の shelf 親 UI 名を取得し、作成先を安定して決める。

        Returns:
            str: Maya の shelfTabLayout 名。
        """
        return mel.eval("$tmp=$gShelfTopLevel")

    @classmethod
    def _create_tool_button(cls, shelf: str, tool_cls: type[ToolBase]) -> None:
        """1つのツールを shelfButton として追加し、ラベル幅と起動コマンドを揃える。

        Args:
            shelf: 追加先の shelfLayout 名。
            tool_cls: shelf に追加するツールクラス。
        """
        cmds.shelfButton(
            parent=shelf,
            label=tool_cls.shelf_text(),
            annotation=f"IPUT Tools - {tool_cls.label}\n{tool_cls.description_text()}",
            image1=tool_cls.icon_path(),
            width=cls.shelf_button_width,
            command=tool_cls.shelf_command(),
            sourceType="python",
        )

    @staticmethod
    def _create_shelf_separator(shelf: str) -> None:
        """カテゴリ区切りを追加し、ツール群の境界を見分けやすくする。

        Args:
            shelf: セパレータを追加する shelfLayout 名。
        """
        cmds.separator(parent=shelf, style="shelf", horizontal=False)

    @classmethod
    def _reset_managed_shelf(cls, top: str) -> None:
        """IPUT Tools 専用 shelf の UI と保存ファイルを破棄し、重複復元の起点を断つ。

        Args:
            top: Maya の shelfTabLayout 名。
        """
        escaped_top = top.replace("\\", "\\\\").replace('"', '\\"')
        escaped_shelf = cls.shelf_name.replace("\\", "\\\\").replace('"', '\\"')
        script = (
            f'string $top = "{escaped_top}";'
            f'string $shelf = "{escaped_shelf}";'
            'string $full = ($top + "|" + $shelf);'
            'if (`shelfLayout -exists $full`) deleteUI -layout $full;'
            'if (`shelfLayout -exists $shelf`) deleteUI -layout $shelf;'
            'string $shelfDirs = `internalVar -userShelfDir`;'
            'string $shelfArray[];'
            'string $pathSeparator = `about -win` ? ";" : ":";'
            'tokenize($shelfDirs, $pathSeparator, $shelfArray);'
            'for ($dir in $shelfArray) {'
            'string $fileName = ($dir + "shelf_" + $shelf + ".mel");'
            'if (`file -q -exists $fileName`) sysFile -delete $fileName;'
            '}'
        )
        try:
            mel.eval(script)
        except RuntimeError as exc:
            ManagerLog.warning("Managed shelf reset failed.", str(exc))
            print(f"[IPUTTools] Managed shelf reset failed: {exc}")
        except TypeError as exc:
            ManagerLog.warning("Managed shelf reset failed.", str(exc))
            print(f"[IPUTTools] Managed shelf reset failed: {exc}")

    @classmethod
    def _create_empty_managed_shelf(cls, top: str) -> str:
        """IPUT Tools 専用 shelf を空のタブとして作り直す。

        Args:
            top: Maya の shelfTabLayout 名。

        Returns:
            str: 新しく作成した shelfLayout 名。
        """
        cls._delete_saved_shelf_file()
        old_shelf = cls._find_shelf(top, cls.shelf_name)
        temp_shelf = ""
        if old_shelf is not None:
            old_count = cls._shelf_child_count(old_shelf)
            print(f"[IPUTTools] Rebuilding shelf: old={old_shelf}, controls={old_count}")
            temp_shelf = cls._create_temporary_shelf(top)
            cmds.shelfTabLayout(top, edit=True, selectTab=temp_shelf)
            cls._delete_shelf_layout(old_shelf)
            remaining = cls._find_shelf(top, cls.shelf_name)
            if remaining is not None:
                cls._delete_shelf_with_mel(top, remaining)
            cls._raise_if_shelf_remains(top, temp_shelf)

        shelf = cmds.shelfLayout(cls.shelf_name, parent=top)
        cls._clear_restored_shelf_controls(shelf)
        print(f"[IPUTTools] Recreated shelf: {shelf}")
        if temp_shelf and cls._ui_exists(temp_shelf):
            cls._delete_shelf_layout(temp_shelf)
        return shelf

    @classmethod
    def _raise_if_shelf_remains(cls, top: str, temp_shelf: str) -> None:
        """削除後も管理 shelf が残る場合に詳細を残して処理を止める。

        Args:
            top: Maya の shelfTabLayout 名。
            temp_shelf: 削除対象から選択を外すための一時 shelf 名。
        """
        remaining = cls._find_shelf(top, cls.shelf_name)
        if remaining is None:
            return
        remaining_count = cls._shelf_child_count(remaining)
        message = f"Managed shelf could not be deleted: {remaining}"
        details = f"remaining controls: {remaining_count}"
        ManagerLog.warning(message, details)
        print(f"[IPUTTools] {message}. {details}")
        if temp_shelf and cls._ui_exists(temp_shelf):
            cls._delete_shelf_layout(temp_shelf)
        raise RuntimeError(f"{message}. {details}")

    @classmethod
    def _clear_restored_shelf_controls(cls, shelf: str) -> None:
        """Maya が自動復元した子 UI を、ツール追加前に空へ戻す。

        Args:
            shelf: 初期化対象の shelfLayout 名。
        """
        restored_count = cls._shelf_child_count(shelf)
        if not restored_count:
            return
        print(f"[IPUTTools] Clearing restored shelf controls: {restored_count}")
        cls._clear_shelf_until_empty(shelf)
        cleared_count = cls._shelf_child_count(shelf)
        if not cleared_count:
            return
        message = f"Restored shelf controls could not be cleared: {shelf}"
        details = f"remaining controls: {cleared_count}"
        ManagerLog.warning(message, details)
        print(f"[IPUTTools] {message}. {details}")
        raise RuntimeError(f"{message}. {details}")

    @classmethod
    def _create_temporary_shelf(cls, top: str) -> str:
        """削除対象 shelf から選択を外すための一時 shelf を作成する。

        Args:
            top: Maya の shelfTabLayout 名。

        Returns:
            str: 作成した一時 shelfLayout 名。
        """
        base_name = f"{cls.shelf_name}_RebuildTemp"
        existing = cls._find_shelf(top, base_name)
        if existing is not None:
            cls._delete_shelf_layout(existing)
        return cmds.shelfLayout(base_name, parent=top)

    @classmethod
    def _delete_shelf_with_mel(cls, top: str, shelf: str) -> None:
        """Python の deleteUI で残った shelf を MEL 側の手段で取り除く。

        Args:
            top: Maya の shelfTabLayout 名。
            shelf: 削除対象の shelfLayout 名。
        """
        shelf_name = cls._ui_short_name(shelf)
        for target in (f"{top}|{shelf_name}", shelf_name):
            escaped_target = target.replace("\\", "\\\\").replace('"', '\\"')
            try:
                mel.eval(f'deleteUI -layout "{escaped_target}"')
            except RuntimeError as exc:
                ManagerLog.warning(f"Managed shelf MEL delete failed: {target}", str(exc))
            except TypeError as exc:
                ManagerLog.warning(f"Managed shelf MEL delete failed: {target}", str(exc))

    @classmethod
    def _delete_saved_shelf_file(cls) -> None:
        """ユーザー prefs の保存済み IPUT Tools shelf ファイルを削除する。"""
        shelf_dirs = cmds.internalVar(userShelfDir=True) or ""
        path_separator = ";" if cmds.about(win=True) else ":"
        for shelf_dir in shelf_dirs.split(path_separator):
            if not shelf_dir:
                continue
            path = Path(shelf_dir) / f"shelf_{cls.shelf_name}.mel"
            try:
                if path.exists():
                    path.unlink()
            except OSError as exc:
                ManagerLog.warning(f"Saved shelf file could not be deleted: {path}", str(exc))

    @staticmethod
    def _shelf_child_count(shelf: str) -> int:
        """指定 shelf の子 UI 数を取得し、削除や再作成の成否を診断できるようにする。

        Args:
            shelf: 確認対象の shelfLayout 名。

        Returns:
            int: 子 UI 数。shelf が存在しない場合は 0。
        """
        try:
            if not cmds.shelfLayout(shelf, exists=True):
                return 0
            children = cmds.shelfLayout(shelf, query=True, childArray=True) or []
            return len(children)
        except RuntimeError:
            return 0
        except TypeError:
            return 0

    @classmethod
    def _find_shelf(cls, top: str, shelf_name: str) -> str | None:
        """親 shelfTabLayout から短縮名が一致する shelfLayout を探す。

        Args:
            top: Maya の shelfTabLayout 名。
            shelf_name: 探す shelfLayout 短縮名。

        Returns:
            str | None: 見つかった shelfLayout 名。見つからない場合は None。
        """
        shelves = cmds.shelfTabLayout(top, query=True, childArray=True) or []
        for shelf in shelves:
            if cls._ui_short_name(shelf) == shelf_name:
                return cls._shelf_ui_name(top, shelf)
        if cmds.shelfLayout(shelf_name, exists=True):
            return shelf_name
        return None

    @classmethod
    def _clear_shelf_until_empty(cls, shelf: str) -> None:
        """shelfLayout の子 UI を複数回確認しながら削除する。

        Args:
            shelf: 初期化する shelfLayout 名。
        """
        previous_count = -1
        for _ in range(10):
            cls._clear_shelf_with_mel(shelf)
            children = cmds.shelfLayout(shelf, query=True, childArray=True) or []
            if not children:
                return
            if len(children) == previous_count:
                message = f"Shelf could not be fully cleared: {shelf}"
                details = f"remaining controls: {len(children)}"
                ManagerLog.warning(message, details)
                print(f"[IPUTTools] {message}. {details}")
                return
            previous_count = len(children)
            for child in children:
                cls._delete_shelf_child(cls._child_ui_name(shelf, child))

    @staticmethod
    def _clear_shelf_with_mel(shelf: str) -> None:
        """MEL の childArray と deleteUI を使い、Python 側で消えない子 UI も削除する。

        Args:
            shelf: 初期化する shelfLayout 名。
        """
        escaped_shelf = shelf.replace("\\", "\\\\").replace('"', '\\"')
        script = (
            f'string $shelf = "{escaped_shelf}";'
            'string $children[] = `shelfLayout -q -childArray $shelf`;'
            'for ($child in $children) {'
            'string $ui = $child;'
            'if (!`gmatch $child "*|*"`) $ui = ($shelf + "|" + $child);'
            'if (`control -exists $ui` || `layout -exists $ui`) deleteUI $ui;'
            'else if (`control -exists $child` || `layout -exists $child`) deleteUI $child;'
            '}'
        )
        try:
            mel.eval(script)
        except RuntimeError as exc:
            ManagerLog.warning(f"Shelf MEL cleanup failed: {shelf}", str(exc))
        except TypeError as exc:
            ManagerLog.warning(f"Shelf MEL cleanup failed: {shelf}", str(exc))

    @staticmethod
    def _expected_shelf_control_count(by_category: dict[str, list[type[ToolBase]]], category_labels: list[str]) -> int:
        """現在のカテゴリ構成から、正常な shelf 子 UI 数を算出する。

        Args:
            by_category: カテゴリ名をキーにしたツール一覧。
            category_labels: 表示順に並んだカテゴリ名。

        Returns:
            int: ツールボタンとカテゴリセパレータを合わせた期待 UI 数。
        """
        category_count = 0
        tool_count = 0
        for category in category_labels:
            tools = by_category[category]
            if not tools:
                continue
            category_count += 1
            tool_count += len(tools)
        if category_count <= 1:
            return tool_count
        return tool_count + category_count - 1

    @staticmethod
    def _save_all_shelves() -> None:
        """Maya の shelf 保存処理を呼び出し、作り直した shelf を prefs に反映する。"""
        try:
            mel.eval("saveAllShelves $gShelfTopLevel")
        except RuntimeError as exc:
            ManagerLog.warning("Shelf settings could not be saved.", str(exc))
        except TypeError as exc:
            ManagerLog.warning("Shelf settings could not be saved.", str(exc))

    def _remove_legacy_shelf_items(self, top: str) -> None:
        """旧版や別フォルダ版が残した IPUT Tools 由来の shelf UI を削除する。

        Args:
            top: Maya の shelfTabLayout 名。
        """
        shelves = cmds.shelfTabLayout(top, query=True, childArray=True) or []
        for shelf in shelves:
            shelf = self._shelf_ui_name(top, shelf)
            if not cmds.shelfLayout(shelf, exists=True):
                continue
            removed_any = self._remove_legacy_shelf_children(shelf)
            self._delete_empty_legacy_shelf(shelf, removed_any)

    def _remove_legacy_shelf_children(self, shelf: str) -> bool:
        """管理対象 shelf は全削除し、他 shelf では旧 IPUT Tools ボタンだけを削除する。

        Args:
            shelf: 掃除対象の shelfLayout 名。

        Returns:
            bool: 何か削除した場合は True。
        """
        children = cmds.shelfLayout(shelf, query=True, childArray=True) or []
        if self._is_legacy_shelf_name(shelf):
            for child in children:
                self._delete_shelf_child(self._child_ui_name(shelf, child))
            return bool(children)

        removed_any = False
        for child in children:
            child_ui = self._child_ui_name(shelf, child)
            if not self._is_legacy_shelf_child(child_ui):
                continue
            self._delete_shelf_child(child_ui)
            removed_any = True
        return removed_any

    def _is_legacy_shelf_child(self, child: str) -> bool:
        """shelf 子 UI が IPUT Tools 由来か判定し、旧版の残骸だけを安全に消す。

        Args:
            child: 判定対象の shelf 子 UI 名。

        Returns:
            bool: IPUT Tools が作った可能性が高い shelf 子 UI なら True。
        """
        ui_type = cmds.objectTypeUI(child)
        if ui_type != "shelfButton":
            return False

        values = self._shelf_button_identity_values(child)
        for value in values:
            for token in self.managed_shelf_tokens:
                if token in value:
                    return True
        return False

    @staticmethod
    def _shelf_button_identity_values(child: str) -> list[str]:
        """shelf button の由来判定に使う文字列を Maya から取得する。

        Args:
            child: 調査対象の shelfButton 名。

        Returns:
            list[str]: 取得できた command、annotation、docTag、label。
        """
        values: list[str] = []
        query_flags = ("command", "annotation", "docTag", "label")
        for flag_name in query_flags:
            try:
                value = cmds.shelfButton(child, query=True, **{flag_name: True})
            except RuntimeError:
                continue
            except TypeError:
                continue
            if isinstance(value, str):
                values.append(value)
        return values

    def _delete_empty_legacy_shelf(self, shelf: str, removed_any: bool) -> None:
        """中身が空になった旧 IPUT Tools shelf タブを削除する。

        Args:
            shelf: 判定対象の shelfLayout 名。
            removed_any: この掃除処理で子 UI を削除したかどうか。
        """
        if not removed_any and not self._is_legacy_shelf_name(shelf):
            return
        children = cmds.shelfLayout(shelf, query=True, childArray=True) or []
        if children:
            return
        self._delete_shelf_layout(shelf)

    @classmethod
    def _delete_shelf_child(cls, child: str) -> bool:
        """shelf の子 UI を削除し、Maya の UI 種別差で通常削除が効かない場合も処理する。

        Args:
            child: 削除対象の shelf 子 UI 名。

        Returns:
            bool: 削除後に UI が存在しなければ True。
        """
        candidates = cls._ui_name_candidates(child)
        errors: list[str] = []
        for candidate in candidates:
            cls._delete_ui(candidate, "control", errors)
            if not cls._ui_exists(child):
                return True
            cls._delete_ui(candidate, "", errors)
            if not cls._ui_exists(child):
                return True

        if not cls._ui_exists(child):
            return True
        ManagerLog.warning(f"Shelf child could not be deleted: {child}", "\n".join(errors))
        print(f"[IPUTTools] Shelf child could not be deleted: {child}")
        return False

    @classmethod
    def _delete_shelf_layout(cls, shelf: str) -> bool:
        """shelfLayout を削除し、Maya の deleteUI フラグ差で残るケースを避ける。

        Args:
            shelf: 削除対象の shelfLayout 名。

        Returns:
            bool: 削除後に UI が存在しなければ True。
        """
        candidates = cls._ui_name_candidates(shelf)
        errors: list[str] = []
        for candidate in candidates:
            cls._delete_ui(candidate, "layout", errors)
            if not cls._ui_exists(shelf):
                return True
            cls._delete_ui(candidate, "", errors)
            if not cls._ui_exists(shelf):
                return True

        if not cls._ui_exists(shelf):
            return True
        ManagerLog.warning(f"Shelf layout could not be deleted: {shelf}", "\n".join(errors))
        print(f"[IPUTTools] Shelf layout could not be deleted: {shelf}")
        return False

    @classmethod
    def _delete_ui(cls, ui_name: str, mode: str, errors: list[str]) -> bool:
        """指定 UI を削除し、失敗理由を呼び出し元がログ化できる形で残す。

        Args:
            ui_name: 削除対象 UI 名。
            mode: control、layout、空文字のいずれか。
            errors: 失敗理由を蓄積するリスト。

        Returns:
            bool: UI が存在しなくなった場合は True。
        """
        try:
            if mode == "control":
                cmds.deleteUI(ui_name, control=True)
            elif mode == "layout":
                cmds.deleteUI(ui_name, layout=True)
            else:
                cmds.deleteUI(ui_name)
        except RuntimeError as exc:
            errors.append(f"{ui_name} {mode}: {exc}")
        except TypeError as exc:
            errors.append(f"{ui_name} {mode}: {exc}")
        return not cls._ui_exists(ui_name)

    @classmethod
    def _ui_exists(cls, ui_name: str) -> bool:
        """Maya UI が存在するか複数の UI コマンドで確認し、名前解決差を吸収する。

        Args:
            ui_name: 確認対象 UI 名。

        Returns:
            bool: UI が存在すると判断できる場合は True。
        """
        for candidate in cls._ui_name_candidates(ui_name):
            if cls._query_ui_exists(candidate):
                return True
        return False

    @staticmethod
    def _query_ui_exists(ui_name: str) -> bool:
        """ひとつの UI 名に対して Maya の各 UI 種別存在確認を試す。

        Args:
            ui_name: 確認対象 UI 名。

        Returns:
            bool: いずれかの UI 種別で存在する場合は True。
        """
        query_commands = (cmds.control, cmds.layout, cmds.shelfLayout, cmds.shelfButton, cmds.separator)
        for query_command in query_commands:
            try:
                if query_command(ui_name, exists=True):
                    return True
            except RuntimeError:
                continue
            except TypeError:
                continue
        return False

    @classmethod
    def _ui_name_candidates(cls, ui_name: str) -> list[str]:
        """フルパスと短縮名の両方を試せる候補リストを作る。

        Args:
            ui_name: 元の UI 名。

        Returns:
            list[str]: 重複を除いた確認候補。
        """
        candidates: list[str] = []
        for candidate in (ui_name, cls._ui_short_name(ui_name)):
            if candidate in candidates:
                continue
            candidates.append(candidate)
        return candidates

    def _is_legacy_shelf_name(self, shelf: str) -> bool:
        """shelfLayout の UI 名が IPUT Tools の旧タブ名か判定する。

        Args:
            shelf: 判定対象の shelfLayout 名。

        Returns:
            bool: 旧 IPUT Tools shelf と判断できる場合は True。
        """
        if self._ui_short_name(shelf) in self.legacy_shelf_names:
            return True
        return False

    @staticmethod
    def _ui_short_name(ui_name: str) -> str:
        """Maya UI のフルパスから短縮名を取り出す。

        Args:
            ui_name: Maya UI 名。

        Returns:
            str: `|` 区切りの末尾要素。
        """
        return ui_name.rsplit("|", 1)[-1]

    @staticmethod
    def _child_ui_name(shelf: str, child: str) -> str:
        """shelfLayout の子 UI 名を削除に使えるフルパスへ揃える。

        Args:
            shelf: 親 shelfLayout 名。
            child: shelfLayout の childArray から返された子 UI 名。

        Returns:
            str: フルパス形式の子 UI 名。
        """
        if "|" in child:
            return child
        return f"{shelf}|{child}"

    @staticmethod
    def _shelf_ui_name(top: str, shelf: str) -> str:
        """shelfTabLayout の子 shelf 名を削除や child 参照に使えるフルパスへ揃える。

        Args:
            top: Maya の shelfTabLayout 名。
            shelf: shelfTabLayout の childArray から返された shelf 名。

        Returns:
            str: フルパス形式の shelfLayout 名。
        """
        if "|" in shelf:
            return shelf
        return f"{top}|{shelf}"
