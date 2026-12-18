# Home Player

A free desktop player for your movies, shows, and music. Add your local folders, mix video and audio in collections, and pick up where you left off. Browsing and playback work offline.

![Home Player showing Continue watching and Continue listening with sample media](docs/images/home.png)

## Build and run from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js](https://nodejs.org/) 20.19 or later on the 20.x line, or 22.12 or later. Run the commands for your platform from the repository root.

### Ubuntu 22.04+

```bash
sudo apt install vlc ffmpeg libxcb-cursor0
uv venv --python /usr/bin/python3 .venv
uv pip sync --python .venv/bin/python backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m home_player
```

### Windows x64

Install 64-bit [VLC 3](https://www.videolan.org/vlc/download-windows.html) and add both `ffmpeg.exe` and `ffprobe.exe` to `PATH`. Use PowerShell.

```powershell
uv venv --python 3.12 .venv
uv pip sync --python .venv\Scripts\python.exe backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m home_player
```

Open **Manage library → Library folders** and add a folder with videos, music, or both.

[Optional features and settings](docs/settings.md) · [Contributing](CONTRIBUTING.md)
