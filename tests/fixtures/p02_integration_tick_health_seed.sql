-- Synthetic legacy row seeded before the new reservation trigger is installed.
INSERT INTO pg_temp.etfiq_fetch_log(run_key,mode,status,slot_at,dispatched_at,finished_at,requests,
    due_ids,original_due_ids,archive_attempts,archived_at)
VALUES('AUTO-ETFIQ-20240101-0800','DUE','SKIPPED',now()-interval '1 day',
    now()-interval '1 day',now()-interval '3 minutes','[]','{}','{}',1,now());
