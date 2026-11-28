"""Youss Garage community server: stores the changes made by each user so everyone can see them.

Run:  python3 server.py [port]        (default port 8080)
API:
  GET  /health
  GET  /changes?limit=100             -> newest first, JSON array
  POST /changes  (JSON body)          -> stores one change
Data is kept in changes.json next to this file.
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.environ.get("DATA_DIR", HERE), "changes.json")
MAX_BODY = 4096
MAX_STORED = 5000
FIELDS = {"user": 40, "kind": 20, "slot": 40, "package": 120, "was": 200, "now": 200, "paint": 60}
lock = threading.Lock()


def load():
    if not os.path.exists(DATA):
        return []
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def save(items):
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    os.replace(tmp, DATA)


def clean(body):
    """Keep only known fields, cut them to a sane length."""
    out = {}
    for key, size in FIELDS.items():
        value = body.get(key, "")
        if value is None:
            value = ""
        out[key] = str(value).strip()[:size]
    if not out["user"] or not out["package"]:
        raise ValueError("user et package sont obligatoires")
    out["time"] = int(time.time())
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "YoussGarage"

    def _send(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self._send(200, {"ok": True})
        if url.path == "/changes":
            try:
                limit = max(1, min(500, int(parse_qs(url.query).get("limit", ["100"])[0])))
            except ValueError:
                limit = 100
            with lock:
                items = load()
            return self._send(200, list(reversed(items))[:limit])
        self._send(404, {"error": "introuvable"})

    def do_POST(self):
        if urlparse(self.path).path != "/changes":
            return self._send(404, {"error": "introuvable"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return self._send(413, {"error": "taille invalide"})
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("JSON objet attendu")
            entry = clean(body)
        except (ValueError, UnicodeDecodeError) as e:
            return self._send(400, {"error": str(e)})
        with lock:
            items = load()
            items.append(entry)
            save(items[-MAX_STORED:])
        self._send(201, {"ok": True})

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
