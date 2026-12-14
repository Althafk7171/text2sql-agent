import datetime
import decimal
import json
import os
import sys
import time

import requests
from sqlalchemy import text

from agent import engine, generate_sql, answer

label = sys.argv[1] if len(sys.argv) > 1 else "baseline"
results_file = f"results_{label}.json"


def normalize(rows):
    """Make results comparable: round decimals, stringify dates, ignore row order."""
    out = []
    for row in rows:
        new = []
        for v in row:
            if isinstance(v, (float, decimal.Decimal)):
                v = round(float(v), 2)
            elif isinstance(v, (datetime.datetime, datetime.date)):
                v = str(v)
            new.append(v)
        out.append(tuple(new))
    return sorted(out, key=lambda r: [str(x) for x in r])


def run(sql):
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 30000"))  # stop queries after 30 sec
        return conn.execute(text(sql)).fetchall()


def run_messy(sql):
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 30000"))
        conn.execute(text("SET search_path TO messy"))
        return conn.execute(text(sql)).fetchall()


def generate_with_retry(question, tries=4):
    for attempt in range(1, tries + 1):
        try:
            return generate_sql(question)
        except requests.HTTPError as e:
            code = e.response.status_code
            if code in (429, 500, 503) and attempt < tries:
                wait = 10 * attempt
                print(f"   (Google returned {code}, waiting {wait}s)")
                time.sleep(wait)
            else:
                raise


def save(results):
    with open(results_file, "w") as f:
        json.dump(results, f, indent=2, default=str)


with open("heldout_set.json") as f:
    tests = json.load(f)

# load earlier progress; keep everything except llm_error rows
done = {}
if os.path.exists(results_file):
    with open(results_file) as f:
        for r in json.load(f):
            if r["status"] != "llm_error":
                done[r["id"]] = r
    print(f"Resuming: {len(done)} questions already done")

results = []
errors_in_a_row = 0
stopped_early = False

for t in tests:
    if t["id"] in done:
        results.append(done[t["id"]])
        continue

    row = {"id": t["id"], "difficulty": t["difficulty"], "question": t["question"]}

    if t["type"] == "clarify":
        row["status"] = "skipped"
        results.append(row)
        save(results)
        print(f"[{t['id']}] skipped")
        continue

    expected = normalize(run(t["sql"]))
    try:
        generated = generate_with_retry(t["question"])
        row["generated_sql"] = generated
        errors_in_a_row = 0
    except Exception as e:
        row["status"] = "llm_error"
        row["error"] = str(e)[:200]
        results.append(row)
        save(results)
        errors_in_a_row += 1
        print(f"[{t['id']}] llm_error")
        if errors_in_a_row >= 3:
            print("\n3 errors in a row. You have probably hit the free limit. Stopping.")
            print("Run the same command later and it will continue from here.")
            stopped_early = True
            break
        continue

    try:
        out = answer(t["question"], generated)
        row["generated_sql"] = out["sql"]
        row["attempts"] = out["attempts"]
        if out["error"]:
            raise Exception(out["error"])
        got = normalize(out["rows"])
        row["status"] = "pass" if got == expected else "wrong_result"
    except Exception as e:
        row["status"] = "sql_error"
        row["error"] = str(e).splitlines()[0]

    results.append(row)
    save(results)
    print(f"[{t['id']}] {t['difficulty']}: {row['status']}")
    time.sleep(4)  # stay under the free-tier rate limit

# summary
scored = [r for r in results if r["status"] in ("pass", "wrong_result", "sql_error")]
passed = [r for r in scored if r["status"] == "pass"]
not_scored = sum(1 for t in tests if t["type"] == "sql") - len(scored)

print("\n=== RESULTS:", label, "===")
for level in ["easy", "medium", "hard", "tricky"]:
    group = [r for r in scored if r["difficulty"] == level]
    if group:
        ok = sum(1 for r in group if r["status"] == "pass")
        print(f"{level:7} {ok}/{len(group)}  ({100 * ok / len(group):.0f}%)")
if scored:
    print(f"OVERALL {len(passed)}/{len(scored)}  ({100 * len(passed) / len(scored):.1f}%)")
print("wrong_result:", sum(r["status"] == "wrong_result" for r in results))
print("sql_error:   ", sum(r["status"] == "sql_error" for r in results))
print("not scored yet:", not_scored)
if not_scored:
    print("The overall number is NOT final until 'not scored yet' is 0.")
print(f"Saved {results_file}")
