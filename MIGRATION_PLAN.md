# Home Player desktop migration plan

This plan records the completed single cutover to the React desktop app. The [migration baseline](MIGRATION_BASELINE.md) remains the reference for supported behavior. Use a separate data directory for desktop verification.

## Target structure and contracts

- Put React, TypeScript, Vite, TanStack Router, and TanStack Query in `frontend/`. Put feature screens, hooks, and queries in `frontend/src/features/`. Keep app routes, the native bridge client, and the typed API client at the app boundary.
- Put Python feature packages in `backend/home_player/`. Start with library, collections, playback, preparation, downloads, and settings. Keep the Qt shell in a desktop package. Keep HTTP handlers thin. Reuse the current SQLite rules, media tools, and subprocess adapters. Extract rules from `MainWindow` as each feature moves.
- Use PyQt5 with QtWebEngine as the first shell candidate. Run the native video surface, file dialogs, and window operations on the Qt GUI thread. Use a narrow Qt WebChannel interface for operations that need the desktop. Accept native drop paths at the shell boundary. Give React playback state and operations with explicit capabilities. Keep playback sessions and progress in Python.
- Start and stop one local FastAPI instance with the desktop app. Serve the built assets and API from one loopback origin. Bind an ephemeral loopback port and restrict API requests to the app session. Give the web view access only to the app origin and open source links through the desktop. Resolve file and artwork requests from library IDs. Keep React away from direct SQLite and arbitrary filesystem access. Bundle the frontend; Vite is a build dependency.
- Use OpenAPI for typed feature requests and responses. Generate frontend types as part of the build and check for drift. Define stable IDs, times in seconds, job states, and a consistent error response. Return current playback and job state when a view opens. Use a native signal for playback and poll active jobs with TanStack Query. Invalidate affected views when a scan, edit, or job changes library data.
- Keep the existing SQLite schema and settings keys through cutover where possible. Use a connection per owning service thread or operation. Keep database writes transactional and keep the current file-identity guards. Keep each queue's exclusive ownership per data directory. Keep the application directory as the base for `.env` and relative `DOWNLOAD_DIR`, even when Python packages move.

Evidence from [baseline ownership](MIGRATION_BASELINE.md#feature-ownership), [SQLite initialization](backend/home_player/library/repository.py), [Qt WebChannel](https://doc.qt.io/qt-6/qtwebchannel-index.html), and [FastAPI static files](https://fastapi.tiangolo.com/tutorial/static-files/).

## 0. Capture the reference and build test libraries

1. Save a reproducible snapshot of the current source, launcher, tests, and runtime dependencies before moving code. The current checkout has no Git commit to use as the rollback reference.
2. Run the existing suite and record the results against that snapshot. Make an isolated copy of the user's SQLite database with its committed WAL contents, settings, and caches. Make a separate fixture for older schema versions and queue recovery. Point fixture jobs and configuration to isolated download and staging paths. Grant test runs access to media for reading.
3. Set up repeatable frontend and backend installs. System Python can find QtWebEngine and QtWebChannel on the current host. FastAPI and Uvicorn need to be provided by the project runtime. Start with a project environment that can load Ubuntu's Qt bindings and has pinned Python dependencies. Use the existing system media tools.
4. Inventory the current app entry point, data paths, and setting values against the baseline. Record the test cases that will run in CI and the native Ubuntu cases that need a real window.

**Exit check** — The old launcher and test suite run from a known snapshot. The replacement can use test data and stage files without changing the live library or live downloads.

## 1. Prove the native desktop integration

1. Add a development entry point that takes an explicit test data directory. Open a minimal Vite build inside QtWebEngine. Connect a React action to a local FastAPI read and a separate native operation.
2. Embed the existing LibVLC surface as a Qt widget with a React transport around it. Exercise playback and data flow from an existing library record through the engine and back to the transport. Verify that native video layers correctly with controls and the temporary sidebar. Prefer a native sibling surface. If stacking prevents the approved overlay, use a small native overlay adapter and retest focus and geometry.
3. Exercise a native file picker, a folder picker, and a drop from Ubuntu Files against a sample collection target. Check drag cancellation and restoration of sidebar state. Test F11, Escape, close, reopen, and keyboard focus moving between the React view, native video surface, and dialogs.
4. Confirm embedded MKV, ordinary audio, and audio-only video on the target Ubuntu display session. Verify seek and resume from a copied library. Check that closing the app shuts down the player and loopback server and saves progress.

**Exit check** — An actual Ubuntu window can play, seek, resume, enter fullscreen, and receive a native drop. If QtWebEngine and the VLC surface cannot meet these checks, resolve the shell or surface arrangement here before building the full UI. Embedded playback remains a release requirement.

## 2. Establish the data and service boundaries

1. Move or wrap the existing SQLite code behind feature services. Keep pre-v2 upgrades, arrival IDs, references, settings, artwork paths, and job rows readable. Reuse the same service behavior from both the old test harness and the new local API while moving call sites.
2. Move indexing and enrichment out of the window. Keep scans cancellable and responsive. Preserve folder permissions and availability handling, duplicate detection, and the distinction between a replacement file and a timestamp change. Expose scan status and warnings.
3. Implement feature APIs for roots, imports, library reads, collections, settings, and artwork. Use the app's native bridge for file pickers and desktop actions. Use test media and fixtures to validate a cold start, a music-only library, unavailable roots, and unpacked application directory resolution.

**Exit check** — The service can open a pre-migration library and preserve its data on reopen. Library and collection operations pass backend integration tests. Cover `LB-01–LB-05` and the persistence parts of `CO-01–CO-03`.

## 3. Migrate browsing, navigation, and collections

1. Build the React shell, Cinema Home, Videos, series, Music, collection pages, search, and item details. Implement the global navigation and empty, loading, missing-file, and error states first. Use the established visual direction and adjust components for the desktop window.
2. Implement the sidebar's pinned, resized, temporary, focus, and drag states. Preserve desktop context menus or their equivalent actions. Connect collection imports, multi-select, reorder, edit, delete, and drop targets. Preserve selection and scroll state during background updates.
3. Move series grouping, recent items, resume eligibility, and search matching into the owning Python features. Connect the featured card and transport entry points to playback. Restore the query and selected row on Back to search. Check keyboard behavior and shelf overflow at the reference minimum window size.

**Exit check** — Complete the browse and collection flows using a copied library with missing files, duplicate imports, series, artwork, and saved positions. Cover `UI-01–UI-08`, `BR-01–BR-09`, and `CO-01–CO-05`. Close the preparation-related parts of `UI-02` and any playback-dependent actions in their owning steps.

## 4. Finish playback and player settings

1. Move playback session state out of `MainWindow`. Keep the native LibVLC engine and mpv adapter. Route all start, resume, restart, pause, stop, seek, volume, and queue commands through one session owner. Publish engine state and available controls to React.
2. Implement the full React transport, video and music navigation rules, keyboard shortcuts, seek preview and commit, and settings. Keep the existing watched threshold, separate listening history, and stale-session write guard. Save position when stopping, changing media, and shutting down. Keep the transport visible during pause and fullscreen.
3. Implement Up Next with elapsed countdown, cancellation, modal handling, and backend selection. Preserve external player options and progress tracking for mpv. Run unit and desktop cases for the queue ends, unavailable tracks, missing player executables, and navigation while audio or video is active.

**Exit check** — All `PL-01–PL-10` pass, including native LibVLC and mpv checks. Reload the library and verify that playback changes appear in the right resume surfaces.

## 5. Finish details and both persisted job queues

1. Implement the metadata editor and cached artwork flow. Preserve original paths, source fields, artwork fallback, and field-level manual overrides. Verify that background updates refresh details, search, and grouping while retaining live user edits.
2. Adapt the preparation worker to Python service lifecycle and expose its state through the API. Preserve batch size and order, one hint, Skip, Retry, bulk preparation, attention states, and explicit resume after relaunch. Check that a second window cannot claim the same queue.
3. Move download queue orchestration and the Downloads view. Preserve URL validation, mode selection, app-relative output configuration, status updates, collection attachment, and source metadata. Keep partials and explicit retry or resume. Preserve idempotency when the same video and mode are requested again or publication succeeds just before a database failure. Expose on-demand preparation only once the imported item is available.
4. Test interruptions in the transfer, publication, and preparation paths. Verify that partial files stay out of the library, a finished item imports once, saved results remain, and the app can browse and play while external tools are unavailable.

**Exit check** — All `MD-01–MD-04`, `PR-01–PR-06`, and `DL-01–DL-07` pass. Also close the attention state checks in `UI-02`. Exercise the installed tools with suitable test inputs after controlled worker tests pass.

## 6. Rehearse the upgrade and cut over once

### Release checks

- Record a pass against all 54 baseline IDs. Keep the existing regression suite or its equivalent at the new boundaries. Run the typed API check, frontend production build, backend integration tests, and React interaction tests.
- Run the production artifact on the target Ubuntu session. Verify offline browsing and playback, embedded video and audio, native fullscreen and keyboard focus, external players, chooser actions, and Ubuntu Files drops. Run the production launcher from outside the repository directory to confirm that assets, data, and download paths resolve correctly.
- Rehearse with a recent copy of a real library and a fixture from an older app schema. Compare roots, collections and order, edited metadata, artwork, arrivals, both playback histories, and preferences before and after the new app opens them. Check active transfer and preparation recovery. Verify explicit resume and validate against the saved configuration and isolated staging paths.
- Test rollback from data written by the replacement on the rehearsal copy. Prefer compatibility with the current schema and settings so the saved old launcher can reopen the updated library. If a necessary change breaks that path, resolve how to preserve new user state on rollback before cutover.

### Cutover

1. Close the old app and confirm its workers and players have exited. Take a consistent backup of the live database, settings, caches, and relevant job staging. Store the launcher and installed artifact from the last working build.
2. Make the new launcher the default once. Open the existing XDG data directory in the replacement. Verify Home, a resumed file, collections, sidebar and player settings, and pending queue controls. Keep the two versions from writing to the live data at the same time.
3. If the startup smoke check fails, close the replacement and use the rehearsed rollback path. Preserve the post-cutover data and any newly published media before a backup restore. Compare live and backup state before replacing any files. Keep the old artifact until the upgrade and rollback checks are complete.

The parity checklist and prior decisions remain in [MIGRATION_BASELINE.md](MIGRATION_BASELINE.md).

## Cutover verification

- The repository switched to React after the Ubuntu checks below. The cutover was tested with isolated data directories. The existing user's database, settings, and downloads were not rewritten by the testing or launcher switch.
- The frontend production build and OpenAPI type generation passed. The original 54-test suite passed.
- The real-window smoke suite passed for embedded MKV, seek and resume, pause, Stop, F11 and Escape, MP3 and audio-only video, mpv timing and Stop, exact episode search and Back to search, player settings, next episode and Cancel, older-schema upgrade, explicit recovery for both queues, and reopening React-written data.
- Manual X11 checks selected a test file and a library folder through the native GTK choosers. A real Ubuntu Files drag over the collapsed sidebar revealed Collections, linked the synthetic file, and restored the collapsed state. Inspection of the captured window confirmed that LibVLC painted inside the desktop shell.
- The real yt-dlp workflow produced an AV1/AAC MKV at 1080p and a separate audio-only MP3. The app played the downloaded MKV. The installed Codex CLI completed preparation of a public-film test record. Both ran in the isolated library. [Blender Foundation test film](https://www.youtube.com/watch?v=aqz-KE-bpKQ)
- The release launcher opened a copy of the user's existing library when run from outside the repository. The copy passed SQLite integrity checks. A local pre-cutover data backup is in `.preview/pre-cutover/library/`. The repository now ships a single React desktop launcher.

Repository cleanup removed the previous Qt UI, its launcher, and its archived source. The current backend suite and native React smoke check cover the retained behavior, including opening earlier SQLite schemas. The data backup remains separate from the application source.
