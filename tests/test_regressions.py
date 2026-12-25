"""Regression tests. They need neither Ollama, Jev nor Docker."""
import os
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agents.cross_validator import CrossValidator
from agents.dataset_versioning import DatasetVersionManager
from agents.excel_multi_sheet import ExcelMultiSheetHandler
from agents.ml_analytics_agent import MLAnalyticsAgent
from agents.multi_file_joiner import JoinConfig, MultiFileJoiner
from agents.ollama_client import OllamaClient
from agents.profiler import DataProfiler
from agents.python_agent import PythonAgent
from agents.self_healer import SelfHealer
from agents.sql_agent import SQLAgent
from graph import AnalystWorkflow
from sandbox.executor import SafeExecutor
from sandbox.safety import PythonSafetyValidator, SQLSafetyValidator


@pytest.fixture
def df():
    return pd.DataFrame({
        "Gender": ["M", "F", "M", "F"],
        "Country": ["IN", "IN", "US", "US"],
        "Age": [20, 30, 40, 50],
        "Unit Price": [1.0, 2.0, 3.0, 6.0],
        "Price (USD)": [10, 20, 30, 40],
        "created_at": ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"],
    })


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    """No LLM, and nothing written into the project."""
    def unavailable(*args, **kwargs):
        raise Exception("offline")
    monkeypatch.setattr(OllamaClient, "generate", unavailable)
    monkeypatch.setattr("config.REPORTS_DIR", str(tmp_path))


def ask(question, df, **patches):
    profile = DataProfiler().profile_data(df)
    workflow = AnalystWorkflow()
    for name, value in patches.items():
        agent, method = name.split("__")
        setattr(getattr(workflow, agent), method, value)
    try:
        return workflow.run(question, df, profile["schema"], profile, record_metrics=False)
    finally:
        workflow.close()


# ---------------------------------------------------------------- questions

QUESTIONS = [
    ("average Age by Gender", [["F", 40.0], ["M", 30.0]]),
    ("What is the maximum age?", [[50]]),
    ("average unit price by gender", [["F", 4.0], ["M", 2.0]]),
    ("total Price (USD)", [[100]]),
    ("count by country", [["IN", 2], ["US", 2]]),
    ("average age by gender where unit price is greater than 1", [["F", 40.0], ["M", 40.0]]),
    ("average gender ages", [["F", 40.0], ["M", 30.0]]),
    ("average gender pric", [["F", 4.0], ["M", 2.0]]),
    ("top 1 gender by unit price", [["F", 8.0]]),
    ("correlation between age and Price (USD)", [["Age", "Price (USD)", 1.0]]),
]


@pytest.mark.parametrize("question,expected", QUESTIONS)
@pytest.mark.parametrize("language", ["sql", "python"])
def test_fallback_answers(question, expected, language, df):
    schema = DataProfiler().profile_data(df)["schema"]
    executor = SafeExecutor()
    if language == "sql":
        executor.setup_duckdb(df)
        run = executor.execute_sql(SQLAgent().generate_sql_mock(question, schema, {})["code"])
    else:
        run = executor.execute_python(PythonAgent().generate_python_mock(question, schema, {})["code"], df)
    executor.close()
    assert run["success"], run["error"]
    rows = [[round(v, 6) if isinstance(v, float) else v for v in row]
            for row in run["result"].values.tolist()]
    assert sorted(rows) == expected


def test_workflow_produces_answer_and_chart(df):
    state = ask("average Age by Gender", df)
    assert state["error"] is None and state["valid"]
    assert len(state["result"]) == 2
    assert state["chart_json"]
    assert state["cross_check_match"] is True


def test_workflow_runs_healed_code(df):
    state = ask(
        "average Age", df,
        sql_agent__generate_sql=lambda **k: {
            "success": True, "code": "SELECT AVG(unit_price) AS p FROM data"},
    )
    assert state["error"] is None
    assert state["result"].iloc[0, 0] == 3.0


@pytest.mark.parametrize("question,task", [
    ("forecast Age", "forecasting"), ("cluster the customers", "clustering"),
])
def test_ml_questions_reach_ml_agent(question, task, df):
    state = ask(question, pd.concat([df] * 6, ignore_index=True))
    assert state["error"] is None
    assert state["ml_task"] == task
    assert isinstance(state["result"], pd.DataFrame)


def test_ml_failure_ends_cleanly(df):
    state = ask("forecast Age", df,
                ml_agent__run_auto_ml=lambda **k: {"success": False, "error": "boom"})
    assert state["error"] == "boom"


# ------------------------------------------------------------------ sandbox

@pytest.mark.parametrize("sql", [
    "SELECT * FROM data WHERE Age < Limit_x",
    "SELECT created_at, last_update FROM data",
    "WITH a AS (SELECT 1 AS x) SELECT x FROM a",
    "SELECT * FROM data WHERE Gender = 'DROP TABLE; --'",
    "SELECT 1;",
])
def test_harmless_sql_is_allowed(sql):
    assert SQLSafetyValidator().validate(sql) == (True, "")


@pytest.mark.parametrize("sql", [
    "DROP TABLE data",
    "SELECT 1; DELETE FROM data",
    "SELECT * FROM read_csv('secret.csv')",
    "SELECT * FROM 'secret.csv'",
    "COPY data TO 'out.csv'",
    "SELECT 1 -- hidden",
])
def test_harmful_sql_is_blocked(sql):
    assert not SQLSafetyValidator().validate(sql)[0]


def test_duckdb_itself_cannot_read_files(df, tmp_path, monkeypatch):
    secret = tmp_path / "secret.csv"
    secret.write_text("k\nTOPSECRET\n")
    executor = SafeExecutor()
    executor.setup_duckdb(df)
    monkeypatch.setattr(executor.sql_validator, "validate", lambda sql: (True, ""))
    assert not executor.execute_sql(f"SELECT * FROM read_csv('{secret.as_posix()}')")["success"]
    executor.close()


def test_sql_comments_are_removed(df):
    executor = SafeExecutor()
    executor.setup_duckdb(df)
    run = executor.execute_sql("-- the answer\nSELECT COUNT(*) AS n FROM data /* all */")
    executor.close()
    assert run["success"] and run["result"]["n"][0] == 4


@pytest.mark.parametrize("code", [
    "import pandas as pd\nimport numpy as np\nprint(np.mean(df['Age']))",
    "x = 2\nf = lambda a: a * x\nprint([f(i) for i in [1, 2]])",
    "print(df.query('Age > 20 and Gender == \"M\"'))",
    "print(df.query('`Unit Price` > 1'))",
    "print('Done! ')\nresult = df['Age'].max()",
])
def test_ordinary_python_runs(code, df):
    run = SafeExecutor().execute_python(code, df)
    assert run["success"], run["error"]


@pytest.mark.parametrize("code", [
    "import math, os",
    "from pandas.io import common",
    "from random import _os",
    "import statistics\nstatistics.sys.modules",
    "pd.read_csv('x.csv')",
    "r = pd.read_pickle\nr('x')",
    "df.to_csv('x.csv')",
    "df.to_string('x.txt')",
    "df.agg('to_csv', path_or_buf='x.csv')",
    "pd.io.common.os.getcwd()",
    "np.save('x', [1])",
    "df.query('@pd.read_csv(\"x\")')",
    "df.query('Age.to_csv(\"x\")')",
    "pd.eval('1')",
    "().__class__.__bases__",
    "'{0.__class__}'.format(df)",
    "__builtins__['__import__']('os')",
    "open('x')",
])
def test_harmful_python_is_blocked(code):
    assert not PythonSafetyValidator().validate(code)[0]


def test_generated_code_cannot_change_the_dataset(df):
    before = df.copy()
    assert SafeExecutor().execute_python("df['Age'] = 0\nprint(df)", df)["success"]
    pd.testing.assert_frame_equal(df, before)


def test_healer_fixes_column_names(df):
    schema = DataProfiler().profile_data(df)["schema"]
    fix = SelfHealer().heal("result = df['age']", "python", "Execution error: KeyError: 'age'", "", schema, {})
    assert fix["code"] == "result = df['Age']"


def test_cross_check_ignores_aliases_and_row_order():
    a = pd.DataFrame({"g": ["x", "y"], "avg_v": [1.0, 2.0]})
    b = pd.DataFrame({"g": ["y", "x"], "v": [2.0, 1.0]})
    compare = CrossValidator()._compare_results
    assert compare(a, b, 0.01)["match"] is True
    b.loc[0, "v"] = 9.0
    assert compare(a, b, 0.01)["match"] is False


# --------------------------------------------------------------------- data

def test_excel_export_keeps_first_row(df, tmp_path):
    path = str(tmp_path / "out.xlsx")
    status = ExcelMultiSheetHandler().export_results_to_excel(
        {"result": df, "charts": ["bar_chart"]}, path)
    assert status["success"], status
    exported = pd.read_excel(path, sheet_name="Analysis Results")
    assert exported["Age"].tolist() == [20, 30, 40, 50]


def test_versions_only_saved_when_changed(df, tmp_path):
    manager = DatasetVersionManager(str(tmp_path))
    assert manager.save_if_changed("d", df)[1] is True
    assert manager.save_if_changed("d", df)[1] is False
    manager.save_if_changed("d", df.head(2))
    manager.delete_version("d", "v0001")
    assert manager.save_version("d", df).version_id == "v0003"


def test_join_with_awkward_names():
    joiner = MultiFileJoiner()
    joiner.register_dataset("order", pd.DataFrame({"Customer ID": [1, 2], "v": [5, 6]}))
    joiner.register_dataset("2024 list", pd.DataFrame({"Customer ID": [1, 2], "n": ["a", "b"]}))
    result = joiner.join_datasets([JoinConfig("order", "2024_list", "Customer ID", "Customer ID")])
    assert result["success"], result["error"]
    assert result["row_count"] == 2


def test_ml_handles_missing_values(df):
    data = pd.concat([df] * 6, ignore_index=True)
    data.loc[0, "Age"] = None
    data.loc[1, "Gender"] = None
    result = MLAnalyticsAgent().run_auto_ml("predict unit price", data)
    assert result["success"], result.get("error")
    assert result["target"] == "Unit Price"


def test_forecast_follows_time_order():
    data = pd.DataFrame({"date": ["2024-03-01", "2024-01-01", "2024-02-01"], "sales": [30, 10, 20]})
    result = MLAnalyticsAgent().run_auto_ml("forecast sales", data)
    assert result["forecast"][:2] == pytest.approx([40, 50])


# ------------------------------------------------------------------ backend

@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import backend.api as api
    monkeypatch.setattr(api, "TEMP_DIR", str(tmp_path / "temp"))
    monkeypatch.setattr(api, "STORAGE_FILE", str(tmp_path / "temp" / "state.json"))
    return TestClient(api.app)


def test_api_chat(client, df):
    upload = client.post("/api/upload", files={"file": ("../../evil.csv", df.to_csv(index=False))})
    assert upload.json()["filename"] == "evil.csv"

    def chat(question):
        response = client.post("/api/chat", json={"question": question})
        assert response.status_code == 200, response.text
        return response.json()["response"]

    assert "35" in chat("average age")
    assert "F: 40" in chat("average age by gender")
    assert "50" in chat("max age")
    assert "M: 2" in chat("count by gender")
    assert "4 rows" in chat("how many rows and columns?")
    assert "no missing" in chat("missing values?")
    assert "You can ask" in chat("hello by the way")


def test_api_rejects_other_files(client):
    assert client.post("/api/upload", files={"file": ("x.exe", b"MZ")}).status_code == 400


def test_api_analyze(client, monkeypatch, tmp_path):
    monkeypatch.setattr("graph.ModelPerformanceDashboard",
                        lambda: type("D", (), {"record": lambda *a: None})())
    body = client.post("/analyze", json={
        "question": "average age by gender",
        "data": [["Gender", "Age"], ["M", 20], ["F", 30], ["M", 40]],
    }).json()
    assert body["success"], body
    assert body["results"] == [["Gender", "mean_Age"], ["F", 30.0], ["M", 30.0]]


def test_api_serves_addin_and_limits_origins(client):
    page = client.get("/addin/taskpane.html", headers={"Origin": "https://evil.example"})
    assert page.status_code == 200 and "dist/bundle.js" in page.text
    assert "access-control-allow-origin" not in page.headers
    local = client.get("/", headers={"Origin": "http://localhost:3000"})
    assert local.headers["access-control-allow-origin"] == "http://localhost:3000"


@pytest.mark.parametrize("reply, kept", [
    ("In 2024, 27 people joined.", True),
    ("In 2024, 1,250 people joined, up 20%.", False),
])
def test_report_rejects_invented_numbers(monkeypatch, reply, kept):
    from agents.report_agent import ReportAgent
    agent = ReportAgent()
    monkeypatch.setattr(agent.ollama_client, "generate", lambda **kwargs: reply)
    report = agent.generate_report("How many people joined in 2024?", {}, pd.DataFrame({"total": [27]}))
    assert (report["executive_summary"] == reply) is kept
    assert "27" in report["executive_summary"]
    assert report["key_insights"] == ["total: 27"]


def test_report_accepts_rounded_and_grouped_numbers():
    from agents.report_agent import only_known_numbers
    result = pd.DataFrame({"City": ["Delhi", "Pune"], "Total": [2136802.0, 1645.678]})
    assert only_known_numbers("Delhi has 2,136,802 and Pune 1,645.68.", result, "total by city")
    assert not only_known_numbers("Delhi has 2,136,803.", result, "total by city")


@pytest.mark.parametrize("result", [
    pd.DataFrame(), pd.DataFrame({"a": [1, 2]}), pd.DataFrame({"a": [None, None], "b": ["x", "y"]}),
    pd.DataFrame({"n": ["x", "y"], "v": [1.5, 2.0]}), ["0.138"], [], None,
])
def test_insights_for_any_result_shape(result):
    from agents.report_agent import ReportAgent
    assert ReportAgent()._generate_key_insights("q", {}, result, None)


def test_cross_check_with_numeric_column_names():
    from agents.cross_validator import CrossValidator
    a, b = pd.DataFrame([["Delhi", 5]], columns=["City", "t"]), pd.DataFrame({0: ["x"]})
    assert CrossValidator()._compare_results(a, b, 0.01)["match"] is False


def test_website_flow(client, monkeypatch):
    monkeypatch.setattr("graph.ModelPerformanceDashboard",
                        lambda: type("D", (), {"record": lambda *a: None})())
    assert client.post("/api/ask", json={"question": "average age"}).status_code == 409

    data = "City,Age,Joined\nPune,20,2024-01-01\nDelhi,30,2024-01-02\nPune,41,2024-01-03\n"
    assert client.post("/api/upload", files={"file": ("people.csv", data)}).json()["success"]
    status = client.get("/api/status").json()
    assert status["has_data"] and status["filename"] == "people.csv"

    assert client.post("/api/ask", json={"question": "  "}).status_code == 400
    answer = client.post("/api/ask", json={"question": "average age by city"}).json()
    assert answer["success"], answer
    assert sorted(answer["rows"]) == [["Delhi", 30.0], ["Pune", 30.5]]
    assert answer["row_count"] == 2 and answer["chart"]["data"] and answer["code"] and answer["summary"]

    single = client.post("/api/ask", json={"question": "max age"}).json()
    assert single["rows"] == [[41]] and single["chart"] is None


def test_api_opens_sample(client):
    assert client.post("/api/sample").json()["profile"]["rows"] == 20


@pytest.mark.parametrize("question", ["find anomalies", "detect anomalies in sales", "any anomaly?"])
def test_anomaly_questions_are_recognised(question):
    data = pd.DataFrame({"sales": range(60), "cost": range(60)})
    result = MLAnalyticsAgent().run_auto_ml(question, data)
    assert result["success"] and result["task"] == "anomaly_detection"
