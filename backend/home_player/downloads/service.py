from pathlib import Path

from .queue import DownloadQueue, transfer_text
from .sources import youtube_id

from ..library.catalog import media_id


class DownloadService:
    def __init__(self, library, directory, parent):
        self.queue = DownloadQueue(library, parent, output_directory=directory)

    def snapshot(self):
        queue = self.queue
        rows = []
        for row in queue.rows():
            active = row["id"] == queue.active
            progress = transfer_text(queue.progress) if active else ("", "", "")
            path = row["path"]
            available = bool(path and Path(path).is_file())
            known = queue.library.get(path) if path else None
            memberships = [entry[0] for entry in queue.library.db.execute(
                "SELECT collection FROM tracks WHERE path = ? UNION "
                "SELECT collection FROM download_collections WHERE job = ? ORDER BY collection", (path, row["id"]))]
            rows.append({
                "id": row["id"], "title": row["title"] or (queue.progress.get("title") if active else None)
                or row["video_id"], "audio": bool(row["audio"]),
                "state": "cancelling" if active and queue.cancel.is_set() else row["state"],
                "error": row["error"], "progress": progress,
                "media": media_id(path) if known else None,
                "available": available, "collections": memberships,
            })
        return {"rows": rows, "paused": queue.paused and bool(queue.pending), "owns": queue.owns_queue}

    def require_owner(self):
        if not self.queue.owns_queue:
            raise ValueError("Downloads are managed by another Home Player window.")

    def enqueue(self, links, audio, collection):
        self.require_owner()
        lines = [(index, text.strip()) for index, text in enumerate(links.splitlines(), 1) if text.strip()]
        keys = [youtube_id(text) for _, text in lines]
        invalid = [str(index) for (index, _), key in zip(lines, keys) if key is None]
        if invalid:
            raise ValueError("Enter a specific YouTube video link on line " + ", ".join(invalid) + ".")
        if keys:
            self.queue.enqueue(keys, audio, collection)

    def resume(self):
        self.require_owner()
        self.queue.resume()

    def retry(self, identifier):
        self.require_owner()
        self.queue.retry(identifier)

    def cancel(self, identifier):
        self.require_owner()
        self.queue.cancel_job(identifier)
