import secrets
import socket
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from PySide6.QtCore import QCoreApplication, QEventLoop, QFile, QIODevice

from .api import create_api
from .dependencies import DesktopRuntime
from .dispatcher import GuiDispatcher


class DesktopServer:
    def __init__(self, app_dir, controller):
        self.dispatcher = GuiDispatcher()
        self.token = secrets.token_urlsafe(32)
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        self.origin = f"http://127.0.0.1:{self.port}"
        app = create_api()
        app.state.runtime = DesktopRuntime(controller, self.dispatcher)

        @app.middleware("http")
        async def verify_session(request: Request, call_next):
            if (request.headers.get("host") != f"127.0.0.1:{self.port}"
                    or not secrets.compare_digest(request.headers.get("x-home-player-session", ""),
                                                  self.token)):
                return Response(status_code=403)
            return await call_next(request)

        web_channel = QFile(":/qtwebchannel/qwebchannel.js")
        if not web_channel.open(QIODevice.OpenModeFlag.ReadOnly):
            self.socket.close()
            raise RuntimeError("Qt WebChannel JavaScript is unavailable.")
        bootstrap = bytes(web_channel.readAll())
        web_channel.close()

        @app.get("/native/qwebchannel.js")
        async def channel_script():
            return Response(bootstrap, media_type="application/javascript")

        app.mount("/", StaticFiles(directory=Path(app_dir) / "frontend" / "dist", html=True))
        self.server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, ws="none", http="h11", timeout_graceful_shutdown=1))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]},
                                       name="home-player-http")

    def start(self):
        self.thread.start()

    def close(self):
        self.dispatcher.stopping.set()
        self.server.should_exit = True
        deadline = time.monotonic() + 3
        while self.thread.is_alive() and time.monotonic() < deadline:
            # Release requests that were waiting to run on the GUI thread.
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            self.thread.join(timeout=0.02)
        self.socket.close()
