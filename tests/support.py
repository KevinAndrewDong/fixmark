import subprocess
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True,
        capture_output=True, text=True,
    ).stdout.strip()


def init_repo(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-b", "fixture")
    return root


def commit(root, message):
    git(root, "add", "--all")
    git(root, "-c", "user.name=Fixmark Test", "-c",
        "user.email=test@fixmark.invalid", "commit", "-m", message)
    return git(root, "rev-parse", "HEAD")


def make_fix(root):
    root = init_repo(root)
    (root / "seed.py").write_text(
        "def run():\n    item = lease_acquire()\n    return item.value\n")
    (root / "worker.py").write_text(
        "def worker():\n    item = lease_acquire()\n    if helper(item):\n"
        "        return 0\n    lease_release(item)\n    return 1\n")
    (root / "helpers.py").write_text(
        "def helper(item):\n    # Only checks state; never releases the lease.\n"
        "    return item.closed\n")
    commit(root, "initial source")
    (root / "seed.py").write_text(
        "def run():\n    item = lease_acquire()\n    value = item.value\n"
        "    lease_release(item)\n    return value\n")
    fix = commit(root, "Balance successful lease_acquire with lease_release")
    return root, fix


def extracted_rule():
    return {
        "title": "Balance acquired leases",
        "rule": "Release a successful lease_acquire result when ownership ends.",
        "applies_when": ["A lease_acquire result remains owned by this function."],
        "anchors": ["lease_acquire("],
        "exceptions": ["Explicit ownership transfer or cleanup in another function."],
        "uncertainties": ["Helper ownership behavior requires source evidence."],
        "evidence": [{"source": "diff", "quote": "+    lease_release(item)"}],
    }


@contextmanager
def model_server(responder):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
            status, payload = responder(body)
            raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def completion(content, usage=True):
    response = {"choices": [{"message": {"content": json.dumps(content)}, "finish_reason": "stop"}]}
    if usage:
        response["usage"] = {"prompt_tokens": 10, "completion_tokens": 5}
    return 200, response
