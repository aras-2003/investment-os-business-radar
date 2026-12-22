"""TEST-only adaptation of the non-admitted eight-route cutover candidate.

This module provides no deployment authority. The caller must execute only
against the explicitly bound, isolated TEST project and always roll back.
"""

import re

from scripts.eodhd_all_atomic_cutover_candidate import Cutover, make_candidate

PRODUCTION_REF = "tywxkbbrgjpiqzgzqqoy"
REF = re.compile(r"[a-z0-9]{20}")


def make_test_candidate(*, test_project_ref, **kwargs):
    """Change only the gateway target guard for an isolated TEST rehearsal."""
    if not isinstance(test_project_ref, str) or not REF.fullmatch(test_project_ref):
        raise ValueError("Invalid TEST project reference")
    if test_project_ref == PRODUCTION_REF:
        raise ValueError("TEST project must differ from production")
    plan = make_candidate(**kwargs)
    production_guard = f"IF url IS DISTINCT FROM 'https://{PRODUCTION_REF}.supabase.co'"
    test_guard = f"IF url IS DISTINCT FROM 'https://{test_project_ref}.supabase.co'"
    if plan.forward.count(production_guard) != 1 or production_guard in plan.inverse:
        raise ValueError("Unexpected production target guard")
    return Cutover(plan.forward.replace(production_guard, test_guard, 1), plan.inverse)


def rollback_rehearsal(*, test_project_ref, **kwargs):
    """Build the two-direction TEST rehearsal with a mandatory final rollback.

    The execution transport must independently bind to the TEST project and
    stop on the first SQL error. This function is not a connection verifier.
    """
    plan = make_test_candidate(test_project_ref=test_project_ref, **kwargs)
    sql = plan.forward + plan.inverse
    if not sql.startswith("BEGIN;\n") or re.search(
        r"\b(?:COMMIT|ROLLBACK|ABORT|END\s+TRANSACTION|START\s+TRANSACTION|"
        r"PREPARE\s+TRANSACTION)\b",
        sql,
        re.IGNORECASE,
    ):
        raise ValueError("Unexpected TEST transaction boundary")
    return sql + "ROLLBACK;\n"
