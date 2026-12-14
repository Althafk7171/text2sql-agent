# Text-to-SQL Agent with an Evaluation Harness

A natural language to SQL assistant over a Postgres database, built around measurement. The app is small. The main work is the 58-question benchmark and 10-question held-out set, the scoring, and the analysis of what the model gets wrong.

![App screenshot](screenshots/app_result.png)

## Results

The agent sees a deliberately messy schema (`t_ord`, `c_st`, `ts1` to `ts5`) built as views over the Olist e-commerce data. Reference answers run on the original tables, so the model has to work from cryptic names alone.

Model: `gemini-3.5-flash-lite` (free tier), temperature 0.

| Version | Fair score | Exact matches only | Strict first-run scorer |
|---|---|---|---|
| Original clean schema (no changes) | 56/58 (96.6%) | n/a | 48/58 (82.8%) |
| **Messy schema, baseline** | **41/58 (70.7%)** | 31/58 (53%) | 28/58 (48.3%) |
| + real values for short columns | 49/58 (84.5%) | 41/58 (71%) | 38/58 (65.5%) |
| + column descriptions | 55/58 (94.8%) | 45/58 (78%) | 41/58 (70.7%) |
| + guardrails and one retry | 55/58 (94.8%) | 45/58 (78%) | 41/58 (70.7%) |
| **Held-out set (10 new questions)** | **8/10 (80%)** | 7/10 | n/a |

Renaming tables and columns alone dropped accuracy from 96.6% to 70.7%.

### How to read these numbers

- **"Fair" scoring** compares result data, ignores row order, rounds decimals, treats `2017-11` and the date 2017-11-01 as equal, and accepts an answer that leaves out an extra column the question did not ask for. **"Exact"** requires the same columns as the reference.
- **I changed the scorer after the first run.** The first scorer marked 8 of 10 failures as wrong when the agent's answer was correct (for example, returning state names without the counts). I fixed the scorer, and I report the strict first-run numbers above so the change is visible.
- **The 94.8% is partly tuned.** I read the failures on these 58 questions before writing the column descriptions. The descriptions are true facts about the data, but some were written because of specific failures. The 10-question held-out set was written after tuning stopped and run once. It is too small to give a precise accuracy (one question is 10 points), so treat 80% as a rough check, not a measurement.
- **Results move by 1 to 3 questions between identical runs**, even at temperature 0. Question 21 broke and came back with no relevant change, and question 59 broke between two runs with the same prompt. Only differences larger than 3 questions are treated as real.

### What each change did

| Change | Questions fixed | What it fixed |
|---|---|---|
| Real values listed for short columns | +9 | The model guessed `'Delivered'`, `'Cancelled'` and `'CC'`, and the data has `delivered`, `canceled` and `credit_card`. Wrong values return zero rows or NULL. |
| Column descriptions | +7 | `cid` changes with every order but `uid` identifies a person, and `ts4` is the delivery date while `ts5` is the estimate. |
| Guardrails and retry | +1 | The retry fixed a query that looked for `oid` in the customers table. |

## What still fails

| Failure type | Questions | Notes |
|---|---|---|
| `COUNT(DISTINCT x)` with `GROUP BY x` | 40 (all 4 messy runs), 104 (held-out), 49 (before descriptions) | Returns one row per group, a column of 1s, instead of one total. It runs without error, so the retry never triggers. |
| Join fan-out | 108 (held-out) | A percentage came out as 104.76% because an order with two items from the same seller was counted twice. |
| Ambiguous question | 2 | "How many customers are from SP?" The agent counted unique people (40,302) and the reference counts customer rows (41,746). Both readings are defensible. I left it as a failure. |
| Run to run variation | 21, 59 | Same prompt, different result. |

Questions like "What was our revenue last month?" have nothing to answer from, because the data ends in 2018. The agent writes a query on `current_date` and returns an empty result instead of saying so. I left the two questions of this type out of the score, because the agent cannot ask for clarification.

![Known failure: revenue last month](screenshots/known_failure.png)

A sanity check that rejects percentages above 100 would have caught question 108. I did not add it, because I would be tuning on the held-out set.

## Guardrails

- Read-only database user (`agent_ro`) with access to the `messy` schema only
- `sqlglot` validator: exactly one statement, and it must be a SELECT
- 30 second statement timeout and a 1000-row cap
- One retry where the model sees the database error message
- Daily query cap in the app

`test_guardrails.py` checks that `DROP`, `DELETE`, a two-statement query, a read from another schema, and `pg_sleep(60)` are all stopped.

Queries the validator rejects are refused, not retried. An earlier version retried them, and the model rewrote a blocked `DELETE` as a harmless `SELECT` that echoed the error text, which the log counted as a success.

![Blocked destructive query](screenshots/guardrails.png)

## Query log

The app writes every question to a `query_log` table (SQL, success, attempts, latency). `log_analysis.sql` reports error rate, retry rate and latency. "Success" there means the query ran without an error. It does not mean the answer was correct.

## Limitations

- 58 development questions and 10 held-out questions for one dataset. The questions and reference SQL were drafted with an AI assistant and reviewed by me. 4 of the 10 held-out questions started as my own.
- One model, on a free tier. Results will differ with another model.
- Olist is a clean dataset once renamed. Real company databases are larger and messier.
- Execution accuracy only. Correct answers with different column names or extra columns need the lenient scorer.
- The app is meant to run locally. It is not deployed, because a public demo would use up the free API limit.

## Project files

| File | Purpose |
|---|---|
| `load_data.py` | Loads the Olist CSVs into Postgres |
| `messy_schema.sql` | Creates the renamed views the model sees |
| `test_set.json`, `heldout_set.json` | Questions and reference SQL (58 scored, 2 clarify-type, plus 10 held-out) |
| `agent.py` | Schema prompt, model call, validation, read-only execution, retry |
| `scoring.py` | Result comparison logic |
| `evaluate.py`, `rescore.py` | Run the benchmark, and re-score saved results |
| `show_failures.py` | Print expected and generated SQL for failures |
| `load_runs.py`, `analysis.sql` | Load all runs into Postgres and compare them with SQL |
| `app.py` | Streamlit app with logging |
| `log_analysis.sql` | Analysis of the query log |
| `test_guardrails.py` | Guardrail checks |

## Run it yourself

Requires Docker, Python 3.9+, and a free Gemini API key.

```bash
# database (port 5433 avoids clashing with a local Postgres)
docker run --name sqlagent-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=olist -p 5433:5432 -d postgres:16

# download "Brazilian E-Commerce Public Dataset by Olist" from Kaggle into data/
pip3 install pandas sqlalchemy psycopg2-binary requests sqlglot streamlit
python3 load_data.py

# messy views and the read-only user
docker exec -i sqlagent-db psql -U postgres -d olist < messy_schema.sql
docker exec -i sqlagent-db psql -U postgres -d olist -c "CREATE ROLE agent_ro LOGIN PASSWORD 'agent_ro'; GRANT USAGE ON SCHEMA messy TO agent_ro; GRANT SELECT ON ALL TABLES IN SCHEMA messy TO agent_ro; ALTER ROLE agent_ro SET search_path = messy; ALTER ROLE agent_ro SET statement_timeout = '30s';"

export GEMINI_API_KEY="your-key"
python3 check_reference.py        # all reference queries should run
python3 evaluate.py baseline      # run the benchmark
python3 rescore.py baseline       # fair scoring
python3 -m streamlit run app.py   # the app
```

The Olist data is not included. Download it from Kaggle.
