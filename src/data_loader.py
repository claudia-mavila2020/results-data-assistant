"""Load an indicator export (CSV / Excel) into a local SQLite database and
describe it for the language model."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd

from src.config import DB_FILE, MARKER_COLUMNS, TABLE


def to_snake(name: str) -> str:
    """'Project Type (Sector)' -> 'project_type_sector'."""
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name)).strip("_").lower()
    return s or "col"


def load_table(path: Path) -> pd.DataFrame:
    """Read the export keeping 'TRUE'/'FALSE'/'N/A' markers as text.

    Only truly empty cells become missing values: by default pandas would turn
    'N/A' into NaN and 'TRUE' into a boolean, and a query such as
    `WHERE youth_sensitive = 'N/A'` would then silently return nothing.
    """
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        raw_cols = pd.read_excel(path, nrows=0).columns
    else:
        raw_cols = pd.read_csv(path, nrows=0).columns
    text_cols = {c: str for c in raw_cols if to_snake(c) in MARKER_COLUMNS}
    opts = dict(keep_default_na=False, na_values=[""], dtype=text_cols)

    df = pd.read_excel(path, **opts) if path.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(path, **opts)
    df.attrs["original_columns"] = dict(zip(map(to_snake, df.columns), df.columns))
    df.columns = [to_snake(c) for c in df.columns]
    return df


def build_database(df: pd.DataFrame, db_file: Path = DB_FILE) -> Path:
    db_file = Path(db_file)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_file) as conn:
        df.to_sql(TABLE, conn, if_exists="replace", index=False)
    return db_file


def schema_context(df: pd.DataFrame, max_distinct: int = 15) -> str:
    """Column list with types, share of missing values and example values.

    Real values (e.g. region codes) stop the model from inventing filters
    such as region = 'Africa' when the data says 'ESA'.
    """
    originals = df.attrs.get("original_columns", {})
    lines = [f'Table "{TABLE}" ({len(df):,} rows). Columns:']
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_integer_dtype(s):
            dtype = "INTEGER"
        elif pd.api.types.is_float_dtype(s):
            dtype = "REAL"
        else:
            dtype = "TEXT"
        info = f"  - {col} ({dtype}; {s.isna().mean():.0%} missing"
        if originals.get(col, col) != col:
            info += f"; original name '{originals[col]}'"
        info += ")"
        uniq = s.dropna().unique()
        if dtype == "TEXT" and 0 < len(uniq) <= max_distinct:
            info += f" -> values: {sorted(map(str, uniq))}"
        elif len(uniq):
            info += f" -> e.g. {list(map(str, uniq[:3]))}"
        lines.append(info)
    return "\n".join(lines)
