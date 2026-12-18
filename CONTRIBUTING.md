# Contributing to Home Player

Follow the [source setup in the README](README.md#build-and-run-from-source).

## Checks

On Ubuntu, run the tests and verify the backend API schema.

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m scripts.export_desktop_schema --check
npm --prefix frontend run build
```

On Windows, run the same checks from PowerShell.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m scripts.export_desktop_schema --check
npm.cmd --prefix frontend run build
```

After an API contract change, rerun `scripts.export_desktop_schema` without `--check`, then run `npm --prefix frontend run schema` (or use `npm.cmd` on Windows).

## Desktop smoke test

Run this in a desktop session with the frontend built, VLC installed, and FFmpeg on `PATH`. Use a new destination for each synthetic fixture.

```bash
.venv/bin/python -m scripts.create_preview_library .preview/smoke-check
.venv/bin/python -m scripts.check_desktop_preview --data-dir .preview/smoke-check
```

On Windows, use `.\.venv\Scripts\python.exe` for both commands. Native Windows playback still needs verification.

To inspect the fixture interactively, run `python -m home_player --data-dir .preview/smoke-check` with the project virtual environment. To rehearse an upgrade with a copy of an existing library, use `scripts.create_preview_library --copy-from` with a separate destination.

## Code layout

The React UI lives in [`frontend/src`](frontend/src). [`backend/home_player/desktop/api.py`](backend/home_player/desktop/api.py) registers the FastAPI routers. The feature packages own their routers, schemas, services, and repositories. The desktop layer connects the API and services to the Qt window.

## README updates

Follow the [README guidelines](AGENTS.md#readme) when changing the public front page.
