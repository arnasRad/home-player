"""Shared scanning and local metadata indexing for both desktop entry points."""

import logging
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .repository import LibraryRepository, enrich


class IndexSignals(QObject):
    changed = Signal()
    finished = Signal(str)


def index_library(directory, cancel, signals, scan):
    library = None
    failed = []
    try:
        library = LibraryRepository(directory)
        if scan:
            for root in library.roots():
                if cancel.is_set():
                    return
                if library.scan_root(root["path"], root["category"], cancel):
                    failed.append(Path(root["path"]).name or root["path"])
                signals.changed.emit()
            library.scan_imported_files(cancel)
        pending = library.pending_enrichment()
        last_update = time.monotonic()
        for row in pending:
            if cancel.is_set():
                return
            enrich(library, row)
            if time.monotonic() - last_update > 0.75:
                last_update = time.monotonic()
                signals.changed.emit()
    except Exception:
        logging.exception("Library indexing failed")
        if not cancel.is_set():
            signals.finished.emit("Library scan stopped. See the terminal for details.")
    else:
        if not cancel.is_set():
            message = f"Some folders could not be read: {', '.join(failed)}" if failed else ""
            signals.finished.emit(message)
    finally:
        if library is not None:
            library.close()
