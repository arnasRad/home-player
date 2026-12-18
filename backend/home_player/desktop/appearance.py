"""Keep the page theme in step with the saved setting and the desktop's light or dark style."""

from PySide6.QtCore import SLOT, QObject, Qt, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage, QDBusVariant
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWebEngineCore import QWebEngineScript


PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
PORTAL_SETTINGS = "org.freedesktop.portal.Settings"
APPEARANCE = "org.freedesktop.appearance"
BACKGROUNDS = {"light": "#f7f2ee", "dark": "#0f0c0d"}  # --bg in frontend/src/style.css
SCRIPT = "home-player-theme"
# At document creation the root element may not exist yet. The observer runs as soon as it is
# parsed, which is still before the first paint.
APPLY = """(() => {
  const apply = () => {
    if (!document.documentElement) return false;
    document.documentElement.dataset.theme = "%s";
    return true;
  };
  if (!apply()) new MutationObserver((_, observer) => { if (apply()) observer.disconnect(); })
    .observe(document, { childList: true });
})();"""


def resolve(setting, system):
    return setting if setting in BACKGROUNDS else system


class SystemTheme(QObject):
    """The desktop style. Qt WebEngine does not pass it to prefers-color-scheme on X11."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        bus = QDBusConnection.sessionBus()
        self.current = self.read(bus)
        bus.connect(PORTAL, PORTAL_PATH, PORTAL_SETTINGS, "SettingChanged", self,
                    SLOT("setting_changed(QDBusMessage)"))
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.refresh)

    @staticmethod
    def read(bus):
        message = QDBusMessage.createMethodCall(PORTAL, PORTAL_PATH, PORTAL_SETTINGS, "Read")
        message.setArguments([APPEARANCE, "color-scheme"])
        reply = bus.call(message, timeout=1000)
        value = reply.arguments()[0] if reply.arguments() else None
        while isinstance(value, QDBusVariant):
            value = value.variant()
        if reply.type() == QDBusMessage.MessageType.ReplyMessage and isinstance(value, int):
            return "dark" if value == 1 else "light"
        dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        return "dark" if dark else "light"

    @Slot(QDBusMessage)
    def setting_changed(self, message):
        if message.arguments()[:2] == [APPEARANCE, "color-scheme"]:
            self.refresh()

    @Slot()
    def refresh(self):
        current = self.read(QDBusConnection.sessionBus())
        if current != self.current:
            self.current = current
            self.changed.emit()


class PageTheme(QObject):
    """Set data-theme before the first paint, then again whenever the theme changes."""

    def __init__(self, page, settings):
        super().__init__(page)
        self.page = page
        self.settings = settings
        self.system = SystemTheme(self)
        self.system.changed.connect(self.apply)
        self.theme = None
        self.apply()

    @Slot()
    def apply(self):
        theme = resolve(self.settings.snapshot()["theme"], self.system.current)
        if theme == self.theme:
            return
        self.theme = theme
        source = APPLY % theme
        script = QWebEngineScript()
        script.setName(SCRIPT)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setSourceCode(source)
        for previous in self.page.scripts().find(SCRIPT):
            self.page.scripts().remove(previous)
        self.page.scripts().insert(script)
        self.page.setBackgroundColor(QColor(BACKGROUNDS[theme]))
        self.page.runJavaScript(source)
