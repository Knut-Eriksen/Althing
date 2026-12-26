"""Althing's website: overview, meetings (replayed live), portfolio, trades and the council's track record.
Run: python backend/viewer.py [althing.db] [port], open http://localhost:8080. Read-only: it never writes to the database.
"""
import json
import sqlite3
import sys
from html import escape as e
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pages import CSS, NAMES, NAV, TYPES, WEB, council, day_json, face_file, layout, meetings, overview, portfolio, stage, trades

DB = sys.argv[1] if len(sys.argv) > 1 else "althing.db"
ICONS = {"/apple-touch-icon.png", "/icon.svg"}
PAGES = {"/": overview, "/meetings": meetings, "/portfolio": portfolio, "/trades": trades, "/council": council}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.partition("?")[0].rstrip("/") or "/"
        if path in ICONS:
            f = WEB / path[1:]
            return self.send(200, f.read_bytes(), TYPES[f.suffix])
        if path.startswith("/faces/"):
            f = face_file(path[7:]) if path[7:].capitalize() in NAMES else None  # only known names: no path tricks
            return self.send(200, f.read_bytes(), TYPES[f.suffix.lower()]) if f else self.send(404, b"", "text/plain")
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)  # read-only: a running backtest owns the writes
        try:
            if path.startswith("/api/day/"):
                d = day_json(con, path[9:])
                return self.send(200 if d else 404, json.dumps(d).encode(), "application/json")
            if path.startswith("/day/"):
                body, refresh = layout(con, path, stage(path[5:])), False
            elif path in PAGES:
                content, refresh = PAGES[path](con)
                body = layout(con, path, content)
            else:
                body, refresh = None, False
        except sqlite3.OperationalError:  # database not created yet (e.g. a backtest about to start)
            body, refresh = "<div class=wrap><h1>Althing</h1><p class=m>Waiting for data…</p></div>", True
        finally:
            con.close()
        meta = "<meta http-equiv=refresh content=10>" if refresh else ""
        title = dict(NAV).get(path) or ("Meeting " + path[5:] if path.startswith("/day/") else "")
        title = "Althing" if path == "/" or not title else f"{title} · Althing"
        html = f"<!doctype html><html lang=en><meta charset=utf-8><title>{e(title)}</title>{meta}{CSS}<body>{body or 'Not found'}</body></html>"
        self.send(200 if body else 404, html.encode(), "text/html; charset=utf-8")

    def send(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if ctype.startswith("image/"):
            self.send_header("Cache-Control", "max-age=86400")  # faces rarely change: skip refetch on every page
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8080
    print(f"Althing on http://0.0.0.0:{port} reading {DB}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
