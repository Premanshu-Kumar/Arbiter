"""
Turns data and workflow results into JSON. Shared by the backend and the public demo.
"""
import json
from typing import Any, List

import pandas as pd


def profile_of(df: pd.DataFrame) -> dict:
    """What the website shows about a file"""
    return {
        "rows": len(df),
        "columns": len(df.columns),
        "column_names": [str(c) for c in df.columns],
        "dtypes": {str(c): str(t) for c, t in df.dtypes.items()},
        "missing_values": {str(c): int(n) for c, n in df.isnull().sum().items()}
    }


def result_rows(result: Any) -> List[list]:
    """The result as rows for JSON; the first row holds the column names"""
    if isinstance(result, pd.DataFrame):
        # to_json turns NaN into null and dates into text
        table = json.loads(result.to_json(orient="split", date_format="iso"))
        return [[str(c) for c in table["columns"]]] + table["data"]
    lines = result if isinstance(result, list) else [result]
    return [["result"]] + [[str(line)] for line in lines]


MAX_ROWS_RETURNED = 1000


def answer_from_state(state: dict) -> dict:
    """The website's answer from a finished workflow"""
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
