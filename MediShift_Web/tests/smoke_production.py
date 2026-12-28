"""Verify real production settings on a disposable, EMPTY PostgreSQL database.
Never run against a real or shared production database.
"""
import os
import secrets
import sys
from pathlib import Path

def main():
    uri = os.environ.get("TEST_PRODUCTION_POSTGRES_URL")
    if not uri or not uri.startswith(("postgresql://", "postgres://")):
        raise SystemExit("Set TEST_PRODUCTION_POSTGRES_URL to a disposable empty PostgreSQL database.")
    # Explicit guard: never bootstrap, alter, or seed a populated database.
    import psycopg
    with psycopg.connect(uri) as c:
        assert c.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='public'").fetchone()[0] == 0, "Use an empty test database."
    password = secrets.token_urlsafe(24)
    os.environ.update(DATABASE_URL=uri, MEDISHIFT_ENV="production",
                      MEDISHIFT_DEMO="0", COOKIE_SECURE="1",
                      PUBLIC_ORIGIN="https://medishift.example",
                      ADMIN_EMAIL="admin@medishift.example", ADMIN_PASSWORD=password)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app,base_url="https://medishift.example") as client:
        assert client.get("/health").json()["database"] == "postgresql"
        assert client.get("/api/config").json()["demo"] is False
        assert client.get("/openapi.json").status_code == 404
        credentials={"email":"admin@medishift.example","password":password}
        assert client.post("/api/login",json=credentials).status_code == 403
        response=client.post("/api/login",json=credentials,headers={"Origin":"https://medishift.example"})
        assert response.status_code == 200, response.text
        assert "Secure" in response.headers["set-cookie"] and "HttpOnly" in response.headers["set-cookie"]
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert client.get("/api/me").status_code == 200
        assert client.get("/api/history").json() == []
        assert client.post("/api/logout",json={},headers={"Origin":"https://medishift.example"}).status_code == 200
        assert client.get("/api/me").status_code == 401
    print("Production PostgreSQL boot, secure cookies, strict origin, HSTS, no demo and logout passed.")

if __name__=="__main__":
    main()
