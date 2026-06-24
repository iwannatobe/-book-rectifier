"""Kivy 主循环 ↔ asyncio 桥接

Kivy 的主循环不是 asyncio；如果只 `loop.create_task(coro)` 而不运行 loop，
coroutine 永远不会被调度。本模块在后台线程跑一个独立的 asyncio 循环，
让 async 任务真正执行。回调通过 Clock.schedule_once 投回 Kivy 主线程。
"""

from __future__ import annotations

import asyncio
import threading
from functools import partial
from typing import Awaitable, Callable, TypeVar

from kivy.clock import Clock
from kivy.logger import Logger


T = TypeVar("T")


# ——— 后台 asyncio loop ———

_loop: asyncio.AbstractEventLoop | None = None
_loop_thread: threading.Thread | None = None
_loop_ready = threading.Event()


def _ensure_loop() -> asyncio.AbstractEventLoop:
    """获取（或创建并启动）后台 asyncio 循环"""
    global _loop, _loop_thread
    if _loop is not None and _loop.is_running():
        return _loop

    _loop = asyncio.new_event_loop()

    def _runner():
        asyncio.set_event_loop(_loop)
        _loop_ready.set()
        Logger.info("asyncio_bridge: 后台 loop 已启动")
        _loop.run_forever()
        Logger.info("asyncio_bridge: 后台 loop 已停止")

    _loop_thread = threading.Thread(target=_runner, daemon=True, name="asyncio-bridge")
    _loop_thread.start()
    _loop_ready.wait(timeout=2.0)
    return _loop


def run_async(
    coro: Awaitable[T],
    on_done: Callable[[T], None] | None = None,
    on_error: Callable[[Exception], None] | None = None,
) -> asyncio.Task:
    """从 Kivy 主线程启动一个 asyncio 协程

    回调通过 Clock.schedule_once 投递到主线程，可安全操作 Kivy 控件。

    Args:
        coro: 要执行的协程
        on_done: 成功回调（在主线程执行）
        on_error: 异常回调（在主线程执行）

    Returns:
        asyncio.Task 对象（外部可用于取消）
    """
    def _done(task: asyncio.Task) -> None:
        try:
            result = task.result()
        except Exception as e:  # noqa: BLE001
            Logger.warning("asyncio_bridge: 任务异常: %s", e)
            if on_error:
                Clock.schedule_once(lambda dt: on_error(e), 0)
            return
        if on_done:
            Clock.schedule_once(lambda dt: on_done(result), 0)

    loop = _ensure_loop()
    # 从主线程调用 loop.call_soon_threadsafe，把 task 创建调度到后台线程
    task_holder: list[asyncio.Task] = []

    def _create():
        task = loop.create_task(coro)
        task.add_done_callback(_done)
        task_holder.append(task)

    loop.call_soon_threadsafe(_create)
    # 阻塞拿 task（实际会很快完成）
    while not task_holder:
        pass
    return task_holder[0]


def schedule_progress(callback: Callable, *args) -> None:
    """将任意回调投递到 Kivy 主线程"""
    Clock.schedule_once(partial(callback, *args), 0)
