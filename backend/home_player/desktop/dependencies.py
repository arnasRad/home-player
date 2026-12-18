from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request

if TYPE_CHECKING:
    from .controller import DesktopController
    from .dispatcher import GuiDispatcher


@dataclass(frozen=True)
class DesktopRuntime:
    services: "DesktopController"
    dispatcher: "GuiDispatcher"


async def get_runtime(request: Request) -> DesktopRuntime:
    return request.app.state.runtime


RuntimeDep = Annotated[DesktopRuntime, Depends(get_runtime)]
