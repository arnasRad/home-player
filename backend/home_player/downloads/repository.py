from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT NOT NULL, audio INTEGER NOT NULL,
    folder TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'queued', path TEXT, title TEXT,
    error TEXT NOT NULL DEFAULT '', UNIQUE(video_id, audio)
);
CREATE TABLE IF NOT EXISTS download_collections (
    job INTEGER REFERENCES downloads ON DELETE CASCADE,
    collection INTEGER REFERENCES collections ON DELETE CASCADE, PRIMARY KEY(job, collection)
);
"""

class DownloadRepository:
    def __init__(self, library):
        self.library = library
        self.db = library.db

    def recover(self):
        with self.db:
            self.db.execute("UPDATE downloads SET state = 'queued' WHERE state = 'running'")

    def get(self, key):
        return self.db.execute("SELECT * FROM downloads WHERE id = ?", (key,)).fetchone()

    @property
    def pending(self):
        return self.db.execute("SELECT COUNT(*) FROM downloads WHERE state = 'queued'").fetchone()[0]

    def rows(self):
        return self.db.execute("SELECT * FROM downloads ORDER BY id DESC").fetchall()

    def enqueue(self, keys, audio, collection, folder):
        with self.db:
            if collection is not None and not self.db.execute(
                "SELECT 1 FROM collections WHERE id = ?", (collection,),
            ).fetchone():
                raise ValueError("The destination collection is unavailable. Choose another collection.")
            for key in dict.fromkeys(keys):
                self.db.execute("""
                    INSERT OR IGNORE INTO downloads (video_id, audio, folder) VALUES (?, ?, ?)
                """, (key, audio, str(folder)))
                row = self.db.execute("SELECT * FROM downloads WHERE video_id = ? AND audio = ?",
                                      (key, audio)).fetchone()
                if collection is not None:
                    self.db.execute("""
                        INSERT OR IGNORE INTO download_collections SELECT ?, id FROM collections WHERE id = ?
                    """, (row["id"], collection))
                if row["state"] == "complete" and row["path"] and Path(row["path"]).is_file():
                    self.library.attach_download(row["id"], row["path"], audio)
                elif row["state"] in ("failed", "cancelled", "complete"):
                    self.db.execute("UPDATE downloads SET state = 'queued', error = '' WHERE id = ?", (row["id"],))

    def claim(self):
        with self.db:
            job = self.db.execute("SELECT * FROM downloads WHERE state = 'queued' ORDER BY id LIMIT 1").fetchone()
            if job is not None:
                self.db.execute("UPDATE downloads SET state = 'running' WHERE id = ?", (job["id"],))
        return job

    def complete(self, job, result, publish):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            path = publish()
            self.library.register_download(job, path, result)
            self.db.execute("UPDATE downloads SET state = 'complete', path = ?, title = ?, error = '' "
                            "WHERE id = ?", (path, result.title, job["id"]))

    def finish(self, key, state, error):
        with self.db:
            self.db.execute("UPDATE downloads SET state = ?, error = ? WHERE id = ?", (state, error, key))

    def cancel(self, key):
        with self.db:
            self.db.execute("UPDATE downloads SET state = 'cancelled' WHERE id = ? AND state = 'queued'", (key,))

    def retry(self, key):
        row = self.get(key)
        if row is None:
            raise ValueError("This download is unavailable.")
        missing = row["state"] == "complete" and (not row["path"] or not Path(row["path"]).is_file())
        if row["state"] not in ("cancelled", "failed") and not missing:
            raise ValueError("This download cannot be retried.")
        with self.db:
            self.db.execute("UPDATE downloads SET state = 'queued', error = '' WHERE id = ? "
                            "AND state IN ('cancelled', 'failed', 'complete')", (key,))
