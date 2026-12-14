\echo '--- 1. Overall: queries, execution success rate, retry rate, latency ---'
SELECT COUNT(*) AS queries,
       ROUND(100.0 * AVG(success::int), 1) AS pct_ran_without_error,
       ROUND(100.0 * AVG((attempts = 2)::int), 1) AS pct_needed_retry,
       ROUND(AVG(latency_ms)) AS avg_latency_ms,
       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY latency_ms) AS p90_latency_ms
FROM query_log;

\echo '--- 2. Queries per day ---'
SELECT created_at::date AS day, COUNT(*) AS queries,
       SUM((NOT success)::int) AS failed
FROM query_log
GROUP BY 1
ORDER BY 1;

\echo '--- 3. Failed queries and their errors ---'
SELECT id, LEFT(question, 45) AS question, LEFT(error, 60) AS error
FROM query_log
WHERE NOT success
ORDER BY id;

\echo '--- 4. Slowest 5 queries ---'
SELECT id, latency_ms, LEFT(question, 50) AS question
FROM query_log
ORDER BY latency_ms DESC
LIMIT 5;
