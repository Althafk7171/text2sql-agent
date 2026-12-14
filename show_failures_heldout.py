import json
import sys

from sqlalchemy import text

from agent import engine
from scoring import compare

label = sys.argv[1]
tests = {t["id"]: t for t in json.load(open("heldout_set.json"))}
results = json.load(open(f"results_{label}.json"))


def run(sql, schema="public"):
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 30000"))
        conn.execute(text(f"SET search_path TO {schema}"))
        return conn.execute(text(sql)).fetchall()


for r in results:
    if r["status"] in ("skipped", "llm_error"):
        continue
    t = tests[r["id"]]
    refs = [t["sql"]] + t.get("alt_sql", [])
    got, err = None, ""
    try:
        got = run(r["generated_sql"], "messy")
    except Exception as e:
        err = str(e).splitlines()[0]
    ok = got is not None and any(compare(run(ref), got) != "wrong" for ref in refs)
    if not ok:
        print("=" * 60)
        print(f"[{r['id']}] {r['question']}")
        print("EXPECTED:", run(t["sql"])[:3])
        print("GENERATED SQL:", " ".join(r["generated_sql"].split()))
        print("GENERATED RESULT:", got[:3] if got is not None else "ERROR " + err)
