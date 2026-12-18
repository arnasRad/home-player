"""Create a new, isolated library using the current release's storage format."""

import argparse
import json
import shutil
import sqlite3
import subprocess
from pathlib import Path

from backend.home_player.library.repository import LibraryRepository


def generate(path, arguments):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", *arguments, str(path)],
                   check=True)


def copy_library(source, directory):
    database = source / "library.sqlite3"
    if not database.is_file():
        raise FileNotFoundError(database)
    for name in ("artwork", "thumbnails"):
        if (source / name).is_dir():
            shutil.copytree(source / name, directory / name)
    if (source / "settings.ini").is_file():
        shutil.copy2(source / "settings.ini", directory / "settings.ini")

    read_only = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    backup = sqlite3.connect(directory / "library.sqlite3")
    try:
        read_only.backup(backup)
    finally:
        backup.close()
        read_only.close()

    def cached_path(value):
        if not value:
            return value
        path = Path(value)
        if path.is_absolute() and path.is_relative_to(source):
            return str(directory / path.relative_to(source))
        return value

    def details(data):
        fields = json.loads(data)
        if "artwork" in fields:
            fields["artwork"] = cached_path(fields["artwork"])
        return json.dumps(fields)

    library = LibraryRepository(directory)
    try:
        db = library.db
        with db:
            db.executemany("UPDATE media SET thumbnail = ? WHERE path = ?",
                           [(cached_path(art), path) for path, art in db.execute("SELECT path, thumbnail FROM media")])
            db.executemany("UPDATE collection_details SET artwork = ? WHERE collection = ?",
                           [(cached_path(art), key) for key, art in db.execute("SELECT collection, artwork FROM collection_details")])
            db.executemany("UPDATE media_details SET prepared = ?, edits = ? WHERE path = ?",
                           [(details(prepared), details(edits), path)
                            for path, prepared, edits in db.execute("SELECT path, prepared, edits FROM media_details")])
            db.executemany("UPDATE youtube_details SET details = ? WHERE path = ?",
                           [(details(fields), path) for path, fields in db.execute("SELECT path, details FROM youtube_details")])
            for job in db.execute("SELECT * FROM downloads").fetchall():
                folder = directory / "downloads" / ("music" if job["audio"] else "video")
                stage = Path(job["folder"]) / ".home-player-partials" / job["video_id"]
                if stage.is_dir():
                    shutil.copytree(stage, folder / ".home-player-partials" / job["video_id"])
                db.execute("UPDATE downloads SET folder = ? WHERE id = ?", (str(folder), job["id"]))
    finally:
        library.close()


def seed_library(directory):
    media = directory / "media"
    media.mkdir()
    video = media / "Test Signal - S01E01 - First Light.mkv"
    episode = media / "Test Signal - S01E02 - Second Light.mkv"
    audio = media / "Calibration Tone.mp3"
    for path, pattern in ((video, "testsrc2"), (episode, "smptebars")):
        generate(path, ["-f", "lavfi", "-i", f"{pattern}=size=640x360:rate=24",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
                        "-t", "36", "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-af", "volume=0.1"])
    generate(audio, ["-f", "lavfi", "-i", "sine=frequency=330:sample_rate=44100",
                     "-t", "36", "-c:a", "libmp3lame", "-af", "volume=0.1"])

    library = LibraryRepository(directory)
    try:
        library.add_videos([str(video), str(episode)])
        collection = library.collections.create("Playback checks")
        library.collections.add_tracks(collection, [str(video), str(audio)])
        library.collections.set_mode(collection, [str(video)], "audio")
        library.progress.save_video(str(video), 8, 36)
        library.progress.save_audio(str(audio), 4)
    finally:
        library.close()



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--copy-from", type=Path, help="Copy an existing library instead of generating fixtures.")
    args = parser.parse_args()
    directory = args.directory.resolve()
    source = args.copy_from.resolve() if args.copy_from else None
    if source and directory.is_relative_to(source):
        parser.error("Choose a destination outside the source library.")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    if source:
        copy_library(source, directory)
    else:
        seed_library(directory)
    (directory / "migration-preview").write_text("copy\n" if source else "fixture\n")
    print(directory)


if __name__ == "__main__":
    main()
