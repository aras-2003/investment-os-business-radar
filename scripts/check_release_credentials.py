"""Check required protected environment credentials without logging values."""

import re
import ssl


def credential_errors(environ):
    errors = []
    host = environ.get("BR_PROD_DB_HOST", "")
    if not re.fullmatch(r"aws-[0-9]+-[a-z0-9-]+\.pooler\.supabase\.com", host):
        errors.append("DB_HOST_MISSING_OR_INVALID")
    if not environ.get("BR_PROD_DB_PASSWORD", "").strip():
        errors.append("DB_PASSWORD_MISSING")
    certificate = environ.get("BR_PROD_DB_CA", "")
    if not certificate.strip():
        errors.append("DB_CA_MISSING")
    else:
        try:
            ssl.create_default_context(cadata=certificate)
        except (ValueError, ssl.SSLError):
            errors.append("DB_CA_INVALID_PEM")
    if not environ.get("BR_RELEASE_EVIDENCE", "").strip():
        errors.append("EVIDENCE_MISSING")
    return errors
