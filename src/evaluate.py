"""Accuracy evaluation: compare the model's SQL result with hand-written reference SQL.

A question counts as correct when the model's query returns the same values as
the reference query (column names and row order are ignored; numbers are rounded).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.assistant import ResultsAssistant
from src.config import EVAL_FILE
from src.sql_safety import run_read_only


def _normalise(df: pd.DataFrame) -> list[tuple]:
    def cell(v):
        if isinstance(v, (int, float)) and pd.notna(v):
            return f"{float(v):.2f}"
        return str(v)
    return sorted(tuple(map(cell, row)) for row in df.values.tolist())


def same_result(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    return a.shape == b.shape and _normalise(a) == _normalise(b)


def load_questions(path: Path = EVAL_FILE) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_evaluation(assistant: ResultsAssistant, questions: list[dict]) -> pd.DataFrame:
    rows = []
    for q in questions:
        expected = run_read_only(assistant.db_file, q["reference_sql"])
        got = assistant.query(q["question"])
        correct = got.ok and same_result(got.result, expected)
        rows.append({"id": q["id"], "category": q["category"], "question": q["question"],
                     "correct": correct, "model_sql": got.sql,
                     "error": got.attempts[-1]["error"] if (got.attempts and not got.ok) else None})
    return pd.DataFrame(rows)
