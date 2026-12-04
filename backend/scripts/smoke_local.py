"""Local end-to-end smoke test without Docker.

Starts the real API and worker processes against an embedded PostgreSQL, with a local SMTP server and a local fake of
the Anthropic API, then drives the web API the way an admin would:

    cd backend && .venv/bin/python scripts/smoke_local.py

It checks the first-admin bootstrap, settings, agent token verification, one campaign run with automatic sending,
delivery of every email and the unsubscribe link. It does not cover Docker, Caddy or TLS: use the checklist in
docs/operations.md on the real VPS for those.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pgserver
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.smtp_server import FakeSmtp, free_port  # noqa: E402

PY = sys.executable


class FakeAnthropic(BaseHTTPRequestHandler):
    calls = 0

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).calls += 1
        if body.get("tools"):
            name = "there"
            for part in str(body["messages"][0]["content"]).split('"name": "')[1:2]:
                name = part.split('"')[0]
            content = [
                {
                    "type": "tool_use",
                    "id": "toolu_1",
                    "name": "write_email",
                    "input": {
                        "subject": f"FCL opportunity for {name}",
                        "body_html": f"<p>Olá {name}, there is space on Santos-Rotterdam.</p>",
                    },
                }
            ]
            stop = "tool_use"
        else:
            content, stop = [{"type": "text", "text": "pong"}], "end_turn"
        payload = json.dumps(
            {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": body["model"],
                "content": content,
                "stop_reason": stop,
                "stop_sequence": None,
                "usage": {"input_tokens": 5, "output_tokens": 5},
            }
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(payload.encode())

    def log_message(self, *args):
        pass


def wait_for(fn, timeout=60, what="condition"):
    end = time.time() + timeout
    while time.time() < end:
        value = fn()
        if value:
            return value
        time.sleep(0.5)
    raise SystemExit(f"timed out waiting for {what}")


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="tailormail-smoke-"))
    pg = pgserver.get_server(tmp / "pg", cleanup_mode="delete")
    api_port, fake_port = free_port(), free_port()
    fake = ThreadingHTTPServer(("127.0.0.1", fake_port), FakeAnthropic)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    env = {
        **os.environ,
        "DATABASE_URL": pg.get_uri().replace("postgresql://", "postgresql+psycopg://", 1),
        "SECRET_KEY": "smoke-secret-key-smoke-secret-key-0123456789",
        "ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "UNSUBSCRIBE_SECRET": "smoke-unsubscribe",
        "PUBLIC_BASE_URL": f"http://127.0.0.1:{api_port}",
        "FIRST_ADMIN_EMAIL": "admin@example.com",
        "FIRST_ADMIN_PASSWORD": "initial-password-1",
        "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{fake_port}",
        "WORKER_POLL_SECONDS": "1",
        "WORKER_HEALTH_FILE": str(tmp / "worker-health"),
    }
    procs: list[subprocess.Popen] = []
    try:
        subprocess.run(
            [PY, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True, capture_output=True
        )
        print("migrations applied")
        with FakeSmtp() as smtp:
            procs.append(
                subprocess.Popen(
                    [PY, "-m", "uvicorn", "app.main:app", "--port", str(api_port), "--log-level", "warning"],
                    cwd=ROOT,
                    env=env,
                )
            )
            base = f"http://127.0.0.1:{api_port}"
            wait_for(lambda: _up(base), 30, "the API")
            print("API is up")
            http = httpx.Client(base_url=base, timeout=30)
            login = http.post(
                "/api/v1/auth/login", json={"email": "admin@example.com", "password": "initial-password-1"}
            ).json()
            assert login["user"]["must_change_password"] is True, "first admin must change the password"
            h = {"Authorization": f"Bearer {login['access_token']}"}
            assert http.get("/api/v1/users", headers=h).status_code == 403
            changed = http.post(
                "/api/v1/auth/change-password",
                headers=h,
                json={"current_password": "initial-password-1", "new_password": "a-better-password-1"},
            ).json()
            h = {"Authorization": f"Bearer {changed['access_token']}"}
            print("bootstrap admin signed in and changed the password")

            def ok(response):
                assert response.status_code < 300, (
                    f"{response.request.method} {response.request.url} -> {response.status_code} {response.text}"
                )
                return response.json() if response.content else None

            ok(
                http.put(
                    "/api/v1/settings",
                    headers=h,
                    json={
                        "smtp_host": "127.0.0.1",
                        "smtp_port": smtp.port,
                        "smtp_security": "none",
                        "from_name": "Acme Logistics",
                        "from_address": "news@acme.example",
                        "send_rate_per_minute": 6000,
                        "agent_rate_per_minute": 6000,
                        "max_agent_calls_per_run": 100,
                    },
                )
            )
            creds = ok(
                http.put(
                    "/api/v1/settings/agent-credentials",
                    headers=h,
                    json={"provider": "anthropic", "token": "sk-ant-smoke-test-1234"},
                )
            )
            assert creds["masked"] == "…1234" and "sk-ant" not in json.dumps(creds)
            print("settings saved; agent token verified against the fake provider and stored masked")

            for name, lane in [
                ("Ana", "Santos-Rotterdam"),
                ("Bruno", "Shanghai-Santos"),
                ("Carla", "Itajaí-Hamburg"),
            ]:
                ok(
                    http.post(
                        "/api/v1/recipients",
                        headers=h,
                        json={
                            "email": f"{name.lower()}@example.com",
                            "name": name,
                            "type": "client",
                            "fields": {"trade_lane": lane},
                        },
                    )
                )
            segment = ok(
                http.post(
                    "/api/v1/segments", headers=h, json={"name": "all clients", "filter": {"type": "client"}}
                )
            )
            template = ok(
                http.post(
                    "/api/v1/templates",
                    headers=h,
                    json={
                        "name": "base",
                        "html_frame": '<h1>{{ content.headline }}</h1><p>Lane: {{ recipient.trade_lane }}</p>{{ agent.body }}<p><a href="{{ unsubscribe_url }}">Unsubscribe</a></p>',
                    },
                )
            )
            now = datetime.now(UTC)
            campaign = ok(
                http.post(
                    "/api/v1/campaigns",
                    headers=h,
                    json={
                        "name": "Weekly freight",
                        "template_id": template["id"],
                        "segment_id": segment["id"],
                        "weekday": now.weekday(),
                        "send_time": "00:00",
                        "timezone": "UTC",
                        "approval_mode": "auto_send",
                        "services_profile": "FCL and LCL ocean freight",
                        "cta_text": "Request a quote",
                        "cta_url": "https://example.com/quote",
                    },
                )
            )
            iso = now.isocalendar()
            ok(
                http.put(
                    f"/api/v1/campaigns/{campaign['id']}/content/{iso.year}/{iso.week}",
                    headers=h,
                    json={"values": {"headline": "Port of Santos update"}},
                )
            )
            # The campaign was created just now, so its earlier occurrence would not run; move the start back.
            import psycopg

            with psycopg.connect(pg.get_uri()) as conn:
                conn.execute("UPDATE campaigns SET schedule_from = now() - interval '2 days'")
            print("campaign created; starting the worker")

            procs.append(subprocess.Popen([PY, "-m", "app.worker.main"], cwd=ROOT, env=env))
            run = wait_for(
                lambda: next(
                    (
                        r
                        for r in http.get("/api/v1/runs", headers=h).json()
                        if r["status"] in ("completed", "failed")
                    ),
                    None,
                ),
                90,
                "the run to finish",
            )
            assert run["status"] == "completed", f"run ended as {run['status']}: {run['error']}"
            assert run["totals"]["sent"] == 3, run["totals"]
            assert len(smtp.messages) == 3
            _, rcpts, msg = smtp.messages[0]
            html = msg.get_payload()[1].get_payload(decode=True).decode()
            assert "Port of Santos update" in html and "Olá" in html and "/u/" in msg["List-Unsubscribe"]
            print(f"run completed: 3 emails delivered through SMTP, {FakeAnthropic.calls} agent calls")

            link = msg["List-Unsubscribe"].strip("<>")
            assert http.get(link).status_code == 200
            assert http.post(link).status_code == 200
            people = ok(http.get("/api/v1/recipients?status=unsubscribed", headers=h))
            assert people["total"] == 1
            print("unsubscribe link works:", people["items"][0]["email"])

            # a second pass of the worker must not send anything again
            time.sleep(4)
            assert len(smtp.messages) == 3, "the worker sent again"
            print("no duplicate sends after further worker cycles")
        print("SMOKE TEST PASSED")
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        fake.shutdown()
        pg.cleanup()


def _up(base: str) -> bool:
    try:
        return httpx.get(f"{base}/healthz", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


if __name__ == "__main__":
    main()
