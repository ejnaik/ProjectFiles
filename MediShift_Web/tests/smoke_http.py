"""Exercise the actual Uvicorn server against a fresh, isolated SQLite database."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = {
            **os.environ,
            "DATABASE_URL": f"sqlite:///{Path(directory) / 'smoke.db'}",
            "MEDISHIFT_DEMO": "1",
            "COOKIE_SECURE": "0",
            "MEDISHIFT_ENV": "local",
        }
        log = Path(directory) / "server.log"
        with log.open("w") as fp:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host",
                 "127.0.0.1", "--port", str(port)],
                env=env, cwd=root, stdout=fp, stderr=fp,
            )
            try:
                with httpx.Client(base_url=f"http://127.0.0.1:{port}",
                                  timeout=30, trust_env=False) as client:
                    for _ in range(100):
                        try:
                            if client.get("/health").status_code == 200:
                                break
                        except httpx.ConnectError:
                            pass
                        time.sleep(0.15)
                    else:
                        raise RuntimeError(log.read_text())
                    def request(method, path, **kwargs):
                        response = client.request(method, path, **kwargs)
                        response.raise_for_status()
                        print(f"{method} {path} -> {response.status_code}")
                        return response
                    for path in ["/", "/static/style.css", "/static/app.js",
                                 "/openapi.json", "/health", "/api/config"]:
                        request("GET", path)
                    request("POST", "/api/login", json={
                        "email": "admin@medishift.demo", "password": "DemoShift!2026"})
                    forecast = request("POST", "/api/forecasts", json={}).json()
                    roster = request("POST", "/api/rosters", json={
                        "start": date.today().isoformat(), "solver": "compare"}).json()
                    assert roster["filled"] == roster["total_required"] == 56
                    assert len(forecast["points"]) == 7
                    assert len(roster["comparison"]["draft_ids"]) == 2
                    assert all(m["available"] and m["coverage_pct"] == 100 for m in roster["comparison"]["metrics"])
                    request("POST", f"/api/rosters/{roster['id']}/publish", json={})
                    request("GET", "/api/dashboard")
                    print("Forecast:", json.dumps({k: forecast[k] for k in [
                        "history_count", "weekly_total", "selected_model", "metrics", "validation_days", "holdout", "full_fit_failures"]}))
                    print("Roster:", json.dumps({k: roster[k] for k in [
                        "filled", "total_required", "coverage_pct", "day_off_violations",
                        "shift_preference_violations", "mip_gap", "solver", "comparison"]}))
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    main()
