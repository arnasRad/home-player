import json
from pathlib import Path
from uuid import uuid4

from ..library.metadata import IN_LIBRARY, media_details


BATCH_SIZE = 5
SCHEMA = """
CREATE TABLE IF NOT EXISTS preparation (
    id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL UNIQUE REFERENCES media ON DELETE CASCADE,
    state TEXT NOT NULL DEFAULT 'queued',
    hint TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '', batch TEXT
);
CREATE TRIGGER IF NOT EXISTS queue_new_media AFTER INSERT ON media BEGIN
    INSERT INTO preparation (path) VALUES (NEW.path);
END;
"""


class PreparationRepository:
    def __init__(self, connection):
        self.db = connection

    def queue_existing(self):
        with self.db:
            return self.db.execute(f"""
                INSERT OR IGNORE INTO preparation (path)
                SELECT media.path FROM media WHERE {IN_LIBRARY}
                AND NOT EXISTS (SELECT 1 FROM youtube_details WHERE youtube_details.path = media.path)
                ORDER BY media.rowid
            """).rowcount

    def rows(self):
        rows = self.db.execute(f"""
            SELECT preparation.id, preparation.path, state, hint, message, batch,
                   title, kind, series, season, episode, artist, stamp,
                   media_details.prepared AS prepared_details, media_details.edits AS edited_details,
                   youtube_details.details AS youtube_details
            FROM preparation JOIN media USING (path)
            LEFT JOIN media_details USING (path)
            LEFT JOIN youtube_details USING (path)
            WHERE {IN_LIBRARY} ORDER BY preparation.id
        """)
        return list(map(media_details, rows))

    def counts(self):
        return dict(self.db.execute(f"""
            SELECT state, count(*) FROM preparation JOIN media USING (path)
            WHERE {IN_LIBRARY} GROUP BY state
        """))

    def queue_download(self, path):
        with self.db:
            return self.db.execute("""
                INSERT OR IGNORE INTO preparation (path)
                SELECT path FROM youtube_details WHERE path = ?
            """, (path,)).rowcount

    def recover(self):
        with self.db:
            self.db.execute("UPDATE preparation SET state = 'queued', batch = NULL "
                            "WHERE state = 'processing'")

    def retry_failed(self):
        with self.db:
            self.db.execute("UPDATE preparation SET state = 'queued', message = '' "
                            "WHERE state = 'failed'")

    def claim(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            rows = list(self.db.execute(f"""
                SELECT preparation.id, preparation.path, hint, title, kind, series, season,
                       episode, artist,
                       CASE WHEN kind = 'audio' OR (
                           NOT EXISTS (SELECT 1 FROM root_files WHERE root_files.path = media.path)
                           AND NOT EXISTS (SELECT 1 FROM imported_videos WHERE imported_videos.path = media.path)
                       ) THEN 'music' ELSE 'video' END AS library_use
                FROM preparation JOIN media USING (path)
                WHERE state = 'queued' AND {IN_LIBRARY} ORDER BY preparation.id LIMIT ?
            """, (BATCH_SIZE,)))
            if not rows:
                return None, []
            batch = uuid4().hex
            self.db.executemany("UPDATE preparation SET state = 'processing', batch = ? WHERE id = ?",
                                ((batch, row["id"]) for row in rows))
        return batch, [dict(row) for row in rows]

    def finish(self, batch, results, error=""):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for row in self.db.execute("SELECT id, path, hint FROM preparation WHERE batch = ? "
                                       "AND state = 'processing'", (batch,)).fetchall():
                result = results.get(row["id"])
                if result is None:
                    message = ("File unavailable." if not Path(row["path"]).is_file()
                               else error or "Codex omitted this item.")
                    state = "failed"
                else:
                    details, matched = result
                    if matched:
                        state, message = "complete", ""
                    else:
                        state = "skipped" if row["hint"] else "needs_input"
                        message = "" if row["hint"] else "What is this file?"
                    self.db.execute("""
                        INSERT INTO media_details (path, prepared) VALUES (?, ?)
                        ON CONFLICT(path) DO UPDATE SET prepared = excluded.prepared
                    """, (row["path"], json.dumps(details)))
                self.db.execute("UPDATE preparation SET state = ?, message = ?, batch = NULL "
                                "WHERE id = ?", (state, message, row["id"]))

    def answer(self, path, hint):
        state = "queued" if hint else "skipped"
        with self.db:
            return self.db.execute("""
                UPDATE preparation SET state = ?, hint = ?, message = ''
                WHERE path = ? AND state = 'needs_input' AND hint = ''
            """, (state, hint or "", path)).rowcount
