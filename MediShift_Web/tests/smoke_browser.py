"""Real Chromium test against Uvicorn and a temporary SQLite demo.
Install playwright and run 'python -m playwright install chromium' first.
"""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import sync_playwright, expect

def main():
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        url=f"http://127.0.0.1:{port}"
        env={**os.environ,"DATABASE_URL":f"sqlite:///{Path(directory)/'browser.db'}",
             "MEDISHIFT_DEMO":"1","COOKIE_SECURE":"0","MEDISHIFT_ENV":"local",
             "PUBLIC_ORIGIN":url}
        with (Path(directory)/"server.log").open("w+") as log:
            server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port)],
                                    cwd=root,env=env,stdout=log,stderr=log)
            try:
                for _ in range(180):
                    try:
                        if httpx.get(url+"/health",timeout=2,trust_env=False).status_code==200: break
                    except httpx.HTTPError: pass
                    if server.poll() is not None: break
                    time.sleep(.15)
                else: raise RuntimeError("Server readiness timed out")
                if server.poll() is not None:
                    log.seek(0); raise RuntimeError(log.read())
                with sync_playwright() as p:
                    browser=p.chromium.launch()
                    page=browser.new_page(viewport={"width":1440,"height":1000})
                    errors=[]
                    page.on("pageerror",lambda exc: errors.append(str(exc)))
                    page.on("dialog",lambda dialog: dialog.accept())
                    page.goto(url)
                    page.locator("#demoFill").click()
                    page.get_by_role("button",name="Sign in").click()
                    expect(page.get_by_role("heading",name="Operations overview")).to_be_visible(timeout=30_000)
                    page.locator('[data-page="forecast"]').click()
                    page.locator("#train").click()
                    expect(page.get_by_role("heading",name="Model leaderboard")).to_be_visible(timeout=120_000)
                    page.locator('[data-page="roster"]').click()
                    page.locator("#rosterSolver").select_option("compare")
                    page.locator("#generateRoster").click()
                    expect(page.get_by_role("heading",name="Solver benchmark")).to_be_visible(timeout=60_000)
                    assert page.locator("[data-roster-draft]").count()==2
                    page.locator("[data-roster-draft]").first.click()
                    page.locator("#publishRoster").click()
                    expect(page.get_by_text("Roster published.",exact=True)).to_be_visible(timeout=30_000)
                    page.locator('[data-page="security"]').click()
                    page.locator('[name="current_password"]').fill("DemoShift!2026")
                    page.locator('[name="new_password"]').fill("Changed-Password-Test-2026")
                    page.locator('[name="confirm_password"]').fill("Changed-Password-Test-2026")
                    page.get_by_role("button",name="Change password").click()
                    expect(page.get_by_role("heading",name="Welcome back")).to_be_visible(timeout=30_000)
                    assert not errors,errors
                    print("Chromium login, ML forecast, dual-solver drafts, publication and password rotation passed.")
                    browser.close()
            finally:
                server.terminate()
                server.wait(timeout=20)

if __name__=="__main__":
    main()
