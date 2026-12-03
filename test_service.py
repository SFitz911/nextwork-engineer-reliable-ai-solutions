from fastapi.testclient import TestClient

import evals
from api import app

c = TestClient(app)


def test_gate_passes():
    assert evals.main() == 0


def test_api_urgent_needs_human():
    r = c.post("/triage", json={"text": "Site is down for everyone in EU, checkout returns 500"}).json()
    assert r["priority"] == "P1" and r["needs_human"] and "human_review_required" in r["trace"]


def test_api_override():
    r = c.post("/triage", json={"text": "How do I export?", "override_priority": "P2", "override_team": "support"}).json()
    assert r["source"] == "human" and r["priority"] == "P2"


def test_controlled_failure_fails_the_gate_and_builds_an_issue(tmp_path, monkeypatch):
    import subprocess, sys
    r = subprocess.run([sys.executable, "evals.py"], capture_output=True, text=True, env={**__import__("os").environ, "EVAL_FORCE_FAIL": "1"})
    assert r.returncode == 1 and "GATE: FAIL" in r.stdout and "controlled failure" in r.stdout
    import open_issue
    title, body = open_issue.build_issue(r.stdout)
    assert title == "Reliability gate failed: 1 policy failure(s)" and "urgent_not_escalated" in body and "controlled failure" in body


def test_issue_handoff_opens_once_then_comments(tmp_path, monkeypatch):
    """Runs open_issue.py against a fake GitHub API: first failure opens an issue, the next one comments on it."""
    import json, subprocess, sys, threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    calls, issues = [], []

    class Fake(BaseHTTPRequestHandler):
        def _send(self, obj, code=200):
            b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            calls.append(("GET", self.path)); assert self.headers["Authorization"] == "Bearer test-token"; self._send(issues)
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); calls.append(("POST", self.path, data))
            if self.path.endswith("/issues"):
                issues.append({"number": 7, "title": data["title"], "html_url": "http://fake/7"}); self._send(issues[-1], 201)
            else: self._send({"id": 1}, 201)
        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
    out = tmp_path / "eval.txt"
    out.write_text(subprocess.run([sys.executable, "evals.py"], capture_output=True, text=True, env={**__import__("os").environ, "EVAL_FORCE_FAIL": "1"}).stdout)
    env = {**__import__("os").environ, "GITHUB_TOKEN": "test-token", "GITHUB_REPOSITORY": "me/repo", "GITHUB_API_URL": f"http://127.0.0.1:{srv.server_port}", "GITHUB_RUN_ID": "42"}
    r1 = subprocess.run([sys.executable, "open_issue.py", str(out)], capture_output=True, text=True, env=env)
    r2 = subprocess.run([sys.executable, "open_issue.py", str(out)], capture_output=True, text=True, env=env)
    srv.shutdown()
    assert "opened issue #7" in r1.stdout and "commented on existing issue #7" in r2.stdout
    posted = [c for c in calls if c[0] == "POST"]
    assert posted[0][1] == "/repos/me/repo/issues" and posted[0][2]["labels"] == ["reliability-gate"] and "actions/runs/42" in posted[0][2]["body"]
    assert posted[1][1] == "/repos/me/repo/issues/7/comments"
