"""Fit and test the race model by the rules in docs/RACE_TEST.md."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import aave_v3, forecast, hourly, oracle, pools, prob, race
from .race_data import BLOCKS, FIRST, FOLDER, LAST, REPAY, SUPPLY, WITHDRAW, Bulk
from .book import Book
from .logs import backfill
from .rpc import ROOT

SPLIT = 1_788_220_800  # 1 September 2026 00:00 UTC
DAY_BLOCKS, HOUR_BLOCKS, WEEK_BLOCKS = 7_200, 300, 50_400
HOURS = 24
SMALLEST = 0.005  # a move that changes log health by less is ignored
FACTORS = list(hourly.FACTORS)
EVENTS = FOLDER / "events.parquet"


def amount(data: str, word: int) -> float:
    return float(int(data[2 + 64 * word : 66 + 64 * word], 16))


def prepare() -> None:
    rpc = Bulk()
    moves = backfill(rpc, "aave_v3_moves", aave_v3.POOL, [[SUPPLY, WITHDRAW, REPAY]], FIRST - 220_000, LAST + 9_999)
    loans = backfill(rpc, "aave_v3_borrow", aave_v3.POOL, [aave_v3.BORROW], FIRST - 220_000, LAST + 9_999)
    logs = pd.concat([moves, loans], ignore_index=True)
    r = aave_v3.reserves(rpc, LAST)
    decimals = dict(zip([a.lower() for a in r["assets"]], r["decimals"].tolist()))
    kinds = {SUPPLY: ("supply", 1), WITHDRAW: ("withdraw", 0), REPAY: ("repay", 0), aave_v3.BORROW: ("borrow", 1)}
    asset = "0x" + logs.topic1.str[-40:]
    logs = logs.assign(asset=asset, user="0x" + logs.topic2.str[-40:], kind=logs.topic0.map(lambda t: kinds[t][0]),
                       size=[amount(d, kinds[t][1]) / 10 ** decimals[a] for d, t, a in zip(logs.data, logs.topic0, asset)])
    logs = logs.sort_values(["block", "index"])[["block", "index", "tx", "user", "asset", "kind", "size"]]
    logs.to_parquet(EVENTS)
    aave_v3.liquidations(rpc, FIRST, LAST + 9_999).to_parquet(FOLDER / "liquidations.parquet")
    past = pd.read_parquet(ROOT / "data" / "oracle" / "history.parquet").drop(columns="time")
    past = past[[c for c in past if ":" not in c]]
    follows = oracle.follow(past, {name: a for name, (a, _) in hourly.FACTORS.items()})
    (FOLDER / "follows.json").write_text(json.dumps(follows, indent=1))
    print(len(logs), logs.kind.value_counts().to_dict())


def closes_until(when: int) -> pd.DataFrame:
    samples = pd.read_parquet(pools.PATH)
    samples.loc[(samples.seen - samples.index).abs() > pools.LATE, pools.NAMES] = np.nan
    return samples[FACTORS].ffill(limit=12).loc[:when].iloc[-365 * 288 :]


def activity(events: pd.DataFrame, users: list[str], block: int) -> tuple[np.ndarray, np.ndarray]:
    """Owner transactions in the 7 days before `block`, and hours since the last one within 30 days."""
    past = events[(events.block <= block) & (events.block > block - 30 * DAY_BLOCKS)]
    since = (block - past.groupby("user").block.max()) / HOUR_BLOCKS
    week = past[past.block > block - WEEK_BLOCKS].groupby("user").tx.nunique()
    return week.reindex(users).fillna(0).to_numpy(float), since.reindex(users).fillna(720).to_numpy(float)


def scene(block: int) -> dict:
    """Everything known at `block`."""
    book = Book.load(FOLDER / "books" / f"{block}.npz")
    book = book.take(book.health() >= 1)
    follows = json.loads((FOLDER / "follows.json").read_text())
    line, debt = race.exposures(book, follows, FACTORS)
    price = dict(zip(book.assets, book.price))
    closes = closes_until(book.time)
    own = np.array([price[hourly.FACTORS[n][0]] for n in FACTORS])
    start = closes.iloc[-1].to_numpy() * price[hourly.USDC] / own
    events = pd.read_parquet(EVENTS, filters=[("block", ">", block - 30 * DAY_BLOCKS), ("block", "<=", block + DAY_BLOCKS)])
    week, since = activity(events, book.users, block)
    owed = debt.sum(1)
    return {"book": book, "follows": follows, "line": line, "debt": debt, "owed": owed, "closes": closes, "start": start,
            "events": events, "recent": np.log1p(week), "sway": race.swing(line, debt, closes.to_numpy()), "account": race.account_terms(owed, week, since),
            "deviation": np.array([hourly.FACTORS[n][1] for n in FACTORS])}


def aftermath(s: dict) -> dict:
    """What happened in the next 24 hours: health along the real price path, the owner's first move, liquidation."""
    book, block = s["book"], s["book"].block
    n = len(book.users)
    samples = pd.read_parquet(pools.PATH)[FACTORS]
    now = s["closes"].iloc[-1].to_numpy()
    later = samples.loc[s["closes"].index[-1] + 1 :].iloc[: HOURS * 12].to_numpy() / now
    shown = forecast.as_oracle(later[None], s["start"], s["deviation"])[0]
    path = np.column_stack([np.vstack([np.ones(len(FACTORS)), shown]), np.ones(len(shown) + 1)])
    x = np.log(np.maximum(s["line"] @ path.T / (s["debt"] @ path.T), 1e-3))
    low = np.minimum(x[:, 1:].reshape(n, HOURS, 12).min(2), x[:, :-1:12])

    row = {u: i for i, u in enumerate(book.users)}
    dead = np.full(n, HOURS)
    taken = pd.read_parquet(FOLDER / "liquidations.parquet")
    taken = taken[(taken.block > block) & (taken.block <= block + DAY_BLOCKS) & taken.user.isin(row)]
    end = np.full(n, block + DAY_BLOCKS)
    for user, first in taken.groupby("user").block.min().items():
        dead[row[user]] = (first - block - 1) // HOUR_BLOCKS
        end[row[user]] = first
    hit = np.isin(np.arange(n), [row[u] for u in taken.user.unique()])

    moves = s["events"]
    # An asset listed after the book has no price in it, so actions in it are left out.
    moves = moves[(moves.block > block) & moves.user.isin(row) & moves.asset.isin(book.assets)].copy()
    moves["i"] = moves.user.map(row)
    moves = moves[moves.block.to_numpy() <= end[moves.i.to_numpy()]]
    column = {a: j for j, a in enumerate(book.assets)}
    usual = np.array([np.median(c[c > 0]) if (c > 0).any() else 0 for c in book.lt.T])
    act, kind, jump = np.full(n, HOURS), np.zeros(n, int), np.zeros(n)
    for i, group in moves.groupby("i"):
        hour = np.minimum((group.block.to_numpy() - block - 1) // HOUR_BLOCKS, HOURS - 1)
        j = group.asset.map(column).to_numpy()
        lead = [s["follows"][a] for a in group.asset]
        f = np.array([len(FACTORS) if a == "USD" else FACTORS.index(a) for a in lead])
        value = group["size"].to_numpy() * book.price[j] * path[12 * hour, f]
        lt = np.where(book.lt[i, j] > 0, book.lt[i, j], usual[j])
        name = group.kind.to_numpy()
        lines = np.select([name == "supply", name == "withdraw"], [value * lt, -value * lt], 0)
        debts = np.select([name == "borrow", name == "repay"], [value, -value], 0)
        r = path[12 * hour[0]]
        have, owe = s["line"][i] @ r, s["debt"][i] @ r

        def change(a, b):
            if owe + b <= 0.01 * owe:
                return race.SPAN
            return float(np.clip(np.log(max(have + a, 1e-3 * have) / (owe + b) / (have / owe)), -race.SPAN, race.SPAN))

        codes = pd.factorize(group.tx)[0]
        steps = [change(lines[codes == c].sum(), debts[codes == c].sum()) for c in range(codes.max() + 1)]
        big = [c for c, v in enumerate(steps) if abs(v) >= SMALLEST]
        if not big:
            continue
        rest = codes >= big[0]
        net = change(lines[rest].sum(), debts[rest].sum())
        act[i], jump[i] = hour[np.argmax(rest)], net
        kind[i] = 1 if (net if abs(net) >= SMALLEST else steps[big[0]]) > 0 else 2
    return {"x": x[:, :-1:12], "low": low, "dead": dead, "hit": hit, "act": act, "kind": kind, "jump": jump}


def rows(block: int, keep: float = 0.01) -> dict:
    s = scene(block)
    a = aftermath(s)
    hours = np.arange(HOURS)[None]
    risk = hours <= np.minimum(a["act"], a["dead"])[:, None]
    moved = (hours == a["act"][:, None]) & risk
    pick = risk & (moved | (np.random.default_rng(block).random(risk.shape) < keep))
    i, h = np.nonzero(pick)
    x = a["x"]
    z = np.concatenate([race.path_terms(x[i, h], x[i, 0], s["recent"][i]), s["account"][i]], 1)
    kind = np.where(moved[i, h], a["kind"][i], 0)
    near = (hours <= a["dead"][:, None]) & (hours < a["act"][:, None] + (a["act"] == HOURS)[:, None]) & (a["low"] < race.EDGE)
    p, q = np.nonzero(near)
    m = np.flatnonzero(a["act"] < HOURS)
    return {"z": z, "kind": kind, "weight": np.where(kind > 0, 1, 1 / keep),
            "low": a["low"][p, q], "owed": s["owed"][p], "sway": s["sway"][p], "killed": (a["hit"][p] & (q == a["dead"][p])).astype(float),
            "move_at": x[m, a["act"][m]], "move_kind": a["kind"][m], "jump": a["jump"][m],
            "hits": np.array([a["hit"].sum()]), "hits_no_path": np.array([(a["hit"] & (a["low"].min(1) > race.EDGE)).sum()]),
            "count": np.array([len(a["hit"])])}


def fit(blocks: list[int], workers: int = 8) -> tuple[race.Model, dict]:
    with ProcessPoolExecutor(workers) as pool:
        parts = list(pool.map(rows, blocks))
    d = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    moves = race.fit_moves(d["z"], d["kind"], d["weight"])
    kill = race.fit_kill(d["low"], d["owed"], d["sway"], d["killed"])
    bins = np.searchsorted(race.BINS, d["move_at"], "right")
    size = np.where(d["move_kind"] == 1, d["jump"], np.maximum(d["move_at"] + d["jump"], 0))
    sizes = [[np.sort(size[(d["move_kind"] == k) & (bins == b)]) for b in range(len(race.BINS) + 1)] for k in (1, 2)]
    return race.Model(moves, kill, sizes), d


def forecasts(block: int, model: race.Model | None, paths: int = 2000) -> pd.DataFrame:
    s = scene(block)
    book = s["book"]
    out = hourly.predict([book], s["follows"], s["closes"], seed=block)
    keep = np.flatnonzero(book.debt_usd.sum(1) >= hourly.MIN_DEBT_USD)
    if model:
        shown = forecast.as_oracle(forecast.paths(s["closes"], paths, seed=block), s["start"], s["deviation"])
        out["race_24h"] = race.odds(model, s["line"][keep], s["debt"][keep], shown, s["account"][keep], s["recent"][keep],
                                     s["sway"][keep])
    out["week"], out["since"] = s["recent"][keep], s["account"][keep, 3]
    r = np.diff(np.log(s["closes"].to_numpy()), axis=0)
    out["vol_day"], out["vol_month"] = r[-288:, 0].std(), r[-8640:, 0].std()
    out["block"] = block
    return out


def available(test: bool = False) -> list[int]:
    stamp = {b: Book.load(FOLDER / "books" / f"{b}.npz").time for b in BLOCKS if (FOLDER / "books" / f"{b}.npz").exists()}
    return [b for b, t in stamp.items() if (t >= SPLIT) == test]


FLOOR = 1 / 8000
FEATURES = ["radar_24h", "radar_1h", "gbm_24h", "clim_24h", "health", "level", "debt", "week", "since", "vol_day", "vol_month"]
MODEL, BOOST, PLATT = FOLDER / "model.json", FOLDER / "boost.txt", FOLDER / "platt.json"


def outcomes(table: pd.DataFrame) -> pd.Series:
    taken = pd.read_parquet(FOLDER / "liquidations.parquet")
    first = {}
    for block in table.block.unique():
        near = taken[(taken.block > block) & (taken.block <= block + DAY_BLOCKS)]
        first[block] = set(near.user)
    return pd.Series([u in first[b] for u, b in zip(table.user, table.block)], index=table.index).astype(float)


def logit(p):
    p = np.clip(p, FLOOR, 1 - FLOOR)
    return np.log(p / (1 - p))


def features(t: pd.DataFrame) -> np.ndarray:
    x = t[FEATURES].astype(float).replace([np.inf, -np.inf], np.nan)
    for name in ("radar_24h", "radar_1h", "gbm_24h", "clim_24h"):
        x[name] = logit(x[name])
    x["debt"] = np.log10(x.debt)
    return x.to_numpy()


def log_loss(p, y):
    p = np.clip(p, FLOOR, 1 - FLOOR)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def saved(block: int, model: race.Model) -> pd.DataFrame:
    path = FOLDER / "odds" / hashlib.sha256(MODEL.read_bytes()).hexdigest()[:12] / f"{block}.parquet"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        table = forecasts(block, model)
        table.to_parquet(path.with_suffix(".part"))
        path.with_suffix(".part").replace(path)
    return pd.read_parquet(path)


def table_of(blocks: list[int], model: race.Model) -> pd.DataFrame:
    with ProcessPoolExecutor(int(os.environ.get("RACE_WORKERS", 2))) as pool:
        t = pd.concat(pool.map(saved, blocks, [model] * len(blocks)), ignore_index=True)
    return t.assign(hit=outcomes(t))


def rivals(t: pd.DataFrame) -> None:
    """Fitted opponents: a two-number recalibration and a boosted tree with rounds picked on the last fifth of the fit books."""
    import lightgbm
    from sklearn.linear_model import LogisticRegression

    line = LogisticRegression(C=1e6).fit(logit(t.radar_24h.to_numpy())[:, None], t.hit)
    PLATT.write_text(json.dumps([float(line.coef_[0, 0]), float(line.intercept_[0])]))
    settings = {"objective": "binary", "learning_rate": 0.03, "num_leaves": 15, "min_data_in_leaf": 200, "lambda_l2": 5,
                "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "seed": 0, "verbose": -1, "num_threads": 8}
    x, y = features(t), t.hit.to_numpy()
    late = (t.block > np.quantile(t.block.unique(), 0.8)).to_numpy()
    trial = lightgbm.train(settings, lightgbm.Dataset(x[~late], y[~late]), 2000, [lightgbm.Dataset(x[late], y[late])],
                           callbacks=[lightgbm.early_stopping(100, verbose=False)])
    lightgbm.train(settings, lightgbm.Dataset(x, y), max(20, trial.best_iteration)).save_model(BOOST)
    print("boost rounds", trial.best_iteration, "platt", PLATT.read_text())


def add_rivals(t: pd.DataFrame) -> pd.DataFrame:
    import lightgbm

    slope, base = json.loads(PLATT.read_text())
    return t.assign(platt_24h=1 / (1 + np.exp(-(slope * logit(t.radar_24h) + base))),
                    boost_24h=lightgbm.Booster(model_file=BOOST).predict(features(t)))


def report(t: pd.DataFrame, draws: int = 10_000) -> dict:
    """Mean log loss, and the race's lead with whole books drawn in runs of five."""
    y, names = t.hit.to_numpy(), ["radar", "clim", "gbm", "platt", "boost", "race"]
    loss = pd.DataFrame({n: log_loss(t[n + "_24h"].to_numpy(), y) for n in names})
    sums = loss.groupby(t.block.to_numpy()).sum()
    size = t.groupby("block").size().to_numpy()
    n = len(sums)
    rng = np.random.default_rng(0)
    pick = (rng.integers(0, n, (draws, -(-n // 5)))[:, :, None] + np.arange(5)).reshape(draws, -1)[:, :n] % n
    out = {"books": n, "rows": len(t), "liquidated": int(y.sum()),
           "log_loss": loss.mean().round(6).to_dict(),
           "brier": {k: round(float(((t[k + "_24h"] - y) ** 2).mean()), 7) for k in names},
           "expected": {k: round(float(t[k + "_24h"].sum()), 1) for k in names}, "race_lead": {}}
    for k in names[:-1]:
        d = (sums[k] - sums.race).to_numpy()
        boot = d[pick].sum(1) / size[pick].sum(1)
        out["race_lead"][k] = [round(float(v), 7) for v in (d.sum() / size.sum(), *np.quantile(boot, [0.025, 0.975]))]
    out["pass"] = all(out["race_lead"][k][1] > 0 for k in ("radar", "clim", "gbm", "platt"))
    out["strong"] = out["pass"] and out["race_lead"]["boost"][1] > 0
    return out


def reliability(t: pd.DataFrame, name: str) -> list[dict]:
    p = t[name + "_24h"].to_numpy()
    edges = [0, 1e-4, 1e-3, 1e-2, 0.03, 0.1, 0.3, 1.01]
    return [{"from": a, "to": min(b, 1), "rows": int(m.sum()), "expected": round(float(p[m].sum()), 2), "seen": int(t.hit[m].sum())}
            for a, b in zip(edges, edges[1:]) if (m := (p >= a) & (p < b)).any()]


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "prepare":
        prepare()
    elif what == "fit":
        blocks = available()
        model, seen = fit(blocks)
        model.save(MODEL)
        print(len(blocks), "books;", "moves", np.bincount(seen["kind"].astype(int)), "hits", seen["hits"].sum(),
              "off path", seen["hits_no_path"].sum(), "kill", model.kill.round(2))
    elif what == "rivals":
        t = table_of(available(), race.Model.load(MODEL))
        rivals(t)
        t = add_rivals(t)
        t.to_parquet(FOLDER / "fit.parquet")
        print(json.dumps(report(t), indent=1))
    elif what == "test":
        t = add_rivals(table_of(available(test=True), race.Model.load(MODEL)))
        t.to_parquet(FOLDER / "test.parquet")
        worst = t.groupby("block").hit.sum().nlargest(3).index
        result = {"all": report(t), "without_three_worst_books": report(t[~t.block.isin(worst)].reset_index(drop=True)),
                  "reliability": {k: reliability(t, k) for k in ("radar", "platt", "boost", "race")}}
        (FOLDER / "result.json").write_text(json.dumps(result, indent=1))
        print(json.dumps(result, indent=1))
