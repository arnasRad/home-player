import argparse
import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ..locks import try_lock
from ..playback.engines import initialize_desktop

from .window import DesktopWindow


def default_data_directory():
    if os.name == "nt":
        data_home = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return (data_home / "home-player").resolve()


def main():
    parser = argparse.ArgumentParser(description="Run the Home Player desktop app.")
    parser.add_argument("--data-dir", type=Path, help="Override the local library directory.")
    parser.add_argument("--debug", action="store_true", help="Log desktop integration diagnostics.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    directory = args.data_dir.resolve() if args.data_dir else default_data_directory()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (directory / "library.sqlite3").is_symlink():
        parser.error("The library database must be in the selected data directory.")
    lock = try_lock(directory / "react-desktop.lock")
    if lock is None:
        parser.exit(1, "This library is already open.\n")
    with lock:
        return run_desktop(directory, parser)


def run_desktop(directory, parser):
    initialize_desktop()
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Home Player")
    try:
        window = DesktopWindow(directory, Path(__file__).resolve().parents[3])
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
