import logging
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer, QUrl, Qt
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget

from ..downloads.sources import download_directory

from .appearance import PageTheme
from .bridge import DesktopBridge
from .controller import DesktopController
from .server import DesktopServer


logger = logging.getLogger(__name__)


class AppRequests(QWebEngineUrlRequestInterceptor):
    def __init__(self, origin, token, parent):
        super().__init__(parent)
        self.origin = QUrl(origin)
        self.token = token.encode("ascii")

    def interceptRequest(self, request):
        url = request.requestUrl()
        if (url.scheme(), url.host(), url.port()) == ("http", self.origin.host(), self.origin.port()):
            request.setHttpHeader(b"X-Home-Player-Session", self.token)
        else:
            request.block(True)


class DesktopWindow(QMainWindow):
    def __init__(self, directory, app_dir):
        super().__init__()
        self.setWindowTitle("Home Player")
        self.setMinimumSize(780, 560)
        self.resize(1160, 780)
        if not (Path(app_dir) / "frontend/dist/index.html").is_file():
            raise RuntimeError("Build the React frontend before launching Home Player.")
        central = QWidget(self)
        self.setCentralWidget(central)
        self.view = QWebEngineView(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.surface = QWidget(central)
        self.surface.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.surface.setMouseTracking(True)
        self.pointer = None
        self.surface.setStyleSheet("background: black")
        self.surface.hide()
        self.setAcceptDrops(True)
        # Qt 6 renders web content through Qt Quick items. An application-wide Python event
        # filter would wrap those internal objects and recurse, so watch the widget tree instead.
        self.watched = set()
        self.watch(self)
        self.was_maximized = False
        self.drag_open = False
        self.web_modal_active = False
        self.closing = False

        marker = directory / "migration-preview"
        isolated = marker.is_file()
        output = directory / "downloads" if isolated else download_directory(app_dir)
        self.controller = DesktopController(directory, self, output)
        if marker.is_file() and marker.read_text().strip() == "copy":
            self.controller.preparation.worker.paused = True
        if not isolated and (not self.controller.preparation.worker.owns_queue
                             or not self.controller.downloads.queue.owns_queue):
            self.controller.close()
            raise RuntimeError("Close the existing Home Player before opening this library.")
        self.bridge = DesktopBridge(self, self.controller)
        self.controller.changed.connect(self.bridge.changed)
        self.server = DesktopServer(app_dir, self.controller)
        self.profile = QWebEngineProfile(self)
        self.interceptor = AppRequests(self.server.origin, self.server.token, self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        page = QWebEnginePage(self.profile, self.view)
        self.channel = QWebChannel(page)
        self.channel.registerObject("desktop", self.bridge)
        page.setWebChannel(self.channel)
        self.theme = PageTheme(page, self.controller.settings)
        self.controller.changed.connect(self.theme.apply)
        self.view.setPage(page)
        self.server.start()
        self.startup_timeout = time.monotonic() + 10
        QTimer.singleShot(0, self.load_when_ready)
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def load_when_ready(self):
        if self.server.server.started:
            self.view.load(QUrl(self.server.origin))
        elif time.monotonic() < self.startup_timeout and self.server.thread.is_alive():
            QTimer.singleShot(30, self.load_when_ready)
        else:
            self.statusBar().showMessage("The local Home Player service did not start.")

    @property
    def modal_active(self):
        return self.web_modal_active or QApplication.activeModalWidget() is not None

    def tick(self):
        self.controller.playback.tick()
        self.bridge.playback.emit(self.controller.playback.snapshot())

    def watch(self, widget):
        for item in (widget, *widget.findChildren(QWidget)):
            if item not in self.watched:
                self.watched.add(item)
                item.installEventFilter(self)
                item.destroyed.connect(lambda _=None, item=item: self.watched.discard(item))

    def eventFilter(self, widget, event):
        kind = event.type()
        if kind == QEvent.Type.ChildAdded and isinstance(event.child(), QWidget):
            self.watch(event.child())
            return super().eventFilter(widget, event)
        if widget is self.surface and kind == QEvent.Type.MouseMove:
            # Showing or hiding the controls moves window edges under a still pointer. Ignore that.
            position = event.globalPosition().toPoint()
            if position != self.pointer:
                self.pointer = position
                self.bridge.videoPointer.emit()
            return True
        if (widget is self.surface and kind == QEvent.Type.MouseButtonDblClick
                and event.button() == Qt.MouseButton.LeftButton):
            self.bridge.fullscreen()
            return True
        events = (QEvent.Type.DragEnter, QEvent.Type.DragMove, QEvent.Type.DragLeave, QEvent.Type.Drop)
        if kind not in events or not isinstance(widget, QWidget) or widget.window() is not self:
            return super().eventFilter(widget, event)
        if kind == QEvent.Type.DragLeave:
            if self.drag_open:
                self.end_drag()
            return False
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if not paths:
            return False
        position = widget.mapTo(self, event.position().toPoint())
        collection = self.bridge.drag_target(position)
        near_rail = position.x() <= 38
        logger.debug("Local desktop drag event %s at (%s, %s), collection %s",
                     kind, position.x(), position.y(), collection)
        if kind == QEvent.Type.Drop:
            self.end_drag()
            if collection is None:
                event.ignore()
                return True
            self.bridge.dropped.emit(paths, collection)
        elif near_rail and not self.drag_open:
            self.drag_open = True
            self.bridge.railDrag.emit(True)
        event.setDropAction(Qt.DropAction.CopyAction if collection is not None or near_rail else Qt.DropAction.IgnoreAction)
        event.accept()
        return True

    def end_drag(self):
        self.drag_open = False
        self.bridge.railDrag.emit(False)

    def showFullScreen(self):
        # QWidget.showFullScreen() forgets that the window was maximized.
        self.was_maximized = self.isMaximized()
        super().showFullScreen()

    def showNormal(self):
        """Leave full screen, returning to a maximized window if that is where it started."""
        if self.was_maximized:
            self.showMaximized()
        else:
            super().showNormal()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "bridge"):
            self.bridge.playback.emit(self.controller.playback.snapshot())

    def closeEvent(self, event):
        if self.closing:
            event.accept()
            return
        self.closing = True
        for item in list(self.watched):
            try:
                item.removeEventFilter(self)
            except RuntimeError:
                pass  # The widget was already deleted.
        self.watched.clear()
        self.timer.stop()
        self.view.stop()
        self.view.setPage(None)
        self.server.close()
        self.controller.close()
        event.accept()
