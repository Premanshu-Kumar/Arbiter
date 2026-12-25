"""
Public demo of the website. Anyone can open it, so unlike backend/api.py it
- keeps nothing: the browser sends the file along with every question
- calls no AI model and no other service
- limits file size, rows, question length and requests per minute
"""
import builtins
import io
import os
import sys
import threading
import time
import zipfile
from collections import defaultdict, deque

os.environ["PUBLIC_DEMO"] = "1"   # config.py reads this, so it comes before the imports

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from agents.profiler import DataProfiler
from backend.answers import answer_from_state, profile_of
from graph import AnalystWorkflow

MAX_BYTES = 4 * 1024 * 1024   # Vercel refuses requests over 4.5 MB
MAX_UNPACKED_BYTES = 60 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 100
MAX_QUESTION = 300
REQUESTS_PER_MINUTE = 30

# Progress messages can name a visitor's columns, and hosting services keep what is printed
builtins.print = lambda *args, **kwargs: None

app = FastAPI(title="Arbiter demo", docs_url=None, redoc_url=None, openapi_url=None)

_recent = defaultdict(deque)
_recent_lock = threading.Lock()


def limit_requests(request: Request) -> None:
    """Counted per server copy, so this slows abuse down rather than stopping it"""
    # Vercel sets x-real-ip itself; a visitor cannot choose it
    visitor = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    now = time.monotonic()
    with _recent_lock:
        if len(_recent) > 5000:
            _recent.clear()
        times = _recent[visitor]
        while times and now - times[0] > 60:
            times.popleft()
        if len(times) >= REQUESTS_PER_MINUTE:
            raise HTTPException(429, "That was a lot of requests. Wait a minute, then try again.")
        times.append(now)


def read_table(file: UploadFile) -> pd.DataFrame:
    """Read the file from memory, within the limits"""
    extension = os.path.splitext(file.filename or "")[1].lower()
    if extension not in (".csv", ".xlsx", ".xls"):
        raise HTTPException(400, "Only CSV and Excel files are supported.")
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "This demo takes files up to 4 MB.")
    
    try:
        if extension == ".csv":
            try:
                df = pd.read_csv(io.BytesIO(content), nrows=MAX_ROWS + 1)
            except UnicodeDecodeError:
                df = pd.read_csv(io.BytesIO(content), nrows=MAX_ROWS + 1, encoding="cp1252")
        else:
            # A tiny workbook can unpack to gigabytes
            if extension == ".xlsx":
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
                        raise HTTPException(413, "This workbook is too large for the demo.")
            engine = "openpyxl" if extension == ".xlsx" else "xlrd"
            df = pd.read_excel(io.BytesIO(content), nrows=MAX_ROWS + 1, engine=engine)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "This file could not be read. Check that it opens in Excel, then try again.")
    
    if len(df) > MAX_ROWS or len(df.columns) > MAX_COLUMNS:
        raise HTTPException(413, f"This demo takes up to {MAX_ROWS:,} rows and {MAX_COLUMNS} columns.")
    if df.empty:
        raise HTTPException(400, "This file has no data rows.")
    return df


@app.get("/api/status")
def status():
    """Also wakes the server up when the page opens"""
    return {"demo": True}


@app.get("/api/sample")
def sample():
    return FileResponse(os.path.join(ROOT, "data", "sample.csv"), media_type="text/csv")


@app.post("/api/open", dependencies=[Depends(limit_requests)])
def open_file(file: UploadFile = File(...)):
    """Describe a file"""
    return {"success": True, "profile": profile_of(read_table(file))}


@app.post("/api/ask", dependencies=[Depends(limit_requests)])
def ask(file: UploadFile = File(...), question: str = Form(...)):
    """Answer one question about the file that comes with it"""
    question = question.strip()
    if not question:
        raise HTTPException(400, "Type a question first.")
    if len(question) > MAX_QUESTION:
        raise HTTPException(400, f"Questions can have up to {MAX_QUESTION} characters.")
    df = read_table(file)
    
    profile = DataProfiler().profile_data(df)
    workflow = AnalystWorkflow()
    try:
        state = workflow.run(question, df, profile["schema"], profile)
    except Exception:
        state = {"error": "failed"}
    finally:
        workflow.close()
    
    # Without an AI model, an unclear question ends up as "show everything"
    if state.get("error") or " ".join(state.get("code", "").split()).lower() == "select * from data":
        return {
            "success": False,
            "error": "The demo's built-in rules could not answer this. Try an average, total, count, "
                     "top 5 or filter, and use the column names from your file.",
        }
    return answer_from_state(state)


# On Vercel the site itself is served separately. This is for trying the demo on this computer.
_site = os.path.join(ROOT, "public")
if os.path.isdir(_site):
    app.mount("/", StaticFiles(directory=_site, html=True), name="site")
