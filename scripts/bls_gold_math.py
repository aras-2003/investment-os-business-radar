"""Independent decimal oracle for the historical research metric view."""

from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

METRICS = (
    ("payroll_ma3", "DR_RAW_PAYROLL_CHANGE", 3, "THOUSAND_PERSONS"),
    ("sahm_research", "DR_RAW_UNEMP_RATE", 15, "PERCENTAGE_POINTS"),
    ("unemployment_3m_delta", "DR_RAW_UNEMP_RATE", 6, "PERCENTAGE_POINTS"),
    ("unemployment_rate", "DR_RAW_UNEMP_RATE", 1, "PERCENT"),
)


def month(index):
    year, m = divmod(2000 * 12 + index, 12)
    return date(year, m + 1, monthrange(year, m + 1)[1]).isoformat()


def compute(normalized):
    by_key = {(x["indicator_code"], x["observation_date"]): x for x in normalized["observations"]}
    result = []
    for code, source, required, unit in METRICS:
        for i in range(323):
            dates = [month(j) for j in range(i - required + 1, i + 1)]
            rows = [by_key.get((source, d)) for d in dates]
            missing = [d for d, row in zip(dates, rows, strict=True) if row is None]
            lineage = [
                [d, row["value"] if row else None, row["capture_sha256"] if row else None]
                for d, row in zip(dates, rows, strict=True)
            ]
            value = None
            if missing:
                status = "INSUFFICIENT_HISTORY" if i < required - 1 else "MISSING_MONTHS"
            else:
                rates = [Decimal(row["value"]) for row in rows]
                if code == "payroll_ma3":
                    value = sum(rates) / 3
                elif code == "unemployment_3m_delta":
                    value = (sum(rates[3:]) - sum(rates[:3])) / 3
                elif code == "sahm_research":
                    value = (sum(rates[-3:]) - min(sum(rates[j : j + 3]) for j in range(12))) / 3
                else:
                    value = rates[0]
                value = value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                status = "AVAILABLE_RESEARCH_ONLY"
            result.append(
                {
                    "metric_code": code,
                    "observation_date": month(i),
                    "value": str(value) if value is not None else None,
                    "unit": unit,
                    "status": status,
                    "required": required,
                    "available": required - len(missing),
                    "missing_months": missing,
                    "lineage": lineage,
                    "sahm_threshold_reached": (
                        value >= Decimal("0.5")
                        if code == "sahm_research" and value is not None
                        else None
                    ),
                }
            )
    return result
