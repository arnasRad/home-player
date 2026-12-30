import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtGui import QImage

from backend.home_player.desktop.appearance import resolve
from backend.home_player.library.catalog import media_id
from desktop_fixture import ControllerFixture


class DesktopHomeTest(ControllerFixture, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.controller = self.open_controller(self.root / "library")
        self.library = self.controller.repository
        self.first = self.create("Café - S01E01 - First Light.mp4")
        self.movie = self.create("Café Evening.mp4")
        self.second = self.create("Café - S01E02 - Photon Highway.mp4")
        self.track = self.create("Café Sessions.flac")
        self.library.add_videos([self.first, self.movie, self.second])
        self.collection = self.library.collections.create("Café collection")
        self.library.collections.add_tracks(self.collection, [self.track])
        self.player = Mock()
        self.player.poll.return_value = (3, 0, 600)
        self.player.is_seekable.return_value = True
        self.controller.playback.session.engine = self.player

    def create(self, name):
        path = self.root / name
        path.touch()
        return str(path)

    def test_sidebar_pin_and_width_survive_reopening(self):
        self.controller.settings.update({"sidebarPinned": False, "sidebarWidth": 270})
        self.close_controller(self.controller)
        reopened = self.open_controller(self.root / "library")
        self.assertFalse(reopened.settings.snapshot()["sidebarPinned"])
        self.assertEqual(reopened.settings.snapshot()["sidebarWidth"], 270)

    def test_theme_defaults_to_system_and_survives_reopening(self):
        self.assertEqual(self.controller.settings.snapshot()["theme"], "system")
        self.controller.settings.update({"theme": "dark"})
        self.close_controller(self.controller)
        reopened = self.open_controller(self.root / "library")
        self.assertEqual(reopened.settings.snapshot()["theme"], "dark")
        reopened.settings.repository.store.setValue("appearance/theme", "sepia")
        self.assertEqual(reopened.settings.snapshot()["theme"], "system")

    def test_explicit_theme_overrides_the_desktop_style(self):
        self.assertEqual(resolve("system", "dark"), "dark")
        self.assertEqual(resolve("system", "light"), "light")
        self.assertEqual(resolve("light", "dark"), "light")

    def test_featured_artwork_prefers_landscape_art_and_falls_back_to_thumbnail(self):
        landscape, portrait, thumbnail = (self.library.directory / f"{name}.png"
                                           for name in ("landscape", "portrait", "thumbnail"))
        for path, width, height in ((landscape, 80, 45), (portrait, 45, 80), (thumbnail, 80, 45)):
            image = QImage(width, height, QImage.Format_RGB32)
            image.fill(0xffffff)
            self.assertTrue(image.save(str(path)))
        with self.library.db:
            self.library.db.execute("UPDATE media SET thumbnail = ? WHERE path = ?",
                                    (str(thumbnail), self.movie))
        self.controller.library_snapshot()
        self.library.metadata.save_edits(self.movie, {"artwork": str(landscape)})
        self.assertEqual(self.controller.library.artwork(media_id(self.movie), "hero"), landscape)
        self.library.metadata.save_edits(self.movie, {"artwork": str(portrait)})
        self.assertEqual(self.controller.library.artwork(media_id(self.movie), "hero"), thumbnail)

    def test_recently_added_groups_series_and_ignores_file_dates(self):
        stat = os.stat(self.first)
        os.utime(self.first, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
        self.library.scan_imported_files(threading.Event())
        snapshot = self.controller.library_snapshot()
        self.assertEqual(snapshot["recentVideos"], [
            {"id": media_id(self.second), "label": "Café", "series": "Café"},
            {"id": media_id(self.movie), "label": "Café Evening", "series": None},
        ])
        self.assertEqual(snapshot["recentMusic"], [media_id(self.track)])

    def test_featured_movie_resumes_from_its_saved_position(self):
        self.library.progress.save_video(self.first, 150, 600)
        self.library.progress.save_video(self.movie, 90, 600)
        snapshot = self.controller.library_snapshot()
        self.assertEqual(snapshot["featured"], media_id(self.movie))
        self.assertEqual([item["id"] for item in snapshot["watching"]], [media_id(self.first)])
        self.controller.playback.play(snapshot["featured"], "video")
        self.assertEqual(self.player.play.call_args.args[2], 90)

    def test_featured_resume_skips_missing_file(self):
        self.library.progress.save_video(self.first, 150, 600)
        self.library.progress.save_video(self.movie, 90, 600)
        Path(self.movie).unlink()
        snapshot = self.controller.library_snapshot()
        self.assertEqual(snapshot["featured"], media_id(self.first))
        self.controller.playback.play(snapshot["featured"], "video")
        self.assertEqual(self.player.play.call_args.args[2], 150)

    def test_featured_next_episode_starts_from_beginning(self):
        self.library.progress.save_video(self.first, 600, 600, ended=True)
        snapshot = self.controller.library_snapshot()
        self.assertEqual(snapshot["featured"], media_id(self.second))
        self.controller.playback.play(snapshot["featured"], "video")
        self.assertEqual(self.player.play.call_args.args[2], 0)

    def test_featured_card_is_omitted_if_nothing_can_resume(self):
        self.library.progress.save_video(self.movie, 90, 600)
        Path(self.movie).unlink()
        snapshot = self.controller.library_snapshot()
        self.assertIsNone(snapshot["featured"])
        movie = next(row for row in snapshot["items"] if row["id"] == media_id(self.movie))
        self.assertFalse(movie["available"])

    def test_featured_video_can_restart(self):
        self.library.progress.save_video(self.first, 150, 600)
        snapshot = self.controller.library_snapshot()
        self.controller.playback.play(snapshot["featured"], "video", restart=True)
        self.assertEqual(self.player.play.call_args.args[2], 0)

    def test_search_returns_all_groups_and_the_exact_episode(self):
        groups = self.controller.library.search("cafe")
        self.assertEqual({group["name"] for group in groups},
                         {"Series", "Movies and videos", "Episodes", "Tracks", "Collections"})
        group, = self.controller.library.search("photon highway")
        episode, = group["rows"]
        self.assertEqual(episode["id"], media_id(self.second))

    def test_episode_end_offers_up_next_without_autoplay(self):
        self.controller.settings.update({"autoplay": False})
        self.end_first_episode()
        next_episode = self.controller.playback.snapshot()["upNext"]
        self.assertEqual(next_episode["title"], "Photon Highway")
        self.assertIsNone(next_episode["seconds"])
        self.assertTrue(self.library.get(self.first)["complete"])
        self.controller.playback.play_next()
        self.assertEqual(self.controller.playback.session.row["path"], self.second)

    def test_default_autoplay_can_be_cancelled_and_explicit_off_persists(self):
        self.assertTrue(self.controller.settings.snapshot()["autoplay"])
        playback = self.controller.playback
        with patch("backend.home_player.playback.service.time.monotonic", return_value=100) as clock:
            self.end_first_episode()
            self.assertEqual(playback.snapshot()["upNext"]["seconds"], 3)
            playback.command("cancelUpNext", 0)
            clock.return_value = 103
            playback.tick()
        self.assertIsNone(playback.snapshot()["upNext"])
        self.player.play.assert_called_once()
        self.controller.settings.update({"autoplay": False})
        self.close_controller(self.controller)
        reopened = self.open_controller(self.root / "library")
        self.assertFalse(reopened.settings.snapshot()["autoplay"])

    def test_changing_autoplay_updates_up_next_and_advances_on_expiry(self):
        playback = self.controller.playback
        self.end_first_episode()
        self.controller.settings.update({"autoplay": False})
        self.assertIsNone(playback.snapshot()["upNext"]["seconds"])
        self.player.poll.return_value = (3, 0, 600)
        with patch("backend.home_player.playback.service.time.monotonic", return_value=100) as clock:
            self.controller.settings.update({"autoplay": True})
            for now, seconds in ((100, 3), (101, 2), (102, 1), (102.9999, 1)):
                clock.return_value = now
                playback.tick()
                self.assertEqual(playback.snapshot()["upNext"]["seconds"], seconds)
                self.player.play.assert_called_once()
            clock.return_value = 103
            playback.tick()
            playback.tick()
        self.assertIsNone(playback.snapshot()["upNext"])
        self.assertEqual(playback.session.row["path"], self.second)
        self.assertEqual(self.player.play.call_count, 2)

    def test_starting_another_video_clears_the_countdown(self):
        playback = self.controller.playback
        with patch("backend.home_player.playback.service.time.monotonic", return_value=100) as clock:
            self.end_first_episode()
            self.player.poll.return_value = (3, 0, 600)
            playback.play(media_id(self.movie), "video")
            clock.return_value = 103
            playback.tick()
        self.assertIsNone(playback.snapshot()["upNext"])
        self.assertEqual(playback.session.row["path"], self.movie)

    def end_first_episode(self):
        self.controller.library_snapshot()
        self.controller.playback.play(media_id(self.first), "video")
        self.player.poll.return_value = (6, 600, 600)
        self.controller.playback.tick()
