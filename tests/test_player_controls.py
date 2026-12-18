import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend.home_player.library.catalog import media_id
from backend.home_player.playback.engines import VLC
from desktop_fixture import ControllerFixture


class PlayerControlsTest(ControllerFixture, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.controller = self.open_controller(self.directory)
        self.player = Mock()
        self.player.is_seekable.return_value = True
        self.player.poll.return_value = (3, 50, 960)
        self.controller.playback.session.engine = self.player
        self.path = self.directory / "Sample movie.mp4"
        self.path.touch()
        self.controller.repository.add_videos([str(self.path)])
        self.controller.library_snapshot()
        self.controller.playback.play(media_id(str(self.path)), "video")
        self.controller.playback.tick()

    def test_seek_updates_displayed_position(self):
        state = self.controller.playback.command("seek", 720)
        self.player.seek.assert_called_once_with(720)
        self.assertEqual(state["position"], 720)

    def test_jump_commands_use_the_selected_interval(self):
        self.controller.settings.update({"jump": 15})
        for direction, expected in ((-1, 35), (1, 50), (-1, 35), (1, 50)):
            self.assertEqual(self.controller.playback.command("jump", direction)["position"], expected)
            self.player.seek.assert_called_with(expected)
        self.assertEqual(self.player.seek.call_count, 4)

    def test_jumps_clamp_to_the_start_and_end(self):
        self.controller.playback.command("seek", 2)
        self.controller.playback.command("jump", -1)
        self.player.seek.assert_called_with(0)
        self.controller.playback.command("seek", 959)
        self.controller.playback.command("jump", 1)
        self.player.seek.assert_called_with(960)

    def test_repeated_jumps_accumulate_while_vlc_is_seeking(self):
        self.controller.playback.command("jump", 1)
        self.player.seek.assert_called_with(60)
        self.controller.playback.tick()
        self.controller.playback.command("jump", 1)
        self.player.seek.assert_called_with(70)

    def test_player_settings_survive_reopening(self):
        self.assertEqual(self.controller.settings.snapshot()["jump"], 10)
        self.controller.settings.update({"jump": 5})
        self.assertEqual(self.controller.playback.command("jump", 1)["position"], 55)
        self.close_controller(self.controller)
        reopened = self.open_controller(self.directory)
        self.assertEqual(reopened.settings.snapshot()["jump"], 5)

    def test_external_playback_does_not_accept_embedded_seek(self):
        row = self.controller.repository.get(str(self.path))
        with patch("backend.home_player.playback.service.shutil.which", return_value="/test/mpv"), \
                patch("backend.home_player.playback.service.Mpv") as mpv:
            mpv.return_value.duration = 0
            mpv.return_value.position = 0
            mpv.return_value.ended = False
            state = self.controller.playback.open_external(row, "mpv")
        self.assertEqual(state["mode"], "external")
        self.assertFalse(state["seekable"])
        self.controller.playback.command("jump", 1)
        self.player.seek.assert_not_called()
        mpv.return_value.position = 62
        mpv.return_value.duration = 120
        self.assertEqual(self.controller.playback.snapshot()["position"], 62)
        self.controller.playback.command("stop", 0)
        mpv.return_value.close.assert_called_once()
        self.assertFalse(self.controller.playback.snapshot()["active"])

    def test_paused_video_remains_active(self):
        self.player.poll.return_value = (4, 50, 960)
        self.controller.playback.tick()
        state = self.controller.playback.snapshot()
        self.assertTrue(state["active"])
        self.assertFalse(state["playing"])
        self.assertTrue(state["seekable"])

    def test_music_queue_reports_controls_at_both_ends(self):
        paths = [str(self.directory / name) for name in ("First.flac", "Last.flac")]
        for path in paths:
            Path(path).touch()
        collection = self.controller.repository.collections.create("Tracks")
        self.controller.repository.collections.add_tracks(collection, paths)
        self.controller.library_snapshot()
        state = self.controller.playback.play(media_id(paths[0]), "audio", collection=collection)
        self.assertFalse(state["previous"])
        self.assertTrue(state["next"])
        state = self.controller.playback.command("next", 0)
        self.assertTrue(state["previous"])
        self.assertFalse(state["next"])
        self.assertEqual(state["title"], "Last")

    def test_upcoming_tracks_follow_the_queue_and_skip_missing_files(self):
        paths = [str(self.directory / name) for name in ("One.flac", "Gone.flac", "Two.flac")]
        for path in paths:
            Path(path).touch()
        collection = self.controller.repository.collections.create("Tracks")
        self.controller.repository.collections.add_tracks(collection, paths)
        self.controller.library_snapshot()
        Path(paths[1]).unlink()
        state = self.controller.playback.play(media_id(paths[0]), "audio", collection=collection)
        self.assertEqual(state["upcoming"], [media_id(paths[2])])
        self.assertEqual(self.controller.playback.command("next", 0)["upcoming"], [])

    def test_fullscreen_listening_lasts_until_the_queue_ends(self):
        paths = [str(self.directory / name) for name in ("First.flac", "Last.flac")]
        for path in paths:
            Path(path).touch()
        collection = self.controller.repository.collections.create("Tracks")
        self.controller.repository.collections.add_tracks(collection, paths)
        self.controller.library_snapshot()
        playback = self.controller.playback
        playback.play(media_id(paths[0]), "audio", collection=collection)
        self.player.poll.return_value = (VLC.ENDED, 960, 960)
        with patch.object(playback.window, "isFullScreen", return_value=True), \
                patch.object(playback.window, "showNormal") as leave:
            playback.tick()
            self.assertEqual(playback.snapshot()["title"], "Last")
            leave.assert_not_called()
            playback.tick()
            leave.assert_called_once()
        self.assertFalse(playback.snapshot()["active"])
