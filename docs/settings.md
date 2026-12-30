# Optional features and settings

## External playback

Install mpv and put its executable on `PATH` to use **Open with → mpv** and track video progress in Home Player. On Windows, Home Player looks for VLC in its standard installation folder or finds `vlc.exe` on `PATH`.

On Windows, the built-in player uses software decoding to avoid VLC hardware decoder errors when switching videos. This can increase CPU use, especially for high-resolution videos.

## Add from URL

Install yt-dlp and put it on `PATH` alongside FFmpeg and ffprobe. On Windows, use `yt-dlp.exe` and an NTFS download folder.

In **Add from URL**, paste one YouTube video link per line and choose a destination. **Audio only** saves MP3s. Video downloads use MKV at up to 1080p. Open **Downloads** to track, retry, or resume transfers.

To change the download folder, copy [`.env.example`](../.env.example) to `.env` in the repository root and set `DOWNLOAD_DIR`. The default is `downloads` under the repository root, with `video` and `music` subfolders.

## Prepare with Codex

Install and sign in to the [Codex CLI](https://learn.chatgpt.com/docs/codex/cli). Make sure `codex` on Linux or the native `codex.exe` on Windows is on `PATH`.

Use **Prepare with Codex** on a media item to look up its title, description, and artwork. The lookup sends filename and tag hints to Codex and requires a network connection. Use **Manage library → Library preparation** to prepare existing items or resume queued work.

## Library data

Home Player stores library data and playback history in `$XDG_DATA_HOME/home-player` or `~/.local/share/home-player` on Linux and in `%LOCALAPPDATA%\home-player` on Windows. Use `--data-dir` to launch with an isolated library.

Media references use absolute paths. Add the folders available on each computer to its own library.
