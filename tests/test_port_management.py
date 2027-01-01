"""Which port the game takes when the usual one is busy."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from rugby_sim import server_port
from rugby_sim.server_port import choose_port, listening_pids

SAMPLE_NETSTAT_OUTPUT = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       812
  TCP    127.0.0.1:5000         0.0.0.0:0              LISTENING       4321
  TCP    0.0.0.0:5001           0.0.0.0:0              LISTENING       7777
  TCP    127.0.0.1:5000         127.0.0.1:52344        ESTABLISHED     4321
  TCP    0.0.0.0:49668          0.0.0.0:0              LISTENING       0
"""


def test_finds_pid_listening_on_the_target_port():
    assert listening_pids(SAMPLE_NETSTAT_OUTPUT, 5000) == {"4321"}


def test_ignores_established_connections_and_other_ports():
    pids = listening_pids(SAMPLE_NETSTAT_OUTPUT, 5001)
    assert pids == {"7777"}


def test_ignores_pid_zero_and_unrelated_ports():
    assert listening_pids(SAMPLE_NETSTAT_OUTPUT, 9999) == set()


def test_empty_output_returns_no_pids():
    assert listening_pids("", 5000) == set()


@pytest.fixture
def program_on_a_port():
    """`start(page)` runs a web server that always answers with `page`."""
    servers = []

    def start(page: bytes) -> HTTPServer:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(page)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_another_program_is_left_alone(program_on_a_port, monkeypatch):
    port = program_on_a_port(b"<title>Somebody's work</title>").server_port
    monkeypatch.setattr(server_port, "_stop_listeners", lambda port: pytest.fail("stopped a program that is not the game"))
    chosen = choose_port(port)
    assert chosen != port and not server_port._in_use(chosen)


def test_an_earlier_run_of_the_game_is_replaced(program_on_a_port, monkeypatch):
    server = program_on_a_port(b"<html>" + server_port.GAME_PAGE_MARK)

    def stop(port):
        server.shutdown()
        server.server_close()

    monkeypatch.setattr(server_port, "_stop_listeners", stop)
    assert choose_port(server.server_port) == server.server_port


def test_a_free_port_is_taken_as_it_is():
    free = next(port for port in range(45_000, 46_000) if not server_port._in_use(port))
    assert choose_port(free) == free


def test_the_mark_is_on_the_real_page():
    from rugby_sim.webapp import app
    assert server_port.GAME_PAGE_MARK in app.test_client().get("/").data[:5000]
