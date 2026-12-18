import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from backend.home_player.library.catalog import media_id
from backend.home_player.library.repository import LibraryRepository
from desktop_fixture import ControllerFixture


class PlaybackResumeTest(ControllerFixture, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = str(self.directory / "Soundtrack clip.mp4")
        Path(self.path).touch()
        library = LibraryRepository(self.directory)
        try:
            self.collection = library.collections.create("Soundtracks")
            library.collections.add_tracks(self.collection, [self.path])
            library.collections.set_mode(self.collection, [self.path], "audio")
        finally:
            library.close()

    def open_player(self):
        controller = self.open_controller(self.directory)
        controller.library_snapshot()
        player = Mock()
        player.is_seekable.return_value = True
        player.poll.return_value = (3, 0, 600)
        controller.playback.session.engine = player
        return controller, player

    def test_existing_music_only_library_is_browsable_from_home(self):
        controller, _ = self.open_player()
        state = controller.library_snapshot()
        self.assertEqual(state["tracks"], [media_id(self.path)])
        self.assertEqual(state["collections"][0]["tracks"], state["tracks"])
        self.assertEqual(state["videos"], [])

    def test_stopping_and_reopening_resumes_the_music_file(self):
        controller, player = self.open_player()
        another = controller.repository.collections.create("Later")
        controller.repository.collections.add_tracks(another, [self.path])
        controller.playback.play(media_id(self.path), "audio", collection=another)
        player.poll.return_value = (4, 300.125, 600)
        controller.playback.command("stop", 0)
        self.close_controller(controller)

        reopened, player = self.open_player()
        state = reopened.library_snapshot()
        self.assertEqual(state["settings"]["collection"], another)
        self.assertEqual(state["listening"], [media_id(self.path)])
        self.assertEqual(state["items"][0]["audioPosition"], 300.125)
        reopened.playback.play(media_id(self.path), "audio")
        player.play.assert_called_once_with(self.path, None, 300.125, 75)

    def test_closing_while_playing_saves_independent_audio_and_video_positions(self):
        controller, player = self.open_player()
        controller.repository.progress.save_video(self.path, 45, 600)
        controller.playback.play(media_id(self.path), "audio")
        player.poll.return_value = (3, 310, 600)
        self.close_controller(controller)

        reopened, player = self.open_player()
        reopened.playback.play(media_id(self.path), "audio")
        player.play.assert_called_once_with(self.path, None, 310, 75)
        self.assertEqual(reopened.repository.get(self.path)["position"], 45)

    def test_finishing_a_track_clears_its_music_resume_position(self):
        controller, player = self.open_player()
        controller.repository.progress.save_audio(self.path, 570)
        controller.playback.play(media_id(self.path), "audio")
        player.poll.return_value = (6, 600, 600)
        controller.playback.tick()

        self.assertIsNone(controller.repository.get(self.path)["listening_position"])
        self.assertFalse(controller.playback.snapshot()["active"])
