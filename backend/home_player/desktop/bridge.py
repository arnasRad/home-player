import os
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QRegion
from PySide6.QtWidgets import QFileDialog

from ..library.artwork import https_url


class DesktopBridge(QObject):
    changed = Signal()
    playback = Signal(dict)
    dropped = Signal(list, int)
    railDrag = Signal(bool)
    videoPointer = Signal()

    def __init__(self, window, controller):
        super().__init__(window)
        self.window = window
        self.controller = controller
        self.rectangles = []

    @Slot(dict)
    def layout(self, bounds):
        surface = self.window.surface
        rect = self.rectangle(bounds.get("video") or {})
        self.rectangles = bounds.get("drops") or []
        if rect.isEmpty():
            surface.hide()
            return
        surface.setGeometry(rect)
        # The video window sits above the page, so cut holes where page controls must show.
        visible = QRegion(surface.rect())
        for item in (bounds.get("sidebar"), *(bounds.get("covers") or [])):
            covered = self.rectangle(item or {})
            if covered.intersects(rect):
                visible -= QRegion(covered.translated(-rect.topLeft()))
        if visible == QRegion(surface.rect()):
            surface.clearMask()
        else:
            surface.setMask(visible)
        if bounds.get("idle"):
            surface.setCursor(Qt.CursorShape.BlankCursor)
        else:
            surface.unsetCursor()
        active = self.controller.playback.session.snapshot()
        surface.setVisible(active["active"] and active["mode"] == "video")
        surface.raise_()
        # Qt 6 gives the web view's renderer its own native window. QWidget.raise_() skips the
        # X11 restack when the surface is already last among its widget siblings, so raise
        # the native window directly to keep the video above the web content.
        if surface.isVisible() and surface.windowHandle():
            surface.windowHandle().raise_()

    @staticmethod
    def rectangle(rect):
        return QRect(*(round(rect.get(key, 0)) for key in ("x", "y", "width", "height")))

    @Slot(result=list)
    def chooseFiles(self):
        return QFileDialog.getOpenFileNames(self.window, "Add media files")[0]

    @Slot(result=str)
    def chooseFolder(self):
        return QFileDialog.getExistingDirectory(self.window, "Choose a library folder")

    @Slot(result=str)
    def chooseImage(self):
        return QFileDialog.getOpenFileName(self.window, "Choose artwork", "",
                                           "Images (*.jpg *.jpeg *.png *.webp *.gif)")[0]

    @Slot(result=str)
    def chooseExecutable(self):
        if os.name == "nt":
            return QFileDialog.getOpenFileName(self.window, "Choose a player executable",
                                               os.environ.get("ProgramFiles", ""), "Executables (*.exe)")[0]
        return QFileDialog.getOpenFileName(self.window, "Choose a player executable", "/usr/bin")[0]

    @Slot(str)
    def source(self, url):
        if https_url(url):
            QDesktopServices.openUrl(QUrl(url))

    @Slot(str)
    def reveal(self, identifier):
        row = self.controller.library.find(identifier)
        if row and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(row["path"]).parent))):
            self.controller.playback.session.error = "Could not open the containing folder."

    @Slot(bool)
    def setModal(self, active):
        self.window.web_modal_active = active

    @Slot()
    def fullscreen(self):
        if self.window.isFullScreen():
            self.window.showNormal()
        elif self.controller.playback.session.row:
            self.window.showFullScreen()
        self.playback.emit(self.controller.playback.snapshot())

    def drag_target(self, position):
        for target in self.rectangles:
            if self.rectangle(target).contains(QPoint(position)):
                return int(target["collection"])
        return None
