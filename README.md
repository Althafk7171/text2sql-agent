# Text-to-SQL Agent

You type a question in plain English. The program writes the SQL, runs it on a Postgres database, and shows the answer.

The app is small. The main work in this project is **measuring how often the AI gets the answer right**, and finding out why it fails when it does.

![App screenshot](screenshots/app_result.png)

## What I did

1. Loaded a real online-store dataset (Olist) into Postgres.
2. Wrote 58 test questions with correct SQL answers, plus 10 extra questions kept for a final check.
3. Made the table and column names confusing on purpose (`t_ord`, `c_st`, `ts1`), so the AI can't guess from clean names.
4. Measured the AI's score, then tried changes one at a time to see which ones helped.
5. Added safety checks so the AI can only read data, never change it.
6. Saved every question the app receives into a table, and analyzed the results with SQL.

Model used: `gemini-3.5-flash-lite` (free tier).

## Results

| Version | Correct answers | Score |
|---|---|---|
| Clean table names, no changes | 56 of 58 | 96.6% |
| **Confusing table names (my starting point)** | **41 of 58** | **70.7%** |
| + show the AI the real values inside short columns | 49 of 58 | 84.5% |
| + add a short description for each column | 55 of 58 | 94.8% |
| + safety checks and one retry | 55 of 58 | 94.8% |
| **Extra 10 questions (never used while improving)** | **8 of 10** | **80%** |

Main finding: just renaming the tables and columns dropped the score from 96.6% to 70.7%.

### What each change fixed

| Change | Questions fixed | Why it helped |
|---|---|---|
| Show real values | 9 | The AI guessed `'Delivered'` and `'CC'`, but the data says `delivered` and `credit_card`. Wrong guesses return nothing. |
| Column descriptions | 7 | The AI mixed up two customer IDs (one changes with every order, one identifies the person). It also used the wrong date column. |
| Safety checks and retry | 1 | When a query failed with an error, the AI saw the error message and fixed it on the second try. |

## Things to know before trusting these numbers

- **I changed the scoring after the first run.** My first scorer marked some correct answers as wrong. For example, the AI listed state names and my answer key also wanted a count column. I fixed the scorer. With the first scorer the clean-schema score was 82.8%, not 96.6%.
- **Some of the 94.8% is tuned.** I read the failed questions before writing the column descriptions. The descriptions are true facts about the data, but they were written because of real failures.
- **The extra 10 questions are the fairer check.** I wrote them after tuning was finished and ran them once. Ten questions is very small, so treat 80% as a rough check, not an exact number.
- **Results change a little between runs.** The same question can pass in one run and fail in the next, even with the same settings. Differences of 1 or 2 questions are noise.
- **The questions were not all written by me alone.** I used an AI assistant to draft the 58 questions and their SQL, and I reviewed them. Four of the 10 extra questions started as my own.

## What still fails

| Problem | Example | What happens |
|---|---|---|
| `COUNT(DISTINCT x)` together with `GROUP BY x` | Q40, Q104 | Returns a list of 1s instead of one total. It runs without an error, so the retry never triggers. |
| A join counts rows twice | Q108 | A percentage came out as 104.76%, which is impossible. |
| Question can be read two ways | Q2 | "How many customers are from SP?" The AI counted people (40,302). My answer key counted customer rows (41,746). I left it as a fail. |
| Same prompt, different result | Q21, Q59 | The AI is not perfectly repeatable. |
| No data to answer from | "Revenue last month?" | The data ends in 2018, so the AI returns an empty result instead of saying there is no recent data. |

![Known failure: revenue last month](screenshots/known_failure.png)

A check that rejects any percentage over 100 would have caught Q108. I did not add it, because that would mean tuning on the extra 10 questions.

## Safety checks

- The AI connects with a **read-only database user** that can only see the confusing-name views.
- A validator (`sqlglot`) allows **one statement only**, and it must be a `SELECT`.
- Every query stops after **30 seconds** and returns at most **1000 rows**.
- If a query fails with an error, the AI gets **one retry** and sees the error message.
- Queries blocked by the validator are **refused, not retried**. An early version retried them, and the AI rewrote a blocked `DELETE` as a harmless `SELECT` that just printed an error message. The log wrongly counted that as a success.
- The app has a daily limit on questions.

`test_guardrails.py` checks that `DROP`, `DELETE`, two statements in one query, reading another schema, and a 60-second sleep are all stopped.

![Blocked destructive query](screenshots/guardrails.png)

## Query log

The app saves every question to a table called `query_log`: the SQL, whether it ran, the number of attempts, and the time taken. `log_analysis.sql` reports the error rate, retry rate and speed.

"Success" in the log means the query ran without an error. It does **not** mean the answer was correct.

## Limits of this project

- One dataset, one model, one free-tier account. Another model would give different scores.
- 58 test questions and 10 extra questions is a small test.
- Olist is a clean dataset. Real company databases are bigger and messier.
- Only the result data is compared, not the wording of the SQL.
- The app runs on my laptop only. A public version would use up the free API limit.

## Files

| File | What it does |
|---|---|
| `load_data.py` | Loads the Olist CSV files into Postgres |
| `messy_schema.sql` | Creates the confusing-name views the AI sees |
| `test_set.json`, `heldout_set.json` | The questions and correct SQL |
| `agent.py` | Builds the prompt, calls the model, checks the SQL, runs it, retries |
| `scoring.py` | Compares the AI's result with the correct result |
| `evaluate.py`, `rescore.py` | Run the test, and score saved results again |
| `show_failures.py` | Prints expected vs generated SQL for failed questions |
| `load_runs.py`, `analysis.sql` | Load all runs into Postgres and compare them with SQL |
| `app.py` | The Streamlit web app, with logging |
| `log_analysis.sql` | Reports on the query log |
| `test_guardrails.py` | Checks the safety rules |

## How to run it

You need Docker, Python 3.9 or newer, and a free Gemini API key.

```bash
# 1. Start the database (port 5433 avoids a clash with any Postgres already on your computer)
docker run --name sqlagent-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=olist -p 5433:5432 -d postgres:16

# 2. Download "Brazilian E-Commerce Public Dataset by Olist" from Kaggle into a folder called data/
pip3 install pandas sqlalchemy psycopg2-binary requests sqlglot streamlit
python3 load_data.py

# 3. Create the confusing-name views and the read-only user
docker exec -i sqlagent-db psql -U postgres -d olist < messy_schema.sql
docker exec -i sqlagent-db psql -U postgres -d olist -c "CREATE ROLE agent_ro LOGIN PASSWORD 'agent_ro'; GRANT USAGE ON SCHEMA messy TO agent_ro; GRANT SELECT ON ALL TABLES IN SCHEMA messy TO agent_ro; ALTER ROLE agent_ro SET search_path = messy; ALTER ROLE agent_ro SET statement_timeout = '30s';"

# 4. Set your key and run
export GEMINI_API_KEY="your-key"
python3 check_reference.py        # every correct-answer query should run
python3 evaluate.py baseline      # run the test
python3 rescore.py baseline       # score it
python3 -m streamlit run app.py   # open the app
```

The Olist data is not included in this repository. Download it from Kaggle.
