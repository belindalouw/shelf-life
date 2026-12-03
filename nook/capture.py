# A dev server for the nook: serves the project like `python -m http.server`, and saves still frames the page posts
# to /__capture?name=<file>.png into nook/beauty/pets/ (the ?petdebug overlay's Capture button), full resolution.
#   python nook/capture.py [port]
import http.server, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "nook", "beauty", "pets")

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=ROOT, **k)
    def do_POST(self):
        m = re.match(r"^/__capture\?name=([\w.-]+\.(png|jpg|webp))$", self.path)
        if not m: self.send_error(404); return
        n = int(self.headers.get("Content-Length", 0))
        if not 0 < n < 60_000_000: self.send_error(413); return
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, m.group(1)), "wb") as f: f.write(self.rfile.read(n))
        self.send_response(204); self.end_headers()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8769
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
