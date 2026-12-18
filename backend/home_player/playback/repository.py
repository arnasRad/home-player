import time

from ..library.files import file_identity


class PlaybackRepository:
    def __init__(self, connection):
        self.db = connection

    def _matches_playing_file(self, path, stamp):
        if stamp is None:
            return True
        # Keep a rescan from replacing this row between the check and the progress write.
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        current = self.db.execute("SELECT stamp FROM media WHERE path = ?", (path,)).fetchone()
        return current is not None and file_identity(current["stamp"]) == file_identity(stamp)

    def save_video(self, path, position, duration, ended=False, *, stamp=None):
        if not ended and (position < 0 or duration <= 0):
            return
        complete = ended or (duration > 0 and position >= duration * 0.9)
        with self.db:
            if not self._matches_playing_file(path, stamp):
                return
            self.db.execute("""
                INSERT INTO progress VALUES (?, ?, ?, ?, ?) ON CONFLICT(path) DO UPDATE SET
                    position = excluded.position, duration = excluded.duration,
                    complete = excluded.complete, updated = excluded.updated
            """, (path, position, duration, complete, time.time()))

    def save_audio(self, path, position, ended=False, *, stamp=None):
        with self.db:
            if not self._matches_playing_file(path, stamp):
                return
            if ended or position == 0:
                self.db.execute("DELETE FROM listening_progress WHERE path = ?", (path,))
            elif position > 0:
                self.db.execute("""
                    INSERT INTO listening_progress VALUES (?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        position = excluded.position, updated = excluded.updated
                """, (path, position, time.time()))
