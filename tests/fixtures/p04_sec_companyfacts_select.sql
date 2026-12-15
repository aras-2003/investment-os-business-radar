-- Synthetic exact accession and period fixture; no real source payload.
DO $test$
DECLARE
    row_value jsonb := '{"accn":"0000123456-26-000001","start":"2026-07-01","end":"2026-09-30",
        "filed":"2026-10-20","form":"10-Q","val":12000000}';
    c record;
    body text;
    result jsonb;
    checked integer := 0;
BEGIN
    FOR c IN SELECT * FROM (VALUES
        ('revenue','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value),'MATCHED_NOT_ADMITTED',12::numeric,0),
        ('duplicate','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value,row_value),'MATCHED_NOT_ADMITTED',12,0),
        ('conflict','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value,row_value||'{"val":13000000}'),'CONFLICT',NULL,0),
        ('amendment','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value,row_value||'{"accn":"0000123456-26-000002","val":13000000}'),
            'MATCHED_NOT_ADMITTED',12,0),
        ('period','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value||'{"start":"2026-01-01"}'),'MISSING',NULL,0),
        ('form','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value||'{"form":"10-K"}'),'MISSING',NULL,0),
        ('filing','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value||'{"filed":"2026-10-21"}'),'MISSING',NULL,0),
        ('unit','DR_SCOPE_REVENUE','Revenues','EUR',jsonb_build_array(row_value),'MISSING',NULL,0),
        ('shape','DR_SCOPE_REVENUE','Revenues','USD',row_value,'INVALID_SHAPE',NULL,0),
        ('value','DR_SCOPE_REVENUE','Revenues','USD',
            jsonb_build_array(row_value,row_value||'{"val":"12"}'),'INVALID_VALUE',NULL,0),
        ('tag','DR_SCOPE_REVENUE','CustomTag','USD',jsonb_build_array(row_value),'UNAPPROVED_MAPPING',NULL,0),
        ('pit','DR_SCOPE_REVENUE','Revenues','USD',jsonb_build_array(row_value),'NOT_AVAILABLE_AS_OF',NULL,2),
        ('capex','DR_SCOPE_CAPEX_CASH_SIGNED','PaymentsToAcquirePropertyPlantAndEquipment','USD',
            jsonb_build_array(row_value),'MATCHED_NOT_ADMITTED',-12,0),
        ('negative_capex','DR_SCOPE_CAPEX_CASH_SIGNED','PaymentsToAcquirePropertyPlantAndEquipment','USD',
            jsonb_build_array(row_value||'{"val":-12000000}'),'INVALID_VALUE',NULL,0),
        ('eps','DR_SCOPE_EPS_DILUTED','EarningsPerShareDiluted','USD/shares',
            jsonb_build_array(row_value||'{"val":1.25}'),'MATCHED_NOT_ADMITTED',1.25,0),
        ('ebit','DR_SCOPE_EBIT','OperatingIncomeLoss','USD',
            jsonb_build_array(row_value),'MATCHED_NOT_ADMITTED',12,0),
        ('net','DR_SCOPE_NET_INCOME','NetIncomeLoss','USD',
            jsonb_build_array(row_value),'MATCHED_NOT_ADMITTED',12,0),
        ('ocf','DR_SCOPE_OCF','NetCashProvidedByUsedInOperatingActivities','USD',
            jsonb_build_array(row_value),'MATCHED_NOT_ADMITTED',12,0),
        ('revenue_alt','DR_SCOPE_REVENUE','RevenueFromContractWithCustomerExcludingAssessedTax','USD',
            jsonb_build_array(row_value),'MATCHED_NOT_ADMITTED',12,0)
    ) v(name,indicator,tag,unit,rows,expected_status,expected_value,shift_days)
    LOOP
        body := jsonb_build_object('cik',123456,'facts',jsonb_build_object('us-gaap',
            jsonb_build_object(c.tag,jsonb_build_object('units',jsonb_build_object(c.unit,c.rows)))))::text;
        result := investment_os_internal.br_silver_sec_companyfacts_select_v1(
            body,encode(sha256(convert_to(body,'UTF8')),'hex'),'0000123456',c.indicator,c.tag,
            '0000123456-26-000001','2026-07-01','2026-09-30','2026-10-20','10-Q',
            timestamptz '2026-10-21 12:00:00+00',
            timestamptz '2026-10-22 12:00:00+00'-make_interval(days=>c.shift_days));
        IF result->>'status' IS DISTINCT FROM c.expected_status
            OR (result->>'value')::numeric IS DISTINCT FROM c.expected_value THEN
            RAISE EXCEPTION 'Selection mismatch: % %',c.name,result;
        END IF;
        IF result IS DISTINCT FROM investment_os_internal.br_silver_sec_companyfacts_select_v1(
            body,encode(sha256(convert_to(body,'UTF8')),'hex'),'0000123456',c.indicator,c.tag,
            '0000123456-26-000001','2026-07-01','2026-09-30','2026-10-20','10-Q',
            timestamptz '2026-10-21 12:00:00+00',
            timestamptz '2026-10-22 12:00:00+00'-make_interval(days=>c.shift_days)) THEN
            RAISE EXCEPTION 'Replay mismatch: %',c.name;
        END IF;
        checked := checked+1;
    END LOOP;
    IF checked<>19 THEN
        RAISE EXCEPTION 'Incomplete fixture';
    END IF;
END;
$test$;
