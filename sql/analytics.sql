-- Latest real dataset with counts by elapsed hour
WITH latest AS (
    SELECT dataset FROM datasets WHERE namespace = 'real' ORDER BY created_at DESC LIMIT 1
)
SELECT hour, transactions, amount, frauds,
       round(100.0 * frauds / nullif(transactions, 0), 4) AS fraud_pct
FROM hourly JOIN latest USING (dataset)
ORDER BY hour;

-- Confirm each approved batch has unique transactions
SELECT d.namespace, t.algorithm, t.version, r.experiment,
       count(*) AS reviewed, count(DISTINCT q.transaction_id) AS unique_ids,
       sum(q.is_fraud::int) AS detected, r.metrics->>'missed' AS missed
FROM releases r JOIN datasets d USING (dataset)
JOIN training t ON t.run_id = r.run_id
JOIN review_queue q ON q.experiment = r.experiment
WHERE r.state = 'APPROVED'
GROUP BY d.namespace, t.algorithm, t.version, r.experiment;

-- Resolve dataset and experiment references for a Prefect run
SELECT recorded_at, flow_run_id, namespace, stage, status,
       details->>'dataset' AS dataset, details->>'experiment' AS experiment
FROM audit ORDER BY recorded_at DESC LIMIT 20;
