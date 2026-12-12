"""Loopback-only HTTP bridge. No disk-backed history or prompt logging."""

import argparse
import json
import select
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Lock

from engine import DEFAULTS, PEOPLE, preset, resolve_fork, run, validate
from local_model import LocalModel

ASSETS = {"/": "text/html", "/app.js": "text/javascript", "/style.css": "text/css"}
ASSETS["/calibrate.mjs"] = "text/javascript"


ASSETS.update({f"/portraits/{name.lower()}.jpg": "image/jpeg" for name in PEOPLE})
ASSETS.update(
    {
        f"/fonts/{font}.woff2": "font/woff2"
        for font in ("instrument", "news", "news-italic")
    }
)


class App(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def headers_for(self, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; img-src 'self' data:",
        )
        self.end_headers()

    def reply(self, value, status=200):
        self.headers_for("application/json", status)
        self.wfile.write(json.dumps(value).encode())

    def trusted(self):
        host = self.headers.get("Host", "")
        return (
            host
            in {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def do_GET(self):
        if not self.trusted():
            return self.reply("Local access only", 403)
        if self.path == "/config":
            return self.reply(
                {
                    "defaults": DEFAULTS,
                    "people": {
                        name: {"config": preset(name), "trait": person["trait"]}
                        for name, person in PEOPLE.items()
                    },
                    "ready": self.server.model is not None,
                    "forks": True,
                    "calibration": True,
                }
            )
        if self.path not in ASSETS:
            return self.reply("Missing", 404)
        self.headers_for(ASSETS[self.path])
        self.wfile.write(
            (
                Path(__file__).parent / "ui" / (self.path[1:] or "index.html")
            ).read_bytes()
        )

    def do_POST(self):
        if not self.trusted() or self.headers.get_content_type() != "application/json":
            return self.reply("Local JSON only", 403)
        self.connection.settimeout(6)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= (32000 if self.path == "/fork" else 12000):
                raise ValueError
            obj = json.loads(self.rfile.read(length))
            if not isinstance(obj, dict):
                raise ValueError
            if self.path == "/cancel":
                if obj.get("run") and obj["run"] == self.server.active:
                    self.server.stop.set()
                    return self.reply("Stopping")
                return self.reply("No active run", 404)
            if self.path == "/fork":
                cfg, fork = resolve_fork(obj)
            elif self.path == "/run":
                cfg, fork = validate(obj), None
            else:
                return self.reply("Missing", 404)
        except (TimeoutError, ValueError, RecursionError):
            if self.path == "/fork":
                return self.reply(
                    "Check the fork fields. If the server restarted, generate a fresh original run.",
                    400,
                )
            return self.reply(
                "Check the length of every field and use plain text.", 400
            )
        if self.server.model is None:
            return self.reply("Run ./setup.sh and restart.", 503)
        if not self.server.gate.acquire(blocking=False):
            return self.reply("Another run is active. Try again when it ends.", 409)
        try:
            stop = self.server.stop = Event()
            self.headers_for("application/x-ndjson")

            def emit(event):
                self.server.active = event["run"]
                self.wfile.write(json.dumps(event).encode() + b"\n")

            def cancelled():
                return stop.is_set() or bool(
                    select.select([self.connection], [], [], 0)[0]
                )

            self.server.worker.submit(
                run, cfg, self.server.model, emit, cancelled, fork
            ).result()
        except (OSError, RuntimeError):
            stop.set()
        finally:
            self.server.active = None
            self.server.gate.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=7385)
    args = parser.parse_args()
    with (
        ThreadingHTTPServer(("127.0.0.1", args.port), App) as server,
        ThreadPoolExecutor(1) as worker,
    ):
        server.worker = worker
        server.active = None
        server.gate = Lock()
        try:
            server.model = worker.submit(LocalModel).result()
        except (OSError, ImportError, ValueError, RuntimeError):
            print("Could not load local weights. Run ./setup.sh before restarting.")
            server.model = None
        print(f"Parallel at http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
