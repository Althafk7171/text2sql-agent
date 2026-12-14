import json
import sys

from sqlalchemy import text

from agent import engine
from scoring import compare

label = sys.argv[1] if len(sys.argv) > 1 else "baseline"

with open("heldout_set.json") as f:
    tests = {t["id"]: t for t in json.load(f)}
with open(f"results_{label}.json") as f:
    results = json.load(f)


def run(sql):
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 30000"))
        return conn.execute(text(sql)).fetchall()


def run_messy(sql):
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 30000"))
        conn.execute(text("SET search_path TO messy"))
        return conn.execute(text(sql)).fetchall()


verdicts = {}
for r in results:
    if r["status"] in ("skipped", "llm_error"):
        continue
    t = tests[r["id"]]
    refs = [t["sql"]] + t.get("alt_sql", [])
    try:
        got = run_messy(r["generated_sql"])
    except Exception:
        verdicts[r["id"]] = ("error", r["difficulty"])
        continue
    verdict = "wrong"
    for ref in refs:
        v = compare(run(ref), got)
        if v != "wrong":
            verdict = v
            break
    verdicts[r["id"]] = (verdict, r["difficulty"])

print(f"=== RESCORED: {label} ===")
total_ok = 0
for level in ["easy", "medium", "hard", "tricky"]:
    group = [v for v, d in verdicts.values() if d == level]
    ok = sum(1 for v in group if v in ("exact", "subset"))
    total_ok += ok
    if group:
        print(f"{level:7} {ok}/{len(group)}  ({100 * ok / len(group):.0f}%)")
n = len(verdicts)
print(f"OVERALL {total_ok}/{n}  ({100 * total_ok / n:.1f}%)")
print("exact:", sum(v == "exact" for v, _ in verdicts.values()),
      "| subset:", sum(v == "subset" for v, _ in verdicts.values()),
      "| wrong:", sum(v == "wrong" for v, _ in verdicts.values()),
      "| error:", sum(v == "error" for v, _ in verdicts.values()))
print("subset ids (review these by hand):", [i for i, (v, _) in verdicts.items() if v == "subset"])
print("wrong ids:", [i for i, (v, _) in verdicts.items() if v in ("wrong", "error")])
