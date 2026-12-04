# Test-only static server that behaves like GitHub Pages (checked 3 Dec 2026: "cache-control: max-age=600" and gzip).
# Usage: python3 tests/serve_like_pages.py <frontend-folder> 600
import functools, gzip, http.server, os, sys
class H(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def end_headers(self):
        self.send_header("Cache-Control", f"max-age={sys.argv[2]}")
        super().end_headers()
    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path): path = os.path.join(path, "index.html")
        if path.endswith((".html", ".js", ".css")) and "gzip" in self.headers.get("Accept-Encoding", "") and os.path.isfile(path):
            data = gzip.compress(open(path, "rb").read())
            self.send_response(200)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            import io; return io.BytesIO(data)
        return super().send_head()
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", 8080), functools.partial(H, directory=sys.argv[1])).serve_forever()
