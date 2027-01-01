from __future__ import annotations

import sys

from .asking import choose
from .single_match import play_a_match
from .tournaments import play_a_custom_tournament, play_a_real_tournament

MENU = {
    "Single match": play_a_match,
    "Real tournament, for example the Six Nations or a World Cup": play_a_real_tournament,
    "Tournament of your own": play_a_custom_tournament,
}


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        # Some names have letters that a Windows console can't show.
        stream.reconfigure(errors="backslashreplace")
    print("=== What If Rugby Edition ===")
    MENU[choose("What do you want to play?", list(MENU))]()


if __name__ == "__main__":
    main()
