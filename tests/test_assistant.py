"""Tests for the safety layer, the data loader, the assistant logic and the
synthetic data. Language models are replaced by fake models, so the tests run
without Ollama."""

import pandas as pd
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from src.assistant import ResultsAssistant
from src.config import DATA_FILE
from src.data_loader import build_database, load_table, schema_context, to_snake
from src.evaluate import same_result
from src.sql_safety import UnsafeQueryError, clean_sql, run_read_only


# ------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def data():
    return load_table(DATA_FILE)


@pytest.fixture(scope="module")
def db(data, tmp_path_factory):
    return build_database(data, tmp_path_factory.mktemp("db") / "test.db")


def assistant(db, data, sql_replies, answer="ok"):
    return ResultsAssistant(
        sql_llm=FakeListChatModel(responses=sql_replies),
        answer_llm=FakeListChatModel(responses=[answer]),
        db_file=db, schema=schema_context(data),
    )


# ------------------------------------------------------------------ SQL safety
@pytest.mark.parametrize("reply, expected", [
    ("SELECT 1", "SELECT 1"),
    ("```sql\nSELECT COUNT(*) FROM results;\n```", "SELECT COUNT(*) FROM results"),
    ("Here is the query:\nSELECT region FROM results", "SELECT region FROM results"),
    ("WITH t AS (SELECT 1) SELECT * FROM t", "WITH t AS (SELECT 1) SELECT * FROM t"),
    ("SELECT 1; DROP TABLE results", "SELECT 1"),   # only the first statement is kept
])
def test_clean_sql_extracts_one_select(reply, expected):
    assert clean_sql(reply) == expected


@pytest.mark.parametrize("reply", [
    "DROP TABLE results",
    "DELETE FROM results",
    "UPDATE results SET region = 'X'",
    "SELECT * FROM results WHERE 1 = 1 UNION SELECT * FROM pragma_table_info('results')",
    "I cannot answer that",
])
def test_clean_sql_rejects_anything_but_reads(reply):
    with pytest.raises(UnsafeQueryError):
        clean_sql(reply)


def test_database_is_opened_read_only(db):
    with pytest.raises(Exception):
        run_read_only(db, "DELETE FROM results")
    assert len(run_read_only(db, "SELECT * FROM results LIMIT 1")) == 1


# ------------------------------------------------------------------ data loader
def test_to_snake():
    assert to_snake("Project Type (Sector)") == "project_type_sector"
    assert to_snake("  EiF Date ") == "eif_date"


def test_markers_stay_as_text(data):
    """'N/A' must not become NaN and 'TRUE' must not become a boolean."""
    assert set(data["youth_sensitive"].unique()) == {"TRUE", "FALSE", "N/A"}


def test_schema_lists_real_values(data):
    schema = schema_context(data)
    assert "region (TEXT" in schema and "'ESA'" in schema


# ------------------------------------------------------------------ assistant
def test_ask_returns_sql_result_and_answer(db, data):
    a = assistant(db, data, ["SELECT COUNT(DISTINCT project_id) AS n FROM results"], answer="150 projects")
    answer = a.ask("How many projects are there?")
    assert answer.ok and answer.result.iloc[0, 0] == 150 and answer.text == "150 projects"


def test_failed_query_is_retried_with_the_error(db, data):
    a = assistant(db, data, ["SELECT no_such_column FROM results", "SELECT COUNT(*) FROM results"])
    answer = a.query("anything")
    assert answer.ok and len(answer.attempts) == 1
    assert "no_such_column" in answer.attempts[0]["error"]


def test_unsafe_query_is_never_run(db, data):
    a = assistant(db, data, ["DROP TABLE results", "DROP TABLE results"])
    answer = a.query("delete everything")
    assert not answer.ok and len(answer.attempts) == 2
    assert len(run_read_only(db, "SELECT * FROM results LIMIT 1")) == 1


def test_same_result_ignores_names_order_and_rounding():
    a = pd.DataFrame({"x": ["A", "B"], "n": [1, 2.0]})
    b = pd.DataFrame({"region": ["B", "A"], "count": [2, 1.000001]})
    assert same_result(a, b)
    assert not same_result(a, b.head(1))


# ------------------------------------------------------------------ synthetic data
def test_disaggregations_add_up_to_total(data):
    """Females + Males = Total, so totals can be tested without double counting."""
    d = data[data.indicator.str.startswith("1  ")]
    wide = d.pivot_table(index=["indicator_id", "reporting_year"], columns="multiplier",
                         values="cumulative_value")
    diff = wide["Females"] + wide["Males"] - wide["Total number of persons receiving services"]
    assert diff.abs().max() == 0


def test_cumulative_values_never_decrease(data):
    d = data.dropna(subset=["cumulative_value"]).sort_values("reporting_year")
    assert (d.groupby("multiplier_id").cumulative_value.diff().dropna() >= 0).all()
