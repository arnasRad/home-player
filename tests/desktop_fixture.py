import os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from backend.home_player.desktop.controller import DesktopController
from backend.home_player.library.service import LibraryService


class ControllerWindow(QWidget):
    modal_active = False

    def __init__(self):
        super().__init__()
        self.surface = QWidget(self)


class ControllerFixture:
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def open_controller(self, directory):
        window = ControllerWindow()
        with patch.object(LibraryService, "scan") as scan:
            controller = DesktopController(directory, window, Path(directory) / "downloads")
        controller.library.scan = scan
        self.addCleanup(window.close)
        self.addCleanup(self.close_controller, controller)
        return controller

    @staticmethod
    def close_controller(controller):
        if not getattr(controller, "_closed_by_test", False):
            controller.close()
            controller._closed_by_test = True
