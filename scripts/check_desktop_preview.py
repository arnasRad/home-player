"""Run the desktop smoke check in a native window."""

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QMimeData, QTimer, QPoint, QPointF, QUrl, Qt
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from backend.home_player.desktop.window import DesktopWindow
from backend.home_player.library.repository import LibraryRepository
from backend.home_player.playback.engines import initialize_desktop
from backend.home_player.playback.service import MPV_PROGRAM


def pause(milliseconds):
    # Qt 6 WebEngine only makes progress inside a running event loop, which QTest.qWait does not provide.
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def wait_for(check, description, timeout=7):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        pause(70)
    raise AssertionError(description)


def evaluate(window, script):
    values = []
    window.view.page().runJavaScript(script, values.append)
    wait_for(lambda: values, f"QtWebEngine did not evaluate {script}", 3)
    return values[0]


def click(window, selector):
    argument = json.dumps(selector)
    wait_for(lambda: evaluate(window, f"!!document.querySelector({argument})"), f"Missing {selector}")
    evaluate(window, f"document.querySelector({argument}).click()")
    pause(220)


def text(window, value):
    return evaluate(window, f"document.body.innerText.includes({json.dumps(value)})")


def send_drop(window, path, collection):
    target = wait_for(lambda: next((item for item in window.bridge.rectangles
                                   if item["collection"] == collection), None), "Collection drop target is missing.")
    position = QPoint(int(target["x"] + 15), int(target["y"] + 10))
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    QApplication.sendEvent(window, QDragEnterEvent(position, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    QApplication.sendEvent(window, QDragMoveEvent(position, Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    QApplication.sendEvent(window, QDropEvent(QPointF(position), Qt.DropAction.CopyAction, mime,
                                               Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))


def video_visible(window):
    """Sample the screen over the video surface, so a covered or black surface fails."""
    surface = window.surface
    origin = surface.mapToGlobal(surface.rect().topLeft())
    image = window.screen().grabWindow(0, origin.x(), origin.y(), surface.width(), surface.height()).toImage()
    colors = {image.pixelColor(int(image.width() * x / 8), int(image.height() * y / 6)).name()
              for x in range(1, 8) for y in range(1, 6)}
    return len(colors) > 4 and colors != {"#000000"}


def set_field(window, selector, value):
    evaluate(window, """(() => {
        const field = document.querySelector(%s);
        const prototype = field.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(prototype, 'value').set.call(field, %s);
        field.dispatchEvent(new Event('input', {bubbles:true}));
    })()""" % (json.dumps(selector), json.dumps(value)))
    pause(100)


def click_named(window, label, scope="button"):
    expression = "[...document.querySelectorAll(%s)].find(button => button.textContent.trim() === %s)" % (
        json.dumps(scope), json.dumps(label))
    wait_for(lambda: evaluate(window, f"!!({expression})"), f"Missing button {label}")
    evaluate(window, f"({expression}).click()")
    pause(220)


def check_download_flow(window, directory, evidence):
    if not window.controller.settings.snapshot()["sidebarPinned"]:
        click(window, 'button[aria-label="Pin sidebar"]')
    click_named(window, "Downloads", "nav button")
    wait_for(lambda: text(window, "Downloaded sample"), "Existing completed download is missing.")
    click_named(window, "Add from URL", ".downloads-page button")
    wait_for(lambda: text(window, "Destination collection"), "Download destination picker is missing.")
    set_field(window, 'dialog input[placeholder="Create a collection"]', "Downloaded videos")
    click_named(window, "Create collection", "dialog button")
    collection = wait_for(lambda: next((row["id"] for row in window.controller.repository.collections.list()
                                       if row["name"] == "Downloaded videos"), None), "Inline collection creation failed.")
    wait_for(lambda: evaluate(window, "document.querySelector('dialog select').value") == str(collection),
             "New collection was not selected as the destination.")
    keys = ["01234567890", "zyxwvutsrqp"]
    titles = ["Downloaded video one", "Downloaded video two"]
    source = directory / "media/Test Signal - S01E01 - First Light.mkv"
    for key, title in zip(keys, titles):
        stage = directory / "downloads/video/.home-player-partials" / key
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, stage / "media.mkv")
        (stage / "media.info.json").write_text(json.dumps({"title": title, "channel": "Fixture"}))
    set_field(window, "dialog textarea", "\n".join(f"https://youtu.be/{key}" for key in keys))
    click_named(window, "Add to queue", "dialog button")
    wait_for(lambda: len(window.controller.repository.tracks(collection)) == 2,
             "Video downloads did not join the selected collection.", 15)
    wait_for(lambda: text(window, titles[0]) and text(window, titles[1]) and not evaluate(window, "!!document.querySelector('dialog')"),
             "Completed videos are missing from the Downloads page.")
    assert set(window.controller.repository.collections.modes(collection).values()) == {"video"}
    click_named(window, "Completed", ".download-toolbar button")
    for title in titles:
        click(window, f'article[aria-label="{title}"] input[type=checkbox]')
    click_named(window, "Add to collection (2)", ".download-toolbar button")
    set_field(window, 'dialog input[placeholder="Create a collection"]', "Download favorites")
    click_named(window, "Create collection", "dialog button")
    other = wait_for(lambda: next((row["id"] for row in window.controller.repository.collections.list()
                                  if row["name"] == "Download favorites"), None), "Picker collection creation failed.")
    click_named(window, "Add to collection", "dialog button")
    wait_for(lambda: len(window.controller.repository.tracks(other)) == 2, "Bulk collection add failed.")
    wait_for(lambda: not evaluate(window, "!!document.querySelector('dialog')"), "Collection picker did not close.")
    click_named(window, "Add to collection (2)", ".download-toolbar button")
    wait_for(lambda: evaluate(window, "document.querySelector('dialog').textContent.includes('2 of 2 already added')"),
             "Collection picker does not show existing membership.")
    evaluate(window, """(() => {const select=document.querySelector('dialog select'); select.value=%s;
        select.dispatchEvent(new Event('change', {bubbles:true}));})()""" % json.dumps(str(other)))
    click_named(window, "Add to collection", "dialog button")
    wait_for(lambda: text(window, "Already added 2"), "Duplicate membership feedback is missing.")
    assert len(window.controller.repository.tracks(other)) == 2
    click_named(window, "Download favorites", ".collection-links button")
    wait_for(lambda: evaluate(window, "document.querySelectorAll('.collection-track select').length") == 2,
             "Video collection mode controls are missing.")
    selector = 'select[aria-label="Playback mode for Downloaded video one"]'
    evaluate(window, """(() => {const select=document.querySelector(%s); select.value='audio';
        select.dispatchEvent(new Event('change', {bubbles:true}));})()""" % json.dumps(selector))
    paths = window.controller.repository.tracks(other)
    one = next(row for row in paths if row["title"] == titles[0])
    two = next(row for row in paths if row["title"] == titles[1])
    wait_for(lambda: window.controller.repository.collections.modes(other)[one["path"]] == "audio",
             "Listen preference did not persist.")
    assert window.controller.repository.collections.modes(collection)[one["path"]] == "video"
    evaluate(window, """document.querySelector(%s).closest('.track').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}))""" % json.dumps(selector))
    session = window.controller.playback.session
    wait_for(lambda: session.row and session.row["path"] == one["path"] and session.mode == "audio" and session.can_seek(),
             "Listen entry did not play as audio.")
    click(window, 'button[aria-label="Next track"]')
    wait_for(lambda: session.row and session.row["path"] == two["path"] and session.mode == "video" and session.can_seek(),
             "Mixed collection did not advance to video playback.")
    click(window, 'button[aria-label="Stop"]')
    click_named(window, "Downloads", "nav button")
    wait_for(lambda: text(window, titles[0]), "Downloads page did not return.")
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)
        window.grab().save(str(evidence / "downloads-completed.png"))
    # Delete only the synthetic file, then exercise the visible recovery action.
    Path(two["path"]).unlink()
    wait_for(lambda: evaluate(window, "document.querySelector('article[aria-label=\"Downloaded video two\"]').textContent.includes('File unavailable')"),
             "Missing completed file was not labelled unavailable.", 10)
    stage = directory / "downloads/video/.home-player-partials" / keys[1]
    stage.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, stage / "media.mkv")
    (stage / "media.info.json").write_text(json.dumps({"title": titles[1], "channel": "Fixture"}))
    click_named(window, "Download again", 'article[aria-label="Downloaded video two"] button')
    wait_for(lambda: Path(two["path"]).is_file(), "Download again did not restore the missing file.", 15)
    wait_for(lambda: evaluate(window, "!document.querySelector('article[aria-label=\"Downloaded video two\"]').textContent.includes('File unavailable')"),
             "Recovered download did not become available.")
    assert len(window.controller.repository.tracks(other)) == 2
    # Verify the form inherits collection context.
    click_named(window, "Downloaded videos", ".collection-links button")
    click_named(window, "Add from URL", ".top button")
    wait_for(lambda: evaluate(window, "document.querySelector('dialog select').value") == str(collection),
             "Add from URL did not preselect the current collection.")
    click(window, 'button[aria-label="Close dialog"]')
    click_named(window, "Downloads", "nav button")
    for width, height in ((780, 560), (1160, 780)):
        window.resize(width, height)
        pause(250)
        assert evaluate(window, """[...document.querySelectorAll('.download-card')].every(card => {
            const b=card.getBoundingClientRect(); return b.right <= innerWidth && card.scrollWidth <= card.clientWidth;
        })"""), "Download cards overflow the desktop window."
    print("PASS Downloads page, destination creation, bulk collection picker, duplicate feedback, saved modes, mixed playback, missing-file recovery and window sizes", flush=True)


def run(app, directory, source, evidence):
    window = DesktopWindow(directory, source)
    window.show()
    window.raise_()
    window.activateWindow()
    try:
        wait_for(lambda: text(window, "Resume at 0:08"), "Home did not display the seeded resume position.")
        click(window, ".hero")
        session = window.controller.playback.session
        wait_for(lambda: session.can_seek() and session.position >= 8, "LibVLC did not resume the MKV.")
        assert window.surface.isVisible() and window.surface.width() > 320
        wait_for(lambda: video_visible(window), "The embedded video picture is not visible on screen.", 12)
        if evidence:
            evidence.mkdir(parents=True, exist_ok=True)
            window.screen().grabWindow(int(window.winId())).save(str(evidence / "embedded-mkv.png"))
        wait_for(lambda: session.position > 8.3, "Video did not advance.")
        print("PASS React Home, seeded resume, real embedded MKV", flush=True)

        window.view.setFocus()
        target = window.view.focusProxy() or window.view
        QTest.keyClick(target, Qt.Key.Key_F11)
        wait_for(window.isFullScreen, "F11 did not enter native fullscreen.")
        surface = window.surface
        controls = "getComputedStyle(document.querySelector('.transport')).visibility"

        def fills_monitor():
            top = surface.mapToGlobal(surface.rect().topLeft())
            return (top, surface.size()) == (window.screen().geometry().topLeft(), window.screen().geometry().size())

        wait_for(fills_monitor, "Full-screen video does not cover the monitor.")
        QTest.mouseMove(surface, surface.rect().center())
        wait_for(lambda: evaluate(window, controls) == "hidden" and surface.mask().isEmpty(),
                 "App controls cover the full-screen video.")
        assert evaluate(window, "!document.querySelector('.rail, .sidebar, .top')")
        assert evaluate(window, "document.querySelector('.video-page .page-heading').offsetParent === null")
        QTest.mouseMove(surface, surface.rect().center())
        QTest.mouseMove(surface, surface.rect().center() + QPoint(40, 20))
        wait_for(lambda: evaluate(window, controls) == "visible" and not surface.mask().isEmpty(),
                 "Moving the mouse did not show the controls.")
        assert fills_monitor(), "Showing the controls resized the video."
        wait_for(lambda: evaluate(window, controls) == "hidden" and surface.mask().isEmpty(),
                 "The controls did not hide. Keep the mouse still during this check.", 25)
        QTest.mouseDClick(surface, Qt.MouseButton.LeftButton)
        wait_for(lambda: not window.isFullScreen(), "Double-click did not leave full screen.")
        wait_for(lambda: evaluate(window, "!!document.querySelector('.top')") and not fills_monitor(),
                 "The normal layout did not return.")
        QTest.mouseDClick(surface, Qt.MouseButton.LeftButton)
        wait_for(lambda: window.isFullScreen() and fills_monitor(), "Double-click did not enter full screen.")
        assert session.row and session.state == 3, "Full screen interrupted the video."
        QTest.keyClick(target, Qt.Key.Key_Escape)
        wait_for(lambda: not window.isFullScreen(), "Escape did not exit native fullscreen.")
        wait_for(lambda: evaluate(window, "!!document.querySelector('.top')"), "The normal layout did not return.")
        print("PASS full-screen video covers the monitor, controls hide, double-click toggles", flush=True)

        def fills_app():
            return surface.mapTo(window, QPoint(0, 0)) == QPoint(0, 0) and surface.size() == window.size()

        session.seek(8)  # The fixture is short, and the steps above wait for controls to hide.
        normal, frame = surface.geometry(), window.geometry()
        click(window, 'button[aria-label="Cinema mode"]')
        wait_for(fills_app, "Cinema mode does not fill the app window.")
        assert not window.isFullScreen() and window.geometry() == frame, "Cinema mode changed the window."
        assert evaluate(window, "!document.querySelector('.rail, .sidebar, .top')")
        window.resize(frame.width() - 200, frame.height() - 120)
        wait_for(lambda: window.width() == frame.width() - 200 and fills_app(), "Resizing left a gap around the video.")
        window.resize(frame.size())
        wait_for(lambda: window.size() == frame.size() and fills_app(), "Resizing left a gap around the video.")
        wait_for(lambda: evaluate(window, controls) == "hidden" and surface.mask().isEmpty(),
                 "The controls did not hide in cinema mode. Keep the mouse still during this check.", 25)
        QTest.mouseDClick(surface, Qt.MouseButton.LeftButton)
        wait_for(lambda: window.isFullScreen() and fills_monitor(), "Cinema mode did not go to full screen.")
        QTest.keyClick(target, Qt.Key.Key_Escape)
        wait_for(lambda: not window.isFullScreen() and fills_app(), "Leaving full screen did not return to cinema mode.")
        QTest.keyClick(target, Qt.Key.Key_Escape)
        wait_for(lambda: surface.geometry() == normal, "Escape did not leave cinema mode.")
        QTest.keyClick(target, Qt.Key.Key_T)
        wait_for(fills_app, "T did not enter cinema mode.")
        QTest.keyClick(target, Qt.Key.Key_T)
        wait_for(lambda: surface.geometry() == normal, "T did not leave cinema mode.")
        assert session.row and session.state == 3, "Cinema mode interrupted the video."
        print("PASS cinema mode fills the app window, full screen returns to it, Escape and T", flush=True)
        # Exercise the actual HTML slider and its change event, then check the native engine.
        evaluate(window, """(() => {const input=document.querySelector('[aria-label="Timeline"]');
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(input,"15");
            input.dispatchEvent(new Event("input",{bubbles:true}));})()""")
        wait_for(lambda: 14.5 <= session.position <= 17, "The React timeline did not seek.")
        click(window, 'button[aria-label="Pause"]')
        wait_for(lambda: session.state == 4, "The Pause button did not pause LibVLC.")
        saved = session.position
        click(window, 'button[aria-label="Stop"]')
        assert session.row is None
        print("PASS native fullscreen, Escape, React seek, pause and Stop", flush=True)

        click(window, '[aria-label="Continue listening"] .card')
        wait_for(lambda: session.mode == "audio" and session.can_seek(), "Embedded audio did not start.")
        click(window, 'button[aria-label="Next track"]')
        wait_for(lambda: session.row and session.row["kind"] == "video" and session.mode == "audio",
                 "Next track did not run the MKV as audio.")
        assert not window.surface.isVisible()
        click(window, 'button[aria-label="Full screen"]')
        wait_for(window.isFullScreen, "Music did not enter full screen.")
        wait_for(lambda: evaluate(window, "document.querySelector('.listening-copy h1')?.textContent") == session.row["title"],
                 "The listening view did not show the track title.")
        wait_for(lambda: evaluate(window, "document.querySelector('.listening-art img')?.naturalWidth > 0"),
                 "The listening view did not show the artwork.")
        assert not window.surface.isVisible()
        click(window, 'button[aria-label="Previous track"]')
        wait_for(lambda: session.row and session.row["kind"] == "audio", "Previous track did not run in full screen.")
        assert window.isFullScreen()
        QTest.keyClick(target, Qt.Key.Key_Escape)
        wait_for(lambda: not window.isFullScreen(), "Escape did not leave the listening view.")
        wait_for(lambda: evaluate(window, "!document.querySelector('.listening-view')"), "The listening view stayed open.")
        assert session.row and session.state == 3, "Leaving full screen interrupted the music."
        frame = window.geometry()
        listening = "!!document.querySelector('.listening-view')"
        fills = """(() => {const b=document.querySelector('.listening-view')?.getBoundingClientRect();
            return !!b && b.x===0 && b.y===0 && b.width===innerWidth && b.height===innerHeight
                && !document.querySelector('.rail, .sidebar, .top');})()"""
        click(window, "button.now-playing")
        wait_for(lambda: evaluate(window, fills), "Music cinema mode does not fill the app window.")
        assert not window.isFullScreen() and window.geometry() == frame, "Music cinema mode changed the window."
        window.resize(frame.width() - 200, frame.height() - 120)
        wait_for(lambda: evaluate(window, "innerWidth") == frame.width() - 200 and evaluate(window, fills),
                 "Resizing left a gap around music cinema mode.")
        window.resize(frame.size())
        wait_for(lambda: evaluate(window, "innerWidth") == frame.width() and evaluate(window, fills),
                 "Resizing left a gap around music cinema mode.")
        click(window, 'button[aria-label="Next track"]')
        wait_for(lambda: session.row and session.row["kind"] == "video", "Next track did not run in music cinema mode.")
        assert evaluate(window, fills) and session.mode == "audio", "Changing track closed music cinema mode."
        click(window, 'button[aria-label="Previous track"]')
        wait_for(lambda: session.row and session.row["kind"] == "audio", "Previous track did not run.")
        click(window, 'button[aria-label="Full screen"]')
        wait_for(window.isFullScreen, "Music cinema mode did not go to full screen.")
        QTest.keyClick(target, Qt.Key.Key_Escape)
        wait_for(lambda: not window.isFullScreen() and evaluate(window, fills), "Full screen did not return to music cinema mode.")
        QTest.keyClick(target, Qt.Key.Key_Escape)
        wait_for(lambda: not evaluate(window, listening), "Escape did not close music cinema mode.")
        QTest.keyClick(target, Qt.Key.Key_T)
        wait_for(lambda: evaluate(window, fills), "T did not open music cinema mode.")
        click(window, ".listening-exit")
        wait_for(lambda: not evaluate(window, listening), "The close button did not close music cinema mode.")
        wait_for(lambda: session.state == 3, "Music cinema mode interrupted the music.")
        print("PASS music cinema mode fills the app window, track change, full screen, Escape and T", flush=True)
        click(window, 'button[aria-label="Full screen"]')
        wait_for(window.isFullScreen, "Music did not enter full screen again.")
        wait_for(lambda: evaluate(window, "document.querySelectorAll('.listening-next li').length") > 0, "Up next is empty.")
        wait_for(lambda: evaluate(window, "!!document.querySelector('.shell.idle')"),
                 "The controls did not hide. Keep the mouse still during this check.", 25)
        click(window, ".listening-exit")
        wait_for(lambda: not window.isFullScreen(), "The exit button did not leave the listening view.")
        assert session.row and session.state == 3, "Leaving full screen interrupted the music."
        print("PASS full-screen listening view, artwork, track change and Escape", flush=True)
        click(window, 'button[aria-label="Stop"]')
        print("PASS MP3 playback and audio-only MKV in collection order", flush=True)

        evaluate(window, """(() => {const input=document.querySelector('[aria-label="Search your library"]');
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(input,"Second Light");
            input.dispatchEvent(new Event("input",{bubbles:true}));})()""")
        wait_for(lambda: text(window, "Episodes") and text(window, "Second Light"), "Episode search result is missing.")
        click(window, ".search-group button")
        wait_for(lambda: text(window, "Edit details") and text(window, "Second Light"), "Search did not open the exact episode.")
        click_named(window, "Edit details", ".details button")
        evaluate(window, """(() => {
            const description = document.querySelector('dialog textarea[name="description"]');
            description.value = "Typed route smoke check";
            description.form.requestSubmit();
        })()""")
        wait_for(lambda: text(window, "Typed route smoke check"), "Details did not update through its route.")
        click(window, ".back")
        wait_for(lambda: text(window, "Search results"), "Back to search did not restore results.")
        evaluate(window, """(() => {const input=document.querySelector('[aria-label="Search your library"]');
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(input,"");
            input.dispatchEvent(new Event("input",{bubbles:true}));})()""")
        print("PASS exact episode search and Back to search", flush=True)

        collection = window.controller.repository.collections.list()[0]["id"]
        sample = directory / "media" / "Desktop Drop.mp3"
        shutil.copy2(directory / "media" / "Calibration Tone.mp3", sample)
        send_drop(window, sample, collection)
        wait_for(lambda: any(row["path"] == str(sample) for row in window.controller.repository.tracks(collection)),
                 "The Qt drop did not reach the React collection action.")
        click(window, 'button[aria-label="Unpin sidebar"]')
        wait_for(lambda: not window.controller.settings.snapshot()["sidebarPinned"], "Sidebar did not unpin.")
        print("PASS Qt-to-React collection drop and persistent sidebar setting", flush=True)

        click(window, 'button[aria-label="Player settings"]')
        wait_for(lambda: text(window, "Jump interval"), "Player settings did not open.")
        evaluate(window, """(() => {const select=[...document.querySelectorAll('dialog label')]
            .find(label => label.textContent.startsWith('Jump interval')).querySelector('select'); select.value='5';
            select.dispatchEvent(new Event('change',{bubbles:true}));})()""")
        wait_for(lambda: window.controller.settings.snapshot()["jump"] == 5, "Jump setting did not persist.")
        for theme, color in (("light", "rgb(247, 242, 238)"), ("dark", "rgb(15, 12, 13)")):
            evaluate(window, """(() => {const select=[...document.querySelectorAll('dialog label')]
                .find(label => label.textContent.startsWith('Theme')).querySelector('select'); select.value='%s';
                select.dispatchEvent(new Event('change',{bubbles:true}));})()""" % theme)
            wait_for(lambda: evaluate(window, "getComputedStyle(document.body).backgroundColor") == color,
                     f"The {theme} theme did not change the page.")
        assert window.controller.settings.snapshot()["theme"] == "dark"
        print("PASS light and dark theme setting", flush=True)
        click(window, 'button[aria-label="Close dialog"]')
        click(window, '.top button:first-of-type')
        wait_for(lambda: text(window, "YouTube links, one per line"), "Add from URL did not open.")
        evaluate(window, """(async()=>{const r=await fetch('/api/downloads',
            {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({links:'invalid',audio:true})});
            document.body.dataset.downloadValidation=String(r.status);})()""")
        wait_for(lambda: evaluate(window, "document.body.dataset.downloadValidation") == "400",
                 "Invalid link was accepted.")
        evaluate(window, """(async()=>{const r=await fetch('/api/downloads',
            {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({links:'invalid'})});
            document.body.dataset.downloadSchema=String(r.status);})()""")
        wait_for(lambda: evaluate(window, "document.body.dataset.downloadSchema") == "422",
                 "The download request schema accepted a missing output mode.")
        click(window, 'button[aria-label="Close dialog"]')
        print("PASS player settings and download validation", flush=True)

        # Preload the same intermediate files yt-dlp writes so the real worker
        # validates, publishes, and registers the fixture without network access.
        stage = directory / "downloads/music/.home-player-partials/abcdefghijk"
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copy2(directory / "media" / "Calibration Tone.mp3", stage / "media.mp3")
        (stage / "media.info.json").write_text(json.dumps({"title": "Downloaded sample", "channel": "Fixture"}))
        evaluate(window, """fetch('/api/downloads', {
            method:'POST', headers:{'Content-Type':'application/json'},
            body:JSON.stringify({links:'https://youtu.be/abcdefghijk',audio:true,collection:1})})""")
        wait_for(lambda: any(job["state"] == "complete" for job in window.controller.downloads.queue.rows()),
                 "Download fixture did not publish and register.")
        assert any(row["title"] == "Downloaded sample" for row in window.controller.repository.tracks(1))
        assert not stage.exists()
        print("PASS download worker validation, publication, and collection import", flush=True)
        check_download_flow(window, directory, evidence)

        with patch("backend.home_player.preparation.worker.run_codex", side_effect=lambda executable, rows, cancel: [
                {"id": row["id"], "match": "matched", "title": row["title"],
                 "source": "https://example.com/fixture", "description": "Smoke check metadata"}
                for row in rows]), patch("backend.home_player.preparation.worker.download_page_artwork", return_value=None):
            window.controller.preparation.resume()
            wait_for(lambda: bool(window.controller.repository.preparation.counts().get("complete")),
                     "Preparation queue did not save its result.")
        print("PASS preparation queue through controlled Codex responses", flush=True)
    finally:
        window.close()
        pause(300)

    pending_path = str(directory / "media" / "Desktop Drop.mp3")
    pending_folder = directory / "downloads" / "video"
    from contextlib import closing

    with closing(LibraryRepository(directory).db) as database, database:
        database.execute("UPDATE preparation SET state = 'processing', batch = 'interrupted' WHERE path = ?",
                         (pending_path,))
        database.execute("INSERT INTO downloads (video_id, audio, folder, state) VALUES (?, 0, ?, 'running')",
                         ("zzzzzzzzzzz", str(pending_folder)))
        database.execute("DELETE FROM media_arrivals WHERE path = ?", (pending_path,))
        database.execute("PRAGMA user_version = 1")

    window = DesktopWindow(directory, source)
    window.show()
    try:
        wait_for(lambda: text(window, "Resume at"), "Resume did not render after restarting the shell.")
        assert window.controller.settings.snapshot()["jump"] == 5
        assert evaluate(window, "document.documentElement.dataset.theme") == "dark"
        row = window.controller.repository.get(str(directory / "media" / "Test Signal - S01E01 - First Light.mkv"))
        assert row and abs(row["position"] - saved) < 1 and not row["complete"]
        assert window.controller.repository.db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert window.controller.repository.get(pending_path)["arrival"] is not None
        assert window.controller.downloads.queue.paused
        assert window.controller.preparation.worker.paused
        wait_for(lambda: text(window, "Resume downloads"), "The interrupted download did not wait for resume.")
        if not window.controller.settings.snapshot()["sidebarPinned"]:
            click(window, 'button[aria-label="Pin sidebar"]')
            wait_for(lambda: window.controller.settings.snapshot()["sidebarPinned"], "Sidebar did not pin.")
        click(window, '.sidebar > button:last-of-type')
        click(window, '.manage-menu button:last-of-type')
        wait_for(lambda: text(window, "Resume processing"), "Interrupted preparation did not wait for resume.")
        click(window, 'button[aria-label="Close dialog"]')
        print("PASS previous schema upgrade, saved state, and explicit queue recovery on relaunch", flush=True)
        item = window.controller.library.resolve(row)
        window.controller.playback.play(item, "video", restart=True)
        wait_for(lambda: window.controller.playback.session.can_seek(), "Reopened video did not start.")
        window.controller.playback.session.seek(35.3)
        wait_for(lambda: window.controller.playback.up_next, "Finishing the episode did not offer the next one.")
        wait_for(lambda: text(window, "Up Next") and text(window, "Second Light"), "React did not show Up Next.")
        click(window, ".up-next button:last-child")
        wait_for(lambda: window.controller.playback.up_next is None, "Cancel failed to clear Up Next.")
        print("PASS native completion, Up Next, and Cancel", flush=True)

        if shutil.which(MPV_PROGRAM):
            window.controller.playback.open_external(row, "mpv")
            wait_for(lambda: window.controller.playback.mpv and window.controller.playback.mpv.duration > 0,
                     "External mpv did not report time.")
            wait_for(lambda: text(window, "Playing in mpv"), "React did not show tracked mpv.")
            click(window, 'button[aria-label="Stop"]')
            assert window.controller.playback.mpv is None
            print("PASS external mpv playback, timing and Stop", flush=True)

    finally:
        window.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    directory = args.data_dir.resolve()
    if not (directory / "migration-preview").is_file() or not (directory / "media/Calibration Tone.mp3").is_file():
        parser.error("Use a fresh synthetic library from scripts.create_preview_library.")
    initialize_desktop()
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    run(app, directory, Path(__file__).resolve().parents[1], args.evidence)


if __name__ == "__main__":
    main()
