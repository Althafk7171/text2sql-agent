import json
import os

from sqlalchemy import text

from agent import engine
from scoring import compare

tests = {}
for fn in ["test_set.json", "heldout_set.json"]:
    for t in json.load(open(fn)):
        tests[t["id"]] = t

# label, schema the generated SQL ran on
RUNS = [
    ("baseline", "public"),
    ("messy_baseline", "messy"),
    ("exp1_values", "messy"),
    ("exp2_descriptions", "messy"),
    ("exp3_guardrails", "messy"),
    ("heldout", "messy"),
]


def run(sql, schema):
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 30000"))
        conn.execute(text(f"SET search_path TO {schema}"))
        return conn.execute(text(sql)).fetchall()


with engine.begin() as conn:
    conn.execute(text("DROP TABLE IF EXISTS eval_results"))
    conn.execute(text("""
        CREATE TABLE eval_results (
            run_label text,
            run_order int,
            schema_used text,
            question_id int,
            difficulty text,
            question text,
            generated_sql text,
            verdict text,
            passed boolean,
            attempts int
        )
    """))

for order, (label, schema) in enumerate(RUNS, start=1):
    path = f"results_{label}.json"
    if not os.path.exists(path):
        print(f"skipping {label}: {path} not found")
        continue
    rows = []
    for r in json.load(open(path)):
        if r["status"] in ("skipped", "llm_error") or "generated_sql" not in r:
            continue
        t = tests[r["id"]]
        refs = [t["sql"]] + t.get("alt_sql", [])
        try:
            got = run(r["generated_sql"], schema)
            verdict = "wrong"
            for ref in refs:
                v = compare(run(ref, "public"), got)
                if v != "wrong":
                    verdict = v
                    break
        except Exception:
            verdict = "error"
        rows.append({
            "run_label": label, "run_order": order, "schema_used": schema,
            "question_id": r["id"], "difficulty": r["difficulty"],
            "question": r["question"], "generated_sql": r["generated_sql"],
            "verdict": verdict, "passed": verdict in ("exact", "subset"),
            "attempts": r.get("attempts", 1),
        })
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO eval_results VALUES
            (:run_label, :run_order, :schema_used, :question_id, :difficulty,
             :question, :generated_sql, :verdict, :passed, :attempts)
        """), rows)
    print(f"loaded {label}: {len(rows)} rows")
