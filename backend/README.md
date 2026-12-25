# Backend API

FastAPI backend for the Multi-Agent Data Analyst system.

## Purpose

This API provides endpoints for:
- Excel Add-in integration
- File upload and data profiling
- Chat-based data analysis
- Persistent data storage

## Running the Backend

```bash
cd backend
python api.py
```

The server will run on http://localhost:8000 and only accepts connections from this
computer. It has no authentication; set `API_HOST=0.0.0.0` only on a trusted network.

## API Endpoints

### GET /
**Status check**
```json
{
  "message": "Multi-Agent Data Analyst API",
  "status": "running",
  "version": "1.0.0"
}
```

### POST /api/upload
**Upload a data file**

**Request:** multipart/form-data with file field

**Response:**
```json
{
  "success": true,
  "filename": "data.csv",
  "profile": {
    "rows": 1000,
    "columns": 5,
    "column_names": ["col1", "col2", ...],
    "dtypes": {...},
    "missing_values": {...}
  }
}
```

### POST /analyze
**Run the multi-agent workflow on worksheet data** (used by the Excel add-in)

**Request:** the first row of `data` holds the column names
```json
{
  "question": "average age by gender",
  "data": [["Gender", "Age"], ["M", 20], ["F", 30]]
}
```

**Response:** `results` is a table with a header row
```json
{
  "success": true,
  "results": [["Gender", "mean_Age"], ["F", 30.0], ["M", 20.0]],
  "chart_data": ["bar_chart"],
  "insights": ["..."]
}
```

### POST /api/chat
**Ask questions about uploaded data**

**Request:**
```json
{
  "question": "How many rows?",
  "context": {}
}
```

**Response:**
```json
{
  "success": true,
  "question": "How many rows?",
  "response": "Your dataset has 1000 rows..."
}
```

### GET /api/status
**Check if data is uploaded**

**Response:**
```json
{
  "has_data": true,
  "profile": {...}
}
```

## Supported Questions

- Row/column counts
- Column names
- Data types
- Missing values
- Summary statistics
- First few rows
- Average/mean values
- Maximum/minimum values

## Data Storage

Uploaded data is stored in:
- File: `temp/{filename}`
- Metadata: `temp/uploaded_data.json`

Data persists across server restarts.

## CORS

Only pages served from this computer (`localhost` or `127.0.0.1`, any port) may call the API
from a browser. Other websites are blocked, because the API has no login.

## Excel Add-in Integration

The backend serves the add-in's pane at `/addin/taskpane.html`, and the pane calls
`POST /analyze`. To set it up, see [SETUP_GUIDE.md](../excel_addin_project/SETUP_GUIDE.md).

## Example Usage

```python
import requests

# Upload file
with open('data.csv', 'rb') as f:
    response = requests.post('http://localhost:8000/api/upload', files={'file': f})

# Ask question
response = requests.post('http://localhost:8000/api/chat', json={
    'question': 'How many rows?'
})
print(response.json()['response'])
```
