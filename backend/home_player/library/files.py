import re
from pathlib import Path


VIDEO = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".mpg", ".mpeg",
         ".ts", ".m2ts", ".wmv", ".ogv", ".vob", ".flv"}
AUDIO = {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".wma",
         ".aiff", ".aif", ".alac", ".ape", ".mka", ".oga", ".aifc"}
EPISODE = re.compile(r"(?<![A-Z0-9])S(\d{1,3})[ ._-]*E(\d{1,3})(?!\d)", re.I)


def classify(path):
    extension = Path(path).suffix.lower()
    if extension in VIDEO:
        return "video"
    if extension in AUDIO:
        return "audio"
    return None


def filename_order(path):
    return [int(part) if part.isdigit() else part.casefold()
            for part in re.split(r"([0-9]+)", Path(path).name)]


def inspect_path(path):
    kind = classify(path)
    if not kind:
        return None
    try:
        if not Path(path).is_file():
            return None
        stats = Path(path).stat()
    except OSError:
        return None
    stem = Path(path).stem
    title = stem if kind == "audio" else clean_title(stem)
    series = season = episode = None
    match = EPISODE.search(stem) if kind == "video" else None
    if match:
        season, episode = map(int, match.groups())
        parent = Path(path).parent
        if re.fullmatch(r"(?:season|series|s)[ ._-]*\d+", parent.name, re.I):
            parent = parent.parent
        series = clean_title(stem[:match.start()]) or clean_title(parent.name) or "Unknown series"
        suffix = clean_title(stem[match.end():])
        title = suffix or f"Episode {episode}"
    stamp = f"{stats.st_dev}:{stats.st_ino}:{stats.st_mtime_ns}:{stats.st_size}"
    return (path, kind, title, series, season, episode, stamp)


def clean_title(value):
    return re.sub(r"[._]+", " ", value).strip(" -")


def file_identity(stamp):
    # A timestamp change or a drive reconnect can change the stamp for the same file.
    _, inode, _, size = stamp.split(":")
    return inode, size
