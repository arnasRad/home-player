import asyncio
import threading
from concurrent.futures import Future
from typing import Callable, TypeVar

from fastapi import HTTPException
from PySide6.QtCore import QObject, Signal, Slot


Result = TypeVar("Result")


class GuiDispatcher(QObject):
    requested = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.requested.connect(self.run)
        self.stopping = threading.Event()

    @Slot(object, object)
    def run(self, action, future):
        if future.set_running_or_notify_cancel():
            try:
                if self.stopping.is_set():
                    raise HTTPException(503, detail="Home Player is closing.")
                future.set_result(action())
            except Exception as error:
                future.set_exception(error)

    async def call(self, operation: Callable[[], Result]) -> Result:
        if self.stopping.is_set():
            raise HTTPException(503, detail="Home Player is closing.")
        future = Future()
        self.requested.emit(operation, future)
        try:
            return await asyncio.wrap_future(future)
        except (ValueError, RuntimeError, OSError) as error:
            raise HTTPException(400, detail=str(error)) from error
