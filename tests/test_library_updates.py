import os
import tempfile
import threading
import unittest
from pathlib import Path

from backend.home_player.library.repository import LibraryRepository
from desktop_fixture import ControllerFixture


class MusicFolderSetupTest(ControllerFixture, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.music = root / "Music"
        self.music.mkdir()
        (self.music / "Track.flac").touch()
        self.data = root / "data"

    def test_adding_a_music_folder_to_an_empty_library_suggests_music(self):
        app = self.open_controller(self.data)
        self.assertTrue(app.library.set_root(str(self.music), "audio"))
        app.repository.scan_root(str(self.music), "audio", threading.Event())
        snapshot = app.library_snapshot()
        self.assertEqual(len(snapshot["tracks"]), 1)
        self.assertEqual(snapshot["tracks"], snapshot["recentMusic"])
        self.assertEqual(snapshot["videos"], [])

    def test_existing_music_only_library_appears_on_home_at_relaunch(self):
        library = LibraryRepository(self.data)
        try:
            library.set_root(str(self.music), "audio")
            library.scan_root(str(self.music), "audio", threading.Event())
        finally:
            library.close()
        snapshot = self.open_controller(self.data).library_snapshot()
        self.assertEqual(len(snapshot["recentMusic"]), 1)
        self.assertFalse(snapshot["recentVideos"])


class FileReplacementTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.media_root = self.root / "Videos"
        self.media_root.mkdir()
        self.file = self.media_root / "Episode S01E01.mp4"
        self.file.write_bytes(b"old media")
        self.path = str(self.file)
        self.library = LibraryRepository(self.root / "data")
        self.addCleanup(self.library.close)
        self.library.set_root(str(self.media_root), "video")
        self.collection = self.library.collections.create("Soundtracks")
        self.library.collections.add_tracks(self.collection, [self.path])
        self.rescan()
        self.old_stamp = self.library.get(self.path)["stamp"]
        self.library.progress.save_video(self.path, 200, 200, ended=True)
        self.library.progress.save_audio(self.path, 60)

    def rescan(self):
        self.assertEqual(self.library.scan_root(str(self.media_root), "video", threading.Event()), [])

    def replace_file(self):
        replacement = self.root / "replacement.mp4"
        replacement.write_bytes(b"new media")
        os.replace(replacement, self.file)

    def test_rescan_clears_watch_and_listening_progress_for_a_replacement(self):
        self.replace_file()
        self.rescan()

        row = self.library.get(self.path)
        self.assertIsNone(row["position"])
        self.assertIsNone(row["complete"])
        self.assertIsNone(row["listening_position"])
        self.assertEqual([row["path"] for row in self.library.tracks(self.collection)], [self.path])

    def test_timestamp_only_changes_preserve_progress(self):
        stat = self.file.stat()
        os.utime(self.file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
        self.rescan()

        row = self.library.get(self.path)
        self.assertNotEqual(row["stamp"], self.old_stamp)
        self.assertEqual(row["position"], 200)
        self.assertTrue(row["complete"])
        self.assertEqual(row["listening_position"], 60)

    def test_a_playing_replaced_file_cannot_write_its_old_progress_back(self):
        self.replace_file()
        self.rescan()
        stamp = self.library.get(self.path)["stamp"]
        self.library.progress.save_video(self.path, 25, 300, stamp=stamp)
        self.library.progress.save_audio(self.path, 35, stamp=stamp)
        self.library.progress.save_video(self.path, 200, 200, ended=True, stamp=self.old_stamp)
        self.library.progress.save_audio(self.path, 0, ended=True, stamp=self.old_stamp)

        row = self.library.get(self.path)
        self.assertEqual(row["position"], 25)
        self.assertFalse(row["complete"])
        self.assertEqual(row["listening_position"], 35)


if __name__ == "__main__":
    unittest.main()
