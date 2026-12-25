"""Exploratory, not pre-registered and not scored: what the reproduction matrix K says beyond R.

K is proportional to 1 / depth, so multiplying all depth by c divides R by c. R is therefore also the share of the
measured depth at which a common fall starts to feed itself (R = 1). The matching eigenvector shows which factor carries it.
"""
from __future__ import annotations

import json

import numpy as np

from . import cascade, replay


def spectrum(k: np.ndarray) -> tuple[float, np.ndarray]:
    """R and each factor's share of the self-feeding: left times right eigenvector, normalised to sum to 1."""
    values, right = np.linalg.eig(k)
    lead = np.abs(values).argmax()
    other, left = np.linalg.eig(k.T)
    match = np.abs(other - values[lead]).argmin()
    share = np.abs(left[:, match] * right[:, lead])
    return float(np.abs(values[lead])), share / share.sum() if share.sum() else share


def study(day: str) -> dict:
    d = replay.load(day)
    shocks = np.arange(0, 41) / 100
    start = cascade.gather(d["books"], d["follows"], replay.FACTORS)
    r, k = cascade.reproduction(start, d["depth"], shocks)
    thin = cascade.reproduction(start, cascade.Depth(d["depth"].names, d["depth"].dollars / 2), shocks)[0]
    fine = np.isfinite(r)
    top = int(np.where(fine, r, -1).argmax())
    _, share = spectrum(k[top])
    over = np.flatnonzero(r >= 1)
    return {"day": day, "largest_R": float(r[top]), "at_fall": float(shocks[top]),
            "first_fall_with_R_1": float(shocks[over[0]]) if len(over) else None,
            "carried_by": {n: round(float(x), 3) for n, x in zip(replay.FACTORS, share) if x >= 0.005},
            "halving_depth_doubles_R": float(np.max(np.abs(thin[fine] / 2 - r[fine])))}


if __name__ == "__main__":
    out = [study(day) for day in replay.DAYS]
    (replay.FOLDER / "explore.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
