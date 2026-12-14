import os
import sys
import requests
from sqlalchemy import create_engine, text

engine = create_engine("postgresql+psycopg2://postgres:postgres@localhost:5433/olist")

MODEL = "gemini-3.5-flash-lite"
API_KEY = os.environ["GEMINI_API_KEY"]
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


def get_schema():
    """Read table and column names from the database and format them as text."""
    query = text("""
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'messy'
        ORDER BY table_name, ordinal_position
    """)
    tables = {}
    with engine.connect() as conn:
        for table, column, dtype in conn.execute(query):
            tables.setdefault(table, []).append(f"{column} {dtype}")
    return "\n".join(f"{t}({', '.join(cols)})" for t, cols in tables.items())


USE_DESCRIPTIONS = True

DESCRIPTIONS = {
    "t_ord.oid": "unique order id",
    "t_ord.cid": "customer id for this order only; the same person gets a new cid on every order",
    "t_ord.st": "order status",
    "t_ord.ts1": "purchase timestamp: when the order was placed",
    "t_ord.ts2": "payment approval timestamp",
    "t_ord.ts3": "date the order was handed to the carrier",
    "t_ord.ts4": "actual date the customer received the order",
    "t_ord.ts5": "estimated delivery date promised to the customer",
    "t_cust.cid": "joins to t_ord.cid",
    "t_cust.uid": "unique person id; stays the same across all orders by that person",
    "t_cust.city": "customer city; names are lowercase without accents",
    "t_cust.c_st": "customer state code",
    "t_itm.oid": "order id",
    "t_itm.seq": "item number within the order",
    "t_itm.pid": "product id",
    "t_itm.sid": "seller id",
    "t_itm.dt": "seller shipping deadline",
    "t_itm.amt": "item price excluding shipping",
    "t_itm.fv": "shipping cost for the item",
    "t_pay.oid": "order id",
    "t_pay.seq": "payment number within the order; one order can have several payments",
    "t_pay.ptype": "payment method",
    "t_pay.inst": "number of installments",
    "t_pay.val": "payment amount",
    "t_rev.oid": "order id",
    "t_rev.score": "review score from 1 to 5",
    "t_rev.cdt": "review creation date",
    "t_rev.adt": "review answer timestamp",
    "t_prod.pid": "product id",
    "t_prod.cat": "product category name in Portuguese; joins to t_cat.cat",
    "t_prod.nl": "length of the product name in characters",
    "t_prod.dl": "length of the product description in characters",
    "t_prod.ph": "number of product photos",
    "t_prod.w": "weight in grams",
    "t_prod.l": "length in cm",
    "t_prod.h": "height in cm",
    "t_prod.wd": "width in cm",
    "t_sel.sid": "seller id",
    "t_sel.city": "seller city",
    "t_sel.s_st": "seller state code",
    "t_cat.cat": "category name in Portuguese",
    "t_cat.cat_en": "category name in English",
}

USE_SAMPLE_VALUES = True


def get_schema_with_values(max_distinct=30):
    cols_q = text("""
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'messy'
        ORDER BY table_name, ordinal_position
    """)
    lines = {}
    with engine.connect() as conn:
        cols = conn.execute(cols_q).fetchall()
        for table, column, dtype in cols:
            desc = f"{column} {dtype}"
            if USE_SAMPLE_VALUES and dtype == "text":
                q = text(f"SELECT DISTINCT {column} FROM messy.{table} WHERE {column} IS NOT NULL LIMIT {max_distinct + 1}")
                vals = [r[0] for r in conn.execute(q)]
                if 0 < len(vals) <= max_distinct:
                    desc += " (values: " + ", ".join(sorted(str(v) for v in vals)) + ")"
            if USE_DESCRIPTIONS and f"{table}.{column}" in DESCRIPTIONS:
                desc += " [" + DESCRIPTIONS[f"{table}.{column}"] + "]"
            lines.setdefault(table, []).append(desc)
    return "\n".join(f"{t}({', '.join(c)})" for t, c in lines.items())


SCHEMA = get_schema_with_values()

SYSTEM_PROMPT = f"""You write PostgreSQL queries for this database.

Schema:
{SCHEMA}

Return only the SQL query. No explanation, no markdown."""


def _call_llm_once(question):
    """The only function that talks to the model. Swap providers here."""
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": question}]}],
        "generationConfig": {"temperature": 0},
    }
    r = requests.post(URL, json=body, headers={"x-goog-api-key": API_KEY}, timeout=60)
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def generate_sql(question):
    sql = call_llm(question).strip()
    # remove markdown fences if the model adds them anyway
    sql = sql.replace("```sql", "").replace("```", "").strip()
    return sql


def run_sql(sql):
    with engine.connect() as conn:
        conn.execute(text("SET search_path TO messy"))
        return conn.execute(text(sql)).fetchall()


import time

import sqlglot
from sqlglot import exp

ro_engine = create_engine("postgresql+psycopg2://agent_ro:agent_ro@localhost:5433/olist")
MAX_ROWS = 1000


def call_llm(question, tries=4):
    """Calls the model, waiting and retrying when Google says 429, 500 or 503."""
    for attempt in range(1, tries + 1):
        try:
            return _call_llm_once(question)
        except requests.HTTPError as e:
            code = e.response.status_code
            if code in (429, 500, 503) and attempt < tries:
                time.sleep(10 * attempt)
            else:
                raise


def validate_sql(sql):
    """Guardrail: exactly one statement, and it must be a read-only query."""
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except Exception as e:
        raise ValueError("could not parse SQL: " + str(e)[:100])
    statements = [x for x in statements if x is not None]
    if len(statements) != 1:
        raise ValueError("exactly one statement is allowed")
    if not isinstance(statements[0], (exp.Select, exp.Union, exp.Except, exp.Intersect)):
        raise ValueError("only SELECT queries are allowed")


def run_readonly(sql):
    """Validate, then run as the read-only user. Timeout comes from the role."""
    validate_sql(sql)
    with ro_engine.connect() as conn:
        result = conn.execute(text(sql))
        return result.fetchmany(MAX_ROWS)


def fix_sql(question, bad_sql, error):
    """Ask the model to repair a query, showing it the error."""
    prompt = (
        f"{question}\n\nYour previous query:\n{bad_sql}\n\n"
        f"It failed with this error:\n{error}\n\nReturn a corrected query."
    )
    sql = call_llm(prompt).strip()
    return sql.replace("```sql", "").replace("```", "").strip()


def answer(question, sql=None):
    """Full pipeline: generate, validate, run read-only, retry once on error."""
    if sql is None:
        sql = generate_sql(question)
    try:
        return {"sql": sql, "rows": run_readonly(sql), "error": None, "attempts": 1}
    except ValueError as e:
        # blocked by the validator: refuse, do not ask the model to rewrite it
        return {"sql": sql, "rows": None, "error": "Blocked: " + str(e), "attempts": 1}
    except Exception as e:
        error = str(e).splitlines()[0]
    sql2 = fix_sql(question, sql, error)
    try:
        return {"sql": sql2, "rows": run_readonly(sql2), "error": None, "attempts": 2}
    except Exception as e:
        return {"sql": sql2, "rows": None, "error": str(e).splitlines()[0], "attempts": 2}


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How many orders are in the database?"
    sql = generate_sql(question)
    print("SQL:\n" + sql + "\n")
    try:
        rows = run_sql(sql)
        print(f"Rows: {len(rows)}")
        print(rows[:5])
    except Exception as e:
        print("ERROR:", str(e).splitlines()[0])
