"""
Question Parser - Rule-based understanding of simple analytical questions.

Shared by the SQL fallback, the Python fallback and the backend API so that a
question is interpreted the same way everywhere when no LLM is available.
"""
import re
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

import pandas as pd


NUMERIC_DTYPE = re.compile(r"^(u?int|float|decimal|double|complex)", re.IGNORECASE)

# "  - Unit Price (USD) (float64) [NUMERIC] - 0.0% null"
SCHEMA_LINE = re.compile(
    r"^\s*[-–]\s+(?P<name>.+?)\s+\((?P<dtype>[^()]*(?:\([^()]*\))?[^()]*)\)"
    r"(?:\s*\[(?P<kind>[A-Z]+)\])?(?:\s*[-–].*)?$"
)

AGGREGATIONS = [
    ("mean", ("average", "avg", "mean")),
    ("median", ("median",)),
    ("sum", ("sum", "total")),
    ("count", ("count", "how many", "number of")),
    ("max", ("max", "maximum", "highest", "largest")),
    ("min", ("min", "minimum", "lowest", "smallest")),
]

SQL_FUNCTIONS = {
    "mean": "AVG", "median": "MEDIAN", "sum": "SUM",
    "count": "COUNT", "max": "MAX", "min": "MIN",
}

COMPARISONS = [
    (">=", ("at least", ">=")),
    ("<=", ("at most", "<=")),
    (">", ("greater than", "more than", "higher than", "above", "over", ">")),
    ("<", ("less than", "fewer than", "lower than", "below", "under", "<")),
]


@dataclass
class QuestionIntent:
    """Structured reading of a question."""

    aggregation: Optional[str] = None
    value_column: Optional[str] = None
    group_column: Optional[str] = None
    sort_descending: Optional[bool] = None   # None = no ranking requested
    limit: Optional[int] = None
    filters: List[Tuple[str, str, float]] = field(default_factory=list)
    correlation_columns: List[str] = field(default_factory=list)
    mentioned: List[str] = field(default_factory=list)


def quote_identifier(name: Any) -> str:
    """Quote an identifier for DuckDB."""
    return '"' + str(name).replace('"', '""') + '"'


def parse_schema(schema: str) -> Tuple[List[str], List[str]]:
    """Return (numeric_columns, categorical_columns) from a schema string."""
    numeric, categorical = [], []
    for line in schema.splitlines():
        match = SCHEMA_LINE.match(line)
        if not match:
            continue
        kind = match.group("kind")
        is_numeric = (
            kind == "NUMERIC" if kind else bool(NUMERIC_DTYPE.match(match.group("dtype")))
        )
        (numeric if is_numeric else categorical).append(match.group("name"))
    return numeric, categorical


def split_columns(df: pd.DataFrame) -> Tuple[List[str], List[str]]:
    """Return (numeric_columns, categorical_columns) of a DataFrame."""
    numeric = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    return numeric, [c for c in df.columns if c not in numeric]


def has_phrase(text: str, *phrases: str) -> bool:
    """True if any phrase occurs in text as whole words."""
    return any(
        re.search(rf"(?<!\w){re.escape(p)}(?!\w)", text, re.IGNORECASE) for p in phrases
    )


def _normalise(text: Any) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(text))   # camelCase
    return " ".join(re.sub(r"[^\w]+|_", " ", text).lower().split())


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _words(text: Any) -> List[str]:
    return [_singular(w) for w in _normalise(text).split()]


def find_columns(text: str, columns: List[str]) -> List[str]:
    """Columns mentioned in text, in order of appearance.

    Full column names win over partial ones, so "unit price" picks
    "Unit Price" and not "Total Price".
    """
    words = _words(text)
    used = [False] * len(words)
    found = []

    # Pass 1: the full column name, longest first
    for col in sorted(columns, key=lambda c: -len(_words(c))):
        target = _words(col)
        if not target:
            continue
        for i in range(len(words) - len(target) + 1):
            span = range(i, i + len(target))
            if words[i:i + len(target)] == target and not any(used[j] for j in span):
                for j in span:
                    used[j] = True
                found.append((i, col))
                break

    # Pass 2: one distinctive word of the column name
    reserved = {
        _singular(w) for _, names in AGGREGATIONS for n in names for w in n.split()
    } | {"by", "per", "each", "group", "top", "bottom", "the", "and", "for", "over"}
    taken = {col for _, col in found}
    def same(word, part):
        return word == part

    def similar(word, part):   # "purchase" ~ "Purchased", "salary" ~ "basesalary"
        return len(word) >= 4 and (part.startswith(word) or part.endswith(word))

    for matches in (same, similar):
        for i, word in enumerate(words):
            if used[i] or word in reserved or len(word) < 3:
                continue
            for col in columns:
                if col not in taken and any(matches(word, part) for part in _words(col)):
                    taken.add(col)
                    used[i] = True
                    found.append((i, col))
                    break

    return [col for _, col in sorted(found, key=lambda item: item[0])]


def _shortest_mention(text: str, column: str, columns: List[str]) -> str:
    """Shortest tail of text that still mentions the column."""
    starts = [m.start() for m in re.finditer(r"\S+", text)]
    for start in reversed(starts):
        if column in find_columns(text[start:], columns):
            return text[start:]
    return text


def parse_question(
    question: str, numeric: List[str], categorical: List[str]
) -> QuestionIntent:
    """Interpret a question against the available columns."""
    columns = list(numeric) + list(categorical)
    intent = QuestionIntent()

    # Filters such as "revenue greater than 5000" are read first and removed,
    # so that the filtered column is not mistaken for the measured one.
    remaining = question
    for operator, phrases in COMPARISONS:
        alternatives = "|".join(re.escape(p) for p in phrases)
        pattern = re.compile(
            rf"(?P<left>(?:[\w]+\s+){{1,4}}?)(?:is\s+|are\s+)?(?:{alternatives})\s*"
            rf"\$?(?P<number>-?\d[\d,]*(?:\.\d+)?)",
            re.IGNORECASE,
        )
        for match in pattern.finditer(remaining):
            candidates = find_columns(match.group("left"), numeric)
            if candidates:
                value = float(match.group("number").replace(",", ""))
                intent.filters.append((candidates[-1], operator, value))
                remaining = remaining.replace(
                    _shortest_mention(match.group("left"), candidates[-1], numeric)
                    + match.group(0)[len(match.group("left")):],
                    " ", 1,
                )

    intent.mentioned = find_columns(remaining, columns)
    mentioned_num = [c for c in intent.mentioned if c in numeric]
    mentioned_cat = [c for c in intent.mentioned if c in categorical]

    if has_phrase(question, "correlation", "correlate", "correlated", "relationship"):
        intent.correlation_columns = mentioned_num if len(mentioned_num) >= 2 else list(numeric)
        return intent

    for name, phrases in AGGREGATIONS:
        if has_phrase(remaining, *phrases):
            intent.aggregation = name
            break

    # Ranking: "top 5 products by revenue"
    ranking = re.search(r"\b(top|bottom)\b(?:\s+(\d+))?", remaining, re.IGNORECASE)
    if ranking:
        intent.sort_descending = ranking.group(1).lower() == "top"
        intent.limit = int(ranking.group(2) or 10)

    # Grouping: what follows "by" / "per" / "for each"
    after = re.search(r"\b(?:group(?:ed)?\s+by|by|per|for\s+each|each)\b(.*)",
                      remaining, re.IGNORECASE | re.DOTALL)
    after_columns = find_columns(after.group(1), columns) if after else []

    if ranking:
        intent.group_column = mentioned_cat[0] if mentioned_cat else None
        intent.value_column = (
            next((c for c in after_columns if c in numeric), None)
            or (mentioned_num[0] if mentioned_num else None)
        )
        if intent.group_column and not intent.aggregation:
            intent.aggregation = "sum" if intent.value_column else "count"
        return intent

    if after_columns:
        intent.group_column = after_columns[0]
    elif mentioned_cat and (mentioned_num or intent.aggregation == "count"):
        intent.group_column = mentioned_cat[0]

    intent.value_column = next(
        (c for c in mentioned_num if c != intent.group_column), None
    )
    if intent.group_column and not intent.aggregation:
        intent.aggregation = "mean" if intent.value_column else "count"
    return intent


_PY_OPERATORS = {">": "gt", "<": "lt", ">=": "ge", "<=": "le"}


def _alias(aggregation: str, column: Optional[str]) -> str:
    if aggregation == "count" or column is None:
        return "count"
    return f"{aggregation}_{column}"


def build_sql(intent: QuestionIntent, numeric: List[str]) -> str:
    """Build a DuckDB query for an intent."""
    q = quote_identifier
    where = ""
    if intent.filters:
        where = " WHERE " + " AND ".join(
            f"{q(col)} {op} {value:g}" if abs(value) < 1e6 else f"{q(col)} {op} {value!r}"
            for col, op, value in intent.filters
        )

    if intent.correlation_columns:
        cols = intent.correlation_columns
        pairs = [(a, b) for i, a in enumerate(cols) for b in cols[i + 1:]]
        if pairs:
            return " UNION ALL ".join(
                f"SELECT {_literal(a)} AS column_1, {_literal(b)} AS column_2, "
                f"CORR({q(a)}, {q(b)}) AS correlation FROM data{where}"
                for a, b in pairs
            )

    aggregation = intent.aggregation
    value = intent.value_column

    if aggregation:
        # Never guess which column to aggregate when there is a choice
        if value is None and aggregation != "count":
            if intent.group_column or len(numeric) == 1:
                candidates = [c for c in numeric if c != intent.group_column]
            else:
                candidates = list(numeric)
            measures = [(c, _alias(aggregation, c)) for c in candidates]
        else:
            measures = [(value, _alias(aggregation, value))]

        if aggregation == "count":
            select = f'COUNT(*) AS {q("count")}'
        else:
            select = ", ".join(
                f"{SQL_FUNCTIONS[aggregation]}({q(c)}) AS {q(alias)}" for c, alias in measures
            )
        if select:
            if not intent.group_column:
                return f"SELECT {select} FROM data{where}"
            group = q(intent.group_column)
            sql = f"SELECT {group}, {select} FROM data{where} GROUP BY {group}"
            if intent.sort_descending is None:
                return f"{sql} ORDER BY {group}"
            direction = "DESC" if intent.sort_descending else "ASC"
            alias = q(measures[0][1])
            return f"{sql} ORDER BY {alias} {direction} LIMIT {intent.limit}"

    sql = f"SELECT * FROM data{where}"
    if intent.sort_descending is not None:
        order_column = value or (numeric[0] if numeric else None)
        if order_column:
            direction = "DESC" if intent.sort_descending else "ASC"
            sql += f" ORDER BY {q(order_column)} {direction}"
        sql += f" LIMIT {intent.limit}"
    return sql


def _literal(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def build_python(intent: QuestionIntent, numeric: List[str]) -> str:
    """Build pandas code for an intent. Mirrors build_sql."""
    lines = ["data = df"]
    for col, op, value in intent.filters:
        lines.append(f"data = data[data[{col!r}].{_PY_OPERATORS[op]}({value!r})]")

    if len(intent.correlation_columns) >= 2:
        cols = intent.correlation_columns
        pairs = [(a, b) for i, a in enumerate(cols) for b in cols[i + 1:]]
        lines.append(f"pairs = {pairs!r}")
        lines.append(
            "result = pd.DataFrame([{'column_1': a, 'column_2': b, "
            "'correlation': data[a].corr(data[b])} for a, b in pairs])"
        )
        lines.append("print(result)")
        return "\n".join(lines)

    aggregation = intent.aggregation
    value = intent.value_column
    group = intent.group_column

    if aggregation:
        values = [value] if value else [c for c in numeric if c != group]
        alias = _alias(aggregation, value or (values[0] if values else None))
        if aggregation == "count":
            if group:
                lines.append(f"result = data.groupby({group!r}, dropna=False).size()"
                             ".reset_index(name='count')")
            else:
                lines.append("result = pd.DataFrame({'count': [len(data)]})")
        elif values:
            names = {c: _alias(aggregation, c) for c in values}
            if group:
                lines.append(
                    f"result = data.groupby({group!r}, dropna=False)[{values!r}]"
                    f".{aggregation}().rename(columns={names!r}).reset_index()"
                )
            else:
                lines.append(
                    f"result = data[{values!r}].{aggregation}().to_frame().T"
                    f".rename(columns={names!r}).reset_index(drop=True)"
                )
        else:
            lines.append("result = data")
        if group and intent.sort_descending is not None and (values or aggregation == "count"):
            lines.append(
                f"result = result.sort_values({alias!r}, "
                f"ascending={not intent.sort_descending}).head({intent.limit})"
            )
    else:
        lines.append("result = data")
        if intent.sort_descending is not None:
            order_column = value or (numeric[0] if numeric else None)
            if order_column:
                lines.append(
                    f"result = result.sort_values({order_column!r}, "
                    f"ascending={not intent.sort_descending})"
                )
            lines.append(f"result = result.head({intent.limit})")

    lines.append("print(result)")
    return "\n".join(lines)
