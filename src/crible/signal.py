"""The invest signal as a field: the tier the drawer shows, for the filter DSL.

The rules live twice, here and in ``ui/src/components/SynthesisBlock.tsx``
(``investVerdict``), locked together by ``ui/src/signal-golden.json``: change
one, change the other and the golden cases. Mechanical thresholds, never advice.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# column → (passes, fails, warns); None = that outcome does not exist
_CHECKS = {
    "piotroski_f": (lambda v: v >= 7, lambda v: v <= 3, None),
    "altman_z": (lambda v: v > 2.99, lambda v: v < 1.81, None),
    "beneish_m": (lambda v: v <= -1.78, None, lambda v: v > -1.78),
    "zmijewski_score": (lambda v: v < 0, lambda v: v > 0, None),
    "ohlson_o": (lambda v: v < 0, lambda v: v > 0, None),
    "montier_c": (lambda v: v <= 1, None, lambda v: v >= 5),
    "dechow_f": (lambda v: v < 1, None, lambda v: v > 1.85),
    "graham_margin_of_safety": (lambda v: v > 0, lambda v: v < 0, None),
    "ncav_to_market_cap": (lambda v: v >= 1.5, None, None),
    "peg_ratio": (lambda v: (v > 0) & (v <= 1), None, None),
    "fcf_conversion": (None, None, lambda v: v < 1),
    "dividend_coverage": (lambda v: v >= 2, lambda v: v < 1, None),
    "rule_of_40": (lambda v: v >= 0.4, None, None),
}
_CRITICAL = ("piotroski_f", "altman_z", "zmijewski_score", "ohlson_o")
# leverage is their business: the distress models were not fitted on them
UNFIT_SECTORS = ("Financials", "Real Estate")
MIN_CHECKS = 5
FAVORABLE_MIN_CHECKS = 8
FAVORABLE_SHARE = 0.6
FAVORABLE_MIN_COMPOSITE = 55

CHECKED = tuple(_CHECKS)
SIGNAL_INPUTS = (*CHECKED, "composite_rank", "net_income", "sector")


def invest_signal(rows: pd.DataFrame) -> pd.Series:
    """favorable · mixed · unfavorable · insufficient, one per row. A column
    that is not there counts as missing on every row."""

    def numbers(column: str) -> pd.Series:
        if column not in rows:
            return pd.Series(np.nan, index=rows.index)
        return pd.to_numeric(rows[column], errors="coerce").replace([np.inf, -np.inf], np.nan).astype(float)

    zero = pd.Series(0, index=rows.index)
    decidable, good, bad, warn, critical = (zero.copy() for _ in range(5))
    for column, (passes, fails, warns) in _CHECKS.items():
        value = numbers(column)
        decidable += value.notna()
        if passes:
            good += passes(value)
        if warns:
            warn += warns(value)
        if fails:
            failed = fails(value)
            bad += failed
            if column in _CRITICAL:
                critical += failed
    composite = numbers("composite_rank")
    unfit = rows["sector"].isin(UNFIT_SECTORS) if "sector" in rows else pd.Series(False, index=rows.index)
    favorable = (
        (bad == 0)
        & (warn <= 1)
        & (decidable >= FAVORABLE_MIN_CHECKS)
        & (good >= np.ceil(decidable * FAVORABLE_SHARE))
        & (composite.isna() | (composite >= FAVORABLE_MIN_COMPOSITE))
        & ~(numbers("net_income") <= 0)
    )
    return pd.Series(
        np.select(
            [unfit | (decidable < MIN_CHECKS), (critical > 0) | (bad >= 2), favorable],
            ["insufficient", "unfavorable", "favorable"],
            default="mixed",
        ),
        index=rows.index,
        dtype=object,
    )
