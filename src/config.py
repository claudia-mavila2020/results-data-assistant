"""Shared configuration: paths, table name, local models and column conventions."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "synthetic" / "results_data.csv"
DB_FILE = ROOT / "outputs" / "results_data.db"
PROMPT_DIR = ROOT / "prompts"
OUTPUT_DIR = ROOT / "outputs"
EVAL_FILE = ROOT / "data" / "eval_questions.json"

# The SQL prompt refers to this table name
TABLE = "results"

# Local models served by Ollama (https://ollama.com)
OLLAMA_URL = "http://localhost:11434"
SQL_MODEL = "qwen2.5-coder:7b"     # question -> SQL
ANSWER_MODEL = "qwen2.5:7b"        # result -> plain-language answer

# How much of a query result is sent to the answer model
MAX_ROWS_TO_LLM = 50
# How many times a failed query is sent back to the model with its error
MAX_SQL_RETRIES = 1

# Cross-cutting markers stored as the strings 'TRUE' / 'FALSE' / 'N/A'.
# They must be read as text: pandas would otherwise turn them into booleans and NaN.
MARKER_COLUMNS = [
    "gender_transformational",
    "youth_sensitive",
    "nutrition_sensitive",
    "people_with_disabilities",
    "indigenous_people",
    "climate_finance",
    "adaptive_capacity",
]
