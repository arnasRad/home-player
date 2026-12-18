import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from backend.home_player.downloads.service import DownloadService
from backend.home_player.downloads.queue import (
    DownloadQueue, DownloadResult, build_command, publish_file, run_transfer, stage_for, transfer_text,
)
from backend.home_player.downloads.sources import download_directory, youtube_id
from backend.home_player.library.repository import LibraryRepository


KEY = "abcdefghijk"


class DownloadProcessTest(unittest.TestCase):
    def test_reads_utf8_progress_and_final_line_without_newline(self):
        messages = []
        output = 'HOME_TITLE:"Žinutė"\nHOME_PROGRESS:{"downloaded_bytes":123}'
        command = [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({output.encode()!r})"]
        self.assertTrue(run_transfer(command, threading.Event(), messages.append))
        self.assertEqual(messages, [{"title": "Žinutė"}, {"downloaded_bytes": 123}])

    def test_cancels_child_while_its_output_is_idle(self):
        cancel = threading.Event()
        command = [sys.executable, "-u", "-c",
                   "import time; print('HOME_PROCESSING'); time.sleep(5); raise SystemExit(3)"]
        self.assertFalse(run_transfer(command, cancel, lambda _: cancel.set()))

    def test_publish_escapes_windows_filename_characters_and_device_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            staged = folder / "media.mkv"
            staged.touch()
            result = DownloadResult(staged, 'AUX.example:  "Why?"', "", 30, None)
            job = {"folder": folder, "video_id": KEY}
            target = Path(publish_file(job, result))
            self.assertEqual(target.name, f"_AUX.example    Why [{KEY}].mkv")
            self.assertTrue(target.samefile(staged))
            self.assertEqual(publish_file(job, result), str(target))


class DownloadsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.library = LibraryRepository(self.root / "library")
        self.addCleanup(self.library.close)
        config = patch("backend.home_player.downloads.queue.download_directory", return_value=self.root / "downloads")
        config.start()
        self.addCleanup(config.stop)

    def open_queue(self):
        queue = DownloadQueue(self.library)
        self.addCleanup(queue.close)
        return queue

    def until(self, condition):
        for _ in range(150):
            if condition():
                return
            QTest.qWait(20)
        self.assertTrue(condition())

    @staticmethod
    def completed(job, data, cancel, progress):
        stage = stage_for(job)
        stage.mkdir(parents=True, exist_ok=True)
        media = stage / ("media.mp3" if job["audio"] else "media.mkv")
        media.write_bytes(b"fixture")
        return DownloadResult(media, "A YouTube title", "Example channel", 30, None)

    def test_collection_import_deduplicates_and_preserves_youtube_details(self):
        queue = self.open_queue()
        one = self.library.collections.create("One")
        two = self.library.collections.create("Two")
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed) as download:
            queue.enqueue([KEY, KEY], True, one)
            self.until(lambda: queue.rows()[0]["state"] == "complete")
            queue.enqueue([KEY], True, two)
            self.assertEqual(download.call_count, 1)
            queue.enqueue([KEY], False, None)
            self.until(lambda: len(queue.rows()) == 2 and all(r["state"] == "complete" for r in queue.rows()))
        row, = self.library.tracks()
        self.assertEqual(row["title"], "A YouTube title")
        self.assertEqual(row["artist"], "Example channel")
        self.assertEqual(row["source"], f"https://www.youtube.com/watch?v={KEY}")
        self.assertEqual(self.library.tracks(one)[0]["path"], self.library.tracks(two)[0]["path"])
        self.assertEqual(self.library.videos()[0]["title"], "A YouTube title")
        self.assertEqual(self.library.preparation.counts(), {})
        self.assertEqual(self.library.preparation.queue_existing(), 0)
        self.assertEqual(self.library.preparation.queue_download(row["path"]), 1)

    def test_cancel_keeps_partial_for_retry(self):
        queue = self.open_queue()
        started = threading.Event()

        def interrupted(job, data, cancel, progress):
            stage = stage_for(job)
            stage.mkdir(parents=True)
            (stage / "media.mp3.part").write_bytes(b"partial")
            started.set()
            cancel.wait(2)
            return None

        with patch("backend.home_player.downloads.queue.download_file", side_effect=interrupted):
            queue.enqueue([KEY], True, None)
            self.assertTrue(started.wait(1))
            queue.cancel_job(queue.active)
            self.until(lambda: queue.rows()[0]["state"] == "cancelled")
        job = queue.rows()[0]
        self.assertTrue((stage_for(job) / "media.mp3.part").is_file())
        self.assertEqual(self.library.tracks(), [])
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed):
            queue.retry(job["id"])
            self.until(lambda: queue.rows()[0]["state"] == "complete")
        self.assertEqual(len(self.library.tracks()), 1)

    def test_submitted_batch_exposes_imported_media_to_the_frontend(self):
        downloads = DownloadService(self.library, self.root / "downloads", None)
        self.addCleanup(downloads.queue.close)
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed):
            downloads.enqueue(f"https://youtu.be/{KEY}\nhttps://youtu.be/01234567890", True, None)
            self.until(lambda: len(downloads.queue.rows()) == 2 and
                       all(row["state"] == "complete" for row in downloads.queue.rows()))
        rows = downloads.snapshot()["rows"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["audio"] and row["media"] and row["state"] == "complete" for row in rows))

    def test_relaunch_waits_for_explicit_resume(self):
        with self.library.db:
            self.library.db.execute("INSERT INTO downloads (video_id, audio, folder, state) "
                                    "VALUES (?, 0, ?, 'running')", (KEY, str(self.root / "video")))
        queue = self.open_queue()
        self.assertEqual(queue.rows()[0]["state"], "queued")
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed) as download:
            queue.start_next()
            download.assert_not_called()
            queue.resume()
            self.until(lambda: queue.rows()[0]["state"] == "complete")

    def test_config_uses_application_directory_and_formats_are_exclusive(self):
        config = self.root / ".env"
        config.write_text('DOWNLOAD_DIR="my media"\n', encoding="utf-8")
        self.assertEqual(download_directory(self.root), self.root / "my media")
        self.assertIn("bv*[height<=1080]+ba/b[height<=1080]",
                      build_command("yt-dlp", {"audio": 0, "video_id": KEY}, self.root))
        audio = build_command("yt-dlp", {"audio": 1, "video_id": KEY}, self.root)
        self.assertEqual(audio[audio.index("--audio-quality") + 1], "0")
        self.assertNotIn("--remux-video", audio)

    def test_youtube_links_and_progress(self):
        self.assertEqual(youtube_id(f"https://www.youtube.com/watch?v={KEY}&list=RDabc"), KEY)
        self.assertEqual(youtube_id(f"https://youtu.be/{KEY}?t=4"), KEY)
        self.assertIsNone(youtube_id("https://www.youtube.com/playlist?list=RDabc"))
        self.assertIsNone(youtube_id(f"https://www.youtube.com.example.org/watch?v={KEY}"))
        self.assertEqual(transfer_text({"downloaded_bytes": 4, "total_bytes": 8, "eta": 65,
                                        "speed": 1048576}), ("50%", "1.0 MB/s", "1:05"))

    def test_video_download_joins_collection_and_can_be_reused(self):
        downloads = DownloadService(self.library, self.root / "downloads", None)
        self.addCleanup(downloads.queue.close)
        one = self.library.collections.create("Watch later")
        two = self.library.collections.create("Favorites")
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed) as transfer:
            downloads.enqueue(f"https://youtu.be/{KEY}", False, one)
            self.until(lambda: downloads.queue.rows()[0]["state"] == "complete")
            job = downloads.snapshot()["rows"][0]
            self.assertTrue(job["available"])
            self.assertEqual(job["collections"], [one])
            path = self.library.tracks(one)[0]["path"]
            self.assertEqual(self.library.collections.modes(one)[path], "video")
            downloads.enqueue(f"https://youtu.be/{KEY}", False, two)
            self.assertEqual(transfer.call_count, 1)
            self.assertEqual(downloads.snapshot()["rows"][0]["collections"], [one, two])
            self.assertEqual(len(self.library.videos()), 1)
            self.assertEqual(self.library.tracks(), [])

    def test_reuse_does_not_restore_removed_membership(self):
        queue = self.open_queue()
        one = self.library.collections.create("One")
        two = self.library.collections.create("Two")
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed):
            queue.enqueue([KEY], False, one)
            self.until(lambda: queue.rows()[0]["state"] == "complete")
            path = queue.rows()[0]["path"]
            self.library.collections.remove_tracks(one, [path])
            queue.enqueue([KEY], False, two)
        self.assertEqual(self.library.tracks(one), [])
        self.assertEqual(len(self.library.tracks(two)), 1)

    def test_missing_download_recovers_membership_and_mode_after_title_change(self):
        downloads = DownloadService(self.library, self.root / "downloads", None)
        self.addCleanup(downloads.queue.close)
        collection = self.library.collections.create("Saved")
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed):
            downloads.enqueue(f"https://youtu.be/{KEY}", False, collection)
            self.until(lambda: downloads.queue.rows()[0]["state"] == "complete")
        before = downloads.snapshot()["rows"][0]
        old = downloads.queue.rows()[0]["path"]
        self.library.collections.set_mode(collection, [old], "audio")
        Path(old).unlink()
        missing = downloads.snapshot()["rows"][0]
        self.assertFalse(missing["available"])
        self.assertEqual(missing["media"], before["media"])
        self.assertEqual(missing["collections"], [collection])

        def changed_title(*args):
            result = self.completed(*args)
            result.title = "Updated title"
            return result

        with patch("backend.home_player.downloads.queue.download_file", side_effect=changed_title):
            downloads.retry(before["id"])
            self.until(lambda: downloads.queue.rows()[0]["state"] == "complete")
        row, = self.library.tracks(collection)
        self.assertNotEqual(row["path"], old)
        self.assertEqual(self.library.collections.modes(collection)[row["path"]], "audio")
        self.assertTrue(downloads.snapshot()["rows"][0]["available"])
        self.assertEqual(len(self.library.videos()), 1)

    def test_deleted_destination_falls_back_to_library(self):
        queue = self.open_queue()
        collection = self.library.collections.create("Temporary")
        queue.paused = True
        queue.enqueue([KEY], False, collection)
        self.library.collections.delete(collection)
        with patch("backend.home_player.downloads.queue.download_file", side_effect=self.completed):
            queue.resume()
            self.until(lambda: queue.rows()[0]["state"] == "complete")
        self.assertEqual(len(self.library.videos()), 1)

    def test_invalid_destination_rejects_the_batch_without_enqueuing(self):
        queue = self.open_queue()
        with self.assertRaisesRegex(ValueError, "destination collection"):
            queue.enqueue([KEY], False, 987654)
        self.assertEqual(queue.rows(), [])
