import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


APP_DIR = Path(__file__).resolve().parents[3]
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
def download_directory(app_dir=APP_DIR):
    value = "downloads"
    config = app_dir / ".env"
    if config.is_file():
        for line in config.read_text(encoding="utf-8").splitlines():
            key, separator, setting = line.strip().removeprefix("export ").partition("=")
            if separator and key.strip() == "DOWNLOAD_DIR":
                setting = setting.strip()
                if setting.startswith(("'", '"')):
                    quote = setting[0]
                    setting = setting[1:].partition(quote)[0]
                else:
                    setting = re.split(r"\s+#", setting, maxsplit=1)[0].strip()
                value = setting or value
    return (app_dir / Path(value).expanduser()).resolve()


def youtube_id(line):
    try:
        parts = urlsplit(line.strip())
        if parts.scheme not in ("http", "https") or parts.username or parts.password:
            return None
        host = parts.hostname
        segments = parts.path.strip("/").split("/")
        if host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
            if segments == ["watch"]:
                key = parse_qs(parts.query).get("v", [""])[0]
            elif len(segments) == 2 and segments[0] in ("shorts", "live", "embed"):
                key = segments[1]
            else:
                return None
        elif host in ("youtu.be", "www.youtu.be") and len(segments) == 1:
            key = segments[0]
        else:
            return None
        return key if VIDEO_ID.fullmatch(key) else None
    except ValueError:
        return None


def youtube_url(key):
    return f"https://www.youtube.com/watch?v={key}"
