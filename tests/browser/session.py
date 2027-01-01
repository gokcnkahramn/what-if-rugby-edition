"""The app on a free local port, and a page of it in a headless browser."""

from __future__ import annotations

import json
import logging
import random
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator, List

from werkzeug.serving import make_server

from rugby_sim.match_sessions import SESSIONS, MatchSession
from rugby_sim.open_games import close_all

# The room a maximised browser window really leaves for the page: a 2560x1080
# and a 1920x1080 monitor, a laptop shown at 1536x864, and a small 1366x768
# laptop, each minus the taskbar and the browser's own bars.
WINDOW_SIZES = ((2560, 912), (1920, 945), (1366, 633), (1536, 696))
DEFAULT_SIZE = WINDOW_SIZES[-1]

# What is made to be shortened when there is no room for it: names and the like,
# with the whole text in a tooltip or in full on another screen.
SHORTENED = ".name, .who, .crest, .pitch, .photo, .lines, .segments, .condition i, .sub i, .bar-title span, small, b, .player span, p span"
# The same teams and the same matches every time.
SEED = 11
SAME_CHANCES = f"let number = {SEED * 10**6}; Math.random = () => (number = number * 16807 % 2147483647) / 2147483647;"
MEASURE = Path(__file__).with_name("measure.js").read_text(encoding="utf-8").replace("SHORTENED", json.dumps(SHORTENED))


@contextmanager
def running_app() -> Iterator[str]:
    """Serves the real app from this process, which can therefore look into it. Its address."""
    from rugby_sim.webapp import app

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        thread.join(timeout=5)


class AppPage:
    """The page, the ways through it that every mode has, and everything that was wrong."""

    def __init__(self, page, address: str):
        self.page, self.address, self.problems = page, address, []
        page.set_default_timeout(20_000)
        page.on("pageerror", lambda error: self.problems.append(f"script error: {error}"))
        page.on("console", lambda line: self.problems.append(f"console: {line.text}") if line.type == "error" else None)
        page.on("dialog", lambda dialog: (self.problems.append(f"dialog: {dialog.message}"), dialog.dismiss()))

    def start(self) -> None:
        self.page.goto(self.address)
        self.page.wait_for_load_state("networkidle")

    def open(self, mode: str, screen: str) -> None:
        self.page.locator(f'#menu [data-mode="{mode}"]').click()
        self.sees(screen)

    def tab(self, key: str) -> None:
        self.page.locator(f'#tabs [data-tab="{key}"]').click()

    def sees(self, screen: str) -> None:
        self.page.wait_for_selector(f".stage > #{screen}")

    def do(self, name: str, value: str = "", nth: int = 0) -> None:
        """Clicks what does that."""
        self.page.locator(f'[data-do="{name}"]' + (f'[data-value="{value}"]' if value else "")).nth(nth).click()

    def go_on(self, screen: str) -> None:
        """The green button, as soon as it can be pressed."""
        self.page.locator("#continue:not([disabled])").click()
        self.sees(screen)

    def quick_match(self) -> None:
        """From the first screen to the line-ups of a match against the computer."""
        self.do("quick-match")
        self.sees("pre-match")
        self.page.wait_for_selector("#pre-match .player")

    def text(self, selector: str) -> str:
        return " ".join(self.page.locator(selector).first.inner_text().split())

    def texts(self, selector: str) -> List[str]:
        return [" ".join(text.split()) for text in self.page.locator(selector).all_inner_texts()]

    def waits(self, condition: str, value=None) -> None:
        """Until this JavaScript is true, or this function of `value`."""
        self.page.wait_for_function(condition, arg=value)

    def fits(self, screen: str) -> None:
        """Notes what of the open screen doesn't fit, in every size of the window."""
        for width, height in WINDOW_SIZES:
            self.page.set_viewport_size({"width": width, "height": height})
            self.page.wait_for_timeout(250)  # it is drawn anew a moment after the last change
            self.problems += [f"{screen} at {width}x{height}: {fault}" for fault in self.page.evaluate(MEASURE)]

    # -- a match ------------------------------------------------------------------------

    @property
    def match(self) -> MatchSession:
        """The one that was opened last, on the server."""
        return next(reversed(SESSIONS.values()))

    def play_until(self, reached: Callable[[MatchSession], bool], then_pause: bool = False) -> None:
        """Lets the clock of the server run ahead, so that nobody has to wait for it.
        `then_pause`: what was reached lasts for a moment only, and the page may be slow."""
        match = self.match
        with match.lock:  # the page would stop looking if it saw one of the pauses on the way
            for _ in range(5000):
                if reached(match):
                    if then_pause:
                        match.pause()
                    return
                if match.pending_penalty:
                    match.decide_penalty("auto")
                if match.paused:
                    match.resume()
                match.watch_for(1.0 if then_pause else 4.0)
        raise AssertionError(f"not reached, minute {match.minute}")

    def to_the_report(self) -> None:
        """From the live match. The assistant plays the rest."""
        self.do("full-time")
        self.waits("document.querySelector('#continue').innerText.includes('Report')")
        self.go_on("report")


@contextmanager
def app_page(engine: str = "old", **stored) -> Iterator[AppPage]:
    """A page at the first screen. `stored`: what the browser remembers of earlier games. At
    the end nothing may have gone wrong and everything must have fitted."""
    from playwright.sync_api import sync_playwright

    random.seed(SEED)
    remembers = {f"whatif_rugby_{name}": json.dumps(value) for name, value in {"engine": engine, **stored}.items()}
    with running_app() as address, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": DEFAULT_SIZE[0], "height": DEFAULT_SIZE[1]})
        context.add_init_script(SAME_CHANCES)
        context.add_init_script(
            f"for (const [key, value] of Object.entries({json.dumps(remembers)})) localStorage.getItem(key) ?? localStorage.setItem(key, value);")
        app = AppPage(context.new_page(), address)
        try:
            app.start()
            yield app
        except Exception:
            print("\n".join(app.problems))  # often the reason
            raise
        finally:
            browser.close()
            close_all()  # a match that still goes on would be saved among those of the next test
    assert not app.problems, "\n".join(app.problems)
