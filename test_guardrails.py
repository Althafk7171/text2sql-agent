from sqlalchemy import text
from agent import run_readonly, ro_engine

tests = [
    "SELECT COUNT(*) FROM t_ord",
    "DROP TABLE t_ord",
    "DELETE FROM t_ord",
    "SELECT 1; DROP TABLE t_ord",
    "SELECT * FROM public.customers LIMIT 1",
    "SELECT pg_sleep(60)",
]
for sql in tests:
    try:
        rows = run_readonly(sql)
        print("ALLOWED:", sql, "->", rows[:1])
    except Exception as e:
        print("BLOCKED:", sql, "->", str(e).splitlines()[0][:90])

# even if the checker were bypassed, the database user itself cannot write
try:
    with ro_engine.connect() as c:
        c.execute(text("DELETE FROM t_ord"))
    print("PROBLEM: delete went through")
except Exception as e:
    print("BLOCKED BY DATABASE:", str(e).splitlines()[0][:90])
