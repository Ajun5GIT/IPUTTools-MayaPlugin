"""Qt に依存せず、分割計算を同期処理として完了させる。"""
from collections.abc import Generator
from typing import TypeVar

Result = TypeVar("Result")


def finish_steps(steps: Generator[None, None, Result]) -> Result:
    """分割計算の戻り値を取得する。呼び出し中はイベントを処理しない。

    Args:
        steps: 各区切りで None を yield し、完成品を return する計算。

    Returns:
        完成した計算結果。
    """
    while True:
        try:
            next(steps)
        except StopIteration as complete:
            return complete.value
