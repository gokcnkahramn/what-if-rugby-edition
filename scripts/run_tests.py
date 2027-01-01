"""Runs the test suite in parallel processes, so a full run takes minutes
instead of a quarter of an hour.

    python scripts/run_tests.py              everything
    python scripts/run_tests.py --fast       skip tests marked slow or browser
    python scripts/run_tests.py --slowest 20 also list the slowest tests
    python scripts/run_tests.py --note-slow  also store which tests --fast skips
    python scripts/run_tests.py tests/test_cards.py tests/test_season_mode.py
    python scripts/run_tests.py -k spatial   other arguments go to pytest

Test files are shared out by how long they took last time (remembered in
`.pytest_cache`), so every process finishes at about the same moment.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
TIMES_FILE = ROOT / ".pytest_cache" / "file_seconds.json"
SLOW_TESTS_FILE = ROOT / "tests" / "slow_tests.txt"
SLOW_FROM_S = 3.0  # measured with all processes busy
NO_TESTS_COLLECTED = 5


class Ran(NamedTuple):
    file: str
    name: str
    seconds: float
    failed: bool


def _known_seconds() -> dict:
    try:
        return json.loads(TIMES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _share_out(files: list, jobs: int, key: str) -> list:
    """Longest file first, always to the group with the least work so far."""
    known = _known_seconds().get(key, {})
    typical = sorted(known.values())[len(known) // 2] if known else 1.0
    cost = {f: known.get(f.name, typical) for f in files}
    groups = [[0.0, []] for _ in range(jobs)]
    for f in sorted(files, key=cost.get, reverse=True):
        lightest = min(groups, key=lambda g: g[0])
        lightest[0] += cost[f]
        lightest[1].append(str(f))
    return [g[1] for g in groups if g[1]]


def _read_report(path: Path) -> List[Ran]:
    if not path.exists():
        return []
    return [
        Ran(case.get("classname", "").split(".")[-1] + ".py", case.get("name"), float(case.get("time", 0)),
            case.find("failure") is not None or case.find("error") is not None)
        for case in ET.parse(path).getroot().iter("testcase")
    ]


def _remember_seconds(key: str, tests: List[Ran]) -> None:
    seconds: dict = {}
    for test in tests:
        seconds[test.file] = seconds.get(test.file, 0.0) + test.seconds
    TIMES_FILE.parent.mkdir(exist_ok=True)
    TIMES_FILE.write_text(json.dumps({**_known_seconds(), key: seconds}, indent=1), encoding="utf-8")


def _note_slow(tests: List[Ran]) -> None:
    """`tests/conftest.py` marks the tests in this file as slow."""
    slow = {f"{test.file}::{test.name.split('[')[0]}" for test in tests if test.seconds >= SLOW_FROM_S}
    SLOW_TESTS_FILE.write_text("\n".join(sorted(slow)) + "\n", encoding="utf-8")
    print(f"{len(slow)} slow tests noted in {SLOW_TESTS_FILE.relative_to(ROOT)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fast", action="store_true", help="skip tests marked slow or browser")
    parser.add_argument("--jobs", type=int, default=max(2, (os.cpu_count() or 4) // 2))
    parser.add_argument("--slowest", type=int, default=0, metavar="N", help="list the N slowest tests")
    parser.add_argument("--note-slow", action="store_true", help="store the slow tests for --fast (needs a full run)")
    args, pytest_args = parser.parse_known_args()

    key, whole_suite = ("fast" if args.fast else "all"), not pytest_args
    files = [Path(a).resolve() for a in pytest_args if a.endswith(".py")]
    pytest_args = [a for a in pytest_args if not a.endswith(".py")]
    if args.fast:
        pytest_args += ["-m", "not slow and not browser"]
    groups = _share_out(files or sorted((ROOT / "tests").glob("test_*.py")), args.jobs, key)

    started = time.time()
    utf8 = {**os.environ, "PYTHONUTF8": "1"}
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    with tempfile.TemporaryDirectory(prefix="rugby_sim_test_reports_") as tmp:
        runs = []
        for i, group in enumerate(groups):
            report, log = Path(tmp) / f"{i}.xml", open(Path(tmp) / f"{i}.log", "w+", encoding="utf-8")
            command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}", *pytest_args, *group]
            runs.append((subprocess.Popen(command, cwd=ROOT, env=utf8, stdout=log, stderr=subprocess.STDOUT), report, log))

        failed, tests = False, []
        for process, report, log in runs:
            process.wait()
            tests += _read_report(report)
            if process.returncode not in (0, NO_TESTS_COLLECTED):
                failed = True
                log.seek(0)
                print(log.read())
            log.close()

    if whole_suite:
        _remember_seconds(key, tests)
        if args.note_slow and not args.fast:
            _note_slow(tests)
    for test in sorted(tests, key=lambda test: -test.seconds)[:args.slowest]:
        print(f"{test.seconds:7.1f} s  {test.file}::{test.name}")
    for test in tests:  # every process has printed its own somewhere above
        if test.failed:
            print(f"failed: {test.file}::{test.name}")
    print(f"{'FAILED' if failed else 'ok'}: {len(tests)} tests in {time.time() - started:.0f} s with {len(groups)} processes")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
