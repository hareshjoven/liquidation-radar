"""Copies the log index and the exact code that writes it into evidence/, so a clone can check both."""
import hashlib
import json
import shutil
from pathlib import Path

import pandas as pd

from . import subnets_page
from .rpc import ROOT

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "evidence"
LOGS = {"first-log": ("v1", "forward/ledger.jsonl"), "second-log": ("v3", "forward_pools/ledger.jsonl"), "miners": ("miners", "miners/log.jsonl")}
PAST = {"handovers.json": "handovers.json", "prices.json": "lock.json", "prices-first-check.json": "lock-first-check.json", "backtest.json": "backtest.json"}
sha = lambda data: hashlib.sha256(data).hexdigest()


def digest(folder: Path) -> str:
    return sha("".join(sha(p.read_bytes()) for p in sorted(folder.glob("*.py"))).encode())


def check(name: str) -> int:
    """How many entries the log holds. Raises if one was edited or was not written by the code beside it."""
    lines = (OUT / name / "log.jsonl").read_bytes().decode().splitlines()
    code, before = digest(OUT / name / "radar"), ""
    for i, line in enumerate(lines):
        row = json.loads(line)
        if row.get("previous", row.get("before")) != (sha(before.encode()) if before or "previous" in row else ""):
            raise ValueError(f"{name}: entry {i} does not follow the one before it")
        if row.get("code", code) != code:
            raise ValueError(f"{name}: entry {i} was written by other code")
        before = line
    return len(lines)


def main():
    for name, (frozen, log) in LOGS.items():
        folder = OUT / name / "radar"
        folder.mkdir(parents=True, exist_ok=True)
        for p in (ROOT / "data" / "frozen" / frozen / "radar").glob("*.py"):
            shutil.copyfile(p, folder / p.name)
        # Never publish half a line while the logger is writing.
        text = (ROOT / "data" / log).read_bytes().replace(b"\r\n", b"\n")
        (OUT / name / "log.jsonl").write_bytes(text[:text.rfind(b"\n") + 1])
        print(name, check(name), "entries")
    (OUT / "subnets").mkdir(exist_ok=True)
    for name, saved in PAST.items():
        shutil.copyfile(ROOT / "data" / "subnets" / saved, OUT / "subnets" / name)
    (OUT / "subnets" / "page.json").write_text(json.dumps(subnets_page.ours(), ensure_ascii=False, separators=(",", ":")), encoding="utf8", newline="\n")
    (OUT / "distance").mkdir(exist_ok=True)
    past = ROOT / "data" / "distance"
    rows = [json.loads(p.read_text()) for p in (past / "rows").glob("*.json")]
    pd.DataFrame(rows).sort_values("block").to_csv(OUT / "distance" / "books.csv", index=False, lineterminator="\n")
    (OUT / "distance" / "result.json").write_bytes((past / "result.json").read_bytes().replace(b"\r\n", b"\n"))


if __name__ == "__main__":
    main()
