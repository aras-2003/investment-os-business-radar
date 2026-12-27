-- Synthetic prior smoke run, created before the new reservation trigger.
INSERT INTO radar_runtime.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,finished_at,requests,
    due_ids,original_due_ids,parsed)
VALUES('SMOKE-P07-LEGACY','SMOKE','SMOKE_PASS',now()-interval '1 day',
    now()-interval '1 day',now()-interval '23 hours','[]','{}',NULL,'[{"date":"2024-01-12"}]');
