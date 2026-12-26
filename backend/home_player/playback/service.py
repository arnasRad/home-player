import os
import shutil
import time
from math import ceil
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from .engines import Mpv, vlc_executable
from .session import PlaybackSession


MPV_PROGRAM = "mpv.exe" if os.name == "nt" else "mpv"
UP_NEXT_DELAY_SECONDS = 3


class PlaybackService(QObject):
    changed = Signal()

    def __init__(self, repository, catalog, preferences, window):
        super().__init__(window)
        self.repository = repository
        self.catalog = catalog
        self.preferences = preferences
        self.window = window
        self.session = PlaybackSession(repository, window.surface)
        self.queue = []
        self.queue_collection = None
        self.queue_index = -1
        self.upcoming = []
        self.up_next = None
        self.next_at = None
        self.mpv = None
        self.external_row = None
        self.external_audio = False
        self.saved_external = 0

    @staticmethod
    def players():
        return {"mpv": bool(shutil.which(MPV_PROGRAM)), "vlc": bool(vlc_executable())}

    def navigate_away(self):
        if self.session.row and self.session.mode == "video":
            return self.command("stop", 0)
        if self.up_next:
            return self.command("cancelUpNext", 0)
        return self.snapshot()

    def snapshot(self):
        state = self.session.snapshot()
        state["id"] = self.catalog.resolve(self.session.row) if self.session.row else None
        if self.mpv:
            state.update(id=self.catalog.resolve(self.external_row), active=True, title=self.external_row["title"], mode="external",
                         duration=self.mpv.duration, position=self.mpv.position, seekable=False)
        upcoming = self.up_next
        if upcoming:
            upcoming = {"id": upcoming[0], "title": upcoming[1], "external": upcoming[2],
                        "seconds": max(0, ceil(self.next_at - time.monotonic())) if self.next_at else None}
        return {**state, "fullscreen": self.window.isFullScreen(),
                "collection": self.queue_collection,
                "previous": self.candidate(-1) is not None,
                "next": self.candidate(1) is not None, "upNext": upcoming,
                "upcoming": self.upcoming if self.session.row and self.session.mode == "audio" else []}

    def play(self, id, mode, restart=False, collection=None):
        row = self.catalog.find(id)
        if row is None:
            raise ValueError("The selected library item was not found.")
        self.stop_external()
        self.clear_up_next()
        if mode == "video" and row["kind"] != "video":
            raise ValueError("This file has no video.")
        if collection is not None or mode == "audio":
            if collection is None:
                preferred = self.preferences.snapshot()["collection"]
                collection = self.repository.collections.preferred_for(row["path"], preferred)
            self.queue = [track["path"] for track in self.repository.tracks(collection)]
            self.queue_index = self.queue.index(row["path"]) if row["path"] in self.queue else -1
            if collection is not None and self.queue_index < 0:
                raise ValueError("This item is no longer in the collection.")
            self.queue_collection = collection
            if collection is not None:
                self.preferences.update({"collection": collection})
        else:
            self.queue, self.queue_index = [], -1
            self.queue_collection = None
        self.session.start(row, mode, restart)
        self.refresh_upcoming()
        return self.snapshot()

    def refresh_upcoming(self, limit=3):
        """Remember the next playable tracks. Snapshots are too frequent to look them up each time."""
        self.upcoming = []
        if self.queue_index < 0:
            return
        for path in self.queue[self.queue_index + 1:]:
            row = self.repository.get(path)
            if row and Path(path).is_file():
                self.upcoming.append(self.catalog.resolve(row))
            if len(self.upcoming) == limit:
                break

    def candidate(self, direction):
        if self.queue_index < 0:
            return None
        modes = self.repository.collections.modes(self.queue_collection) if self.queue_collection is not None else None
        index = self.queue_index + direction
        while 0 <= index < len(self.queue):
            path = self.queue[index]
            row = self.repository.get(path)
            if row and Path(path).is_file() and (modes is None or path in modes):
                return index, row, modes[path] if modes is not None else "audio"
            index += direction
        return None

    def step(self, direction):
        candidate = self.candidate(direction)
        if candidate is None:
            return False
        index, row, mode = candidate
        self.clear_up_next()
        self.session.start(row, mode)
        self.queue_index = index
        self.refresh_upcoming()
        return True

    def command(self, action, value):
        if action == "pause":
            self.session.pause()
        elif action == "stop":
            self.session.stop()
            self.stop_external()
            self.clear_up_next()
            self.queue, self.queue_index = [], -1
            self.queue_collection = None
            self.upcoming = []
            if self.window.isFullScreen():
                self.window.showNormal()
            self.changed.emit()
        elif action == "seek":
            self.session.seek(value)
        elif action == "jump":
            self.session.seek(self.session.position + self.preferences.snapshot()["jump"] * value)
        elif action == "volume":
            self.session.set_volume(int(value))
        elif action in ("next", "previous"):
            self.step(1 if action == "next" else -1)
        elif action == "cancelUpNext":
            self.clear_up_next()
            if self.window.isFullScreen():
                self.window.showNormal()
        return self.snapshot()

    def play_external(self, identifier, kind, program=None):
        return self.open_external(self.catalog.find(identifier), kind, program)

    def open_external(self, row, kind, program=None):
        if not row or not Path(row["path"]).is_file():
            raise ValueError("This file is unavailable.")
        self.session.stop()
        self.stop_external()
        self.clear_up_next()
        self.queue, self.queue_index = [], -1
        self.queue_collection = None
        if self.window.isFullScreen():
            self.window.showNormal()
        if kind == "mpv":
            executable = shutil.which(MPV_PROGRAM)
            if not executable:
                raise ValueError("Install mpv to use this player.")
            self.external_row = row
            self.external_audio = row["kind"] == "audio"
            start = row["position"] if not row["complete"] and not self.external_audio else 0
            self.mpv = Mpv(row["path"], start or 0, self)
            self.mpv.finished.connect(self.external_finished)
            self.mpv.open(executable)
        elif kind == "default":
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(row["path"])):
                raise ValueError("No application could open this file.")
        else:
            executable = vlc_executable() if kind == "vlc" else program
            if not executable or not Path(executable).is_file() or not os.access(executable, os.X_OK):
                raise ValueError("The selected player is not executable.")
            started, _ = QProcess.startDetached(executable, [row["path"]])
            if not started:
                raise ValueError("Could not start the selected player.")
        return self.snapshot()

    def save_external(self, player, ended=False):
        row = self.external_row
        if row and not self.external_audio and (player.duration > 0 or ended):
            self.repository.progress.save_video(row["path"], player.position, player.duration, ended, stamp=row["stamp"])

    def stop_external(self):
        if self.mpv:
            player, self.mpv = self.mpv, None
            player.close()
            self.save_external(player, player.ended)
            self.external_row = None

    def external_finished(self, ended, error):
        if self.sender() is not self.mpv:
            return
        previous = self.external_row
        audio = self.external_audio
        self.stop_external()
        if ended and not audio:
            self.offer_next(previous["path"], external=True)
        if error:
            self.session.error = error
        self.changed.emit()

    def offer_next(self, path, *, external=False):
        if self.queue_collection is not None:
            candidate = self.candidate(1)
            next_row = candidate[1] if candidate else None
        else:
            next_row = self.repository.next_episode(path)
        if next_row:
            self.up_next = (self.catalog.resolve(next_row), next_row["title"], external)
            self.refresh_countdown()
        elif self.window.isFullScreen():
            self.window.showNormal()

    def refresh_countdown(self):
        if self.up_next:
            self.next_at = time.monotonic() + UP_NEXT_DELAY_SECONDS if self.preferences.snapshot()["autoplay"] else None

    def clear_up_next(self):
        self.up_next = self.next_at = None

    def play_next(self):
        if self.up_next:
            identifier, _, external = self.up_next
            if self.queue_collection is not None:
                candidate = self.candidate(1)
                if candidate is None or self.catalog.resolve(candidate[1]) != identifier:
                    return self.command("cancelUpNext", 0)
                return self.play(identifier, candidate[2], collection=self.queue_collection)
            row = self.catalog.find(identifier)
            if not row or not Path(row["path"]).is_file():
                return self.command("cancelUpNext", 0)
            if external and shutil.which(MPV_PROGRAM):
                return self.open_external(row, "mpv")
            return self.play(identifier, "video")
        return self.snapshot()

    def tick(self):
        if self.mpv and time.monotonic() - self.saved_external >= 3:
            self.save_external(self.mpv)
            self.saved_external = time.monotonic()
        ended = self.session.tick()
        if ended:
            row, mode = ended
            candidate = self.candidate(1)
            if mode == "audio" and (candidate is None or candidate[2] == "audio"):
                if not self.step(1) and self.window.isFullScreen():
                    self.window.showNormal()
            else:
                self.offer_next(row["path"])
            self.changed.emit()
        if self.up_next and self.next_at:
            if self.window.modal_active:
                self.next_at += 0.2
            elif time.monotonic() >= self.next_at:
                try:
                    self.play_next()
                except (ValueError, RuntimeError) as error:
                    self.clear_up_next()
                    self.session.error = str(error)

    def close(self):
        self.session.close()
        self.stop_external()
