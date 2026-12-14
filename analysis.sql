\echo '--- 1. Accuracy by run ---'
SELECT run_label, COUNT(*) AS scored, SUM(passed::int) AS passed,
       ROUND(100.0 * AVG(passed::int), 1) AS pct
FROM eval_results
GROUP BY run_label, run_order
ORDER BY run_order;

\echo '--- 2. Accuracy by difficulty across the messy-schema runs (%) ---'
SELECT difficulty,
  ROUND(100.0 * AVG(passed::int) FILTER (WHERE run_label = 'messy_baseline')) AS baseline,
  ROUND(100.0 * AVG(passed::int) FILTER (WHERE run_label = 'exp1_values')) AS values_added,
  ROUND(100.0 * AVG(passed::int) FILTER (WHERE run_label = 'exp2_descriptions')) AS descriptions,
  ROUND(100.0 * AVG(passed::int) FILTER (WHERE run_label = 'exp3_guardrails')) AS guardrails
FROM eval_results
WHERE question_id < 100
GROUP BY difficulty
ORDER BY CASE difficulty WHEN 'easy' THEN 1 WHEN 'medium' THEN 2 WHEN 'hard' THEN 3 ELSE 4 END;

\echo '--- 3. Questions that failed in 2 or more of the 4 messy-schema runs ---'
SELECT question_id, difficulty, COUNT(*) FILTER (WHERE NOT passed) AS runs_failed,
       LEFT(question, 70) AS question
FROM eval_results
WHERE run_label IN ('messy_baseline', 'exp1_values', 'exp2_descriptions', 'exp3_guardrails')
GROUP BY question_id, difficulty, question
HAVING COUNT(*) FILTER (WHERE NOT passed) >= 2
ORDER BY runs_failed DESC, question_id;

\echo '--- 4. Questions that changed result between consecutive runs ---'
WITH x AS (
  SELECT question_id, run_label, run_order, passed,
         LAG(passed) OVER (PARTITION BY question_id ORDER BY run_order) AS prev
  FROM eval_results
  WHERE run_label IN ('messy_baseline', 'exp1_values', 'exp2_descriptions', 'exp3_guardrails')
)
SELECT run_label, question_id,
       CASE WHEN passed THEN 'fixed' ELSE 'broke' END AS change
FROM x
WHERE prev IS NOT NULL AND passed <> prev
ORDER BY run_order, change, question_id;
