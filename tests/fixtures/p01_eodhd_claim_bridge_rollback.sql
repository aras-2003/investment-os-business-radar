-- Exact TEST bridge rollback. No CASCADE, no changes to shared schema or other grants.
DROP FUNCTION public.br_worker_claim_eodhd_v1(uuid,text);
DROP FUNCTION br_worker_private.claim_eodhd_v1(uuid,text);
