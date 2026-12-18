# Home Player migration baseline

Reviewed 16 December 2026. Use this file as the behavior and acceptance checklist for the migration.

## Scope and decisions

- Keep Home Player a local, offline-first Ubuntu **desktop application**. Keep the existing functionality available in the migrated app, including embedded playback, file and folder dialogs, Ubuntu Files drag-and-drop, downloads, and preparation with Codex. Browsing and playback work offline. URL downloads and metadata research use the network.
- Use React, TypeScript, and Vite for the desktop UI, with TanStack Router and TanStack Query. Use Python and FastAPI for local services. Keep LibVLC for embedded playback and retain the current mpv and other external-player actions. The desktop shell owns native desktop operations and hosts the built UI. PyQt with QtWebEngine is the current shell candidate. Verify the web view and LibVLC surface together on Ubuntu before committing to that shell design.
- Package code by feature in both frontend and backend. Keep settings, search and grouping rules, progress, job state, and filesystem operations in Python. Use one typed frontend API client. Keep routes thin and colocate each feature's UI, queries, and hooks. Keep native window handles, chooser results, and process control inside the desktop integration.
- Use implementation milestones to validate the work. The migrated app replaces the current one when it covers the full checklist. The earlier reduced-scope beta proposal is superseded by the full-parity request.
- Preserve the approved information hierarchy and interactions. Typography, colors, spacing, component styling, and page composition can improve in React. Screens and dimensions named below describe the current experience and its intended outcomes.

## Desktop shell, navigation, and design

| ID | Behavior to preserve |
| --- | --- |
| UI-01 | Launch into Home. Keep persistent access to Home, Videos, Music, Collections, collection creation, and Manage library. Show which destination is active with a label and a visible selection state. Keep global search, Add from URL, Downloads, and the settings gear easy to reach. |
| UI-02 | Manage library opens a menu with Library folders, Rescan, and Library preparation. Make routine scanning or preparation legible within the menu. Show a distinct attention state for preparation that needs a hint, has failed, is blocked, or needs explicit resume. Explain the reason in text and expose it to assistive technology. |
| UI-03 | The pinned sidebar reserves space and can be resized by dragging its divider. Save the preferred width and pin state across launches. Respect the workspace's minimum usable width and restore the preferred width when space returns. |
| UI-04 | When unpinned, leave a slim strip with a pin toggle. Hover or keyboard focus reveals the sidebar over the page without reflowing it. Keep the peek open while interacting with it or its menu. Enter or Space pins it. Escape closes an open menu first, then dismisses a peek and restores focus to the toggle. Moving away closes an idle peek. |
| UI-05 | Dragging local media over the strip can reveal the sidebar so a collection can receive the drop. The strip itself is a reveal target. Restore the prior collapsed state after the drag ends. Fullscreen hides the sidebar and strip, then restores the previous pin state without leaving a peek open. |
| UI-06 | Use the approved **Cinema** direction on Home and a denser **Library** direction for browsing. Cinema Home puts cached artwork and the next action first, with warm dark surfaces and readable text over artwork. Use a quieter, scannable list or grid for library views. Keep the app comfortable with mouse, keyboard, and trackpad. Skills UI is a visual reference. |
| UI-07 | Horizontal shelves show page controls when content overflows. Keep the last card reachable with arrows, keyboard navigation, and scrolling. Keep the title and supporting line readable at the minimum window size. Expose a full title on hover or focus when truncated. Video shelves use landscape frames or backdrops where available. Music covers are square. Preserve the aspect ratio of portrait posters on smaller cards or detail views. |
| UI-08 | Keep clear loading, empty, unavailable, error, and completion states. Home offers Add videos and Library folders when empty. Videos offers a folder setup action when empty. Music explains folder or collection setup when empty. Keep visible keyboard focus and names or tooltips for icon-only controls. Test the current 780 × 560 minimum window as a regression case for usable shelves and controls. |

Evidence from [UI/UX Improvements v1](codex://threads/01a27d7e-7a64-70b0-bc48-893c98d923f6), [sidebar](frontend/src/main.tsx), [shelves and hero](frontend/src/features/library/Browse.tsx), [main window](backend/home_player/desktop/window.py), [Skills UI](https://skillsui.app/skills).

## Home, Videos, and search

| ID | Behavior to preserve |
| --- | --- |
| BR-01 | Home shows Continue watching, Continue listening, Recently added videos, and Recently added music when they contain items. Show scanning instead of an empty-library instruction during an initial scan. |
| BR-02 | Use the first playable entry in the existing Continue watching order for the featured video. Skip unavailable files for that spot. Omit the featured card when none can play. Show the card once under Continue watching, with the remaining resume cards below or beside it. The same item can also appear in Recently added. |
| BR-03 | Make the whole featured card one focusable action. Click or Enter starts playback. Show title, series and episode information where applicable, and a clear Resume or Play next episode action. Show saved time and progress when available. Keep Play from beginning in its context menu. Use cached landscape art, then a video frame, then a dark fallback. |
| BR-04 | All Continue watching and Continue listening cards enter playback directly. Ordinary video and music cards open details. A series card opens its series page. Show availability, resume time, watched state, duration, artist or album, and preparation status where relevant. |
| BR-05 | Recently added is an arrival queue, newest additions first, with separate video and music shelves. Scan order or file timestamps must not reshuffle items already indexed. Group each series into one recent video card, using its most recent arrival. Keep dates out of the shelf UI. The current Home shelf cap is 12 entries where applied. |
| BR-06 | Videos includes Continue watching, Series, and Movies and videos. Group episodes by series name without case sensitivity and order by season and episode. Recognize local episode markers such as `S01E03`. Put standalone files under Movies and videos. |
| BR-07 | The series page has its title and available series overview, grouped season shelves, and a Continue watching or Play action. Preserve the ability to open the exact episode and to return to All videos. Use the same episode grouping after a metadata edit or preparation result. |
| BR-08 | Global search searches as you type without case or accent sensitivity. Match all input terms across relevant fields. Group results into Series, Movies and videos, Episodes, Tracks, and Collections. Match episode codes and original filenames, plus display titles, series names, descriptions, year, artist, album, or collection description where currently indexed. |
| BR-09 | Ctrl+F focuses the search box and selects the query. Down focuses the results. Enter opens the selected or first result. An episode opens its own details, a series opens its seasons, and a collection opens its track list. Back to search restores the query and selected result, including after opening a series or collection. Clearing the box or pressing Escape restores the prior view. Opening and dismissing search over playback does not interrupt the session. |

Evidence from [MVP1](codex://threads/01a27969-333e-7a01-9ef2-fc986ff044ee), [UI/UX Improvements v1](codex://threads/01a27d7e-7a64-70b0-bc48-893c98d923f6), [browse rules](backend/home_player/library/browse.py), [library rules](backend/home_player/library/repository.py), [desktop UI tests](tests/test_desktop_home.py).

## Library folders, imports, and collections

| ID | Behavior to preserve |
| --- | --- |
| LB-01 | Configure multiple local folders as Videos, Music, or both through a native folder chooser. Allow an existing folder to be added with an updated category and allow removal of folder registrations. Scan subfolders on launch and on explicit Rescan. Skip hidden directories and files. Keep browsing and playback responsive while indexing. |
| LB-02 | Use native multi-file selection for individual video imports from Home or Videos and file imports from a collection. Report added, duplicate, unavailable, and unsupported files. Remove imported video entries through their context action without removing the source file. Items also found in a registered folder may remain visible there. |
| LB-03 | Keep original local locations and use references across library areas. If a folder is temporarily unreadable, preserve its known entries and show unavailability where applicable. A completed scan can remove stale folder membership. A moved or missing explicitly imported or collected file remains a reference and cannot play until available. Report missing files and scan issues without dropping progress for unrelated files. |
| LB-04 | Keep the supported extension set. Video includes MP4, MKV, WebM, MOV, AVI, M4V, MPG, MPEG, TS, M2TS, WMV, OGV, VOB, and FLV. Audio includes MP3, FLAC, M4A, AAC, OGG, OPUS, WAV, WMA, AIFF, AIF, ALAC, APE, MKA, OGA, and AIFC. Actual decode support comes from the playback engine. |
| LB-05 | Adding a music folder when no video library is configured can open Music immediately. A music-only library is discoverable on Home after relaunch. Video and music remain separate browsing experiences. |
| CO-01 | Collections are user-curated. Create, rename, edit description and cover, and delete with confirmation. Reject blank names and duplicate names regardless of case. Removing tracks from a collection or deleting a collection leaves the original files on disk. |
| CO-02 | Take native Ubuntu Files drops in a collection's track list and on a collection name in the sidebar. Append valid files in filename order, skip duplicates within that collection, and permit the same file in multiple collections. Accept both audio and video in a music collection. |
| CO-03 | Allow multi-select and reordering in a collection and retain the order across launches. The all-Music list is ordered by title and shows music roots, imported audio, and items referenced by collections. A collection preserves its own ordering. Keep the selected tracks and scroll position stable across background refresh where possible. |
| CO-04 | Track rows expose title, available artwork, artist or filename, and applicable duration, resume, or preparation status. Double-click or keyboard activation plays from that track in the current queue. A single selection enables Track details. A Resume action when idle targets the latest playable unfinished track in the current view. |
| CO-05 | Context actions include play, details, Show in Files, eligible restart, Open with, Add to collection, and Remove from collection where applicable. Adding or removing via a multi-selection operates on the selection. The video context menu also offers adding a video to a collection for audio-only playback. |

Evidence from [MVP1](codex://threads/01a27969-333e-7a01-9ef2-fc986ff044ee), [library indexing and collections](backend/home_player/library/repository.py), [native dialogs](backend/home_player/desktop/bridge.py) and [collection actions](backend/home_player/collections/service.py), [library update tests](tests/test_library_updates.py).

## Playback and persistence

| ID | Behavior to preserve |
| --- | --- |
| PL-01 | Default to embedded LibVLC video and audio. Keep playback inside the app, including native fullscreen video. Video playback has Back to library, Open with, and Fullscreen. Music can keep playing while browsing. Leaving embedded video for another library view saves its progress and stops it. |
| PL-02 | Use icon controls for Play/Pause, Stop, seek jumps, and volume. Add Previous and Next for embedded music, keeping their locations stable and disabling unavailable directions at queue ends. Play through the current queue in order and skip missing files when stepping. Hide the transport when idle. Keep it visible during pause and fullscreen. Keep the seek row wide with elapsed and total time. |
| PL-03 | Clicking the timeline seeks to the clicked position. Dragging previews the position and commits the seek on release. Clamp seeks to the duration. Disable seek when the engine cannot seek or duration is unknown. Repeated jumps accumulate even while VLC reports a stale position. |
| PL-04 | The jump buttons and Left/Right shortcuts use the same persistent setting. Offer 5, 10, and 15 seconds, defaulting to 10. Update button labels and shortcuts when settings change. Keep arrow keys available to edit text and navigate results where appropriate. F11 toggles video fullscreen. Escape follows the active menu, sidebar peek, search, Up Next, and fullscreen context. |
| PL-05 | Video progress survives switching media, Stop, closing the app, and relaunch. Save during playback as well as when stopping. A video becomes watched on playback completion or at 90%. Continue watching resumes the latest unfinished series episode or advances from a watched episode to the next unwatched one. Watched standalone movies leave Continue watching. Play from beginning overrides the saved start position. |
| PL-06 | Audio-only progress is separate from the video position for the same file. Resume tracks across launches and remember the collection context for subsequent playback when available. Completing audio clears its listening resume point. Audio-only playback of a video suppresses video output and does not change its watched state. |
| PL-07 | On episode end, offer the next available unwatched episode, ordered by season and episode. Present the episode and Play next episode and Cancel actions. Autoplay defaults off and persists when changed. If enabled, show a five-second countdown. Changing the setting updates an open prompt. Cancel or Escape dismisses it. Keep the countdown from taking action during a modal dialog. |
| PL-08 | Open with includes mpv when installed, an external VLC window when available, the default app, and a native executable chooser. Validate a chosen executable and surface launch or playback errors. In a tracked mpv session show the title, Playing in mpv, Stop, and timing if reported. The external player owns pause, seek, and volume. |
| PL-09 | Track video progress for embedded VLC and mpv sessions launched by Home Player. Retain the mpv backend for the next episode when available. External VLC, the default app, and a user-selected executable manage their own playback history. Audio resume is recorded by the embedded player. |
| PL-10 | Preserve X11/XWayland compatibility on the supported Ubuntu setup. In fullscreen hide the search bar and sidebar, including the reveal strip. Keep the embedded transport visible and restore the previous desktop layout on exit. Report playback failure and allow another player to be selected. |

Evidence from [MVP1](codex://threads/01a27969-333e-7a01-9ef2-fc986ff044ee), [UI/UX Improvements v1](codex://threads/01a27d7e-7a64-70b0-bc48-893c98d923f6), [playback engines](backend/home_player/playback/engines.py), [player controls tests](tests/test_player_controls.py), [resume tests](tests/test_playback_resume.py).

## Details, artwork, and preparation

| ID | Behavior to preserve |
| --- | --- |
| MD-01 | Show the clean display title, relevant metadata, description if available, artwork, original filename, and optional source link. Show Play or Resume as appropriate and disable it for a missing file. In a failed or unclear preparation state, show the next action on the same detail view. Show in Files opens the containing folder. Keep source media paths and filenames intact. |
| MD-02 | Edit the display title, description, year, artwork, and relevant fields. Video exposes series, season, and episode. Audio exposes artist and album. Require a display title and a complete season and episode when assigning a series. Allow selecting a local image or using the fallback. Collection details expose name, description, and artwork. |
| MD-03 | Use filename cleanup and local FFmpeg/ffprobe metadata and frames before or without online preparation. Apply source metadata for downloaded media, then prepared details, then manual overrides. Keep user edits across subsequent Codex results. Retain optional fields when available and leave unknown details empty. |
| MD-04 | Cache artwork locally. Use a relevant movie or series poster or a music release cover for a clear match. Use source-page artwork when a direct image cannot be retrieved. Use embedded art, a frame, or a suitable icon if needed. Keep normal browsing functional without image requests to the network. |
| PR-01 | Use the user's installed, signed-in Codex CLI for research. Send filename and tag hints and a user-provided clue as applicable. Keep media contents and full paths local. Use structured results and verified sources. Apply a clear match automatically. |
| PR-02 | Queue new scanned and manually imported entries once per file. Run background preparation in ordered batches of up to five. Eleven files use three batches of five, five, and one. Keep browsing, playing, and editing available. Update the UI after each completed batch and communicate queued and active work. |
| PR-03 | If a file is unclear, offer one non-blocking hint and a Skip action. Keep a clean title and usable artwork fallback. Leave unsupported details blank. After one unsuccessful hint, stop asking and leave it skipped. One unclear file does not stop the rest of the queue. |
| PR-04 | Library preparation lists work and distinguishes queued, processing, needs a hint, prepared, skipped, and failed. Open the corresponding details from the list. Prepare existing library queues earlier eligible files on request. Retry failed work explicitly. Surface dependency, connectivity, missing-file, and per-item failures. |
| PR-05 | Persist unfinished preparation across app exits. Recover interrupted work and wait for Resume processing after relaunch. Keep successfully saved results and prevent duplicate work if another window owns the queue. An item remains playable with missing Codex or no network. |
| PR-06 | A completed URL download starts with YouTube metadata and its cached artwork. Offer Prepare with Codex on demand from that item's details. Keep ordinary downloads out of automatic preparation and out of the bulk Prepare existing library action. |

Evidence from [MVP1](codex://threads/01a27969-333e-7a01-9ef2-fc986ff044ee), [details](frontend/src/features/library/Details.tsx) and [preparation UI](frontend/src/features/preparation/Preparation.tsx), [catalog state and precedence](backend/home_player/library/metadata.py), [Codex worker](backend/home_player/preparation/worker.py), [artwork](backend/home_player/library/artwork.py), [preparation tests](tests/test_preparation.py).

## Add from URL and Downloads

| ID | Behavior to preserve |
| --- | --- |
| DL-01 | Add from URL accepts multiple YouTube video links, one per line. A playlist or mix attached to a valid video link downloads that video alone. Support the existing watch, short-link, Shorts, live, and embed forms, including music links. For invalid or playlist-only input, identify the line and let the user correct the batch before it starts. One Audio only checkbox applies to the whole batch. |
| DL-02 | Checked produces highest-quality variable-bitrate MP3. Unchecked produces MKV with video up to 1080p and source audio. Each request uses one output mode. Generate only the selected format by default. Keep the installed yt-dlp with FFmpeg and ffprobe workflow. |
| DL-03 | Read `DOWNLOAD_DIR` from the application's `.env`. Resolve relative paths against the application directory, including after moving the Python module in the repo. Default to `downloads` with `video/` and `music/` subfolders. Preserve completed paths for existing jobs. |
| DL-04 | Transfers run in the background. Downloads exposes state, percentage or amount, speed and time remaining when provided, and status or failure details. Keep the queue visible and browsing responsive. Completed items open their library details and appear without a manual rescan. |
| DL-05 | Keep one persisted job per YouTube ID and output mode. Reuse an existing completed file for the same key. Allow the other format for the same video as a separate job. If the stored completed file is missing, the same request can download it again. |
| DL-06 | Import completed videos into Videos and audio into Music. If audio is requested from a selected collection, also append its reference there. Reuse can attach the same file to another collection without adding a duplicate track or transferring again. Keep the YouTube title, channel, source URL, and any cached thumbnail. |
| DL-07 | Cancel active or queued work. Keep usable partial files outside the library and reuse them for Retry when possible. Retry canceled or failed jobs. On relaunch, show Resume downloads for interrupted or queued transfers and wait for the user to start them. Preserve published files and job state through retries or failures. |

Evidence from [MVP1 download decisions](codex://threads/01a27969-333e-7a01-9ef2-fc986ff044ee), [YouTube Downloader format reference](codex://threads/01a27959-6696-7a63-90bd-5a4caadf8851), [download worker](backend/home_player/downloads/queue.py), [download UI](frontend/src/features/downloads/Downloads.tsx), [download tests](tests/test_downloads.py).

## Existing installations and data

- Keep the XDG data location `$XDG_DATA_HOME/home-player` or `~/.local/share/home-player` and the isolated `--data-dir` option. Preserve the local library database, settings, artwork and thumbnails, and any job staging files. Respect the current application-directory download configuration. Keep upgrade behavior for databases from before the arrival queue was introduced.
- Preserve folder registrations and categories, original paths, imports, collections and order, collection description and art, prepared and manually edited details, separate video and listening histories, arrival order, remembered collection, jump interval, autoplay, sidebar pin and width, and both job queues. Keep compatibility with the current settings keys or migrate their values.
- Keep file replacement detection separate from an ordinary timestamp change. A detected replacement invalidates the old watch and listening progress and stale source metadata, then queues preparation for the new file. A timestamp-only change preserves progress. Guard against an old playback session writing progress back after a replacement was indexed.
- Use temporary library copies for migration tests. Verify restart and interruption with SQLite data and staging files together. Ensure that each background queue has one owner for a data directory. Confirm a completed transfer creates one library entry even after retry or reopening.
- Maintain one local desktop launch flow. Treat internet availability, player binaries, and the Codex CLI as dependencies only for the actions that need them. Keep ordinary browsing usable if an optional dependency is missing.

Evidence from [launch and data location](home_player/__main__.py), [README](README.md), [SQLite initialization and file identity](backend/home_player/library/repository.py), [preparation](backend/home_player/preparation/worker.py), [downloads](backend/home_player/downloads/queue.py).

## Feature ownership

| Feature | Python and desktop | React |
| --- | --- | --- |
| Library and catalog | File classification, indexing, arrivals, search, grouping, detail edits, artwork cache | Home, Videos, series, Music, search, details, availability |
| Collections | Membership, ordering, validation, remembered collection | Collection navigation, track list, drop targets, editing |
| Playback | VLC and mpv adapters, native surface, session, queue, progress, next episode | Transport, context actions, progress display, Up Next |
| Preparation | Eligibility, batching, worker, persisted state, metadata results | Status, hints, skip, retry, resume, existing-library action |
| Downloads | URL validation, output selection, transfer queue, publishing, library registration | Add from URL, Downloads, progress, cancel, retry and resume |
| Settings and desktop | Startup, data directory, file and folder dialogs, native drop paths, display mode, player selection, persistence | Preferences and shell navigation, with a narrow bridge for native actions |

Keep these as feature folders under `frontend/src/features/` and `backend/home_player/`. Share only cross-feature infrastructure such as the database connection, application shell, and API client. Use FastAPI for local feature queries and actions. Use the desktop adapter where a native window, dialog, or drop event is required.

## Implementation and verification

1. **Establish the desktop boundary.** Use a copied library to prove native MKV and audio-only playback, React controls around the native surface, fullscreen, focus, native chooser results, and file drops. Test the supported Ubuntu display session. Keep the media engine and SQLite behaviors as the starting point.
2. **Move complete features through the boundary.** Implement library, browsing, and collections, then playback, metadata and preparation, downloads, and settings. The order can change as needed for shared contracts. Each feature includes its user actions, persistence, recovery, and failure states. Keep Python rules callable independently of the React UI and Qt widgets.
3. **Run parity checks before replacement.** Run the current regression tests or equivalent tests at the new boundaries. Exercise every ID above against a migrated data copy. Use real local files and a real Ubuntu desktop for MKV and MP3, video as audio, timeline seek and resume, mpv handoff, fullscreen and focus, sidebar peek, and drops from Ubuntu Files. Use controlled tests for download and preparation retries, then check the installed tools with an authorized input. Verify the app can browse and play offline. Reopen the data directory and confirm the saved state.

Before cutover, the original baseline recorded **54 passing tests** with `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests`. The current suite covers state, UI interactions, and worker behavior. It uses test doubles for some media and job operations. A real Ubuntu run is still needed for the migrated native surface and operating system integrations.

## Decisions from prior threads that govern parity

- The final MVP1 answers chose automatic background preparation for new local files, a single hint or Skip for unclear matches, and **explicit** Resume processing after relaunch. Earlier proposals in that thread included manual preparation for new files, a match picker, and automatic restart. The implementation and this baseline follow the later decisions.
- The standalone YouTube workflow supplied the output formats. The Home Player thread chose one format per batch, an app-relative configurable download location, and on-demand Codex preparation for finished downloads. Keep those app-specific choices.
- The UI thread approved **Cinema Home** plus a resizable, pinnable, hover-to-open sidebar. It also chose a **Library** direction for browsing. The separate visual overhaul of the browsing pages was discussed as a later pass. Treat layout details in this file as interaction guidance for the React redesign.
- The current overhaul thread settled Ubuntu desktop, the React/Python split, feature-based packaging, and full parity. Network access from other devices, a desktop runtime change beyond what the migration needs, and packaging format are outside the current baseline.
