"""Make model-written SQL safe to run: extract one statement, allow reads only,
and open the database in read-only mode."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|vacuum|reindex)\b|\bpragma", re.I
)


class UnsafeQueryError(ValueError):
    """The model produced something other than a single read-only query."""


def clean_sql(text: str) -> str:
    """Extract a single SELECT/WITH statement from the model's reply.

    Removes ``` fences and any explanation before the query, keeps only the
    first statement, and rejects anything that could change the database.
    """
    text = re.sub(r"```(?:sql)?", "", text, flags=re.I).strip()
    match = re.search(r"\b(with|select)\b.*", text, flags=re.I | re.S)
    sql = (match.group(0) if match else text).split(";")[0].strip()
    if not re.match(r"(with|select)\b", sql, re.I):
        raise UnsafeQueryError(f"Not a SELECT query: {sql[:200]}")
    if FORBIDDEN.search(sql):
        raise UnsafeQueryError(f"Query not allowed (read-only): {sql[:200]}")
    return sql


def run_read_only(db_file: Path, sql: str) -> pd.DataFrame:
    """Run a query on a connection opened in read-only mode (second safeguard)."""
    uri = f"file:{Path(db_file).resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as conn:
        return pd.read_sql_query(sql, conn)
