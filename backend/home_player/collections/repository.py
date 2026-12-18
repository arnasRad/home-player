from ..library.files import filename_order, inspect_path


SCHEMA = """
CREATE TABLE IF NOT EXISTS collection_details (
    collection INTEGER PRIMARY KEY REFERENCES collections ON DELETE CASCADE,
    description TEXT NOT NULL DEFAULT '', artwork TEXT
);
"""


class CollectionRepository:
    def __init__(self, connection, index_media):
        self.db = connection
        self.index_media = index_media

    def list(self):
        return list(self.db.execute("""
            SELECT id, name, description, artwork FROM collections
            LEFT JOIN collection_details ON id = collection ORDER BY name
        """))

    def preferred_for(self, path, preferred):
        row = self.db.execute("""
            SELECT tracks.collection FROM tracks JOIN collections ON tracks.collection = collections.id
            WHERE path = ?
            ORDER BY CASE WHEN tracks.collection = ? THEN 0 ELSE 1 END, collections.name LIMIT 1
        """, (path, preferred)).fetchone()
        return row["collection"] if row else None

    def create(self, name):
        return self.save(None, name)

    def delete(self, collection):
        with self.db:
            self.db.execute("DELETE FROM collections WHERE id = ?", (collection,))

    def add_tracks(self, collection, paths):
        entries = []
        skipped = 0
        for path in sorted(paths, key=filename_order):
            entry = inspect_path(path)
            if entry:
                entries.append(entry)
            else:
                skipped += 1
        with self.db:
            if not self.db.execute("SELECT 1 FROM collections WHERE id = ?", (collection,)).fetchone():
                raise ValueError("This collection is unavailable.")
            self.index_media(entries)
            position = self.db.execute("""
                SELECT COALESCE(MAX(position), -1) + 1 FROM tracks WHERE collection = ?
            """, (collection,)).fetchone()[0]
            added = 0
            for entry in entries:
                result = self.db.execute("INSERT OR IGNORE INTO tracks (collection, path, position, mode) "
                                         "VALUES (?, ?, ?, ?)",
                                         (collection, entry[0], position + added, entry[1]))
                added += result.rowcount
        return added, len(entries) - added, skipped

    def modes(self, collection):
        return dict(self.db.execute("SELECT path, mode FROM tracks WHERE collection = ?", (collection,)))

    def set_mode(self, collection, paths, mode):
        with self.db:
            for path in paths:
                row = self.db.execute("SELECT media.kind FROM tracks JOIN media USING (path) "
                                      "WHERE collection = ? AND path = ?", (collection, path)).fetchone()
                if row is None:
                    raise ValueError("The collection changed. Refresh it before changing playback mode.")
                if mode == "video" and row["kind"] != "video":
                    raise ValueError("Audio files can only use Listen mode.")
                self.db.execute("UPDATE tracks SET mode = ? WHERE collection = ? AND path = ?",
                                (mode, collection, path))

    def reorder(self, collection, paths):
        with self.db:
            self.db.executemany("UPDATE tracks SET position = ? WHERE collection = ? AND path = ?",
                                ((index, collection, path) for index, path in enumerate(paths)))

    def remove_tracks(self, collection, paths):
        with self.db:
            self.db.executemany("DELETE FROM tracks WHERE collection = ? AND path = ?",
                                ((collection, path) for path in paths))

    def save(self, collection, name, *, description=None, artwork=None, artwork_changed=False):
        with self.db:
            if collection is None:
                collection = self.db.execute("INSERT INTO collections (name) VALUES (?)", (name,)).lastrowid
            elif not self.db.execute("UPDATE collections SET name = ? WHERE id = ?", (name, collection)).rowcount:
                raise ValueError("This collection is unavailable.")
            if description is not None or artwork_changed:
                existing = self.db.execute(
                    "SELECT description, artwork FROM collection_details WHERE collection = ?", (collection,),
                ).fetchone()
                description = description.strip() if description is not None else (existing["description"] if existing else "")
                artwork = artwork if artwork_changed else (existing["artwork"] if existing else None)
                self.db.execute("""
                    INSERT INTO collection_details VALUES (?, ?, ?)
                    ON CONFLICT(collection) DO UPDATE SET description = excluded.description,
                                                           artwork = excluded.artwork
                """, (collection, description, artwork))
        return collection
