from PySide6.QtCore import QSettings


class SettingsRepository:
    def __init__(self, directory):
        self.store = QSettings(str(directory / "settings.ini"), QSettings.Format.IniFormat)

    def number(self, key, default, low, high):
        value = self.store.value(key, default, type=str)
        return min(max(int(value), low), high) if value.isdigit() else default

    def snapshot(self):
        interval = self.number("player/jump_seconds", 10, 5, 15)
        collection = self.store.value("library/music_collection", "", type=str)
        theme = self.store.value("appearance/theme", "system", type=str)
        return {
            "theme": theme if theme in ("system", "light", "dark") else "system",
            "jump": interval if interval in (5, 10, 15) else 10,
            "autoplay": self.store.value("player/autoplay_next", False, type=bool),
            "sidebarPinned": self.store.value("sidebar/pinned", True, type=bool),
            "sidebarWidth": self.number("sidebar/width", 208, 170, 320),
            "collection": int(collection) if collection.isdigit() else None,
        }

    def update(self, values):
        for label, key in (("theme", "appearance/theme"), ("jump", "player/jump_seconds"),
                           ("autoplay", "player/autoplay_next"),
                           ("sidebarPinned", "sidebar/pinned"), ("sidebarWidth", "sidebar/width"),
                           ("collection", "library/music_collection")):
            if label in values:
                value = values[label]
                self.store.setValue(key, "" if value is None else value)
        self.store.sync()
