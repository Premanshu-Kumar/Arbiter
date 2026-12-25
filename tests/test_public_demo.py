"""Tests for the public demo. It runs in its own process: demo mode is set at import."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CHECKS = r'''
import io, os, sys, zipfile
sys.path.insert(0, ROOT)
import requests
def no_network(*args, **kwargs): raise AssertionError("the demo must not call other services")
requests.get = requests.post = no_network

from fastapi.testclient import TestClient
from demo import public_app
import config
assert config.JEV_API_KEY == ""
client = TestClient(public_app.app)

def post(path, content, name="people.csv", ip="1.1.1.1", **data):
    return client.post(path, files={"file": (name, content)}, data=data, headers={"x-real-ip": ip})

PEOPLE = "City,Age\nPune,20\nDelhi,30\nPune,41\n"
OTHER = "City,Age\nGoa,70\nGoa,80\n"

assert post("/api/open", PEOPLE).json()["profile"]["rows"] == 3
answer = post("/api/ask", PEOPLE, question="average age by city").json()
assert sorted(answer["rows"]) == [["Delhi", 30.0], ["Pune", 30.5]], answer
assert answer["chart"]["data"] and answer["cross_check"] is True

# Every visitor gets answers about their own file, also at the same time
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(6) as pool:
    jobs = [(data, want, pool.submit(post, "/api/ask", data, ip=f"2.2.2.{i}", question="max age"))
            for i in range(6) for data, want in [(PEOPLE, 41), (OTHER, 80)]]
    for _, want, job in jobs:
        assert job.result().json()["rows"] == [[want]]

# Limits
assert post("/api/ask", PEOPLE, question=" ").status_code == 400
assert post("/api/ask", PEOPLE, question="x" * 301).status_code == 400
assert post("/api/open", "x", name="notes.txt").status_code == 400
assert post("/api/open", b"not a workbook", name="broken.xlsx").status_code == 400
assert post("/api/open", b"a\n" + b"1\n" * 20001).status_code == 413
assert post("/api/open", b"a" * (4 * 1024 * 1024 + 1)).status_code == 413
bomb = io.BytesIO()
with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z: z.writestr("a", b"0" * 61 * 1024 * 1024)
assert post("/api/open", bomb.getvalue(), name="bomb.xlsx").status_code == 413

# A question the rules cannot answer says so
unclear = post("/api/ask", PEOPLE, question="hello there").json()
assert unclear["success"] is False and "built-in rules" in unclear["error"]

# Nothing from the local version is reachable
for path in ("/api/chat", "/api/upload", "/analyze", "/docs", "/openapi.json"):
    assert client.post(path).status_code in (404, 405) and client.get(path).status_code in (404, 405), path

codes = [post("/api/open", PEOPLE, ip="9.9.9.9").status_code for _ in range(31)]
assert codes[:30] == [200] * 30 and codes[30] == 429
sys.stdout.write("ALL GOOD")
'''


def _files():
    return {os.path.join(folder, name): os.path.getmtime(os.path.join(folder, name))
            for part in ("temp", "reports", "eval", "data") if os.path.isdir(os.path.join(ROOT, part))
            for folder, _, names in os.walk(os.path.join(ROOT, part))
            for name in names if not name.endswith(".pyc")}


def test_public_demo():
    before = _files()
    run = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", f"ROOT = {ROOT!r}\n{CHECKS}"], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=150,
        env={**os.environ, "JEV_API_KEY": "must-not-be-used"},
    )
    assert run.stdout.endswith("ALL GOOD"), run.stdout[-1500:] + run.stderr[-3000:]
    assert "City" not in run.stdout + run.stderr, "the demo logged a column name"
    assert _files() == before, "the demo wrote files"
