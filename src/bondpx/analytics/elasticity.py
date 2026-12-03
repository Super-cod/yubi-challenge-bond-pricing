"""Empirical demand elasticity estimator via OLS with HC1 robust SEs (T-317)."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray

from bondpx.io.loaders import TradeRecord

_Z_95 = 1.959963984540054


def _fit_ols_hc1(
    prices: NDArray[np.float64],
    quantities: NDArray[np.float64],
    controls: NDArray[np.float64] | None = None,
) -> dict[str, float | int | bool]:
    n = int(prices.shape[0])
    log_p = np.log(prices)
    log_q = np.log(quantities)

    cols = [np.ones(n, dtype=np.float64), log_p]
    if controls is not None and controls.shape[1] > 0:
        cols.append(controls)
    x = np.column_stack(cols)
    k = int(x.shape[1])

    if n <= k + 1 or np.std(log_p) < 1e-12:
        return {
            "n": n,
            "epsilon": 0.0,
            "se_hc1": 0.0,
            "ci95_low": 0.0,
            "ci95_high": 0.0,
            "r2": 0.0,
            "sufficient": False,
        }

    beta, _, _, _ = np.linalg.lstsq(x, log_q, rcond=None)
    resid = log_q - x @ beta
    tss = float(np.sum((log_q - np.mean(log_q)) ** 2))
    rss = float(np.sum(resid**2))
    r2 = 1.0 - (rss / tss) if tss > 0.0 else 0.0

    xtx_inv = np.linalg.pinv(x.T @ x)
    meat = (x.T * (resid**2)) @ x
    hc1_scale = n / float(n - k)
    cov_hc1 = hc1_scale * (xtx_inv @ meat @ xtx_inv)
    se = math.sqrt(max(0.0, float(cov_hc1[1, 1])))
    eps = float(beta[1])
    return {
        "n": n,
        "epsilon": eps,
        "se_hc1": se,
        "ci95_low": eps - _Z_95 * se,
        "ci95_high": eps + _Z_95 * se,
        "r2": r2,
        "sufficient": n >= 30,
    }


def estimate_demand_elasticity(trades: Sequence[TradeRecord]) -> list[dict[str, Any]]:
    """Estimate price elasticity of demand overall and by rating/tenor bucket."""
    if not trades:
        return []

    ratings = sorted({t.rating_bucket for t in trades})
    tenors = sorted({t.tenor_bucket for t in trades})
    prices = np.array([t.clean_price for t in trades], dtype=np.float64)
    qtys = np.array([t.quantity for t in trades], dtype=np.float64)

    ctrl_cols: list[NDArray[np.float64]] = []
    for r in ratings[1:]:
        ctrl_cols.append(np.array([1.0 if t.rating_bucket == r else 0.0 for t in trades]))
    for tn in tenors[1:]:
        ctrl_cols.append(np.array([1.0 if t.tenor_bucket == tn else 0.0 for t in trades]))
    controls = np.column_stack(ctrl_cols) if ctrl_cols else None

    results: list[dict[str, Any]] = []
    overall = _fit_ols_hc1(prices, qtys, controls=controls)
    results.append({"bucket": "ALL", **overall})

    grouped: dict[str, list[TradeRecord]] = defaultdict(list)
    for t in trades:
        grouped[f"{t.rating_bucket}_{t.tenor_bucket}"].append(t)

    for bucket in sorted(grouped):
        grp = grouped[bucket]
        p_arr = np.array([t.clean_price for t in grp], dtype=np.float64)
        q_arr = np.array([t.quantity for t in grp], dtype=np.float64)
        res = _fit_ols_hc1(p_arr, q_arr, controls=None)
        results.append({"bucket": bucket, **res})

    return results
