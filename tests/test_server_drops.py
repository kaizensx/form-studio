"""A connection the other end dropped before its request line was read passes quietly (launch B6).

Windows logs showed socketserver tracebacks ending in ConnectionAbortedError (WinError 10053) from reading the request
line in the engine's page server: the app had closed a connection it no longer needed. Inside a request the handler
already said nothing for a drop; before one, socketserver's handle_error printed it. Both servers (the engine's and the
local HTTP API's) now pass drops and timeouts quietly, and still report anything else.
"""
import contextlib
import io
import socket
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form import http_api, server  # noqa: E402


def handler(exc):
    class H(BaseHTTPRequestHandler):
        def handle(self):                      # where socketserver reads the request line
            raise exc

        def log_message(self, *a):
            pass
    return H


def serve_once(cls, exc) -> str:
    """Start the server, make one connection that raises `exc` in the handler, return what was printed to stderr."""
    err = io.StringIO()
    srv = cls(("127.0.0.1", 0), handler(exc))
    srv.daemon_threads = False                 # finished before we read stderr
    t = threading.Thread(target=srv.handle_request)
    with contextlib.redirect_stderr(err):
        t.start()
        with socket.create_connection(srv.server_address, timeout=5) as s:
            s.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        t.join(10)
        srv.server_close()
    return err.getvalue()


class Drops(unittest.TestCase):
    servers = (server.EngineServer, http_api._Server)

    def test_dropped_connections_are_quiet(self):
        for cls in self.servers:
            for exc in (ConnectionAbortedError(10053, "An established connection was aborted by the software in your host machine"),
                        ConnectionResetError(104, "Connection reset by peer"), BrokenPipeError(32, "Broken pipe"),
                        TimeoutError("timed out"), socket.timeout("timed out")):
                with self.subTest(server=cls.__name__, exc=type(exc).__name__):
                    self.assertEqual(serve_once(cls, exc), "")

    def test_other_errors_are_still_reported(self):
        for cls in self.servers:
            with self.subTest(server=cls.__name__):
                out = serve_once(cls, ValueError("a real bug"))
                self.assertIn("ValueError: a real bug", out)
                self.assertIn("Traceback", out)

    def test_dropped(self):
        self.assertTrue(server.dropped(ConnectionAbortedError()))
        self.assertTrue(server.dropped(socket.timeout()))
        self.assertFalse(server.dropped(OSError(22, "Invalid argument")))
        self.assertFalse(server.dropped(None))


if __name__ == "__main__":
    unittest.main()
