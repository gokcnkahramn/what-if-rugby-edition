"""The port the game runs on.

It is the same one every time, so a bookmark keeps working. Two things can be
in the way: an earlier run of the game, which is stopped, or another program,
which is none of our business. Then the game moves to the next free port.
"""

from __future__ import annotations

import platform
import socket
import subprocess
import time
import urllib.request
from typing import Set

GAME_PAGE_MARK = b"<title>What If Rugby Edition</title>"


def choose_port(wanted: int) -> int:
    if not _in_use(wanted):
        return wanted
    if _is_this_game(wanted):
        print(f"The game is already running on port {wanted}, stopping that run...")
        _stop_listeners(wanted)
        if _becomes_free(wanted):
            return wanted
    port = next(port for port in range(wanted + 1, wanted + 100) if not _in_use(port))
    print(f"Port {wanted} is taken by another program, so the game uses {port} this time.")
    return port


def _in_use(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def _is_this_game(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as page:
            return GAME_PAGE_MARK in page.read(5000)
    except (OSError, ValueError):  # no answer, or not a web server at all
        return False


def _becomes_free(port: int, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while _in_use(port):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.1)
    return True


def _stop_listeners(port: int) -> None:
    """Windows only, elsewhere the game moves to another port."""
    if platform.system() != "Windows":
        return
    netstat = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10).stdout
    for pid in listening_pids(netstat, port):
        subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True, timeout=10)


def listening_pids(netstat_output: str, port: int) -> Set[str]:
    """The processes that listen on `port`, from the output of `netstat -ano`."""
    pids = set()
    for line in netstat_output.splitlines():
        columns = line.split()
        if len(columns) < 5 or "LISTENING" not in columns:
            continue
        local_address, pid = columns[1], columns[-1]
        if local_address.endswith(f":{port}") and pid.isdigit() and pid != "0":
            pids.add(pid)
    return pids
