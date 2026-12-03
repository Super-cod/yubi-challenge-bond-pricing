"""Deterministic CSV and JSON output writers (T-206)."""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bondpx.models.enums import ResultStatus
from bondpx.models.results import Cashflow, PricingResult, RunReport

RESULTS_COLUMNS: tuple[str, ...] = (
    "bond_id",
    "status",
    "error_code",
    "error_message",
    "warnings",
    "settlement_date",
    "outstanding_notional",
    "clean_price",
    "dirty_price",
    "accrued_interest",
    "ytm",
    "ytw",
    "z_spread",
    "g_spread",
    "macaulay_duration",
    "modified_duration",
    "convexity",
    "dv01",
    "yield_elasticity",
    "next_coupon_date",
    "prev_coupon_date",
    "backend",
)

CASHFLOWS_COLUMNS: tuple[str, ...] = (
    "bond_id",
    "period_no",
    "acc_start",
    "acc_end",
    "pay_date",
    "year_fraction",
    "coupon_rate",
    "notional_outstanding",
    "coupon_amount",
    "principal_amount",
    "total_amount",
    "is_stub",
)

_INJECTION_PREFIXES = ("=", "+", "-", "@")


def format_float(x: float) -> str:
    """Format a finite float to 10 decimal places, normalizing -0.0 and NaN."""
    if math.isnan(x):
        return ""
    if x == 0.0:
        return "0.0000000000"
    formatted = format(x, ".10f")
    if formatted == "-0.0000000000":
        return "0.0000000000"
    return formatted


def sanitize_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula injection on string cells."""
    if value.startswith(_INJECTION_PREFIXES):
        return "'" + value
    return value


def write_results_csv(path: Path, results: Sequence[PricingResult]) -> None:
    """Write `results.csv` with fixed column order, LF endings, and UTF-8 without BOM."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(RESULTS_COLUMNS)
        for r in results:
            warnings_str = ";".join(sorted(set(r.warnings)))
            writer.writerow(
                [
                    sanitize_csv_cell(r.bond_id),
                    "OK" if r.status == ResultStatus.OK else "ERROR",
                    sanitize_csv_cell(r.error_code),
                    sanitize_csv_cell(r.error_message),
                    sanitize_csv_cell(warnings_str),
                    r.settlement_date.isoformat() if r.settlement_date else "",
                    format_float(r.outstanding_notional),
                    format_float(r.clean_price),
                    format_float(r.dirty_price),
                    format_float(r.accrued_interest),
                    format_float(r.ytm),
                    format_float(r.ytw),
                    format_float(r.z_spread),
                    format_float(r.g_spread),
                    format_float(r.macaulay_duration),
                    format_float(r.modified_duration),
                    format_float(r.convexity),
                    format_float(r.dv01),
                    format_float(r.yield_elasticity),
                    r.next_coupon_date.isoformat() if r.next_coupon_date else "",
                    r.prev_coupon_date.isoformat() if r.prev_coupon_date else "",
                    sanitize_csv_cell(r.backend),
                ]
            )


def write_cashflows_csv(path: Path, cashflows: Sequence[Cashflow]) -> None:
    """Write `cashflows.csv` with fixed column order, LF endings, and UTF-8 without BOM."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(CASHFLOWS_COLUMNS)
        for cf in cashflows:
            writer.writerow(
                [
                    sanitize_csv_cell(cf.bond_id),
                    str(cf.period_no),
                    cf.acc_start.isoformat(),
                    cf.acc_end.isoformat(),
                    cf.pay_date.isoformat(),
                    format_float(cf.year_fraction),
                    format_float(cf.coupon_rate),
                    format_float(cf.notional_outstanding),
                    format_float(cf.coupon_amount),
                    format_float(cf.principal_amount),
                    format_float(cf.total_amount),
                    "true" if cf.is_stub else "false",
                ]
            )


def write_run_report_json(path: Path, report: RunReport) -> None:
    """Write `run_report.json` with sorted keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    path.write_text(payload, encoding="utf-8", newline="\n")


def write_elasticity_json(path: Path, entries: Sequence[dict[str, Any]]) -> None:
    """Write `elasticity.json` with sorted keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(list(entries), indent=2, sort_keys=True) + "\n"
    path.write_text(payload, encoding="utf-8", newline="\n")
