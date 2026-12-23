"""Clickable local web UI for the "what if" builder.

    python -m rugby_sim.webapp

Starts a Flask server on http://127.0.0.1:5000 serving a single-page,
click-driven team builder (no typing required for the core flow - pick a
pool, click a position, click a player) on top of the exact same
`POOLS`/`get_all_legends`/`MatchEngine` used by the interactive CLI. This
is a thin JSON API + static frontend, not a reimplementation - all rugby
logic (fit ratings, match simulation) is the real engine, called directly.

Single-process, single-user, local-only tool: team/player state lives in
plain in-memory dicts (`_TEAMS`, `_PLAYER_BY_ID`), reset whenever the
server restarts. Not meant to be exposed on a network or shared between
browser tabs expecting isolation.

This module itself is now just a thin entry point: `app` and every shared
registry live in `webapp_state.py`, the JSON-shape helpers live in
`webapp_json.py`, and every route group has its own `api_*.py` blueprint
module (team builder, classic matches, single/live match, tournament,
season, draft, and the read-only reference-data catalog) - see
`webapp_state.py`'s own module docstring for why this was split up, and
`tournament/report.py`'s for the precedent this follows. Every blueprint
registers itself onto `app` at import time (`app.register_blueprint(bp)` at
the bottom of each `api_*.py` module), so importing them here is enough to
wire up every route - nothing else needs to be done in this file beyond
the import itself.
"""

from __future__ import annotations

# `app` + every shared in-memory registry - re-exported below for anything
# that still does `from .webapp import app` / `from rugby_sim.webapp import
# _parse_listening_pids` etc. (see the various `tests/test_*.py` imports).
from .webapp_state import (  # noqa: F401
    app,
    index,
    static_files,
    _web_dir,
    _PLAYER_BY_ID,
    _ID_BY_PLAYER,
    _register,
    _dedupe_players_by_name,
    _player_json,
    _TEAMS,
    _register_team,
    _MATCH_RESULTS,
    _register_match,
    STRONG_UNIONS_FILL_ORDER,
)
from .webapp_json import _card_report_json, _team_form_json, _team_stats_json  # noqa: F401 - imported directly by tests

# Each of these imports registers that module's blueprint onto `app` as a
# side effect (see each module's own `bp = Blueprint(...)` +
# `app.register_blueprint(bp)`) - order doesn't matter, Flask only cares
# that every blueprint is registered before `app.run()`.
from . import api_catalog  # noqa: F401
from . import api_team_builder  # noqa: F401
from . import api_classic_matches  # noqa: F401
from . import api_single_match  # noqa: F401
from . import api_tournament  # noqa: F401
from . import api_season  # noqa: F401
from . import api_draft  # noqa: F401
from . import api_draft_cup  # noqa: F401
from . import api_spatial_demo  # noqa: F401

# The full player catalog (every union/club/Legend/Dream Team edition) is
# app-wide, not Draft-Cup-specific - see `master_catalog.py`'s own module
# docstring. Warmed here, once, at server startup, so it's usually already
# ready by the time any mode's first request wants it (currently just Draft
# Cup, but any future "every player in our database" feature reuses the
# exact same warm catalog instead of re-fetching anything).
from .data.sources.master_catalog import warm_master_catalog_in_background

warm_master_catalog_in_background()

# Re-exported for `tests/test_season_mode.py`/anything else that reaches
# into season-mode internals directly off `rugby_sim.webapp`.
from .api_season import (  # noqa: F401
    _load_season_checkpoints,
    _save_season_checkpoint,
    _delete_season_checkpoint,
    _SEASON_SESSIONS,
)
from .api_draft import _DRAFT_SESSIONS, DRAFT_ROSTER_TARGET  # noqa: F401
from .api_tournament import _TOURNAMENT_SESSIONS  # noqa: F401
from .api_single_match import _LIVE_MATCHES  # noqa: F401

# `_CLASSIC_PROGRESS_PATH` is re-bound as its own module-level name here (not
# just re-exported) so that `monkeypatch.setattr(webapp, "_CLASSIC_PROGRESS_PATH", ...)`
# in tests actually takes effect - these two wrappers read it fresh from
# webapp's own globals on every call and push it into `api_classic_matches`
# before delegating, instead of capturing `api_classic_matches`'s own
# module-level path at import time.
_CLASSIC_PROGRESS_PATH = api_classic_matches._CLASSIC_PROGRESS_PATH


def _load_classic_progress():
    api_classic_matches._CLASSIC_PROGRESS_PATH = _CLASSIC_PROGRESS_PATH
    return api_classic_matches._load_classic_progress()


def _save_classic_progress(progress):
    api_classic_matches._CLASSIC_PROGRESS_PATH = _CLASSIC_PROGRESS_PATH
    return api_classic_matches._save_classic_progress(progress)


def main():
    import os
    port = int(os.environ.get("WEBAPP_PORT", "5000"))
    _free_port_if_busy(port)
    _load_season_checkpoints()
    url = f"http://127.0.0.1:{port}"
    print(f"What If Rugby Edition - web UI starting on {url}")
    if os.environ.get("WEBAPP_OPEN_BROWSER", "1") != "0":
        _open_browser_when_ready(url)
    try:
        app.run(debug=False, port=port, threaded=True)
    except OSError as e:
        print(
            f"\nCould not bind to port {port}: {e}\n"
            f"Something else is using it and couldn't be stopped automatically - "
            f"close it manually, or set WEBAPP_PORT to a free port."
        )


def _open_browser_when_ready(url: str, timeout_s: float = 10.0) -> None:
    """Opens the user's default browser once the server actually accepts
    connections, instead of firing immediately (which would often race
    Flask's own startup and land on a connection-refused page) or blocking
    `main()` itself. Runs in a background thread; `app.run()` right after
    this call is what actually starts accepting connections. Best-effort -
    a failure here (e.g. no display, no default browser configured) should
    never stop the server itself from starting, so every exception is
    swallowed."""
    import socket
    import threading
    import time
    import webbrowser

    host, _, port_str = url.rpartition(":")
    port = int(port_str)

    def _wait_and_open():
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.1)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_wait_and_open, daemon=True).start()


def _parse_listening_pids(netstat_output: str, port: int) -> set:
    """Pure-logic half of `_free_port_if_busy`, split out so it's testable
    without actually shelling out to `netstat`. Parses Windows
    `netstat -ano` output for PIDs LISTENING on `port`."""
    pids = set()
    for line in netstat_output.splitlines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if len(parts) < 5:
            continue
        local_address, pid = parts[1], parts[-1]
        if local_address.endswith(f":{port}") and pid.isdigit() and pid != "0":
            pids.add(pid)
    return pids


def _free_port_if_busy(port: int) -> None:
    """Best-effort: if something (almost always a stale run of this same
    server, left over from before a code change) is already listening on
    `port`, stop it so `python -m rugby_sim.webapp` can always just use the
    same URL instead of climbing to a new port every time. Windows-only
    (uses `netstat`/`taskkill`); on other platforms this is a no-op and
    Flask's own "address already in use" error explains what to do."""
    import platform
    import subprocess

    if platform.system() != "Windows":
        return
    try:
        netstat = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, timeout=5
        ).stdout
    except Exception:
        return

    pids_to_kill = _parse_listening_pids(netstat, port)

    for pid in pids_to_kill:
        print(f"Port {port} is already in use (PID {pid}) - stopping it so this run can use it...")
        try:
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, timeout=5)
        except Exception as e:
            print(f"  could not stop PID {pid}: {e} - you may need to close it yourself.")

    if pids_to_kill:
        import time
        time.sleep(0.5)


if __name__ == "__main__":
    main()
