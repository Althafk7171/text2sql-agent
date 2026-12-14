import time

import pandas as pd
import streamlit as st
from sqlalchemy import text

from agent import answer, engine

DAILY_CAP = 100  # protects your free API limit

st.set_page_config(page_title="Text-to-SQL Agent", layout="wide")
st.title("Text-to-SQL Agent")
st.caption(
    "Ask a question about the Olist e-commerce database in plain English. "
    "The model sees a deliberately messy schema (t_ord, c_st, ts1...) and writes the SQL. "
    "Queries run through a validator and a read-only database user."
)

with engine.begin() as conn:
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS query_log (
            id serial PRIMARY KEY,
            created_at timestamp DEFAULT now(),
            question text,
            generated_sql text,
            success boolean,
            error text,
            attempts int,
            row_count int,
            latency_ms int
        )
    """))


def log_query(question, sql, success, error, attempts, row_count, latency_ms):
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO query_log
            (question, generated_sql, success, error, attempts, row_count, latency_ms)
            VALUES (:q, :s, :ok, :e, :a, :r, :l)
        """), {"q": question, "s": sql, "ok": success, "e": error,
               "a": attempts, "r": row_count, "l": latency_ms})


def queries_today():
    with engine.connect() as conn:
        return conn.execute(text(
            "SELECT COUNT(*) FROM query_log WHERE created_at::date = CURRENT_DATE"
        )).scalar()


question = st.text_input(
    "Your question",
    placeholder="Which 5 product categories sold the most items?",
)

if st.button("Run") and question.strip():
    question = question.strip()
    if queries_today() >= DAILY_CAP:
        st.error("Daily query limit reached. Try again tomorrow.")
        st.stop()

    start = time.time()
    try:
        out = answer(question)
    except Exception as e:
        log_query(question, None, False, str(e)[:200], 0, None, int((time.time() - start) * 1000))
        st.error("The model call failed, probably the free-tier limit. Try again later.")
        st.stop()
    latency = int((time.time() - start) * 1000)

    rows = out["rows"]
    log_query(question, out["sql"], out["error"] is None, out["error"],
              out["attempts"], len(rows) if rows is not None else None, latency)

    st.subheader("Generated SQL")
    st.code(out["sql"], language="sql")
    if out["attempts"] == 2 and out["error"] is None:
        st.info("The first attempt failed, so the agent fixed the query using the error message.")

    if out["error"]:
        st.error("The query failed: " + out["error"])
    elif not rows:
        st.warning("The query ran but returned no rows.")
    else:
        df = pd.DataFrame([dict(r._mapping) for r in rows])
        for col in df.columns:
            if df[col].dtype == object:
                try:
                    df[col] = pd.to_numeric(df[col])
                except (ValueError, TypeError):
                    pass
        st.subheader(f"Result ({len(df)} rows, {latency / 1000:.1f}s)")
        st.dataframe(df, use_container_width=True)
        if len(df.columns) >= 2 and 2 <= len(df) <= 40 and pd.api.types.is_numeric_dtype(df.iloc[:, 1]):
            st.bar_chart(df.set_index(df.columns[0])[df.columns[1]])

with st.expander("Last 10 logged queries"):
    with engine.connect() as conn:
        log_df = pd.read_sql(text(
            "SELECT created_at, question, success, attempts, latency_ms "
            "FROM query_log ORDER BY id DESC LIMIT 10"), conn)
    st.dataframe(log_df, use_container_width=True)
