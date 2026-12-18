from PySide6.QtCore import QObject, QTimer, Signal

from ..collections.service import CollectionService
from ..downloads.service import DownloadService
from ..library.repository import LibraryRepository
from ..library.service import LibraryService
from ..playback.service import PlaybackService
from ..preparation.service import PreparationService
from ..settings.repository import SettingsRepository
from ..settings.service import SettingsService


class DesktopController(QObject):
    """Owns the desktop feature instances and wires their lifecycle and signals."""

    changed = Signal()

    def __init__(self, directory, window, download_directory):
        super().__init__(window)
        self.repository = LibraryRepository(directory)
        self.library = LibraryService(self.repository, self)
        preferences = SettingsRepository(directory)
        self.playback = PlaybackService(self.repository, self.library, preferences, window)
        self.collections = CollectionService(self.library)
        self.preparation = PreparationService(self.library, self)
        self.downloads = DownloadService(self.repository, download_directory, self)
        self.settings = SettingsService(preferences, self.playback)
        self.library.changed.connect(self.changed)
        self.library.scan_idle.connect(self.preparation.worker.start_next)
        self.playback.changed.connect(self.changed)
        self.preparation.worker.changed.connect(self.changed)
        self.downloads.queue.changed.connect(self.changed)
        self.downloads.queue.library_changed.connect(self.download_imported)
        QTimer.singleShot(0, self.library.scan)

    def library_snapshot(self):
        return {**self.library.snapshot(), "settings": self.settings.snapshot(),
                "preparation": self.preparation.snapshot(), "downloads": self.downloads.snapshot(),
                "players": self.playback.players()}

    def download_imported(self, thumbnail):
        if thumbnail:
            self.library.scan(full=False)
        self.changed.emit()

    def close(self):
        self.library.close()
        self.playback.close()
        self.preparation.worker.close()
        self.downloads.queue.close()
        self.repository.close()
