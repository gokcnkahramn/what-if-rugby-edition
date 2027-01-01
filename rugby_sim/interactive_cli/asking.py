"""Questions in the terminal. `[...]` behind one is the answer to just pressing Enter."""

from __future__ import annotations

from typing import Callable, Optional, Sequence, TypeVar

T = TypeVar("T")


def ask(question: str, default: str = "") -> str:
    return input(f"{question} [{default}]: " if default else f"{question}: ").strip() or default


def choose(question: str, options: Sequence[T], label: Callable[[T], str] = str) -> T:
    """Lists the options and asks for the number of one."""
    for number, option in enumerate(options, 1):
        print(f"  {number}. {label(option)}")
    while True:
        answer = ask(question)
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1]
        print(f"  Please type a number from 1 to {len(options)}.")


def yes(question: str) -> bool:
    return ask(f"{question} (y/n)", "n").lower() in ("y", "yes")


def ask_number(question: str, default: int) -> int:
    answer = ask(question, str(default))
    return int(answer) if answer.isdigit() else default


def ask_seed() -> Optional[int]:
    """The same seed and teams give the same results again."""
    answer = ask("Random seed (blank = a different result every time)")
    return int(answer) if answer.isdigit() else None
