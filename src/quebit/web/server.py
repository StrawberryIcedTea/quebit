"""The QueBit API: a small local server, standard library only.

    uv run quebit-web            serves the API on http://localhost:8642

The interface is a separate Next.js app in src/frontend (npm run dev, then
open http://localhost:3000). It calls this server for everything under /api.

The server holds no compiler state. Compiling and benchmarking each run in a
fresh Python process, so edits to the compiler show up on the next click.
"""

import argparse
import json
import subprocess
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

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
            self.send_json({"runs": runs, "baselines": read_json("baselines.json", None), "held_out": read_json("held_out.json", None)})
        elif path == "/api/suite":
            self.send_json(run_module("quebit.bench", ["--cases"]))
        elif path == "/api/suite/case":
            case_id = parse_qs(urlparse(self.path).query).get("id", [""])[0]
            self.send_json(run_module("quebit.bench", ["--case", case_id]) if case_id else {"error": "which circuit? give ?id="})
        elif path == "/api/devices":
            self.send_json(run_module("quebit.fidelity", ["--json"]))
        elif path == "/api/models":
            self.send_json(run_module("quebit.models", ["--json"]))
        elif path.startswith("/api/"):
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        elif path == "/":
            self.send_json({"service": "QueBit API", "interface": "http://localhost:3000 (cd src/frontend && npm run dev)"})
        else:
            self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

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

    def log_message(self, format: str, *args) -> None:
        pass  # keep the terminal quiet


def main() -> None:
    global DATA_DIR
    parser = argparse.ArgumentParser(description="Serve the QueBit API for the web interface.")
    parser.add_argument("--port", type=int, default=8642)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="where runs.json and baselines.json live")
    args = parser.parse_args()
    DATA_DIR = args.data_dir
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"QueBit API is running at http://localhost:{args.port}  (Ctrl+C to stop)")
    print("Start the interface with: cd src/frontend && npm run dev   then open http://localhost:3000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
