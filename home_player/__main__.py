"""Launch the React desktop app, through its project runtime."""

import os
import subprocess
import sys
from pathlib import Path


def main():
    environment = Path(__file__).resolve().parents[1] / ".venv"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if Path(sys.prefix).resolve() != environment.resolve() and python.is_file():
        command = [str(python), "-m", "backend.home_player.desktop", *sys.argv[1:]]
        if os.name == "nt":
            return subprocess.call(command)
        os.execv(python, command)

    from backend.home_player.desktop.__main__ import main as run_desktop

    return run_desktop()


if __name__ == "__main__":
    sys.exit(main())
