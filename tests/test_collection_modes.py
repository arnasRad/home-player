import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from backend.home_player.library.catalog import media_id
from backend.home_player.library.repository import LibraryRepository
from backend.home_player.playback.engines import VLC
from desktop_fixture import ControllerFixture


class CollectionModesTest(ControllerFixture, unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.controller = self.open_controller(self.directory)
        self.playback = self.controller.playback
        self.engine = Mock()
        self.engine.poll.return_value = (3, 0, 120)
        self.engine.is_seekable.return_value = True
        self.playback.session.engine = self.engine

    def collection(self, names):
        paths = [str(self.directory / name) for name in names]
        for path in paths:
            Path(path).touch()
        collection = self.controller.repository.collections.create("Mixed")
        self.controller.repository.collections.add_tracks(collection, paths)
        self.controller.repository.collections.reorder(collection, paths)
        self.controller.library_snapshot()
        return collection, paths

    def test_v2_migration_preserves_listen_modes_and_order(self):
        collection, paths = self.collection(["First.mp4", "Second.mp3"])
        self.close_controller(self.controller)
        with closing(sqlite3.connect(self.directory / "library.sqlite3")) as db, db:
            db.execute("ALTER TABLE tracks DROP COLUMN mode")
            db.execute("PRAGMA user_version = 2")
        repository = LibraryRepository(self.directory)
        self.addCleanup(repository.close)
        self.assertEqual(repository.collections.modes(collection), dict.fromkeys(paths, "audio"))
        self.assertEqual([row["path"] for row in repository.tracks(collection)], paths)
        self.assertEqual(repository.db.execute("PRAGMA user_version").fetchone()[0], 3)
        self.assertEqual(repository.videos(), [])
        repository.close()
        reopened = LibraryRepository(self.directory)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.collections.modes(collection), dict.fromkeys(paths, "audio"))

    def test_mode_is_per_collection_and_duplicate_add_does_not_change_it(self):
        collection, paths = self.collection(["Video.mp4", "Audio.mp3"])
        other = self.controller.repository.collections.create("Listen")
        self.controller.collections.add_tracks(other, [], [media_id(paths[0])])
        self.controller.collections.set_mode(other, [media_id(paths[0])], "audio")
        self.controller.collections.add_tracks(other, [], [media_id(paths[0])])
        self.assertEqual(self.controller.repository.collections.modes(collection)[paths[0]], "video")
        self.assertEqual(self.controller.repository.collections.modes(other)[paths[0]], "audio")
        with self.assertRaisesRegex(ValueError, "Audio files"):
            self.controller.collections.set_mode(collection, list(map(media_id, paths)), "video")
        self.assertEqual(self.controller.repository.collections.modes(collection)[paths[1]], "audio")

    def test_mixed_queue_offers_next_and_resumes_each_mode(self):
        self.controller.settings.update({"autoplay": False})
        collection, paths = self.collection(["First.mp4", "Second.mp3", "Third.mp4"])
        self.controller.repository.progress.save_audio(paths[1], 23)
        self.controller.repository.progress.save_video(paths[2], 45, 120)
        self.playback.play(media_id(paths[0]), "video", collection=collection)
        self.engine.poll.return_value = (VLC.ENDED, 120, 120)
        self.playback.tick()
        self.assertEqual(self.playback.snapshot()["upNext"]["id"], media_id(paths[1]))
        self.assertIsNone(self.playback.snapshot()["upNext"]["seconds"])
        self.playback.play_next()
        self.assertEqual(self.playback.snapshot()["mode"], "audio")
        self.assertEqual(self.playback.snapshot()["position"], 23)
        self.playback.tick()
        self.assertEqual(self.playback.snapshot()["upNext"]["id"], media_id(paths[2]))
        self.playback.play_next()
        self.assertEqual(self.playback.snapshot()["mode"], "video")
        self.assertEqual(self.playback.snapshot()["position"], 45)

    def test_collection_order_overrides_series_and_stops_at_collection_end(self):
        collection, paths = self.collection(["Show - S01E01 - First.mkv", "Other.mp4", "Show - S01E02 - Second.mkv"])
        self.controller.repository.add_videos(paths)
        self.controller.repository.collections.remove_tracks(collection, [paths[2]])
        self.playback.play(media_id(paths[0]), "video", collection=collection)
        self.engine.poll.return_value = (VLC.ENDED, 120, 120)
        self.playback.tick()
        self.assertEqual(self.playback.snapshot()["upNext"]["id"], media_id(paths[1]))
        self.playback.play_next()
        self.playback.tick()
        self.assertIsNone(self.playback.snapshot()["upNext"])
        self.engine.poll.return_value = (3, 0, 120)
        self.playback.play(media_id(paths[0]), "video", restart=True)
        self.engine.poll.return_value = (VLC.ENDED, 120, 120)
        self.playback.tick()
        self.assertEqual(self.playback.snapshot()["upNext"]["id"], media_id(paths[2]))

    def test_next_skips_missing_or_removed_entries_and_restarts_completed_video(self):
        collection, paths = self.collection(["First.mp4", "Gone.mp4", "Removed.mp4", "Last.mp4"])
        self.controller.repository.progress.save_video(paths[3], 120, 120, ended=True)
        self.playback.play(media_id(paths[0]), "video", collection=collection)
        Path(paths[1]).unlink()
        self.controller.repository.collections.remove_tracks(collection, [paths[2]])
        self.playback.command("next", 0)
        state = self.playback.snapshot()
        self.assertEqual(state["id"], media_id(paths[3]))
        self.assertEqual(state["position"], 0)
        self.assertFalse(state["next"])
        self.assertTrue(state["previous"])

    def test_autoplay_uses_collection_and_saved_mode(self):
        collection, paths = self.collection(["Video.mp4", "Audio.mp3"])
        self.playback.play(media_id(paths[0]), "video", collection=collection)
        self.engine.poll.return_value = (VLC.ENDED, 120, 120)
        with patch("backend.home_player.playback.service.time.monotonic", return_value=100) as clock:
            self.playback.tick()
            self.assertEqual(self.playback.snapshot()["upNext"]["seconds"], 3)
            clock.return_value = 103
            self.playback.tick()
        state = self.playback.snapshot()
        self.assertEqual(state["id"], media_id(paths[1]))
        self.assertEqual(state["mode"], "audio")
        self.assertEqual(state["collection"], collection)

    def test_autoplay_clears_if_the_offered_video_disappears(self):
        collection, paths = self.collection(["First.mp4", "Second.mp4", "Third.mp4"])
        self.playback.play(media_id(paths[0]), "video", collection=collection)
        self.engine.poll.return_value = (VLC.ENDED, 120, 120)
        with patch("backend.home_player.playback.service.time.monotonic", return_value=100) as clock:
            self.playback.tick()
            self.assertEqual(self.playback.snapshot()["upNext"]["id"], media_id(paths[1]))
            Path(paths[1]).unlink()
            clock.return_value = 103
            self.playback.tick()
        self.assertIsNone(self.playback.snapshot()["upNext"])
        self.engine.play.assert_called_once()
