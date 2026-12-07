"""Benford's Law first-digit (1D) and first-two-digit (F2D) tests with Nigrini
MAD conformity grading (thresholds taken from the reference forensic suite)."""

import math

import numpy as np
import pandas as pd

MAD = {
    "1D": [(0.006, "Close conformity"), (0.012, "Acceptable conformity"),
           (0.015, "Marginally acceptable"), (math.inf, "Non-conformity")],
    "F2D": [(0.0012, "Close conformity"), (0.0018, "Acceptable conformity"),
            (0.0022, "Marginally acceptable"), (math.inf, "Non-conformity")],
}


def _grade(test, mad):
    return next(label for lim, label in MAD[test] if mad <= lim)


def benford(amounts: pd.Series, min_amount: float = 10.0):
    a = amounts[amounts >= min_amount].astype(float)
    n = int(len(a))
    out = {"n": n, "min_amount": min_amount, "tests": {}}
    if n == 0:
        return out
    exp10 = np.floor(np.log10(a.values))
    lead2 = np.floor(a.values / 10 ** (exp10 - 1)).astype(int)
    lead2 = np.clip(lead2, 10, 99)
    for test, digits, vals in (("1D", range(1, 10), lead2 // 10), ("F2D", range(10, 100), lead2)):
        counts = pd.Series(vals).value_counts().reindex(list(digits), fill_value=0)
        rows = []
        for d in digits:
            p = math.log10(1 + 1 / d)
            obs = counts[d] / n
            # Nigrini z-statistic with continuity correction
            se = math.sqrt(p * (1 - p) / n)
            z = max(abs(obs - p) - 1 / (2 * n), 0) / se if se else 0
            rows.append({"Digit": d, "Count": int(counts[d]), "Actual_%": round(100 * obs, 3),
                         "Expected_%": round(100 * p, 3), "Z_Stat": round(z, 2),
                         "Significant_(Z>1.96)": "Yes" if z > 1.96 and obs > p else ""})
        df = pd.DataFrame(rows)
        mad = float(np.mean(np.abs(df["Actual_%"] - df["Expected_%"]) / 100))
        out["tests"][test] = {"table": df, "mad": round(mad, 5), "conformity": _grade(test, mad)}
    return out
