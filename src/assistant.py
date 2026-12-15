"""Two-step assistant: question -> SQL -> plain-language answer.

Step 1 uses prompts/sql_generation_prompt.md (data dictionary, rules, examples)
plus the live schema. Step 2 uses prompts/analysis_prompt.md (M&E analyst).
The language models are passed in, so tests can use fake models and the
app can switch between local models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from src.config import MAX_ROWS_TO_LLM, MAX_SQL_RETRIES, PROMPT_DIR
from src.sql_safety import clean_sql, run_read_only


def _escape(text: str) -> str:
    """Escape {braces} in prompt files so the template does not read them as variables."""
    return text.replace("{", "{{").replace("}", "}}")


def load_prompts(prompt_dir: Path = PROMPT_DIR) -> tuple[str, str]:
    sql_system = (prompt_dir / "sql_generation_prompt.md").read_text(encoding="utf-8")
    analysis_system = (prompt_dir / "analysis_prompt.md").read_text(encoding="utf-8")

    sql_template = _escape(sql_system) + (
        "\n\n## Live schema (column values from the loaded data)\n{schema}\n\n"
        "{error_block}Question: {question}\nSQL:"
    )
    answer_template = _escape(analysis_system) + (
        "\n\n## Input\nQuestion: {question}\n\nSQL query that was run:\n{sql}\n\n"
        "Result ({n_rows} rows, showing up to {shown}):\n{result}\n\nAnswer:"
    )
    return sql_template, answer_template


@dataclass
class Answer:
    question: str
    sql: str | None = None
    result: pd.DataFrame | None = None
    text: str | None = None
    attempts: list[dict] = field(default_factory=list)   # failed SQL attempts and their errors

    @property
    def ok(self) -> bool:
        return self.result is not None


class ResultsAssistant:
    def __init__(self, sql_llm: BaseChatModel, answer_llm: BaseChatModel | None,
                 db_file: Path, schema: str, prompt_dir: Path = PROMPT_DIR,
                 max_retries: int = MAX_SQL_RETRIES):
        sql_template, answer_template = load_prompts(prompt_dir)
        self.sql_chain = ChatPromptTemplate.from_template(sql_template) | sql_llm | StrOutputParser()
        self.answer_chain = (ChatPromptTemplate.from_template(answer_template) | answer_llm | StrOutputParser()
                             if answer_llm is not None else None)
        self.db_file, self.schema, self.max_retries = db_file, schema, max_retries

    def generate_sql(self, question: str, previous_error: str = "") -> str:
        error_block = (f"YOUR PREVIOUS ATTEMPT FAILED. Fix it.\n{previous_error}\n\n"
                       if previous_error else "")
        raw = self.sql_chain.invoke({"schema": self.schema, "error_block": error_block,
                                     "question": question})
        return clean_sql(raw)

    def query(self, question: str) -> Answer:
        """Step 1 only: write and run the SQL, retrying with the error message."""
        answer, error = Answer(question), ""
        for _ in range(self.max_retries + 1):
            sql = None
            try:
                sql = self.generate_sql(question, error)
                answer.sql, answer.result = sql, run_read_only(self.db_file, sql)
                return answer
            except Exception as exc:  # unsafe query, SQL error, ...
                error = f"SQL: {sql}\nError: {exc}"
                answer.attempts.append({"sql": sql, "error": str(exc)})
        return answer

    def ask(self, question: str) -> Answer:
        """Both steps: SQL, then a plain-language answer in the question's language."""
        answer = self.query(question)
        if not answer.ok or self.answer_chain is None:
            return answer
        shown = answer.result.head(MAX_ROWS_TO_LLM)
        answer.text = self.answer_chain.invoke({
            "question": question, "sql": answer.sql,
            "n_rows": len(answer.result), "shown": len(shown),
            "result": shown.to_markdown(index=False) if len(shown) else "(no rows)",
        })
        return answer


def ollama_assistant(db_file: Path, schema: str, sql_model: str, answer_model: str,
                     base_url: str) -> ResultsAssistant:
    """Assistant backed by local Ollama models."""
    from langchain_ollama import ChatOllama

    return ResultsAssistant(
        sql_llm=ChatOllama(model=sql_model, base_url=base_url, temperature=0),
        answer_llm=ChatOllama(model=answer_model, base_url=base_url, temperature=0.2),
        db_file=db_file, schema=schema,
    )
