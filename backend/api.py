"""
FastAPI backend for the Excel add-in and other clients
"""
import json
import os
import sys
from typing import Any, List, Optional

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Add parent directory to path to import from main project
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import config
from agents.ollama_client import OllamaClient
from agents.profiler import DataProfiler
from question_parser import build_sql, has_phrase, parse_question, split_columns
from sandbox.executor import SafeExecutor

app = FastAPI(title="Multi-Agent Data Analyst API")

# CORS middleware - only pages from this computer. With a wildcard, any website
# open in the browser could read the uploaded data.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Persistent storage
TEMP_DIR = os.path.join(PROJECT_ROOT, "temp")
STORAGE_FILE = os.path.join(TEMP_DIR, "uploaded_data.json")

def load_data():
    """Load uploaded data from storage"""
    if os.path.exists(STORAGE_FILE):
        with open(STORAGE_FILE, 'r') as f:
            data = json.load(f)
        data["df"] = None
        if data.get("file_path") and os.path.exists(data["file_path"]):
            try:
                data["df"] = DataProfiler().load_data(data["file_path"])
            except Exception as e:
                print(f"Could not reload {data['file_path']}: {e}")
        return data
    return {"file_path": None, "df": None, "profile": None}

def save_data(data):
    """Save uploaded data to storage"""
    # Don't save the actual DataFrame, just the file path and profile
    os.makedirs(TEMP_DIR, exist_ok=True)
    with open(STORAGE_FILE, 'w') as f:
        json.dump({"file_path": data.get("file_path"), "profile": data.get("profile")}, f)

class ChatRequest(BaseModel):
    question: str
    context: Optional[dict] = None

class AnalyzeRequest(BaseModel):
    question: str
    data: List[List[Any]]   # first row holds the column names

@app.get("/")
def root():
    return {"message": "Multi-Agent Data Analyst API", "status": "running", "version": "1.0.0"}

@app.post("/api/upload")
def upload_file(file: UploadFile = File(...)):
    """Upload and profile a data file - for Excel Add-in and other clients"""
    # Keep only the name: a client could send "../../something.csv"
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    if os.path.splitext(filename)[1].lower() not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only CSV and Excel files are supported")
    
    content = file.file.read(config.MAX_FILE_SIZE + 1)
    if len(content) > config.MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File is too large")
    
    os.makedirs(TEMP_DIR, exist_ok=True)
    file_path = os.path.join(TEMP_DIR, filename)
    with open(file_path, "wb") as buffer:
        buffer.write(content)
    
    return open_file(file_path)

@app.post("/api/sample")
def open_sample():
    """Open the sample dataset that comes with the project"""
    return open_file(os.path.join(PROJECT_ROOT, "data", "sample.csv"))

def open_file(file_path: str) -> dict:
    """Profile a data file and make it the one that questions are about"""
    try:
        df = DataProfiler().load_data(file_path)
    except Exception as e:
        print(f"Could not read {file_path}: {e}")
        return {"success": False, "error": "This file could not be read. Check that it opens in Excel, then try again."}
    
    profile = {
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": [str(c) for c in df.columns],
        "dtypes": {str(c): str(t) for c, t in df.dtypes.items()},
        "missing_values": {str(c): int(n) for c, n in df.isnull().sum().items()}
    }
    save_data({"file_path": file_path, "profile": profile})
    
    return {"success": True, "filename": os.path.basename(file_path), "profile": profile}

HELP = """You can ask me about:
- Row/column counts
- Column names
- Data types
- Missing values
- Summary statistics
- First few rows
- Average, sum, count, maximum or minimum of a column
- Grouped analysis (e.g., 'average [column] by [column]')
- Rankings and filters (e.g., 'top 5 [column] by [column]', '[column] greater than 100')"""

def answer_question(question: str, df: pd.DataFrame, profile: dict) -> str:
    """Answer a question about the dataset with rules only"""
    columns = profile["column_names"]
    size = f"{profile['rows']} rows and {profile['columns']} columns"
    df = df.rename(columns=str)
    
    # Questions about the dataset itself
    if has_phrase(question, "row", "rows") and (
        has_phrase(question, "column", "columns", "how many", "number of", "count")
    ):
        return f"Your dataset has {size}.\n\nColumns: {', '.join(columns)}"
    if has_phrase(question, "column", "columns") and has_phrase(
        question, "name", "names", "which", "what", "list", "how many"
    ):
        return f"The {len(columns)} columns in your dataset are: {', '.join(columns)}"
    if has_phrase(question, "data type", "data types", "dtype", "dtypes", "column types"):
        return "Column data types:\n" + "\n".join(f"{c}: {t}" for c, t in profile["dtypes"].items())
    if has_phrase(question, "missing", "null", "nulls"):
        missing = [f"{c}: {n}" for c, n in profile["missing_values"].items() if n > 0]
        if not missing:
            return "There are no missing values in your dataset."
        return "Missing values:\n" + "\n".join(missing)
    if has_phrase(question, "describe", "summary", "summarize"):
        return f"Dataset summary:\n{df.describe().to_string()}"
    if has_phrase(question, "head", "first few rows", "first rows", "preview"):
        return f"First 5 rows:\n{df.head().to_string()}"
    
    # Questions about the values
    numeric, categorical = split_columns(df)
    intent = parse_question(question, numeric, categorical)
    understood = (
        intent.aggregation or intent.filters or intent.correlation_columns
        or intent.sort_descending is not None
    )
    if not understood:
        return f"I understand you want to: {question}\n\nYour dataset has {size}: {', '.join(columns)}.\n\n{HELP}"
    if intent.aggregation not in (None, "count") and not numeric:
        return f"Cannot calculate the {intent.aggregation}: the dataset has no numeric columns."
    
    executor = SafeExecutor()
    try:
        executor.setup_duckdb(df)
        execution = executor.execute_sql(build_sql(intent, numeric))
    finally:
        executor.close()
    if not execution["success"]:
        return f"Could not answer the question: {execution['error']}"
    
    result = execution["result"]
    if result.empty:
        return "No rows match your question."
    
    if intent.aggregation and not intent.group_column:
        return "\n".join(f"{c}: {_number(v)}" for c, v in result.iloc[0].items())
    if intent.aggregation:
        # A table with one line per group
        lines = [
            f"{row.iloc[0]}: " + ", ".join(_number(v) for v in row.iloc[1:])
            for _, row in result.iterrows()
        ]
        measures = ", ".join(result.columns[1:])
        response = f"{measures} by {intent.group_column}:\n" + "\n".join(lines)
        top = result.iloc[:, 1].idxmax() if result.iloc[:, 1].notna().any() else None
        if top is not None and len(result) > 1:
            response += f"\n\nHighest: {result.iloc[top, 0]} with {_number(result.iloc[top, 1])}"
        return response
    
    shown = result.head(50)
    response = shown.to_string(index=False)
    if len(result) > len(shown):
        response += f"\n\n... {len(result)} rows in total"
    return response

def _number(value: Any) -> str:
    """Format a value without decimals where there are none"""
    if pd.isna(value):
        return "n/a"
    if isinstance(value, str) or float(value).is_integer():
        return str(value) if isinstance(value, str) else str(int(value))
    return f"{value:.2f}"

@app.post("/api/chat")
def chat(request: ChatRequest):
    """Chat interface for data analysis - for Excel Add-in and other clients"""
    data = load_data()
    if data["df"] is None:
        response = "Please upload a CSV or Excel file first using the upload section. Once uploaded, you can ask questions about your data!"
    else:
        response = answer_question(request.question, data["df"], data["profile"])
    return {"success": True, "question": request.question, "response": response}

def run_workflow(question: str, df: pd.DataFrame) -> dict:
    """Answer a question with the full multi-agent workflow"""
    from graph import AnalystWorkflow   # slow to import, only needed here
    profile = DataProfiler().profile_data(df)
    workflow = AnalystWorkflow()
    try:
        return workflow.run(question, df, profile["schema"], profile)
    finally:
        workflow.close()

def result_rows(result: Any) -> List[list]:
    """The result as rows for JSON; the first row holds the column names"""
    if isinstance(result, pd.DataFrame):
        # to_json turns NaN into null and dates into text
        table = json.loads(result.to_json(orient="split", date_format="iso"))
        return [[str(c) for c in table["columns"]]] + table["data"]
    lines = result if isinstance(result, list) else [result]
    return [["result"]] + [[str(line)] for line in lines]

MAX_ROWS_RETURNED = 1000

@app.post("/api/ask")
def ask(request: ChatRequest):
    """Run the multi-agent workflow on the uploaded file - used by the website"""
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Type a question first")
    df = load_data()["df"]
    if df is None:
        raise HTTPException(status_code=409, detail="Upload a file first")
    
    state = run_workflow(question, df)
    if state.get("error"):
        return {"success": False, "error": state["error"]}
    
    header, *rows = result_rows(state.get("result"))
    chart = state.get("chart_json") if state.get("charts") else None
    return {
        "success": True,
        "columns": header,
        "rows": rows[:MAX_ROWS_RETURNED],
        "row_count": len(rows),
        "summary": state.get("summary", ""),
        "insights": state.get("insights", []),
        "chart": json.loads(chart) if chart else None,
        "code": state.get("code", ""),
        "code_type": state.get("code_type", ""),
        # True or False: a second method agreed or not. None: there was no second check
        "cross_check": state.get("cross_check_match") if state.get("cross_check_performed") else None,
        "seconds": round(state.get("latency_ms", 0) / 1000, 1),
    }

@app.post("/analyze")
def analyze(request: AnalyzeRequest):
    """Run the multi-agent workflow on a worksheet - used by the Excel add-in"""
    rows = [row for row in request.data if any(cell not in (None, "") for cell in row)]
    if len(rows) < 2:
        return {"success": False, "error": "The sheet needs a header row and at least one data row"}
    
    header = [str(h).strip() or f"Column{i}" for i, h in enumerate(rows[0], 1)]
    if len(set(header)) != len(header):
        return {"success": False, "error": "Column names must be unique"}
    try:
        df = pd.DataFrame(rows[1:], columns=header).replace("", None).infer_objects()
    except ValueError as e:
        return {"success": False, "error": f"Could not read the sheet: {e}"}
    
    state = run_workflow(request.question, df)
    if state.get("error"):
        return {"success": False, "error": state["error"]}
    
    return {
        "success": True,
        "results": result_rows(state.get("result")),
        "chart_data": state.get("charts") or None,
        "insights": state.get("insights", []),
    }

ADDIN_DIR = os.path.join(PROJECT_ROOT, "excel_addin_project")

@app.get("/addin/taskpane.html")
def addin_page():
    """The Excel add-in's task pane"""
    # no-cache: Excel would otherwise keep showing an old build
    return FileResponse(os.path.join(ADDIN_DIR, "taskpane.html"), headers={"Cache-Control": "no-cache"})

@app.get("/addin/dist/bundle.js")
def addin_script():
    path = os.path.join(ADDIN_DIR, "dist", "bundle.js")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Add-in not built. Run: npm run build")
    return FileResponse(path, headers={"Cache-Control": "no-cache"})

@app.get("/api/status")
def status():
    """Check if data is uploaded"""
    data = load_data()
    return {
        "has_data": data["df"] is not None,
        "filename": os.path.basename(data["file_path"]) if data["df"] is not None else None,
        "model": config.CODER_MODEL if config.CODER_MODEL in OllamaClient().list_models() else None,
        "profile": data["profile"] if data["df"] is not None else None
    }

# The website, built with "npm run build" in frontend/
WEBSITE_DIR = os.path.join(PROJECT_ROOT, "frontend", "dist")
if os.path.isdir(WEBSITE_DIR):
    app.mount("/app", StaticFiles(directory=WEBSITE_DIR, html=True), name="website")

if __name__ == "__main__":
    import uvicorn
    # Local only by default: the API has no authentication
    uvicorn.run(app, host=os.getenv("API_HOST", "127.0.0.1"), port=int(os.getenv("API_PORT", "8000")))
