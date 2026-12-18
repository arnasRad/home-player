import json
import logging
import math
import os
import shutil
import sqlite3
import subprocess
from hashlib import sha256
from pathlib import Path

from ..collections.repository import SCHEMA as COLLECTION_SCHEMA, CollectionRepository
from ..playback.repository import PlaybackRepository
from ..preparation.repository import SCHEMA as PREPARATION_SCHEMA, PreparationRepository
from .files import classify, file_identity, filename_order, inspect_path
from .metadata import IN_LIBRARY, SCHEMA as CATALOG_SCHEMA, MetadataRepository, media_details
from ..downloads.sources import youtube_url
from ..downloads.repository import SCHEMA as DOWNLOAD_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS roots (path TEXT PRIMARY KEY, category TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS media (
    path TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
    series TEXT, season INTEGER, episode INTEGER, stamp TEXT NOT NULL,
    artist TEXT, duration REAL, thumbnail TEXT, enriched INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS root_files (
    root TEXT REFERENCES roots ON DELETE CASCADE, path TEXT REFERENCES media,
    PRIMARY KEY (root, path)
);
CREATE TABLE IF NOT EXISTS imported_videos (
    path TEXT PRIMARY KEY REFERENCES media ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS imported_audio (
    path TEXT PRIMARY KEY REFERENCES media ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS youtube_details (
    path TEXT PRIMARY KEY REFERENCES media ON DELETE CASCADE, details TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS media_arrivals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL UNIQUE REFERENCES media ON DELETE CASCADE
);
CREATE TRIGGER IF NOT EXISTS record_media_arrival AFTER INSERT ON media BEGIN
    INSERT INTO media_arrivals (path) VALUES (NEW.path);
END;
CREATE TABLE IF NOT EXISTS collections (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE
);
CREATE TABLE IF NOT EXISTS tracks (
    collection INTEGER REFERENCES collections ON DELETE CASCADE,
    path TEXT REFERENCES media, position INTEGER NOT NULL, PRIMARY KEY (collection, path)
);
CREATE TABLE IF NOT EXISTS progress (
    path TEXT PRIMARY KEY REFERENCES media, position REAL NOT NULL, duration REAL NOT NULL,
    complete INTEGER NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS listening_progress (
    path TEXT PRIMARY KEY REFERENCES media, position REAL NOT NULL, updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS root_files_by_path ON root_files (path);
CREATE INDEX IF NOT EXISTS tracks_by_path ON tracks (path);
"""
MEDIA_QUERY = """
SELECT media.*, progress.position, progress.complete, progress.updated,
       progress.duration AS playback_duration,
       listening_progress.position AS listening_position,
       listening_progress.updated AS listening_updated,
       media_details.prepared AS prepared_details, media_details.edits AS edited_details,
       youtube_details.details AS youtube_details,
       preparation.state AS preparation_state, preparation.message AS preparation_message,
       media_arrivals.id AS arrival,
       EXISTS (SELECT 1 FROM imported_videos WHERE imported_videos.path = media.path) AS imported
FROM media LEFT JOIN progress USING (path) LEFT JOIN listening_progress USING (path)
LEFT JOIN media_details USING (path) LEFT JOIN preparation USING (path)
LEFT JOIN media_arrivals USING (path)
LEFT JOIN youtube_details USING (path)
"""


class LibraryRepository:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.directory / "library.sqlite3", timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA + CATALOG_SCHEMA + COLLECTION_SCHEMA + PREPARATION_SCHEMA + DOWNLOAD_SCHEMA)
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version < 2:
            with self.db:
                if version < 1:
                    self.db.execute("UPDATE media SET enriched = 0 WHERE kind = 'audio' AND enriched = 1")
                self.db.execute("""
                    INSERT OR IGNORE INTO media_arrivals (path) SELECT path FROM media ORDER BY rowid
                """)
                self.db.execute("PRAGMA user_version = 2")
        if version < 3:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in self.db.execute("PRAGMA table_info(tracks)")}
                if "mode" not in columns:
                    self.db.execute("ALTER TABLE tracks ADD COLUMN mode TEXT NOT NULL DEFAULT 'audio' "
                                    "CHECK (mode IN ('audio', 'video'))")
                self.db.execute("DELETE FROM download_collections WHERE job IN "
                                "(SELECT id FROM downloads WHERE state = 'complete')")
                self.db.execute("PRAGMA user_version = 3")
        self.progress = PlaybackRepository(self.db)
        self.metadata = MetadataRepository(self.db)
        self.preparation = PreparationRepository(self.db)
        self.collections = CollectionRepository(self.db, self.index)

    def close(self):
        self.db.close()

    def roots(self):
        return list(self.db.execute("SELECT * FROM roots ORDER BY path COLLATE NOCASE"))

    def has_video_library(self):
        return self.db.execute("""
            SELECT 1 FROM roots WHERE category IN ('video', 'both')
            UNION ALL SELECT 1 FROM imported_videos LIMIT 1
        """).fetchone() is not None

    def set_root(self, path, category):
        with self.db:
            self.db.execute("""
                INSERT INTO roots VALUES (?, ?) ON CONFLICT(path)
                    DO UPDATE SET category = excluded.category
            """, (path, category))

    def remove_root(self, path):
        with self.db:
            self.db.execute("DELETE FROM roots WHERE path = ?", (path,))

    def index(self, entries):
        if not entries:
            return
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        previous = dict(self.db.execute("SELECT path, stamp FROM media"))
        replaced = [(path,) for path, *_, stamp in entries
                    if path in previous and file_identity(previous[path]) != file_identity(stamp)]
        self.db.executemany("DELETE FROM progress WHERE path = ?", replaced)
        self.db.executemany("DELETE FROM listening_progress WHERE path = ?", replaced)
        self.db.executemany("DELETE FROM media_details WHERE path = ?", replaced)
        self.db.executemany("DELETE FROM youtube_details WHERE path = ?", replaced)
        self.db.executemany("""
            INSERT INTO preparation (path) VALUES (?)
            ON CONFLICT(path) DO UPDATE SET state = 'queued', hint = '', message = '', batch = NULL
        """, replaced)
        self.db.executemany("""
            INSERT INTO media (path, kind, title, series, season, episode, stamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                title = excluded.title, series = excluded.series, season = excluded.season,
                episode = excluded.episode, stamp = excluded.stamp,
                artist = NULL, duration = NULL, thumbnail = NULL, enriched = 0
            WHERE media.stamp <> excluded.stamp
        """, entries)

    def scan_root(self, root, category, cancelled):
        entries = []
        errors = []
        for folder, directories, files in os.walk(root, onerror=errors.append):
            if cancelled.is_set():
                return []
            directories[:] = sorted(name for name in directories if not name.startswith("."))
            for filename in sorted(files, key=filename_order):
                if filename.startswith("."):
                    continue
                path = os.path.join(folder, filename)
                kind = classify(path)
                if kind and category in (kind, "both"):
                    entry = inspect_path(path)
                    if entry:
                        entries.append(entry)
        with self.db:
            # Lock writes before checking the root. The UI can change it during a scan.
            self.db.execute("UPDATE roots SET category = category WHERE path = ?", (root,))
            current = self.db.execute("SELECT category FROM roots WHERE path = ?", (root,)).fetchone()
            if not current or current["category"] != category or cancelled.is_set():
                return []
            self.index(entries)
            if not errors:
                self.db.execute("DELETE FROM root_files WHERE root = ?", (root,))
            self.db.executemany("INSERT OR IGNORE INTO root_files VALUES (?, ?)",
                                ((root, entry[0]) for entry in entries))
        return errors

    def videos(self):
        rows = self.db.execute(MEDIA_QUERY + """
            WHERE media.kind = 'video' AND (
                EXISTS (SELECT 1 FROM root_files WHERE root_files.path = media.path)
                OR EXISTS (SELECT 1 FROM imported_videos WHERE imported_videos.path = media.path)
                OR EXISTS (SELECT 1 FROM tracks WHERE tracks.path = media.path AND tracks.mode = 'video')
            )
        """)
        return sorted(map(media_details, rows), key=lambda row: (row["title"].casefold(), row["path"]))

    def scan_imported_files(self, cancelled):
        paths = self.db.execute("""
            SELECT path FROM imported_videos UNION SELECT path FROM imported_audio UNION SELECT path FROM tracks
        """)
        entries = []
        for (path,) in paths:
            if cancelled.is_set():
                return
            entry = inspect_path(path)
            if entry:
                entries.append(entry)
        with self.db:
            self.index(entries)

    def tracks(self, collection=None):
        if collection is None:
            rows = self.db.execute(MEDIA_QUERY + """
                WHERE (media.kind = 'audio' AND EXISTS
                      (SELECT 1 FROM root_files WHERE root_files.path = media.path))
                   OR EXISTS (SELECT 1 FROM imported_audio WHERE imported_audio.path = media.path)
                   OR EXISTS (SELECT 1 FROM tracks WHERE tracks.path = media.path AND tracks.mode = 'audio')
                ORDER BY media.title COLLATE NOCASE, media.path
            """)
        else:
            rows = self.db.execute(MEDIA_QUERY + """
                JOIN tracks ON media.path = tracks.path WHERE collection = ? ORDER BY tracks.position
            """, (collection,))
        entries = list(map(media_details, rows))
        if collection is None:
            entries.sort(key=lambda row: (row["title"].casefold(), row["path"]))
        return entries

    def pending_enrichment(self):
        return list(self.db.execute(f"SELECT * FROM media WHERE enriched = 0 AND {IN_LIBRARY}"))

    def get(self, path):
        return media_details(self.db.execute(MEDIA_QUERY + " WHERE media.path = ?", (path,)).fetchone())

    def add_videos(self, paths):
        entries = [entry for path in paths if classify(path) == "video"
                   and (entry := inspect_path(path)) is not None]
        with self.db:
            self.index(entries)
            added = self.db.executemany("INSERT OR IGNORE INTO imported_videos VALUES (?)",
                                        ((entry[0],) for entry in entries)).rowcount
        return added, len(entries) - added, len(paths) - len(entries)

    def remove_imported_video(self, path):
        with self.db:
            self.db.execute("DELETE FROM imported_videos WHERE path = ?", (path,))

    def attach_download(self, key, path, audio):
        table = "imported_audio" if audio else "imported_videos"
        self.db.execute(f"INSERT OR IGNORE INTO {table} VALUES (?)", (path,))
        self.db.execute("""
            INSERT OR IGNORE INTO tracks (collection, path, position, mode)
            SELECT target.collection, ?, COALESCE(
                (SELECT MAX(position) + 1 FROM tracks WHERE collection = target.collection), 0), ?
            FROM download_collections AS target WHERE job = ?
        """, (path, "audio" if audio else "video", key))
        self.db.execute("DELETE FROM download_collections WHERE job = ?", (key,))

    def register_download(self, job, path, result):
        entry = inspect_path(path)
        if entry is None:
            raise ValueError("The completed file is unavailable.")
        known = self.get(path)
        self.index([entry])
        if known is None or file_identity(known["stamp"]) != file_identity(entry[-1]):
            self.db.execute("DELETE FROM preparation WHERE path = ?", (path,))
        self.db.execute("UPDATE media SET duration = ?, enriched = ? WHERE path = ?",
                        (result.duration, 2 if result.artwork or job["audio"] else 0, path))
        details = {"title": result.title, "artist": result.channel, "source": youtube_url(job["video_id"])}
        if result.artwork:
            details["artwork"] = result.artwork
        self.db.execute("""
            INSERT INTO youtube_details VALUES (?, ?)
            ON CONFLICT(path) DO UPDATE SET details = excluded.details
        """, (path, json.dumps(details)))
        previous = job["path"]
        if previous and previous != path:
            self.db.execute("""
                INSERT OR IGNORE INTO tracks (collection, path, position, mode)
                SELECT collection, ?, position, mode FROM tracks WHERE path = ?
            """, (path, previous))
            self.db.execute("DELETE FROM tracks WHERE path = ?", (previous,))
            self.db.execute("DELETE FROM imported_videos WHERE path = ?", (previous,))
            self.db.execute("DELETE FROM imported_audio WHERE path = ?", (previous,))
        self.attach_download(job["id"], path, job["audio"])

    def continue_watching(self, movies, series):
        result = []
        for movie in movies:
            if movie["updated"] and not movie["complete"]:
                result.append((movie["updated"], movie, ""))
        for title, episodes in series.items():
            watched = [episode for episode in episodes if episode["updated"]]
            if not watched:
                continue
            latest = max(watched, key=lambda row: row["updated"])
            target = latest
            if latest["complete"]:
                index = episodes.index(latest) + 1
                target = next((row for row in episodes[index:] if not row["complete"]), None)
            if target:
                result.append((latest["updated"], target, title))
        return [(row, title) for _, row, title in sorted(result, key=lambda item: -item[0])]

    def next_episode(self, path):
        watched = self.get(path)
        if not watched or not watched["series"]:
            return None
        current = (watched["season"], watched["episode"])
        key = watched["series"].casefold()
        upcoming = (row for row in self.videos()
                    if row["series"] and row["series"].casefold() == key
                    and (row["season"], row["episode"]) > current
                    and not row["complete"] and Path(row["path"]).is_file())
        return min(upcoming, key=lambda row: (row["season"], row["episode"], row["path"]), default=None)


def probe(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:format_tags=title,artist,album:stream_disposition=attached_pic",
         "-of", "json", path],
        capture_output=True, encoding="utf-8", errors="replace", timeout=12, check=True,
    )
    return json.loads(result.stdout)


def enrich(library, row):
    path = row["path"]
    if not Path(path).is_file():
        return
    duration = None
    tags = {}
    embedded_cover = False
    if shutil.which("ffprobe"):
        try:
            metadata = probe(path)
            info = metadata.get("format", {})
            embedded_cover = any(stream.get("disposition", {}).get("attached_pic")
                                 for stream in metadata.get("streams", []))
            duration = float(info["duration"]) if "duration" in info else None
            if duration is not None and (not math.isfinite(duration) or duration <= 0):
                duration = None
            tags = {key.lower(): value for key, value in info.get("tags", {}).items()}
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            logging.debug("Cannot read metadata for %s: %s", path, error)
    title = row["title"]
    artist = ""
    if row["kind"] == "audio":
        title = tags.get("title", "").strip() or title
        artist = tags.get("artist", "").strip()
    thumbnail = None
    video = row["kind"] == "video"
    if (video or embedded_cover) and shutil.which("ffmpeg"):
        cache = library.directory / "thumbnails"
        cache.mkdir(exist_ok=True)
        key = sha256(os.fsencode(path) + row["stamp"].encode()).hexdigest()
        target = cache / f"{key}.jpg"
        temporary = cache / f"{key}.{os.getpid()}.tmp"
        if not target.is_file():
            offset = min((duration or 0) * 0.18, 600) if video else 0
            try:
                subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(offset),
                     "-i", path, "-map", "0:V:0" if video else "0:v:0", "-frames:v", "1",
                     "-threads", "1", "-vf", "scale=384:216:force_original_aspect_ratio=decrease",
                     "-f", "image2", str(temporary)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=20, check=True,
                )
                if temporary.is_file():
                    temporary.replace(target)
            except (OSError, subprocess.SubprocessError) as error:
                logging.debug("Cannot create thumbnail for %s: %s", path, error)
            finally:
                temporary.unlink(missing_ok=True)
        if target.is_file():
            thumbnail = str(target)
    with library.db:
        library.db.execute("""
            UPDATE media SET title = ?, artist = ?, duration = ?, thumbnail = ?, enriched = 2
            WHERE path = ? AND stamp = ?
        """, (title, artist, duration, thumbnail, path, row["stamp"]))
