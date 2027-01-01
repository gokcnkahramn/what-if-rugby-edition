"""The one door to the internet: every download goes through `open_url`.

With `RUGBY_SIM_OFFLINE=1` the door stays shut and the game lives on what is
in its cache. Worker processes (`prepare.py`) inherit the setting. Tests and
measurements use it, so that no website can change their result.
"""

from __future__ import annotations

import os
import socket
import urllib.error
import urllib.request
from typing import Union


def is_shut() -> bool:
    return os.environ.get("RUGBY_SIM_OFFLINE") == "1"


def open_url(request: Union[str, urllib.request.Request], timeout: float):
    """Fails at once when the door is shut, the way a computer without a connection does."""
    if is_shut():
        raise urllib.error.URLError(socket.gaierror("RUGBY_SIM_OFFLINE is set"))
    return urllib.request.urlopen(request, timeout=timeout)
