"""Seasonality index from last-year actuals, used by the forecast and the FY+1 build."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .variance import KEY, fiscal_position

NO_BASIS = "no seasonality basis"


def flat_index() -> np.ndarray:
    return np.ones(12)


def _index_for_series(by_pos: pd.Series, smooth: bool) -> np.ndarray | None:
    """Index for one line given LY values by fiscal position 1..12, or None (no basis)."""
    if by_pos.reindex(range(1, 13)).isna().any():
        return None  # incomplete LY year: cannot build a reliable index
    vals = by_pos.reindex(range(1, 13)).to_numpy(dtype=float)
    total = vals.sum()
    if not np.isfinite(total) or total <= 0:
        return None
    raw = vals / (total / 12.0)
    if smooth:
        # 3-month centred rolling mean; ends use the available neighbours.
        sm = pd.Series(raw).rolling(3, center=True, min_periods=2).mean().to_numpy()
        raw = sm * (12.0 / sm.sum())  # re-normalise so the index averages exactly 1.0
    return raw


def seasonality_table(ly: pd.DataFrame | None, lines: pd.DataFrame, fy_start_month: int,
                      smooth: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (index_wide, basis).

    index_wide: one row per line (KEY columns) and columns 1..12 (fiscal position).
    basis: KEY + has_basis (bool) + note ('no seasonality basis' where flat 1.0 was used).

    monthly_index[m] = LY_actual[m] / (LY_full_year / 12), smoothed. Missing LY, an
    incomplete LY year, or a zero LY total falls back to a flat 1.0 index.
    """
    keys = lines[KEY].drop_duplicates().reset_index(drop=True)
    series: dict[tuple, pd.Series] = {}
    if ly is not None and len(ly):
        l = ly.copy()
        l["pos"] = l["period"].map(lambda p: fiscal_position(p, fy_start_month))
        for k, g in l.groupby(KEY):
            series[k if isinstance(k, tuple) else (k,)] = g.groupby("pos")["amount"].sum()
    rows, basis = [], []
    for k in keys.itertuples(index=False, name=None):
        idx = _index_for_series(series[k], smooth) if k in series else None
        ok = idx is not None
        rows.append((*k, *(idx if ok else flat_index())))
        basis.append((*k, ok, "" if ok else NO_BASIS))
    wide = pd.DataFrame(rows, columns=[*KEY, *range(1, 13)])
    return wide, pd.DataFrame(basis, columns=[*KEY, "has_basis", "note"])


def index_matrix(wide: pd.DataFrame, lines: pd.DataFrame) -> np.ndarray:
    """(n_lines, 12) matrix aligned to ``lines`` order; flat 1.0 for lines not in ``wide``."""
    merged = lines[KEY].merge(wide, on=KEY, how="left")
    mat = merged[list(range(1, 13))].to_numpy(dtype=float)
    return np.where(np.isnan(mat), 1.0, mat)
