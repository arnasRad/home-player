import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImageReader

from .artwork import import_artwork
from .browse import catalog_snapshot, search
from .catalog import media_id
from .indexing import IndexSignals, index_library


class LibraryService(QObject):
    changed = Signal()
    scan_idle = Signal()

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.repository = repository
        self.ids = {}
        self.scanning = False
        self.scan_again = None
        self.scan_error = ""
        self.cancel = threading.Event()
        self.index_signals = IndexSignals(self)
        self.index_signals.changed.connect(self.changed)
        self.index_signals.finished.connect(self.index_finished)

    def snapshot(self):
        return {**catalog_snapshot(self.repository, self.resolve),
                "scanning": self.scanning, "scanError": self.scan_error}

    def search(self, query):
        return search(self.repository, query)

    def resolve(self, row):
        identifier = media_id(row["path"])
        self.ids[identifier] = row["path"]
        return identifier

    def find(self, identifier):
        path = self.ids.get(identifier)
        return self.repository.get(path) if path else None

    def path(self, identifier):
        row = self.find(identifier)
        if row is None:
            raise ValueError("This library item is unavailable.")
        return row["path"]

    def artwork(self, identifier, variant="normal"):
        if identifier.startswith("collection-"):
            key = identifier.removeprefix("collection-")
            candidates = [row["artwork"] for row in self.repository.collections.list() if str(row["id"]) == key]
        else:
            row = self.find(identifier)
            artwork = row.get("artwork") if row else None
            if artwork and variant == "hero":
                size = QImageReader(artwork).size()
                artwork = artwork if size.width() > size.height() else None
            candidates = [artwork, row.get("thumbnail")] if row else []
        root = self.repository.directory
        for candidate in filter(None, candidates):
            path = Path(candidate).resolve()
            if path.is_relative_to(root) and path.is_file():
                return path
        return None

    def scan(self, *, full=True):
        if self.scanning:
            self.scan_again = bool(self.scan_again) or full
            return
        self.scanning = True
        self.scan_error = ""
        threading.Thread(target=index_library, args=(self.repository.directory, self.cancel,
                                                     self.index_signals, full),
                         name="home-player-index", daemon=True).start()
        self.changed.emit()

    def index_finished(self, message):
        self.scanning = False
        self.scan_error = message
        if self.scan_again is not None:
            full, self.scan_again = self.scan_again, None
            self.scan(full=full)
        else:
            self.scan_idle.emit()
            self.changed.emit()

    def set_root(self, path, category):
        path = Path(path).absolute()
        if not path.is_dir() or category not in ("video", "audio", "both"):
            raise ValueError("Choose a valid library folder and category.")
        self.repository.set_root(str(path), category)
        show_music = category == "audio" and not self.repository.has_video_library()
        self.scan()
        return show_music

    def remove_root(self, path):
        self.repository.remove_root(path)
        self.changed.emit()

    def import_paths(self, paths, identifiers):
        return [str(Path(path).absolute()) for path in paths] + [self.path(identifier) for identifier in identifiers]

    def import_videos(self, paths, identifiers):
        result = self.repository.add_videos(self.import_paths(paths, identifiers))
        if result[0]:
            self.scan(full=False)
        else:
            self.changed.emit()
        return result

    def remove_video(self, identifier):
        self.repository.remove_imported_video(self.path(identifier))
        self.changed.emit()

    def edit_details(self, identifier, changes):
        path = self.path(identifier)
        fields = {**self.repository.get(path), **changes}
        if not fields["title"] or not fields["title"].strip():
            raise ValueError("Enter a display title.")
        if fields["series"] and (fields["season"] is None or fields["episode"] is None):
            raise ValueError("Enter the season and episode for this series.")
        if "series" in changes and not changes["series"]:
            changes = {**changes, "season": None, "episode": None}
        if changes.get("artwork"):
            artwork = import_artwork(self.repository.directory, changes["artwork"])
            changes = {**changes, "artwork": artwork}
        self.repository.metadata.save_edits(path, changes)
        self.changed.emit()

    def close(self):
        self.cancel.set()
