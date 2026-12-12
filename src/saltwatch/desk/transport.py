"""A bounded HTTP transport for a workstation over a trusted network."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..archive.service import encode
from .contracts import MAX_BODY, Response


class Handler(BaseHTTPRequestHandler):
    server_version = 'SaltWatch/1'

    def do_GET(self):
        self._answer(self.server.desk.handle('GET', self.path))

    def do_POST(self):
        length = self.headers.get('Content-Length')
        if length is None:
            self._answer(Response(411, {'error': 'Content-Length is required'}))
            return
        if not length.isascii() or not length.isdecimal() or len(length) > 10:
            self._answer(Response(400, {'error': 'invalid Content-Length'}))
            return
        size = int(length)
        if size > MAX_BODY:
            self._answer(Response(413, {'error': 'request body is too large'}))
            return
        if self.headers.get_content_type() != 'application/json':
            self._answer(Response(415, {'error': 'use application/json'}))
            return
        data = self.rfile.read(size)
        if len(data) != size:
            self._answer(Response(400, {'error': 'incomplete request body'}))
            return
        self._answer(self.server.desk.handle('POST', self.path, data))

    def _answer(self, response):
        body = encode(response.body).encode('utf-8')
        self.send_response(response.status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, desk):
        super().__init__(address, Handler)
        self.desk = desk

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(15)
        return sock, address


def run_http(desk, host, port):
    with Server((host, port), desk) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
