import json
import re
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS media_details (
    path TEXT PRIMARY KEY REFERENCES media ON DELETE CASCADE,
    prepared TEXT NOT NULL DEFAULT '{}', edits TEXT NOT NULL DEFAULT '{}'
);
"""
IN_LIBRARY = """(EXISTS (SELECT 1 FROM root_files WHERE root_files.path = media.path)
             OR EXISTS (SELECT 1 FROM imported_videos WHERE imported_videos.path = media.path)
             OR EXISTS (SELECT 1 FROM imported_audio WHERE imported_audio.path = media.path)
             OR EXISTS (SELECT 1 FROM tracks WHERE tracks.path = media.path))"""
RELEASE_INFO = re.compile(
    r"(?i)(?:^|[ ._\-\[(])(?:2160p|1080[pi]|720p|480p|4k|uhd|hdr10\+?|"
    r"blu[ ._\-]?ray|web[ ._\-]?(?:dl|rip)|brrip|remux|hdtv|[xh][ ._\-]?26[45]|hevc|av1)"
    r"(?=$|[ ._\-\])])"
)


def display_title(value):
    match = RELEASE_INFO.search(value)
    if match and match.start():
        value = value[:match.start()]
    value = value.replace("_", " ")
    if " " not in value:
        value = value.replace(".", " ")
    return " ".join(value.strip(" .-_[]").split())


def media_details(record):
    if record is None:
        return None
    row = dict(record)
    if row["kind"] == "video" or row["title"] == Path(row["path"]).stem:
        row["title"] = display_title(row["title"]) or row["title"]
    youtube = row.pop("youtube_details", None)
    if youtube:
        row.update(json.loads(youtube))
    row["youtube"] = bool(youtube)
    row.update(json.loads(row.pop("prepared_details") or "{}"))
    row.update(json.loads(row.pop("edited_details") or "{}"))
    if not row["series"] or row["season"] is None or row["episode"] is None:
        row.update(series=None, season=None, episode=None)
    return row


class MetadataRepository:
    def __init__(self, db):
        self.db = db

    def save_edits(self, path, changes):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT edits FROM media_details WHERE path = ?", (path,)).fetchone()
            edits = json.loads(row["edits"]) if row else {}
            edits.update(changes)
            self.db.execute("""
                INSERT INTO media_details (path, edits) VALUES (?, ?)
                ON CONFLICT(path) DO UPDATE SET edits = excluded.edits
            """, (path, json.dumps(edits)))
