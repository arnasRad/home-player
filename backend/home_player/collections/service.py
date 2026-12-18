import sqlite3

from ..library.artwork import import_artwork


class CollectionService:
    def __init__(self, library):
        self.library = library
        self.repository = library.repository.collections

    def save(self, values):
        name = values["name"].strip()
        if not name:
            raise ValueError("Enter a collection name.")
        artwork = values.get("artwork")
        if artwork:
            artwork = import_artwork(self.library.repository.directory, artwork)
        try:
            identifier = self.repository.save(
                values.get("id"), name, description=values.get("description"),
                artwork=artwork, artwork_changed="artwork" in values,
            )
        except sqlite3.IntegrityError as error:
            raise ValueError("A collection with that name already exists.") from error
        self.library.changed.emit()
        return identifier

    def delete(self, identifier):
        self.repository.delete(identifier)
        self.library.changed.emit()

    def add_tracks(self, collection, paths, identifiers):
        result = self.repository.add_tracks(collection, self.library.import_paths(paths, identifiers))
        if result[0]:
            self.library.scan(full=False)
        else:
            self.library.changed.emit()
        return result

    def set_mode(self, collection, identifiers, mode):
        self.repository.set_mode(collection, [self.library.path(identifier) for identifier in identifiers], mode)
        self.library.changed.emit()

    def reorder(self, collection, identifiers):
        current = {row["path"] for row in self.library.repository.tracks(collection)}
        paths = [self.library.path(identifier) for identifier in identifiers]
        if len(paths) != len(current) or set(paths) != current:
            raise ValueError("The collection changed. Refresh it before reordering.")
        self.repository.reorder(collection, paths)
        self.library.changed.emit()

    def remove_tracks(self, collection, identifiers):
        self.repository.remove_tracks(collection, [self.library.path(identifier) for identifier in identifiers])
        self.library.changed.emit()
