"""Chat interface: "Ask your results data".

    streamlit run app/streamlit_app.py

Runs on the synthetic dataset (or on a CSV / Excel export uploaded in the
sidebar). Every answer shows the SQL that was run and the table behind it,
so users can check where each number comes from.
"""

from __future__ import annotations

import json
import sys
import tempfile
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parents[1]))
from src.assistant import ollama_assistant  # noqa: E402
from src.config import ANSWER_MODEL, DATA_FILE, OLLAMA_URL, OUTPUT_DIR, SQL_MODEL  # noqa: E402
from src.data_loader import build_database, load_table, schema_context  # noqa: E402

st.set_page_config(page_title="Results Data Assistant", layout="wide")

EXAMPLES = [
    "How many projects are there in each region?",
    "Which projects are below 50% of their mid-term target for households reached?",
    "¿Cuántas mujeres y cuántos hombres han recibido servicios en el último año?",
    "How many gender-transformational projects were approved since 2018?",
]


def installed_models(url: str) -> list[str] | None:
    """Models available in the local Ollama server, or None if it is not running."""
    try:
        with urllib.request.urlopen(f"{url}/api/tags", timeout=2) as r:
            return sorted(m["name"] for m in json.load(r)["models"])
    except Exception:
        return None


@st.cache_data
def prepare(path: str) -> tuple[pd.DataFrame, str, str]:
    df = load_table(Path(path))
    db = build_database(df, OUTPUT_DIR / f"{Path(path).stem}.db")
    return df, schema_context(df), str(db)


st.title("Results Data Assistant")
st.caption("Chat with your results and indicator data · runs 100% locally · synthetic demonstration data")

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Data")
    upload = st.file_uploader("Upload an indicator export (.csv / .xlsx)", type=["csv", "xlsx"])
    path = str(DATA_FILE)
    if upload:
        tmp = Path(tempfile.mkdtemp()) / upload.name
        tmp.write_bytes(upload.getbuffer())
        path = str(tmp)
    df, schema, db_file = prepare(path)
    st.success(f"{len(df):,} rows · {df['project_id'].nunique() if 'project_id' in df else '?'} projects")

    st.header("Local models")
    models = installed_models(OLLAMA_URL)
    if models is None:
        st.error("Ollama is not running. Install it from ollama.com and start it.")
        st.stop()
    if not models:
        st.error(f"No models installed. Run:  ollama pull {SQL_MODEL}")
        st.stop()
    pick = lambda label, default: st.selectbox(label, models, index=models.index(default) if default in models else 0)
    sql_model = pick("SQL model", SQL_MODEL)
    answer_model = pick("Answer model", ANSWER_MODEL)

    with st.expander("Columns the assistant can see"):
        st.code(schema, language=None)
    if st.button("Clear conversation"):
        st.session_state.messages = []

assistant = ollama_assistant(Path(db_file), schema, sql_model, answer_model, OLLAMA_URL)

# ---------------------------------------------------------------- chat
st.session_state.setdefault("messages", [])


def show(msg: dict) -> None:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sql"):
            with st.expander("How this was calculated"):
                st.code(msg["sql"], language="sql", wrap_lines=True)
                st.dataframe(msg["table"], width="stretch", hide_index=True)
                st.download_button("Download table (CSV)", msg["table"].to_csv(index=False),
                                   file_name="result.csv", key=f"dl{id(msg)}")


for msg in st.session_state.messages:
    show(msg)

if not st.session_state.messages:
    st.markdown("**Try one of these:**")
    cols = st.columns(2)
    for i, example in enumerate(EXAMPLES):
        if cols[i % 2].button(example, width="stretch"):
            st.session_state.pending = example
            st.rerun()

question = st.chat_input("Ask a question about the results data, in any language")
question = question or st.session_state.pop("pending", None)

if question:
    user_msg = {"role": "user", "content": question}
    st.session_state.messages.append(user_msg)
    show(user_msg)
    with st.spinner("Writing the query and reading the results…"):
        answer = assistant.ask(question)
    if answer.ok:
        reply = {"role": "assistant", "content": answer.text, "sql": answer.sql, "table": answer.result}
    else:
        reply = {"role": "assistant",
                 "content": "I could not build a valid query for this question. "
                            "Try rephrasing it or naming the indicator, region or year.\n\n"
                            f"`{answer.attempts[-1]['error']}`"}
    st.session_state.messages.append(reply)
    show(reply)
