"""Ask a question from the command line, or run the accuracy evaluation.

    python ask.py "How many projects are there in the ESA region?"
    python ask.py "¿Cuántas mujeres han recibido servicios?" --show-sql
    python ask.py --evaluate                       # writes outputs/eval_results.csv
    python ask.py --evaluate --sql-model qwen2.5-coder:3b
    python ask.py "..." --input path/to/your_export.xlsx
"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.assistant import ollama_assistant
from src.config import ANSWER_MODEL, DATA_FILE, DB_FILE, OLLAMA_URL, OUTPUT_DIR, SQL_MODEL
from src.data_loader import build_database, load_table, schema_context
from src.evaluate import load_questions, run_evaluation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?", help="Question in plain language (any language)")
    parser.add_argument("--input", default=str(DATA_FILE), help="CSV or Excel export to query")
    parser.add_argument("--sql-model", default=SQL_MODEL)
    parser.add_argument("--answer-model", default=ANSWER_MODEL)
    parser.add_argument("--show-sql", action="store_true", help="Print the generated SQL")
    parser.add_argument("--evaluate", action="store_true", help="Run the accuracy evaluation")
    args = parser.parse_args()
    if not args.question and not args.evaluate:
        parser.error("give a question or --evaluate")

    df = load_table(Path(args.input))
    db = build_database(df, DB_FILE)
    assistant = ollama_assistant(db, schema_context(df), args.sql_model, args.answer_model, OLLAMA_URL)

    if args.evaluate:
        results = run_evaluation(assistant, load_questions())
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        out = OUTPUT_DIR / "eval_results.csv"
        results.to_csv(out, index=False)
        for r in results.itertuples():
            print(("PASS " if r.correct else "FAIL ") + f"{r.id} [{r.category}] {r.question}")
        print(f"\nAccuracy with {args.sql_model}: {results.correct.sum()}/{len(results)} "
              f"({results.correct.mean():.0%}) -> {out}")
        print(results.groupby("category").correct.agg(["sum", "count"]).to_string())
        return

    answer = assistant.ask(args.question)
    if not answer.ok:
        print("Could not produce a valid query:\n" + answer.attempts[-1]["error"])
        return
    if args.show_sql:
        print(f"SQL:\n{answer.sql}\n")
    print(answer.text)


if __name__ == "__main__":
    main()
