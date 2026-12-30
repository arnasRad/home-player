import ctypes as C
import ctypes.util
import json
import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QDir, QObject, QProcess, QTemporaryDir, QTimer, Signal
from PySide6.QtNetwork import QLocalSocket


def initialize_desktop():
    if not sys.platform.startswith("linux"):
        return
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    library = ctypes.util.find_library("X11")
    if library:
        C.CDLL(library).XInitThreads()


def vlc_executable():
    if os.name == "nt":
        program_files = os.environ.get("ProgramFiles")
        if program_files:
            installed = Path(program_files) / "VideoLAN" / "VLC" / "vlc.exe"
            if installed.is_file():
                return str(installed)
        return shutil.which("vlc.exe")
    return shutil.which("vlc")


class VLC:
    """The small subset of the LibVLC 3 API used by the desktop player."""

    ENDED = 6
    ERROR = 7

    def __init__(self):
        try:
            if os.name == "nt":
                executable = vlc_executable()
                if executable is None:
                    raise OSError("VLC executable not found")
                self.lib = C.CDLL(str(Path(executable).with_name("libvlc.dll")))
            else:
                self.lib = C.CDLL("libvlc.so.5")
        except OSError as error:
            raise RuntimeError("Install VLC 3 with the same architecture as Python to use the built-in player.") from error
        pointer = C.c_void_p
        self.new = self.bind("new", pointer, C.c_int, C.POINTER(C.c_char_p))
        self.release = self.bind("release", None, pointer)
        self.player_new = self.bind("media_player_new", pointer, pointer)
        self.player_release = self.bind("media_player_release", None, pointer)
        self.media_new = self.bind("media_new_path", pointer, pointer, C.c_char_p)
        self.media_release = self.bind("media_release", None, pointer)
        self.add_option = self.bind("media_add_option", None, pointer, C.c_char_p)
        self.set_media = self.bind("media_player_set_media", None, pointer, pointer)
        if os.name == "nt":
            self.set_window = self.bind("media_player_set_hwnd", None, pointer, pointer)
        else:
            self.set_window = self.bind("media_player_set_xwindow", None, pointer, C.c_uint32)
        self.set_mouse = self.bind("video_set_mouse_input", None, pointer, C.c_uint)
        self.set_keyboard = self.bind("video_set_key_input", None, pointer, C.c_uint)
        self.play_media = self.bind("media_player_play", C.c_int, pointer)
        self.stop_media = self.bind("media_player_stop", None, pointer)
        self.pause_media = self.bind("media_player_set_pause", None, pointer, C.c_int)
        self.get_time = self.bind("media_player_get_time", C.c_int64, pointer)
        self.get_duration = self.bind("media_player_get_length", C.c_int64, pointer)
        self.set_time = self.bind("media_player_set_time", None, pointer, C.c_int64)
        self.get_state = self.bind("media_player_get_state", C.c_int, pointer)
        self.get_seekable = self.bind("media_player_is_seekable", C.c_int, pointer)
        self.set_volume = self.bind("audio_set_volume", C.c_int, pointer, C.c_int)
        options = (C.c_char_p * 2)(b"--no-video-title-show", b"--no-metadata-network-access")
        self.instance = self.new(len(options), options)
        if not self.instance:
            raise RuntimeError("VLC could not initialize.")
        self.player = self.player_new(self.instance)
        if not self.player:
            self.release(self.instance)
            raise RuntimeError("VLC could not create a player.")
        self.set_mouse(self.player, 0)
        self.set_keyboard(self.player, 0)
        self.pending_seek = None

    def bind(self, name, result, *arguments):
        method = getattr(self.lib, f"libvlc_{name}")
        method.argtypes = arguments
        method.restype = result
        return method

    def play(self, path, window, start, volume):
        media = self.media_new(self.instance, os.fsencode(path))
        if not media:
            raise RuntimeError("VLC could not open this file.")
        try:
            if not window:
                self.add_option(media, b":no-video")
            elif os.name == "nt":
                # Set this on the input. LibVLC 3's player shadows the instance decoder option.
                self.add_option(media, b":avcodec-hw=none")
            self.set_window(self.player, window or 0)
            self.set_media(self.player, media)
            self.pending_seek = start or None
            if self.play_media(self.player) < 0:
                raise RuntimeError("VLC could not start playback.")
            self.volume(volume)
        finally:
            self.media_release(media)

    def poll(self):
        state = self.get_state(self.player)
        position = self.get_time(self.player) / 1000
        duration = self.get_duration(self.player) / 1000
        if self.pending_seek is not None and state == 3 and self.is_seekable():
            position = self.pending_seek
            self.seek(position)
            self.pending_seek = None
        return state, position, duration

    def seek(self, seconds):
        self.set_time(self.player, round(seconds * 1000))

    def is_seekable(self):
        return bool(self.get_seekable(self.player))

    def pause(self):
        self.pause_media(self.player, int(self.get_state(self.player) != 4))

    def volume(self, volume):
        self.set_volume(self.player, volume)

    def stop(self):
        self.stop_media(self.player)
        self.pending_seek = None

    def close(self):
        self.stop()
        self.player_release(self.player)
        self.release(self.instance)


class Mpv(QObject):
    finished = Signal(bool, str)

    def __init__(self, path, start, parent):
        super().__init__(parent)
        self.position = start
        self.duration = 0.0
        self.directory = None
        if os.name == "nt":
            self.endpoint = rf"\\.\pipe\home-player-{uuid4().hex}"
        else:
            self.directory = QTemporaryDir(QDir.temp().filePath("home-player-XXXXXX"))
            if not self.directory.isValid():
                raise RuntimeError("Could not create an mpv control socket directory.")
            self.endpoint = self.directory.filePath("mpv.sock")
        self.socket = QLocalSocket(self)
        self.socket.connected.connect(self.observe)
        self.socket.readyRead.connect(self.read)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.discard_output)
        self.process.finished.connect(self.process_finished)
        self.process.errorOccurred.connect(self.process_error)
        self.retry = QTimer(self)
        self.retry.setInterval(100)
        self.retry.timeout.connect(self.connect_socket)
        self.ended = False
        self.reported = False
        self.closing = False
        self.path = path
        self.start = start

    def open(self, executable):
        self.process.start(executable, [
            f"--input-ipc-server={self.endpoint}", f"--start={self.start:.3f}",
            "--resume-playback=no", "--save-position-on-quit=no", "--idle=no", "--", self.path,
        ])
        if not self.reported:
            self.retry.start()

    def connect_socket(self):
        if self.socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
            self.socket.connectToServer(self.endpoint)

    def observe(self):
        self.retry.stop()
        for index, name in enumerate(("time-pos", "duration"), start=1):
            self.command("observe_property", index, name)
        self.command("request_log_messages", "no")

    def command(self, *arguments):
        self.socket.write((json.dumps({"command": arguments}) + "\n").encode())
        self.socket.flush()

    def read(self):
        while self.socket.canReadLine():
            try:
                message = json.loads(bytes(self.socket.readLine()))
            except (ValueError, UnicodeError):
                continue
            if message.get("event") == "end-file":
                self.ended = message.get("reason") == "eof"
            if message.get("event") == "property-change":
                data = message.get("data")
                if isinstance(data, (int, float)):
                    if message.get("name") == "time-pos":
                        self.position = data
                    elif message.get("name") == "duration":
                        self.duration = data

    def discard_output(self):
        self.process.readAllStandardOutput()

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.report(False, "Could not start mpv.")

    def process_finished(self, code, status):
        self.read()
        failed = (code != 0 or status == QProcess.ExitStatus.CrashExit) and not self.closing
        self.report(self.ended, "mpv exited before playback finished." if failed else "")

    def report(self, ended, error):
        if self.reported:
            return
        self.reported = True
        self.retry.stop()
        self.finished.emit(ended, error)

    def close(self):
        self.closing = True
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.command("quit")
            if not self.process.waitForFinished(350):
                self.process.terminate()
                if not self.process.waitForFinished(350):
                    self.process.kill()
                    self.process.waitForFinished(350)
        self.socket.abort()
        if self.directory is not None:
            self.directory.remove()
        self.deleteLater()
