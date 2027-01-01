"""What a packaged game brings along, so that a new computer can play at once: every finished
squad, the lists of fixtures and the pages that are read while the game runs. Working all that
out from nothing takes thousands of downloads. `rugby_sim.spec` says what is in it.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .atomic_write import write_atomic
from .paths import cache_root, shipped_cache

# A virus scanner looks at every file the first time somebody opens it. One by one the first
# start took over half a minute, like this it takes about ten seconds.
AT_A_TIME = 8


def unpack() -> None:
    """Puts it where the game looks for everything. Takes some seconds at the first start and
    nothing after that. What is there already stays, it may be newer."""
    shipped, cache = shipped_cache(), cache_root()
    if shipped is None:
        return
    files = {file: cache / file.relative_to(shipped) for file in shipped.rglob("*") if file.is_file()}
    missing = {file: target for file, target in files.items() if not target.exists()}
    if missing:
        print("Unpacking the squads, only this once ...", flush=True)
    with ThreadPoolExecutor(AT_A_TIME) as threads:
        list(threads.map(lambda file: write_atomic(missing[file], file.read_bytes()), missing))  # an error comes out here
