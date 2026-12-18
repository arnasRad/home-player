class SettingsService:
    def __init__(self, repository, playback):
        self.repository = repository
        self.playback = playback

    def snapshot(self):
        return self.repository.snapshot()

    def update(self, values):
        self.repository.update(values)
        if "autoplay" in values:
            self.playback.refresh_countdown()
        self.playback.changed.emit()
