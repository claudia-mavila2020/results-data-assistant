# Results Data Assistant

**Chat with your results and indicator data in plain language, 100% locally. Ask a question in any language and the assistant writes the SQL, runs it read-only, and explains the answer as a monitoring & evaluation (M&E) analyst would. It shows the query and the table behind every number.**

> All data in this repository is **synthetic** (fictitious projects and countries). The project reproduces, with invented data, an approach I prototyped professionally for querying the results data (logframes) of a portfolio of ~200 rural development projects in a UN agency.

![Chat interface](docs/img/chat_demo.png)

<sub>Interface preview. The SQL and the table are real results on the synthetic data; the answer text is illustrative. Run the app locally to see the output of your own model.</sub>

---

## The problem

Results data (indicators, disaggregations, baselines, targets, annual and cumulative values) is rich but hard to query. Programme staff depend on analysts for every question, and a general-purpose LLM is not a safe shortcut. It knows SQL but not the logic of a results framework, so it gives **plausible but wrong numbers**:

- it counts the same project many times (one project spans hundreds of rows);
- it adds *Females + Males + Total* and double-counts people;
- it sums **cumulative** values across years;
- it mixes units (people, households, hectares, %).

In results reporting, a plausible wrong number is worse than no number. This project encodes the domain knowledge in **two specialised prompts**, puts safeguards around the model, and **measures** how often it is right.

## How it works

```
 Question (any language)
          │
          ▼
 1. SQL generation ───── prompts/sql_generation_prompt.md  (data dictionary, rules, examples)
          │               + live schema with real column values
          ▼
 2. Safety layer ─────── one SELECT only · write statements rejected · database opened read-only
          │               SQL error? → sent back to the model once to self-correct
          ▼
 3. SQLite query ─────── result table
          │
          ▼
 4. Analysis ─────────── prompts/analysis_prompt.md  (M&E interpretation, data-quality flags)
          │
          ▼
 Answer + SQL + table (chat app, CLI or notebook)
```

| Component | File |
|---|---|
| Data loading, SQLite, schema description | `src/data_loader.py` |
| Two-step assistant (question → SQL → answer) | `src/assistant.py` |
| Safety layer | `src/sql_safety.py` |
| Accuracy evaluation | `src/evaluate.py`, `data/eval_questions.json` |
| Chat interface | `app/streamlit_app.py` |
| Command line | `ask.py` |

## The two prompts

| Prompt | Role | What it encodes |
|---|---|---|
| [`sql_generation_prompt.md`](prompts/sql_generation_prompt.md) | Data engineer | The 3-level hierarchy (project → indicator → multiplier) stored in one flat table; every column; rules against double counting, cumulative sums and unit mixing; date and `TRUE`/`FALSE`/`N/A` conventions; worked example queries |
| [`analysis_prompt.md`](prompts/analysis_prompt.md) | M&E analyst | How a results framework works (core vs project-specific indicators, outreach/output/outcome, targets); judging progress against targets; flagging data-quality issues; never inventing figures; answering in the user's language |

The model is interchangeable; the prompts are where the domain expertise lives.

## Evaluation

`data/eval_questions.json` holds 18 questions in 8 categories (counting, filtering, cross-cutting markers, dates, disaggregations, targets, indicators). Each question has a **reference SQL query written by hand**. A generated query is correct when it returns the same values.

```bash
python ask.py --evaluate                              # default model
python ask.py --evaluate --sql-model qwen2.5-coder:3b # compare models
```

| SQL model (Ollama, local) | Accuracy |
|---|---|
| `qwen2.5-coder:7b` | _to be filled in after running_ |
| `qwen2.5-coder:3b` | _to be filled in after running_ |

## Lessons built into the design

- **Domain rules beat model size.** Most wrong answers come from not knowing the data's grain, not from bad SQL. Telling the model what one row means removes whole classes of errors: "1 project × 1 indicator × 1 multiplier × 1 year", count with `COUNT(DISTINCT project_id)`, never sum cumulative values across years.
- **Show the model real values.** The schema sent to the model lists actual values (`APR`, `ESA`, …), so it does not invent filters like `region = 'Africa'`.
- **Pandas can silently break your filters.** By default, `'N/A'` becomes empty and `'TRUE'` becomes a boolean, so `WHERE youth_sensitive = 'N/A'` returns nothing. Marker columns are read as text, and a test guards it.
- **Never trust generated SQL.** Only one `SELECT` is extracted, write statements are rejected, and the database itself is opened read-only.
- **Make every number traceable.** The app shows the SQL and the table behind each answer, with a CSV download, so users can check the figure before they use it.
- **Measure, don't assume.** An evaluation set with reference queries turns "it seems to work" into an accuracy figure per question category.

## Quick start

```bash
# 1. Install Ollama (https://ollama.com/download) and the local models
ollama pull qwen2.5-coder:7b
ollama pull qwen2.5:7b

# 2. Python environment
git clone https://github.com/claudia-mavila2020/results-data-assistant.git
cd results-data-assistant
pip install -r requirements.txt

# 3. Run
python -m src.generate_synthetic_data        # (re)create the synthetic dataset
pytest                                       # run the tests (no Ollama needed)
streamlit run app/streamlit_app.py           # open the chat interface
python ask.py "How many projects are there in each region?" --show-sql
```

About 16 GB of RAM is recommended for the 7B models. On smaller machines, use the `3b` versions (change them in `src/config.py` or select them in the app).

To use your own data, upload a CSV/Excel export in the app sidebar or run `python ask.py "..." --input path/to/export.xlsx`. Then adapt the column table in `prompts/sql_generation_prompt.md` to your indicator system. Run it on your own machine: nothing is sent outside.

## Repository structure

```
├── app/streamlit_app.py          chat interface
├── ask.py                        command line: ask a question or run the evaluation
├── data/
│   ├── synthetic/results_data.csv   150 synthetic projects, ~5,000 rows
│   └── eval_questions.json          evaluation questions + reference SQL
├── notebooks/walkthrough.ipynb   step-by-step demo
├── prompts/
│   ├── sql_generation_prompt.md  step 1: data dictionary and SQL rules
│   └── analysis_prompt.md        step 2: M&E analyst
├── src/
│   ├── config.py                 paths, models, conventions
│   ├── data_loader.py
│   ├── assistant.py
│   ├── sql_safety.py
│   ├── evaluate.py
│   └── generate_synthetic_data.py
└── tests/test_assistant.py       safety, loading, retry logic, data consistency
```

## Related project

[**Logframe Data Quality Tracker**](https://github.com/claudia-mavila2020/logframe-data-quality-tracker) validates logframe submissions *before* they are consolidated. The two projects form one workflow: first make sure the results data is right, then make it easy to ask questions about it.

## Tools

Python (pandas, SQLite, LangChain, Streamlit, pytest) · Ollama with open-source LLMs (Qwen 2.5) · prompt and context engineering. A no-code version of the same idea was prototyped in n8n.

## Author

**Claudia Avila Cueva** – Data & AI Consultant · [LinkedIn](https://www.linkedin.com/in/claudiaavilacueva/)

Built with AI-assisted development (Claude); all code reviewed and tested.
