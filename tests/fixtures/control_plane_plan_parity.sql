-- Exhaustive three-valued boolean matrix; no clock, database reads or runtime effects.
DO $test$
DECLARE
    state record;
    expected text;
    actual text;
    checked integer := 0;
    signature text := 'investment_os_internal.br_control_plan_next_action_v1'
        || '(boolean,boolean,boolean,boolean,boolean)';
BEGIN
    FOR state IN
        SELECT e.v AS enabled, a.v AS authorized, d.v AS due, p.v AS pending, s.v AS slot_used
        FROM (VALUES (true), (false), (NULL::boolean)) e(v)
        CROSS JOIN (VALUES (true), (false), (NULL::boolean)) a(v)
        CROSS JOIN (VALUES (true), (false), (NULL::boolean)) d(v)
        CROSS JOIN (VALUES (true), (false), (NULL::boolean)) p(v)
        CROSS JOIN (VALUES (true), (false), (NULL::boolean)) s(v)
    LOOP
        expected := CASE
            WHEN state.enabled IS NULL OR state.authorized IS NULL OR state.due IS NULL
              OR state.pending IS NULL OR state.slot_used IS NULL THEN 'BLOCKED_INVALID_STATE'
            WHEN NOT state.authorized THEN 'BLOCKED_AUTHORIZATION'
            WHEN state.pending THEN 'FINALIZE'
            WHEN NOT state.enabled THEN 'DISABLED'
            WHEN NOT state.due THEN 'NOT_DUE'
            WHEN state.slot_used THEN 'SLOT_USED'
            ELSE 'DISPATCH'
        END;
        actual := investment_os_internal.br_control_plan_next_action_v1(
            state.enabled, state.authorized, state.due, state.pending, state.slot_used);
        IF actual IS DISTINCT FROM expected THEN RAISE EXCEPTION 'CONTROL_PLAN_MATRIX'; END IF;
        IF actual = 'DISPATCH' AND
            (NOT state.authorized OR NOT state.enabled OR NOT state.due OR state.pending OR state.slot_used)
        THEN RAISE EXCEPTION 'CONTROL_PLAN_UNSAFE_DISPATCH'; END IF;
        checked := checked + 1;
    END LOOP;
    IF checked <> 243 THEN RAISE EXCEPTION 'CONTROL_PLAN_COVERAGE'; END IF;
    IF has_function_privilege('anon',signature,'EXECUTE')
       OR has_function_privilege('authenticated',signature,'EXECUTE')
    THEN RAISE EXCEPTION 'CONTROL_PLAN_ACL'; END IF;
END;
$test$;
