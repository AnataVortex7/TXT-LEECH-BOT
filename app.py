#!/usr/bin/env python3
"""Minimal HTTP /exec runner for AI agents + /health endpoint."""
import base64
import hmac
import json
import os
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", 10000))


def envf(name, default):
    try:
        return float(os.environ.get(name) or default)
    except Exception:
        return float(default)


EXEC_MAX_S = envf("EXEC_MAX_SECONDS", 3600)
EXEC_MAX_OUT = int(envf("EXEC_MAX_OUT_KB", 1024)) * 1024


def load_token():
    t = (os.environ.get("SSH_TOKEN") or os.environ.get("EXEC_TOKEN") or "").strip()
    if t:
        return t
    path = os.environ.get("SSH_TOKEN_FILE", "/var/lib/hermes/ssh-token")
    try:
        t = open(path).read().strip()
        if t:
            return t
    except Exception:
        pass
    t = base64.urlsafe_b64encode(os.urandom(24)).decode().rstrip("=")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(t)
        os.chmod(path, 0o600)
    except Exception:
        pass
    print(f"SSH_TOKEN was not set -> generated one: {t}   (set SSH_TOKEN env var to choose your own)", flush=True)
    return t


AUTH_TOKEN = load_token()
FAIL_TIMES = []


def run_command(cmd, timeout, cwd):
    """Run bash -lc <cmd> in its own session with capped stdout+stderr output."""
    t0 = time.time()
    p = subprocess.Popen(
        ["bash", "-lc", cmd],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env=dict(os.environ, HOME="/root", TERM="dumb"),
    )
    buf = bytearray()
    flags = {"trunc": False}

    def reader():
        fd = p.stdout.fileno()
        while True:
            try:
                d = os.read(fd, 65536)
            except OSError:
                break
            if not d:
                break
            room = EXEC_MAX_OUT - len(buf)
            if room > 0:
                buf.extend(d[:room])
            if len(d) > room:
                flags["trunc"] = True

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    timed = False
    try:
        rc = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except Exception:
            p.kill()
        rc = p.wait()
    th.join(2)
    if rc < 0:
        rc = 128 - rc
    return {
        "rc": rc,
        "output": bytes(buf).decode("utf-8", "replace"),
        "timed_out": timed,
        "truncated": flags["trunc"],
        "seconds": round(time.time() - t0, 2),
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, ctype="text/plain; charset=utf-8"):
        b = body if isinstance(body, bytes) else str(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def token_ok(self):
        if not AUTH_TOKEN:
            return False
        cand = [self.headers.get("X-Ssh-Token", ""), self.headers.get("X-Exec-Token", "")]
        a = self.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            cand.append(a[7:].strip())
        elif a.lower().startswith("basic "):
            try:
                cand.append(base64.b64decode(a[6:]).decode("utf-8", "replace").split(":", 1)[-1])
            except Exception:
                pass
        if any(c and hmac.compare_digest(c.encode(), AUTH_TOKEN.encode()) for c in cand):
            return True
        now = time.time()
        FAIL_TIMES[:] = [t for t in FAIL_TIMES if now - t < 60] + [now]
        time.sleep(1 + min(len(FAIL_TIMES) / 5, 8))
        return False

    def handle_exec(self):
        if self.command != "POST":
            return self.reply(
                405,
                'POST /exec with header X-Ssh-Token and JSON {"cmd": "...", "timeout": 120, "cwd": "/root"}',
            )
        if not self.token_ok():
            return self.reply(401, "bad or missing token (header X-Ssh-Token)")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1 << 20:
            return self.reply(413, "command too large")
        body = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        cmd, timeout, cwd = body, 120.0, "/root"
        if body.lstrip().startswith("{"):
            try:
                j = json.loads(body)
                cmd = str(j.get("cmd") or "")
                cwd = str(j.get("cwd") or "/root")
                timeout = float(j.get("timeout") or 120)
            except Exception:
                return self.reply(400, "invalid JSON")
        if not cmd.strip():
            return self.reply(400, "empty cmd")
        timeout = max(1.0, min(timeout, EXEC_MAX_S))
        if not os.path.isdir(cwd):
            cwd = "/"
        self.reply(200, json.dumps(run_command(cmd, timeout, cwd)), "application/json")

    def handle_any(self):
        p = self.path.split("?")[0]
        if p == "/exec":
            return self.handle_exec()
        if p == "/health" and self.command in ("GET", "HEAD"):
            return self.reply(200, "ok")
        if p == "/" and self.command in ("GET", "HEAD"):
            return self.reply(200, json.dumps({"status": "ok", "service": "hermes-exec"}), "application/json")
        return self.reply(404, "not found")

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = handle_any

    def log_message(self, *a):
        pass


def main():
    s = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    s.daemon_threads = True
    print(f"hermes-exec listening on 0.0.0.0:{PORT}", flush=True)
    s.serve_forever()


if __name__ == "__main__":
    main()
