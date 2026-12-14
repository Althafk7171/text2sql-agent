import json
from sqlalchemy import create_engine, text

engine = create_engine("postgresql+psycopg2://postgres:postgres@localhost:5433/olist")

with open("heldout_set.json") as f:
    tests = json.load(f)

errors = 0
with engine.connect() as conn:
    for t in tests:
        if t["sql"] is None:
            print(f"[{t['id']}] SKIPPED (clarify question)")
            continue
        try:
            rows = conn.execute(text(t["sql"])).fetchall()
            print(f"[{t['id']}] {t['difficulty']} OK, {len(rows)} rows, first: {rows[:2]}")
        except Exception as e:
            errors += 1
            conn.rollback()
            print(f"[{t['id']}] ERROR: {str(e).splitlines()[0]}")

print(f"\nDone. Errors: {errors}")
