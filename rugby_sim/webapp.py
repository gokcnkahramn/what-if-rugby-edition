"""The game in the browser.

    python -m rugby_sim.webapp

starts a local server and opens its page. The rules of rugby are in `engine/`, the
competitions in `tournament/`; the `api_*.py` modules only hand them to the page, which is
in `web/`.
"""

from __future__ import annotations

import logging
import os
import socket
import sys
import threading
import time
import webbrowser

from werkzeug.serving import run_simple

from . import (  # noqa: F401 - each of them adds its addresses to `app`
    api_catalog, api_classic_matches, api_draft, api_draft_cup, api_market, api_match_sessions, api_pictures, api_saves,
    api_season, api_team_builder, api_tournament,
)
from . import shipped_data
from .data.sources.master_catalog import warm_up_in_background
from .season_saves import convert_old_checkpoints
from .server_port import choose_port
from .webapp_state import app


def main():
    # Without this only warnings are shown, and the modules that fetch data say more than that.
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if getattr(sys, "frozen", False):  # a line for every picture the page asks for is nothing for players
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
    port = choose_port(int(os.environ.get("WEBAPP_PORT", "5000")))
    shipped_data.unpack()
    convert_old_checkpoints()
    warm_up_in_background()
    url = f"http://127.0.0.1:{port}"
    print(f"The game is open at {url}. Leave this window open while you play: closing it ends the game.\n"
          "Everything is saved by itself.", flush=True)
    if os.environ.get("WEBAPP_OPEN_BROWSER", "1") != "0":
        _open_browser_when_ready(url)
    try:
        run_simple("127.0.0.1", port, app, threaded=True)
    except OSError as e:
        print(f"\nCould not start on port {port}: {e}\nSet WEBAPP_PORT to a free port and try again.")


def _open_browser_when_ready(url: str, timeout_s: float = 10.0) -> None:
    """Opens the page as soon as the server answers, in a thread of its own. Without a browser the game runs as well."""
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


if __name__ == "__main__":
    main()
