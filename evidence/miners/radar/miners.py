"""Hourly log of the sealed forecasts on Bittensor subnet 123. Rules: docs/MINERS_TEST.md."""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd
import requests
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from . import timelock
from .rpc import ROOT
from .substrate import URLS, twox

HOME = ROOT / "data" / "miners"
NETUID, MINUTE, FRESH, LIMIT = 123, 40, 900, 200_000
DRAND = "https://api.drand.sh/v2/beacons/quicknet/rounds/"
SUBNET_RPC = "https://rpc.blockmachine.io"  # read through subnet 19 first
PLACE = re.compile(rb"https://[a-z0-9-]+\.r2\.dev/([1-9A-HJ-NP-Za-km-z]{47,48})")
WANTED = {"ETHLBFGS": "eth", "BTCLBFGS": "btc"}


def ask(method: str, *params):
    last = None
    for url in [SUBNET_RPC, *URLS]:
        try:
            got = requests.post(url, timeout=30, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).json()
            return got["result"]
        except (requests.RequestException, ValueError, KeyError) as error:
            last = error
    raise RuntimeError(f"{method}: {last}")


def rows(keys: list[str]) -> list[bytes]:
    return [bytes.fromhex(v[2:]) for _, v in ask("state_queryStorageAt", keys)[0]["changes"] if v]


def places() -> dict[str, str]:
    """Where each registered miner publishes, by hotkey."""
    start = lambda pallet, item: (twox(pallet, 128) + twox(item, 128) + NETUID.to_bytes(2, "little")).hex()
    seats, commits = start(b"SubtensorModule", b"Keys"), start(b"Commitments", b"CommitmentOf")
    owners = rows([f"0x{seats}{seat.to_bytes(2, 'little').hex()}" for seat in range(256)])
    found = (PLACE.search(v) for v in rows([f"0x{commits}{(twox(k, 64) + k).hex()}" for k in owners]))
    return {m.group(1).decode(): m.group().decode() for m in found if m}


def fetch(url: str) -> dict | None:
    try:
        with requests.get(url, timeout=10, stream=True, allow_redirects=False) as r:
            stamp = r.headers.get("last-modified")
            if r.status_code != 200 or not stamp or time.time() - parsedate_to_datetime(stamp).timestamp() > FRESH:
                return None
            body = r.raw.read(LIMIT + 1, decode_content=True)
        p = json.loads(body) if len(body) <= LIMIT else {}
        return {"hk": str(p["hk"]), "round": int(p["round"]), "owner": p["owner_pk"], "pke": p["W_owner"]["pke"], "time": p["W_time"]["ct"],
                "nonce": p["C"]["nonce"], "text": p["C"]["ct"]}
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


def capture() -> dict:
    HOME.mkdir(parents=True, exist_ok=True)
    began, where = time.time(), places()
    with ThreadPoolExecutor(12) as pool:
        got = [p for key, p in zip(where, pool.map(fetch, where.values())) if p and p["hk"] == key]
    body = json.dumps(sorted(got, key=lambda p: p["hk"]), separators=(",", ":")).encode()
    saved, log = int(time.time()), HOME / "log.jsonl"
    name = time.strftime("%Y%m%dT%H%M", time.gmtime(saved)) + ".json.gz"
    (HOME / name).write_bytes(gzip.compress(body, mtime=0))
    before = hashlib.sha256(log.read_bytes().splitlines()[-1]).hexdigest() if log.exists() else ""
    row = {"file": name, "began": int(began), "saved": saved, "miners": len(got), "sha256": hashlib.sha256(body).hexdigest(), "before": before}
    with log.open("ab") as f:
        f.write(json.dumps(row).encode() + b"\n")
    return row


def signature(number: int, known: dict = {}) -> bytes:
    if number not in known:
        known[number] = bytes.fromhex(requests.get(DRAND + str(number), timeout=15).json()["signature"])
    return known[number]


def open_one(p: dict, sig: bytes) -> dict:
    secret = bytes.fromhex(timelock.unlock(bytes.fromhex(p["time"]), sig).decode())
    if len(secret) != 64:
        raise ValueError("wrong key length")
    pub = X25519PrivateKey.from_private_bytes(secret[:32]).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    bound = hashlib.sha256(b":".join([p["hk"].encode(), str(p["round"]).encode(), bytes.fromhex(p["owner"]), pub])).digest()
    said = json.loads(ChaCha20Poly1305(secret[32:]).decrypt(bytes.fromhex(p["nonce"]), bytes.fromhex(p["text"]), bound))
    if said.get("hotkey") != p["hk"]:
        raise ValueError("signed for another miner")
    return said


def five(values) -> list[float] | None:
    """The five range probabilities, or None if they are not a forecast."""
    if not isinstance(values, list) or len(values) != 17:
        return None
    try:
        v = [float(x) for x in values[:5]]
    except (TypeError, ValueError):
        return None
    good = all(0 <= x <= 1 for x in v) and abs(sum(v) - 1) < 1e-3
    return v if good else None


def open_ripe() -> int:
    path = HOME / "opened.jsonl"
    done = {(r["file"], r["hk"]) for r in map(json.loads, path.read_text().splitlines())} if path.exists() else set()
    now, count = time.time() - 5, 0
    for file in sorted(HOME.glob("*.json.gz")):
        for p in json.loads(gzip.decompress(file.read_bytes())):
            if (file.name, p["hk"]) in done or timelock.opens_at(p["round"]) > now:
                continue
            row = {"file": file.name, "hk": p["hk"], "opens": timelock.opens_at(p["round"])}
            sig = signature(p["round"])
            try:
                said = open_one(p, sig)
                row |= {short: five(said.get(name)) for name, short in WANTED.items()}
            except Exception as error:  # a stranger's file may be broken in any way
                row["error"] = type(error).__name__
            with path.open("a") as f:
                f.write(json.dumps(row) + "\n")
            count += 1
    return count


def table() -> pd.DataFrame:
    return pd.read_json(HOME / "opened.jsonl", lines=True)


def main() -> None:
    while True:
        if "--loop" in sys.argv:
            time.sleep((MINUTE * 60 - time.time()) % 3600 or 3600)
        try:
            print(capture(), "opened", open_ripe(), flush=True)
        except Exception as error:
            print(time.strftime("%H:%M"), type(error).__name__, error, flush=True)
        if "--loop" not in sys.argv:
            return


if __name__ == "__main__":
    main()
