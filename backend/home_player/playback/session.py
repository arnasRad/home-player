import time
from pathlib import Path

from .engines import VLC


class PlaybackSession:
    """Owns the embedded engine and commits progress to the library."""

    def __init__(self, library, surface):
        self.library = library
        self.surface = surface
        self.engine = None
        self.row = None
        self.mode = "video"
        self.position = self.duration = 0
        self.volume = 75
        self.seek_target = None
        self.state = 0
        self.saved_at = 0
        self.error = ""

    def start(self, row, mode, restart=False):
        if not Path(row["path"]).is_file():
            raise ValueError("This file is unavailable.")
        self.stop()
        if self.engine is None:
            self.engine = VLC()
        audio = mode == "audio"
        saved = row["listening_position"] if audio else (None if row["complete"] else row["position"])
        position = 0 if restart else saved or 0
        self.surface.setVisible(not audio and self.surface.width() > 0)
        try:
            self.engine.play(row["path"], int(self.surface.winId()) if not audio else None,
                             position, self.volume)
        except RuntimeError:
            self.surface.hide()
            raise
        self.row, self.mode = row, mode
        self.position, self.duration = position, row.get("duration") or 0
        self.state, self.saved_at = 1, time.monotonic()
        self.error = ""

    def read_engine(self):
        state, position, duration = self.engine.poll()
        self.state = state
        if duration > 0:
            self.duration = duration
        if self.seek_target is not None:
            target, expires = self.seek_target
            if time.monotonic() < expires and abs(position - target) > 1:
                return
            self.seek_target = None
        if position >= 0:
            self.position = position

    def snapshot(self):
        return {
            "active": self.row is not None, "title": self.row["title"] if self.row else "",
            "mode": self.mode, "playing": self.state in (1, 2, 3), "position": self.position,
            "duration": self.duration, "volume": self.volume, "seekable": self.can_seek(),
            "error": self.error,
        }

    def tick(self):
        if self.row is None:
            return
        self.read_engine()
        if self.state == VLC.ENDED:
            previous = self.row, self.mode
            self.stop(ended=True)
            return previous
        if self.state == VLC.ERROR:
            self.stop()
            self.error = "VLC could not play this file. Try another player."
        elif time.monotonic() - self.saved_at >= 3:
            self.save()
            self.saved_at = time.monotonic()

    def save(self, ended=False):
        if not self.row or (self.position <= 0 and not ended):
            return
        path, stamp = self.row["path"], self.row["stamp"]
        if self.mode == "audio":
            self.library.progress.save_audio(path, self.position, ended, stamp=stamp)
        else:
            self.library.progress.save_video(path, self.position, self.duration, ended, stamp=stamp)

    def can_seek(self):
        return bool(self.row and self.duration > 0 and self.engine.is_seekable())

    def seek(self, position):
        if self.can_seek():
            self.position = min(max(position, 0), self.duration)
            self.engine.seek(self.position)
            self.seek_target = (self.position, time.monotonic() + 1)

    def pause(self):
        if self.row:
            self.engine.pause()

    def set_volume(self, value):
        self.volume = max(0, min(100, value))
        if self.engine is not None:
            self.engine.volume(self.volume)

    def stop(self, ended=False):
        if self.row is None:
            return
        self.read_engine()
        self.save(ended or self.state == VLC.ENDED)
        self.engine.stop()
        self.surface.hide()
        self.row = None
        self.state, self.position, self.duration = 0, 0, 0
        self.seek_target = None

    def close(self):
        self.stop()
        if self.engine is not None:
            self.engine.close()
