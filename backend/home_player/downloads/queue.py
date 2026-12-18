import json
import math
import os
import re
import queue
import shutil
import sqlite3
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QObject, QTimer, Signal

from ..library.artwork import import_artwork
from ..locks import try_lock
from ..processes import stop_process
from .repository import DownloadRepository
from .sources import download_directory, youtube_url


def build_command(executable, job, stage):
    command = [
        executable, "--ignore-config", "--no-playlist", "--continue", "--no-overwrites",
        "--retries", "3", "--fragment-retries", "3", "--abort-on-unavailable-fragments",
        "--socket-timeout", "30", "--newline", "--no-colors", "--encoding", "utf-8", "--quiet", "--progress",
        "--progress-delta", "0.5", "--progress-template", "download:HOME_PROGRESS:%(progress)j",
        "--progress-template", "postprocess:HOME_PROCESSING", "--no-simulate",
        "--print", "before_dl:HOME_TITLE:%(title)j",
        "--write-info-json", "--write-thumbnail", "-P", str(stage), "-o", "media.%(ext)s",
    ]
    bundled_node = Path("/usr/lib/chatgpt/resources/node")
    if os.name != "nt" and bundled_node.is_file() and os.access(bundled_node, os.X_OK):
        command += ["--js-runtimes", f"node:{bundled_node}"]
    elif shutil.which("node"):
        command += ["--js-runtimes", "node"]
    if job["audio"]:
        command += ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        command += ["-f", "bv*[height<=1080]+ba/b[height<=1080]",
                    "--merge-output-format", "mkv", "--remux-video", "mkv"]
    return command + ["--", youtube_url(job["video_id"])]


@dataclass
class DownloadResult:
    file: Path
    title: str
    channel: str
    duration: float
    artwork: str


def run_transfer(command, cancel, progress):
    def read_output(stream, lines):
        try:
            for line in stream:
                lines.put(line)
        except OSError as error:
            lines.put(error)
        finally:
            lines.put(None)

    error = ""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          start_new_session=os.name != "nt") as process:
        lines = queue.Queue()
        threading.Thread(target=read_output, args=(process.stdout, lines), daemon=True).start()
        while not cancel.is_set():
            try:
                raw = lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if raw is None:
                # The child may close its output before it exits.
                while not cancel.is_set():
                    try:
                        if process.wait(timeout=0.1):
                            raise ValueError(error or "yt-dlp could not complete the download.")
                        return not cancel.is_set()
                    except subprocess.TimeoutExpired:
                        continue
                break
            if isinstance(raw, OSError):
                stop_process(process)
                raise raw
            line = raw.decode("utf-8", errors="replace").strip()
            if line.startswith("HOME_PROGRESS:"):
                try:
                    progress(json.loads(line.removeprefix("HOME_PROGRESS:")))
                except ValueError:
                    continue
            elif line.startswith("HOME_PROCESSING"):
                progress({"processing": True})
            elif line.startswith("HOME_TITLE:"):
                try:
                    progress({"title": json.loads(line.removeprefix("HOME_TITLE:"))})
                except ValueError:
                    continue
            elif line.startswith("ERROR:"):
                error = line.removeprefix("ERROR:").strip()[:420]
        stop_process(process)
    return False


def stage_for(job):
    return Path(job["folder"]) / ".home-player-partials" / job["video_id"]


def download_file(job, data_dir, cancel, progress):
    stage = stage_for(job)
    stage.mkdir(parents=True, exist_ok=True)
    file = stage / ("media.mp3" if job["audio"] else "media.mkv")
    info = stage / "media.info.json"
    if not file.is_file() or not info.is_file():
        executable = shutil.which("yt-dlp")
        if not executable or not shutil.which("ffmpeg"):
            raise ValueError("Install yt-dlp and FFmpeg, then retry.")
        if not run_transfer(build_command(executable, job, stage), cancel, progress):
            return None
    metadata = json.loads(info.read_text(encoding="utf-8"))
    try:
        media = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,height:format=duration",
             "-of", "json", str(file)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=15, check=True,
        )
    except subprocess.CalledProcessError:
        file.unlink(missing_ok=True)
        raise ValueError("The finished file could not be read. You can retry the download.") from None
    verified = json.loads(media.stdout)
    audio = [stream for stream in verified.get("streams", []) if stream["codec_type"] == "audio"]
    video = [stream for stream in verified.get("streams", []) if stream["codec_type"] == "video"]
    if job["audio"]:
        valid = not video and any(stream["codec_name"] == "mp3" for stream in audio)
    else:
        valid = bool(audio and video) and all(0 < stream.get("height", 0) <= 1080 for stream in video)
    duration = float(verified.get("format", {}).get("duration") or 0)
    if not valid or not math.isfinite(duration) or duration <= 0:
        file.unlink(missing_ok=True)
        raise ValueError("The finished file did not match the requested format.")
    artwork = None
    for thumbnail in stage.glob("media.*"):
        if thumbnail.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".avif"):
            try:
                artwork = import_artwork(data_dir, thumbnail)
            except (OSError, ValueError):
                continue
            break
    return DownloadResult(file, metadata.get("title") or job["video_id"],
                          metadata.get("channel") or metadata.get("uploader") or "", duration, artwork)


def publish_file(job, result):
    title = re.sub(r'[\x00-\x1f/\\<>:"|?*]+', " ", result.title).strip(" .")
    title = title.encode("utf-8")[:180].decode("utf-8", errors="ignore") or "YouTube"
    folder = Path(job["folder"])
    for index in range(1, 1000):
        suffix = "" if index == 1 else f" ({index})"
        name = f"{title} [{job['video_id']}]{suffix}{result.file.suffix}"
        target = folder / (f"_{name}" if PureWindowsPath(name).is_reserved() else name)
        try:
            os.link(result.file, target)
            return str(target)
        except FileExistsError:
            if not target.is_symlink() and os.path.samefile(result.file, target):
                return str(target)
    raise ValueError("Could not find a free filename in the download folder.")


def number(value):
    return value if isinstance(value, (float, int)) and math.isfinite(value) and value >= 0 else None


def transfer_text(progress):
    if progress.get("processing"):
        return "Finishing file", "", ""
    downloaded = number(progress.get("downloaded_bytes"))
    total = number(progress.get("total_bytes")) or number(progress.get("total_bytes_estimate"))
    speed = number(progress.get("speed"))
    eta = number(progress.get("eta"))
    percent = f"{min(100, downloaded * 100 / total):.0f}%" if downloaded is not None and total else ""
    if not percent and downloaded is not None:
        percent = f"{downloaded / 1048576:.1f} MB"
    rate = f"{speed / 1048576:.1f} MB/s" if speed is not None else ""
    minutes, seconds = divmod(int(eta), 60) if eta is not None else (0, 0)
    remaining = f"{minutes}:{seconds:02}" if eta is not None else ""
    return percent, rate, remaining


class DownloadQueue(QObject):
    changed = Signal()
    library_changed = Signal(bool)
    progress_changed = Signal(int, object)
    finished = Signal(int, object, str)

    def __init__(self, library, parent=None, *, output_directory=None):
        super().__init__(parent)
        self.library = library
        self.output_directory = output_directory
        self.repository = DownloadRepository(library)
        self.active = None
        self.progress = {}
        self.thread = None
        self.cancel = threading.Event()
        self.closed = False
        self.lock = try_lock(library.directory / "downloads.lock")
        self.owns_queue = self.lock is not None
        if self.owns_queue:
            self.repository.recover()
        self.paused = bool(self.pending)
        self.progress_changed.connect(self.update_progress)
        self.finished.connect(self.finish)

    @property
    def pending(self):
        return self.repository.pending

    def rows(self):
        return self.repository.rows()

    def enqueue(self, keys, audio, collection):
        folder = (self.output_directory or download_directory()) / ("music" if audio else "video")
        self.repository.enqueue(keys, audio, collection, folder)
        self.library_changed.emit(False)
        self.changed.emit()
        self.start_next()

    def start_next(self):
        if self.closed or not self.owns_queue or self.paused or self.active is not None:
            return
        job = self.repository.claim()
        if job is None:
            return
        self.active = job["id"]
        self.progress = {}
        self.cancel = threading.Event()
        self.thread = threading.Thread(target=self.process, args=(dict(job), self.cancel), daemon=True)
        self.thread.start()
        self.changed.emit()

    def process(self, job, cancel):
        try:
            result = download_file(job, self.library.directory, cancel,
                                   lambda value: self.progress_changed.emit(job["id"], value))
            error = ""
        except (OSError, ValueError, subprocess.SubprocessError) as failure:
            result = None
            error = str(failure)
        except Exception:
            result = None
            error = "Could not finish the download."
        if not self.closed:
            self.finished.emit(job["id"], result, error)

    def update_progress(self, key, values):
        if not self.closed and key == self.active:
            title = self.progress.get("title")
            self.progress = dict(values)
            if title:
                self.progress.setdefault("title", title)
            self.changed.emit()

    def finish(self, key, result, error):
        if self.closed or self.active != key:
            return
        saved = False
        job = self.repository.get(key)
        if self.cancel.is_set():
            state, error = "cancelled", ""
        elif result is None:
            state = "failed"
        else:
            try:
                self.repository.complete(job, result, lambda: publish_file(job, result))
                saved = True
            except (OSError, ValueError, sqlite3.Error) as failure:
                error = str(failure)
                state = "failed"
        if saved:
            shutil.rmtree(stage_for(job), ignore_errors=True)
            self.library_changed.emit(not job["audio"] and not result.artwork)
        else:
            self.repository.finish(key, state, error)
        self.active = None
        self.progress = {}
        self.changed.emit()
        QTimer.singleShot(0, self.start_next)

    def cancel_job(self, key):
        if not self.owns_queue:
            return
        if key == self.active:
            self.cancel.set()
        else:
            self.repository.cancel(key)
        self.changed.emit()

    def retry(self, key):
        if self.owns_queue and key != self.active:
            self.repository.retry(key)
            self.resume()

    def resume(self):
        self.paused = False
        self.start_next()
        self.changed.emit()

    def close(self):
        self.closed = True
        self.cancel.set()
        if self.thread is not None:
            self.thread.join(timeout=0.8)
        if self.lock is not None:
            self.lock.close()
