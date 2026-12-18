from ..library.catalog import media_id
from .worker import PreparationWorker


class PreparationService:
    def __init__(self, library, parent=None):
        self.library = library
        self.repository = library.repository.preparation
        self.worker = PreparationWorker(library.repository, parent)

    def snapshot(self):
        return {
            "rows": [{"id": media_id(row["path"]), "title": row["title"], "state": row["state"],
                      "message": row["message"]} for row in self.repository.rows()],
            "counts": self.repository.counts(), "owns": self.worker.owns_queue, "paused": self.worker.paused,
            "error": self.worker.error, "active": self.worker.batch is not None,
        }

    def require_owner(self):
        if not self.worker.owns_queue:
            raise ValueError("Another Home Player window is handling preparation.")

    def prepare_existing(self):
        self.require_owner()
        self.repository.queue_existing()
        self.worker.start_next()
        self.library.changed.emit()

    def prepare_download(self, identifier):
        self.require_owner()
        self.repository.queue_download(self.library.path(identifier))
        self.worker.start_next()
        self.library.changed.emit()

    def answer(self, identifier, hint):
        self.require_owner()
        self.repository.answer(self.library.path(identifier), hint.strip())
        self.worker.start_next()
        self.library.changed.emit()

    def resume(self):
        self.require_owner()
        self.worker.resume()

    def retry_failed(self):
        self.require_owner()
        self.repository.retry_failed()
        self.worker.resume()
