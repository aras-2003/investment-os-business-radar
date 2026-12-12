-- Disposable signature-compatible fixtures; never install in actual environments.
CREATE SCHEMA vault;
CREATE TABLE vault.decrypted_secrets (name text NOT NULL, decrypted_secret text NOT NULL);
CREATE SCHEMA net;
CREATE TABLE net.mock_queue (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url text NOT NULL, body jsonb NOT NULL, params jsonb NOT NULL,
    headers jsonb NOT NULL, timeout_ms integer NOT NULL
);
CREATE FUNCTION net.http_post(text,jsonb,jsonb,jsonb,integer)
RETURNS bigint
LANGUAGE sql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $mock$
    INSERT INTO net.mock_queue(url,body,params,headers,timeout_ms)
    VALUES ($1,$2,$3,$4,$5) RETURNING id
$mock$;
