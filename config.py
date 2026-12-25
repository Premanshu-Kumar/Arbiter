"""
Configuration settings for Multi-Agent Data Analyst
"""
import os
import sys
from dotenv import load_dotenv

load_dotenv()

# Progress messages contain emoji, which crash on Windows when output is piped
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

# Set by demo/public_app.py: no AI or other outside calls, and nothing written to disk
PUBLIC_DEMO = os.getenv("PUBLIC_DEMO") == "1"

# Jev Configuration
JEV_API_KEY = "" if PUBLIC_DEMO else os.getenv("JEV_API_KEY", "")
JEV_MODEL = os.getenv("JEV_MODEL", "jev-1")
# Questions and column names are sent here when JEV_API_KEY is set
JEV_BASE_URL = os.getenv("JEV_BASE_URL", "https://api.jev.ai/v1")

# Ollama Configuration
# On Windows every "localhost" lookup can take 2 seconds
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").replace(
    "://localhost", "://127.0.0.1")

# Model Configuration
CODER_MODEL = os.getenv("CODER_MODEL", "phi3:mini")
REASONING_MODEL = os.getenv("REASONING_MODEL", "phi3:mini")

# Execution Configuration
MAX_RETRIES = 3
EXECUTION_TIMEOUT = 10 if PUBLIC_DEMO else 30  # seconds

# File Configuration
ALLOWED_EXTENSIONS = {'.csv', '.xlsx', '.xls'}
MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB

# Paths
DATA_DIR = "data"
REPORTS_DIR = "reports"
PROMPTS_DIR = "prompts"
TEMPLATES_DIR = "templates"

# Ensure directories exist
if not PUBLIC_DEMO:
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)
