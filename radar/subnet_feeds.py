"""What two other subnets say about each subnet token. Subnet 30's miners forecast prices; subnet 88's miners run model portfolios."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict

import requests

from .miners import rows
from .substrate import twox

RISK, BOOK = "https://api.endure.network/risk/v1/subnets", "https://api.investing88.ai/strat"
LIMIT, MANAGERS = 8_000_000, 88
WANTED = ("twap_price", "max_drawdown")
PART = re.compile(r"[{,]\s*'?(\d{1,5})'?\s*:\s*(\d{1,9}(?:\.\d{1,18})?(?:[eE]-?\d{1,3})?)(?=\s*[,}])")
LETTERS = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def get(url: str):
    with requests.get(url, timeout=30, stream=True, allow_redirects=False) as r:
        r.raise_for_status()
        body = r.raw.read(LIMIT + 1, decode_content=True)
    if len(body) > LIMIT:
        raise ValueError(f"{url} is too large")
    return json.loads(body)


def address(key: bytes) -> str:
    body = b"\x2a" + key
    n, out = int.from_bytes(body + hashlib.blake2b(b"SS58PRE" + body).digest()[:2], "big"), ""
    while n:
        n, r = divmod(n, 58)
        out = LETTERS[r] + out
    return out


def seated() -> dict[int, str]:
    start = (twox(b"SubtensorModule", 128) + twox(b"Keys", 128) + MANAGERS.to_bytes(2, "little")).hex()
    return {i: address(k) for i, k in enumerate(rows([f"0x{start}{i.to_bytes(2, 'little').hex()}" for i in range(256)]))}


def forecasts(feed: dict) -> dict:
    """The feed cut down to what the page shows, in the feed's own layout so the page can read a fresh one the same way."""
    p = feed["payload"]
    return {"as_of": p["as_of"], "subnets": [{"netuid": s["netuid"], "tier": s["tier"], "consensus": [
        {k: c[k] for k in ("output", "horizon_seconds", "median", "n_submitters")} for c in s["consensus"] if c["output"] in WANTED]} for s in p["subnets"]]}


def portfolios(book: list, seats: dict[int, str], block: int) -> dict:
    """Each seated manager's newest readable portfolio of subnet tokens. Newer ones are published as hashes until about ten days have passed."""
    mine = defaultdict(list)
    for uid, short, _day, _hour, at, _kind, _size, text in (r[:8] for r in book):
        if 0 < at <= block and len(short) >= 6 and seats.get(uid, "").startswith(short):
            mine[uid].append((at, text))
    hold, share, ages, sealed = Counter(), defaultdict(float), [], 0
    for sent in mine.values():
        sent.sort()
        open_ = [(at, PART.findall(text)) for at, text in sent if not text.startswith("delayed")]
        if not open_:
            continue
        at, parts = open_[-1]
        ages.append((block - at) / 7200)
        sealed += sent[-1][0] > at
        for netuid, weight in {int(n): float(w) for n, w in parts}.items():
            if weight > 0:
                hold[netuid] += 1
                share[netuid] += weight
    if not hold:
        raise ValueError("no readable portfolio; the source may have changed its layout")
    return {"count": len(ages), "sealed": sealed, "newest": round(min(ages), 1), "oldest": round(max(ages), 1), "hold": {n: [hold[n], round(share[n] / len(ages), 5)] for n in sorted(hold)}}


def read(block: int) -> dict:
    book = get(BOOK)
    return {"risk": forecasts(get(RISK)), "managers": portfolios(json.loads(book) if isinstance(book, str) else book, seated(), block)}
