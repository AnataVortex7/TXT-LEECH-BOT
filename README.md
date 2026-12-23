# hermes-exec

Minimal HTTP `/exec` runner for AI agents (Tailscale, OpenSSH, proxy, and backup removed).

## Environment Variables
- `SSH_TOKEN` (or `EXEC_TOKEN`): Secret token for `POST /exec`. If unset, a random token is generated and printed in logs.
- `PORT`: Listening port (default `10000`).
- `RAM_LIMIT_MB` / `CPU_LIMIT`: Optional container limits for `oomguard.py` and `cgshim.py`.
- `EXEC_MAX_SECONDS` (default `3600`), `EXEC_MAX_OUT_KB` (default `1024`).

## Usage (AI Agent)
```bash
curl -s -X POST https://YOUR-URL/exec \
  -H "X-Ssh-Token: YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"ls -la /root && free -m","timeout":60,"cwd":"/root"}'
```

Response:
```json
{"rc": 0, "output": "...", "timed_out": false, "truncated": false, "seconds": 0.1}
```

## Health Check
- `GET /health` -> `200 ok`
- `GET /` -> `200 {"status": "ok", "service": "hermes-exec"}`
