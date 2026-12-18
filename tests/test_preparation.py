import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest

from backend.home_player.library.catalog import media_id
from backend.home_player.library.repository import LibraryRepository
from backend.home_player.preparation.worker import normalized_result
from desktop_fixture import ControllerFixture


class PreparationTest(ControllerFixture, unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = self.root / "library"
        self.library = LibraryRepository(self.data)
        self.addCleanup(self.library.close)

    def add_videos(self, count):
        paths = []
        for index in range(count):
            path = self.root / f"Sample.{index:02}.1080p.mkv"
            path.touch()
            paths.append(str(path))
        self.library.add_videos(paths)
        return paths

    def until(self, condition):
        for _ in range(120):
            if condition():
                return
            QTest.qWait(20)
        self.assertTrue(condition())

    def test_imports_are_queued_once_in_batches_of_five(self):
        paths = self.add_videos(11)
        self.library.add_videos(paths)
        collection = self.library.collections.create("Also in music")
        self.library.collections.add_tracks(collection, paths[:2])
        self.assertEqual(self.library.preparation.queue_existing(), 0)
        catalog = self.library.preparation
        processed = []
        for expected in [5, 5, 1]:
            batch, rows = catalog.claim()
            self.assertEqual(len(rows), expected)
            processed.extend(row["path"] for row in rows)
            catalog.finish(batch, {row["id"]: ({"title": "Prepared"}, True) for row in rows})
        self.assertEqual(processed, paths)
        self.assertEqual(catalog.counts(), {"complete": 11})

    def test_interrupted_batch_waits_for_resume_after_reopening(self):
        paths = self.add_videos(6)
        catalog = self.library.preparation
        batch, first = catalog.claim()
        catalog.finish(batch, {row["id"]: ({"title": "Already done"}, True) for row in first})
        _, interrupted = catalog.claim()
        self.assertEqual(interrupted[0]["path"], paths[-1])

        calls = []

        def finish_batch(directory, executable, rows, cancel):
            calls.append([row["path"] for row in rows])
            return {row["id"]: ({"title": "Resumed"}, True) for row in rows}

        runner = patch("backend.home_player.preparation.worker.prepare_batch", side_effect=finish_batch)
        executable = patch("backend.home_player.preparation.worker.shutil.which", return_value="/test/codex")
        with runner, executable:
            window = self.open_controller(self.data)
            self.assertTrue(window.library_snapshot()["preparation"]["paused"])
            self.assertEqual(calls, [])
            window.preparation.resume()
            self.until(lambda: catalog.counts() == {"complete": 6})
            self.assertFalse(window.library_snapshot()["preparation"]["paused"])
            self.assertEqual(calls, [[paths[-1]]])
            self.assertEqual(self.library.get(paths[0])["title"], "Already done")

    def test_worker_processes_an_eleven_file_import_as_five_five_one(self):
        window = self.open_controller(self.data)
        paths = self.add_videos(11)
        calls = []

        def finish_batch(directory, executable, rows, cancel):
            calls.append([row["path"] for row in rows])
            return {row["id"]: ({"title": "Prepared"}, True) for row in rows}

        runner = patch("backend.home_player.preparation.worker.prepare_batch", side_effect=finish_batch)
        executable = patch("backend.home_player.preparation.worker.shutil.which", return_value="/test/codex")
        with runner, executable:
            window.library.index_finished("")
            self.until(lambda: self.library.preparation.counts() == {"complete": 11})
        self.assertEqual(calls, [paths[:5], paths[5:10], paths[10:]])

    def test_prepare_existing_adds_items_from_before_the_queue(self):
        path, = self.add_videos(1)
        with self.library.db:
            self.library.db.execute("DELETE FROM preparation WHERE path = ?", (path,))
        self.assertEqual(self.library.preparation.counts(), {})
        self.assertEqual(self.library.preparation.queue_existing(), 1)
        self.assertEqual(self.library.preparation.queue_existing(), 0)
        self.assertEqual(self.library.preparation.counts(), {"queued": 1})

    def test_preparation_reports_hint_and_failure_separately_from_queued_work(self):
        window = self.open_controller(self.data)
        self.add_videos(3)
        self.assertEqual(window.library_snapshot()["preparation"]["counts"], {"queued": 3})
        batch, rows = self.library.preparation.claim()
        results = {rows[0]["id"]: ({}, False), rows[1]["id"]: ({}, False)}
        self.library.preparation.finish(batch, results, "Sample preparation error")
        state = window.library_snapshot()["preparation"]
        self.assertEqual(state["counts"], {"failed": 1, "needs_input": 2})
        self.assertIn("Sample preparation error", [row["message"] for row in state["rows"]])

    def test_unclear_item_can_get_one_hint_or_be_skipped(self):
        first, second = self.add_videos(2)
        catalog = self.library.preparation
        batch, rows = catalog.claim()
        catalog.finish(batch, {row["id"]: ({}, False) for row in rows})
        self.assertTrue(catalog.answer(first, "Excerpt from a home recording"))
        self.assertTrue(catalog.answer(second, ""))
        self.assertFalse(catalog.answer(second, "A later guess"))
        batch, rows = catalog.claim()
        self.assertEqual([row["hint"] for row in rows], ["Excerpt from a home recording"])
        catalog.finish(batch, {rows[0]["id"]: ({}, False)})
        self.assertFalse(catalog.answer(first, "Try again"))
        self.assertEqual(catalog.counts(), {"skipped": 2})
        self.assertEqual(self.library.get(second)["title"], "Sample 01")
        self.assertEqual(Path(second).name, "Sample.01.1080p.mkv")

    def test_background_result_keeps_manual_edits(self):
        path, = self.add_videos(1)
        batch, rows = self.library.preparation.claim()
        self.library.metadata.save_edits(path, {"title": "My title", "description": "", "artwork": None})
        self.library.preparation.finish(batch, {rows[0]["id"]: (
            {"title": "Suggested", "description": "Suggestion", "artwork": "/tmp/suggestion.png", "year": 2001},
            True,
        )})
        row = self.library.get(path)
        self.assertEqual(row["title"], "My title")
        self.assertEqual(row["description"], "")
        self.assertIsNone(row["artwork"])
        self.assertEqual(row["year"], 2001)
        self.assertTrue(Path(path).exists())

    def test_artwork_uses_the_source_page_if_the_direct_image_is_unavailable(self):
        source = "https://example.com/movie"
        image = "https://example.com/poster.jpg"
        item = {"match": "matched", "title": "Sample Movie", "source": source, "artwork_url": image}
        direct = patch("backend.home_player.preparation.worker.download_artwork", side_effect=OSError("Forbidden"))
        page = patch("backend.home_player.preparation.worker.download_page_artwork", return_value="/test/local.png")
        with direct as download, page as from_page:
            details, matched = normalized_result(item, self.data, threading.Event())
        self.assertTrue(matched)
        self.assertEqual(details["artwork"], "/test/local.png")
        download.assert_called_once_with(self.data, image)
        from_page.assert_called_once_with(self.data, source)

    def test_video_details_play_original_path_while_batch_is_active(self):
        window = self.open_controller(self.data)
        path, = self.add_videos(1)
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def finish_batch(directory, executable, rows, cancel):
            started.set()
            release.wait(2)
            return {rows[0]["id"]: (
                {"title": "Resolved title", "description": "Research finished."}, True)}

        player = Mock()
        player.poll.return_value = (3, 5, 20)
        window.playback.session.engine = player
        runner = patch("backend.home_player.preparation.worker.prepare_batch", side_effect=finish_batch)
        executable = patch("backend.home_player.preparation.worker.shutil.which", return_value="/test/codex")
        with runner, executable:
            window.preparation.worker.start_next()
            self.assertTrue(started.wait(1))
            card, = window.library_snapshot()["items"]
            self.assertEqual(card["prepared"], "processing")
            window.playback.play(media_id(path), "video")
            self.assertEqual(player.play.call_args.args[0], path)
            release.set()
            self.until(lambda: self.library.get(path)["title"] == "Resolved title")
            window.playback.command("stop", 0)
            card, = window.library_snapshot()["items"]
            self.assertEqual(card["title"], "Resolved title")


if __name__ == "__main__":
    unittest.main()
