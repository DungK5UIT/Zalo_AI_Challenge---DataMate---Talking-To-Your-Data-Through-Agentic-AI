from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def _ok(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"data": [{"id": "datamate"}], "choices": [{"message": {"content": "2"}}]}')

    do_GET = _ok

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._ok()

    def log_message(self, *a):
        pass


HTTPServer(("127.0.0.1", 8000), H).serve_forever()
