"""The QueBit web interface: a small local server, standard library only.

    uv run quebit-web            then open http://localhost:8642

The server holds no compiler state. Compiling and benchmarking each run in a
fresh Python process, so edits to the compiler show up on the next click.
"""

import argparse
import json
import mimetypes
import subprocess
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path(__file__).parent / "static"
DATA_DIR = Path("benchmarks")


def run_module(module: str, args: list[str], stdin: str = "") -> dict:
    """Run `python -m module` and parse its JSON output."""
    done = subprocess.run(
        [sys.executable, "-m", module, *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if done.returncode != 0:
        # Most likely a bug in the compiler code being worked on: show it.
        return {"error": done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "the process failed", "traceback": done.stderr}
    return json.loads(done.stdout)


def read_json(name: str, default):
    path = DATA_DIR / name
    return json.loads(path.read_text()) if path.exists() else default


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path == "/api/benchmarks":
            runs = read_json("runs.json", [])
            for run in runs:
                run.setdefault("model", "naive")  # recorded before models existed
            self.send_json({"runs": runs, "baselines": read_json("baselines.json", None)})
        elif path == "/api/models":
            self.send_json(run_module("quebit.models", ["--json"]))
        elif path.startswith("/api/"):
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        else:
            self.send_static("index.html" if path == "/" else path.lstrip("/"))

    def do_POST(self) -> None:
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or "{}")
        except json.JSONDecodeError:
            self.send_json({"error": "request body is not valid JSON"}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/compile":
            self.send_json(run_module("quebit.web.worker", [], json.dumps(body)))
        elif self.path == "/api/runs":
            label = str(body.get("label", "")).strip()
            if not label:
                self.send_json({"error": "give the run a label"}, HTTPStatus.BAD_REQUEST)
                return
            args = ["--label", label, "--notes", str(body.get("notes", "")), "--data-dir", str(DATA_DIR), "--json"]
            if body.get("model"):
                args += ["--model", str(body["model"])]
            self.send_json(run_module("quebit.bench", args))
        else:
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def send_json(self, payload, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_static(self, name: str) -> None:
        path = (STATIC / name).resolve()
        if STATIC.resolve() not in path.parents or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args) -> None:
        pass  # keep the terminal quiet


def main() -> None:
    global DATA_DIR
    parser = argparse.ArgumentParser(description="Serve the QueBit web interface.")
    parser.add_argument("--port", type=int, default=8642)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="where runs.json and baselines.json live")
    args = parser.parse_args()
    DATA_DIR = args.data_dir
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"QueBit is running at http://localhost:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
