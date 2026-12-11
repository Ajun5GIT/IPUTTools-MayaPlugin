"""複数のMaya編集をまとめ、途中失敗時は変更した分だけを戻す。"""
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass

import maya.cmds as cmds


@dataclass
class EditTransaction:
    """空のチャンクで以前のユーザー操作をUndoしないための変更記録。"""
    changed: bool = False


@contextmanager
def undo_transaction(name: str, rollback: Callable[[], None]) -> Generator[EditTransaction, None, None]:
    """記録を必ず閉じ、例外が起きた場合は実際の変更がある時だけ戻す。

    Args:
        name: MayaのUndo表示名。
        rollback: 編集側の通知を抑制してUndoする処理。

    Yields:
        変更した操作の直後にchangedをTrueにするための記録。
    """
    transaction = EditTransaction()
    failed = False
    cmds.undoInfo(openChunk=True, chunkName=name)
    try:
        yield transaction
    except Exception:
        failed = True
        raise
    finally:
        cmds.undoInfo(closeChunk=True)
        if failed and transaction.changed:
            rollback()
