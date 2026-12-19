"""A stand-in for GitHub on this computer, over HTTPS with a certificate that is made each time.

To serve a folder: python -m tests.fake_github FOLDER PORT CERTIFICATE
"""
import functools
import http.server
import shutil
import socketserver
import ssl
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

Answer = Callable[[http.server.BaseHTTPRequestHandler], None]
_GIT_FOR_WINDOWS = "C:/Program Files/Git/usr/bin/openssl.exe"


def make_certificate(path: Path) -> None:
    """The certificate and its key, in one file."""
    openssl = shutil.which("openssl") or _GIT_FOR_WINDOWS
    key = path.with_suffix(".key")
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-addext", "extendedKeyUsage=serverAuth",
                    "-keyout", key, "-out", path],
                   check=True, capture_output=True)


def secure(server: http.server.HTTPServer, certificate: Path) -> None:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, certificate.with_suffix(".key"))
    server.socket = context.wrap_socket(server.socket, server_side=True)


def content(data: bytes, length: int | None = None) -> Answer:
    """A length that is too large makes the download end early."""
    def answer(request: http.server.BaseHTTPRequestHandler) -> None:
        request.send_response(200)
        request.send_header("Content-Length", str(len(data) if length is None else length))
        request.end_headers()
        request.wfile.write(data)
    return answer


def redirect(url: str) -> Answer:
    def answer(request: http.server.BaseHTTPRequestHandler) -> None:
        request.send_response(302)
        request.send_header("Location", url)
        request.send_header("Content-Length", "0")
        request.end_headers()
    return answer


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:
        """Without looking up this computer's name, which can take a Mac half a minute."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


class FakeGitHub(_Server):

    def __init__(self, certificate: Path) -> None:
        super().__init__(("localhost", 0), _Handler)
        secure(self, certificate)
        self.host = f"localhost:{self.server_address[1]}"
        self.repository = f"https://{self.host}/sir-flynn/natterpad"
        self.answers: dict[str, Answer] = {}  # by path after the repository
        self.requests: list[tuple[str, dict[str, str]]] = []
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.shutdown()
        self.server_close()

    def handle_error(self, _request, _client) -> None:
        """Programs under test hang up early on purpose."""


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = self.path.removeprefix("/sir-flynn/natterpad")
        self.server.requests.append((path, dict(self.headers)))
        answer = self.server.answers.get(path)
        if answer:
            answer(self)
        else:
            self.send_error(404)

    def log_message(self, *_arguments) -> None:
        pass


if __name__ == "__main__":
    folder, port, made_certificate = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
    with _Server(("localhost", port), handler) as static:
        secure(static, made_certificate)
        static.serve_forever()
