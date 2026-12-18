# Home Player

Home Player is a desktop app for watching local videos and organizing music. Library browsing and playback work offline. It plays media through LibVLC and stores settings, library details, artwork, and playback progress locally.

## Run on Ubuntu

Install the native Ubuntu packages. Home Player needs Ubuntu 22.04 or newer. `libxcb-cursor0` is required by the Qt 6 X11 plugin. mpv is optional and appears in **Open with** when installed.

```bash
sudo apt install vlc ffmpeg libxcb-cursor0 mpv
```

From this directory, prepare the Python environment and build the frontend. The environment installs PySide6 (Qt 6) and its web engine from PyPI. The frontend build requires Node.js 20.19+ or 22.12+. The desktop app uses the build output at runtime.

```bash
uv venv --python /usr/bin/python3 .venv
uv pip sync --python .venv/bin/python backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m home_player
```

The launcher opens the React desktop UI in a PySide6 window with Qt WebEngine and uses embedded LibVLC on X11 or XWayland. FFmpeg and ffprobe generate thumbnails and read media tags. All media stays on your computer.

## Run on Windows

These PowerShell commands target 64-bit Windows on Intel or AMD. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), Node.js 20.19+ or 22.12+, 64-bit [VLC 3](https://www.videolan.org/vlc/download-windows.html), and FFmpeg. Make sure both `ffmpeg.exe` and `ffprobe.exe` are on `PATH`. Home Player finds VLC in its standard installation folder or next to `vlc.exe` on `PATH`.

Run from the repository root in PowerShell.

```powershell
uv venv --python 3.12 .venv
uv pip sync --python .venv\Scripts\python.exe backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m home_player
```

For **Open with mpv**, add `mpv.exe` to `PATH`. For **Add from URL**, add `yt-dlp.exe` to `PATH` and use an NTFS download folder. For **Prepare with Codex**, install the [native Windows Codex CLI](https://learn.chatgpt.com/docs/codex/cli), make sure `codex.exe` is on `PATH`, and sign in.

## Playback controls

- Click the timeline to seek to that position, or drag the handle to scrub.
- Use the jump icons or the Left and Right arrow keys to skip backward or forward in the built-in player. Open the **Settings** gear and select **Player** to set the interval to 5, 10, or 15 seconds. The default is 10 seconds.
- When a series episode ends, **Up Next** offers the next available unwatched episode. Enable autoplay in **Settings → Player** to start it after a five-second countdown. Use **Cancel** to return to the library.
- External players use their own playback controls and shortcuts.

## Use the library

- Drag the divider to resize the pinned sidebar. Use the sidebar toggle to unpin it, then hover over the left strip or tab to the toggle to reveal it. Pin it to keep it open. You can also drag local files over the strip and drop them onto a collection.
- Home opens with **Continue watching**, **Continue listening**, and separate recently added rows for videos and music when those rows have items. Continue cards play with one click. Recently added cards follow the order in which files entered the library. One series card represents its episodes.
- Use the search box or **Ctrl+F** to find movies, series, episodes, tracks, and collections. Press **Down** to focus results, **Enter** to open the selected result, or **Escape** to dismiss search. Use **Back to search** to return to the same query and selection.
- Open **Manage library → Library folders** to add folders for Videos, Music, or both. When you add a music folder to an empty video library, Home Player shows **Music**. The app scans subfolders at startup. Select **Manage library → Rescan** to find files added during the session and clear old progress for detected replacements.
- Use **Add files** in Videos to add individual videos. Open a video card for its detail page. In Music, select a track and click **Details**, or double-click to play it.
- Use filenames such as `Show Name - S01E03 - Episode Name.mkv` for shows. Files with no episode marker appear in **Movies and videos**.
- Open **Continue watching** to resume a video or start the next unwatched episode. A video counts as watched when it ends or reaches 90 percent. Use **Play from beginning** in the video card's context menu to replay it.
- Create a collection and drop local files from the system file manager into its track list or onto its name in the sidebar. Drops add references in filename order and skip duplicates within that collection. Drag to reorder tracks. Double-click a track to play the collection from that track.
- Collections support videos and audio. Each video has a **Watch / Listen** selector. New videos default to Watch. Existing collection entries retain Listen when the library is upgraded. The preference is saved separately for each collection.
- Use **Add to collection** on an item's details, selected videos or tracks, or completed downloads. Choose an existing collection or create one in the picker. It shows existing membership and skips duplicates.
- Playback started inside a collection follows its order. Video completion offers **Up Next** and uses the autoplay setting. Playback skips unavailable entries, resumes unfinished items, and starts completed items from the beginning. Videos started outside collections continue in series order.
- **Continue listening** uses your saved position and remembers your collection for playback. In Music, you can also use **Resume** or double-click a track marked with a saved position. Audio-only playback of a video has its own resume position.
- Right-click an item for **Open with**. Home Player tracks video progress in its built-in player and in mpv sessions launched from the app. A standalone VLC window, a default application, or a chosen executable manages its own playback history.

## Add from URL

Open **Add from URL** and paste YouTube video links, one per line. Choose **Library only** or a destination collection. You can create a collection in the form. Opening the form from a collection preselects it. **Audio only** applies to the whole batch. Select it for highest-quality VBR MP3s. Leave it clear for MKVs with video up to 1080p and source audio.

Set `DOWNLOAD_DIR` in the application's `.env` file. The default `downloads` resolves relative to the application directory, with `video/` and `music/` subfolders. The feature uses the installed yt-dlp, FFmpeg and ffprobe.

Open **Downloads** in the sidebar to see current transfers and completed download history. Filter by All, In progress, Completed, or Failed. Completed rows show artwork, collection membership, **Play**, **Add to collection**, and **Show in library**. Select several available downloads to add them to a collection together. Active rows show transfer progress, speed, and time remaining when available. Cancelled transfers keep their partial files for **Retry**. After relaunch, click **Resume downloads**. Pasting an existing video ID in the same output mode reuses its completed file.

Completed files appear in Videos or Music with their YouTube title, channel, source, and available cached artwork. Both video and audio downloads join the selected destination collection. If a downloaded file is moved or deleted, its history entry shows **File unavailable** and offers **Download again**. Recovery preserves collection memberships and playback preferences. Open an item's details to use **Prepare with Codex**.

## Prepare library details

Sign in to the local Codex CLI to look up titles, descriptions, and artwork. Home Player sends filename and tag hints in batches of up to five. Preparation uses the network. The app caches downloaded artwork locally and uses embedded art, a frame, or an icon when a cover is unavailable.

- New files start preparation in the background. Open **Manage library → Library preparation** and select **Prepare existing library** for files added before this feature. Select **Resume processing** to pick up pending work after relaunch.
- Open a detail page to edit its library title, description, artwork, or episode information. **Show in Files** opens the containing folder. The source filename stays the same, and later Codex results preserve your edits.
- On a file marked **Needs a hint**, enter a short clue or click **Skip**. The file stays playable and the next batch continues.

Home Player stores its data in `$XDG_DATA_HOME/home-player` or `~/.local/share/home-player` on Linux and in `%LOCALAPPDATA%\home-player` on Windows. Set `--data-dir` to launch with an isolated library. Media references use absolute paths on the machine that indexed them. On the other computer, add the local folders to its library.

Run the automated tests with `.venv/bin/python -m unittest discover -s tests` on Linux or `.\.venv\Scripts\python.exe -m unittest discover -s tests` on Windows.

## Verify on an isolated library

Create a fixture in a new directory. It contains synthetic MKV episodes and an MP3 with seeded resume positions.

```bash
.venv/bin/python -m scripts.create_preview_library .preview/playback-check
.venv/bin/python -m home_player --data-dir .preview/playback-check
```

Add `--copy-from /path/to/existing-library` to the fixture command to rehearse an upgrade. It backs up SQLite, copies settings, caches, and available staging files, and directs new downloads into the preview directory. Media references retain their original paths. A copied library waits for explicit resume before starting Codex preparation.

Use a fresh synthetic fixture for the automated smoke check in a desktop session.

```bash
.venv/bin/python -m scripts.create_preview_library .preview/smoke-check
.venv/bin/python -m scripts.check_desktop_preview --data-dir .preview/smoke-check
.venv/bin/python -m scripts.export_desktop_schema --check
```

In PowerShell, run the same check with the Windows virtual environment.

```powershell
.\.venv\Scripts\python.exe -m scripts.create_preview_library .preview/smoke-check
.\.venv\Scripts\python.exe -m scripts.check_desktop_preview --data-dir .preview/smoke-check
.\.venv\Scripts\python.exe -m scripts.export_desktop_schema --check
```

When the API contract changes, run `.venv/bin/python -m scripts.export_desktop_schema` and `npm --prefix frontend run schema` before rebuilding. See the [migration plan](MIGRATION_PLAN.md) and [parity baseline](MIGRATION_BASELINE.md) for the release checks.

## Backend structure

The FastAPI application registers feature routers in [desktop/api.py](backend/home_player/desktop/api.py). Library, collections, playback, downloads, preparation, and settings each define their HTTP endpoints, Pydantic schemas, and service operations inside their feature package. SQLite queries live in repositories. The desktop app owns dependency creation, the Qt-thread dispatcher, and the local session.

When adding an operation, add it to the owning feature's router and service. Put new persistence queries in that feature's repository when it owns the data. Use the existing library snapshot for information displayed together on startup.
