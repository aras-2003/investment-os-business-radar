CREATE FUNCTION public.decision_radar_warsaw_slot_v1(p_time timestamptz,p_direction text)
RETURNS timestamptz LANGUAGE sql IMMUTABLE STRICT SET search_path=''
AS $fixture$
    WITH x AS (SELECT p_time AT TIME ZONE 'Europe/Warsaw' AS t)
    SELECT (CASE WHEN p_direction='CEIL' THEN
        CASE WHEN t::time<=time '08:00' THEN t::date+time '08:00'
             WHEN t::time<=time '20:00' THEN t::date+time '20:00'
             ELSE (t::date+1)+time '08:00' END
        WHEN p_direction='FLOOR' THEN
        CASE WHEN t::time>=time '20:00' THEN t::date+time '20:00'
             WHEN t::time>=time '08:00' THEN t::date+time '08:00'
             ELSE (t::date-1)+time '20:00' END END) AT TIME ZONE 'Europe/Warsaw'
    FROM x
$fixture$;
