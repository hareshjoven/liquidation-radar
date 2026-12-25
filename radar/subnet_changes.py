"""What changed in the removal line since the last reading, as Atom feeds: one for the whole line and one for each subnet.

There is no server and no database. The last reading is published next to the feeds, so each run reads it back from the site,
compares it with the chain and publishes both again. `python -m radar.subnet_changes <folder> <site address> [start]`.
"""
from __future__ import annotations

import json
import sys
import time
import unicodedata
import uuid
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from radar import subnets

KEEP = 300              # entries kept in all
SHOW = 40               # entries in one feed
CLEAR = 1.005           # a new first place is announced once the old one is this far above it, so two level prices don't flap
BANDS = ((5, 6), (10, 12))  # told on reaching the first place, and on getting past the second


def clean(name: str) -> str:
    """Anyone can write anything in a subnet's name."""
    plain = "".join(" " if c.isspace() else c for c in name if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(plain.split())[:40].strip()


def nth(n: int) -> str:
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def compare(old: dict | None, net: subnets.Network) -> tuple[dict, list[dict]]:
    line = [int(net.netuid[i]) for i in subnets.queue(net)]
    place = {n: k + 1 for k, n in enumerate(line)}
    now = {int(n): {"born": int(net.born[i]), "name": clean(net.name[i]) or f"Subnet {n}", "started": bool(~np.isnan(net.started[i])),
                    "slow": float(net.slow[i]), "band": 0} for i, n in enumerate(net.netuid)}
    before = {int(n): s for n, s in old["subnets"].items()} if old else {}
    label = lambda n, s=None: f"{(s or now[n])['name']} ({n})"
    taken, out = f"{len(now)} of {net.limit} places are taken", []
    tell = lambda kind, n, title, text, main=True: out.append({"kind": kind, "id": n, "born": (now.get(n) or before.get(n) or {"born": 0})["born"],
                                                               "title": title, "text": text, "main": main})
    same = {n for n in now if n in before and before[n]["born"] == now[n]["born"]}

    for n in sorted(set(before) - same):
        was = before[n]
        tell("removed", n, f"{label(n, was)} was removed", f"It held number {n} since block {was['born']:,}. {taken}.")
        out[-1]["born"] = was["born"]
    for n in sorted(set(now) - same) if old else []:
        tell("new", n, f"{label(n)} is new", f"It registered at block {now[n]['born']:,} and is protected until block {now[n]['born'] + net.immunity:,}. {taken}.")
    for n in sorted(same):
        if now[n]["started"] and not before[n]["started"]:
            tell("started", n, f"{label(n)} started trading", "Its slow price now begins to follow its market price.")
        if n in place and before[n]["band"] is None:
            tell("open", n, f"{label(n)} lost its newcomer's protection", f"It joins the line in {nth(place[n])} place of {len(line)}.")

    first = line[0] if line else None
    held = old and old["first"]
    if held and held[0] in same and held[0] in place and first != held[0] and now[held[0]]["slow"] < CLEAR * now[first]["slow"]:
        first = held[0]
    if old and first is not None and (not held or held != [first, now[first]["born"]]):
        gone = held and held[0] in same
        tell("first", first, f"{label(first)} is now first in line to be removed",
             (f"It takes that place from {label(held[0])}. " if gone else "") + ("The next registration can remove it." if len(now) >= net.limit else f"Nothing is removed until every place is taken, and {taken}."))
        if gone:
            tell("left", held[0], f"{label(held[0])} is no longer first in line", f"It is {nth(place[held[0]])} of {len(line)}." if held[0] in place else "It is protected again.", False)

    for n, s in now.items():
        if n not in place:
            s["band"] = None
            continue
        was = before[n]["band"] if n in same and before[n]["band"] is not None else 0
        s["band"] = next((enter for enter, leave in BANDS if place[n] <= (leave if 0 < was <= enter else enter)), 0)
        if n in same and before[n]["band"] is not None and s["band"] != was:
            nearer = s["band"] and (not was or s["band"] < was)
            tell("near" if nearer else "away", n, f"{label(n)} is {nth(place[n])} in line",
                 f"It has come within {s['band']} places of the exit." if nearer else f"It has moved out of the {was} places nearest the exit.", False)

    full = len(now) >= net.limit
    if old and full != old["full"]:
        tell("full" if full else "room", first or 0, f"All {net.limit} places are taken" if full else "There is a free place again",
             (f"The next registration removes a subnet. First in line is {label(first)}." if first else "Every subnet is protected.") if full else f"{taken}, so a registration removes nobody.")
    if not old:
        far = subnets.soonest(net) / subnets.DAY
        tell("start", 0, "This feed has started", f"{taken}. " + (f"First in line is {label(first)}. " if first else "") + f"No removal is possible for at least {far:.1f} days.")
    return {"block": net.block, "limit": net.limit, "full": full, "first": [first, now[first]["born"]] if first else None, "subnets": now}, out


def advance(state: dict | None, net: subnets.Network, now: int) -> dict:
    if state and net.block <= state["seen"]["block"]:
        raise ValueError(f"block {net.block} is not after block {state['seen']['block']}")
    seen, new = compare(state and state["seen"], net)
    stamp = [e | {"block": net.block, "time": now} for e in new]
    return {"seen": seen, "entries": (stamp[::-1] + (state["entries"] if state else []))[:KEEP]}


def atom(state: dict, site: str, n: int | None = None) -> str:
    when = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
    mark = lambda *x: uuid.uuid5(uuid.NAMESPACE_URL, "/".join(map(str, ("bittensor-removal-line", *x)))).urn
    rows = [e for e in state["entries"] if (e["main"] if n is None else e["id"] == n or e["kind"] in ("full", "room", "start"))][:SHOW]
    here = state["seen"]["subnets"].get(n)
    name = "Bittensor's removal line" if n is None else f"{here['name'] if here else 'Subnet'} ({n}) in Bittensor's removal line"
    page = lambda x: f"{site}/subnets.html" + (f"#{x}" if x else "")
    body = "".join(f"<entry><id>{mark(e['kind'], e['id'], e['born'], e['block'])}</id><title>{escape(e['title'])}</title><updated>{when(e['time'])}</updated>"
                   f"<link href={quoteattr(page(e['id']))}/><summary>{escape(e['text'])} Block {e['block']:,}.</summary></entry>\n" for e in rows)
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><id>{mark("feed", n or "all")}</id><title>{escape(name)}</title>'
            f"<updated>{when(rows[0]['time'] if rows else 0)}</updated><author><name>Liquidation Radar</name></author><link href={quoteattr(page(n))}/>"
            f"<link rel=\"self\" href={quoteattr(f'{site}/feed/{n or 'all'}.xml')}/>\n{body}</feed>\n")


def write(state: dict, folder: Path, site: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for n in [None, *sorted({*state["seen"]["subnets"], *(e["id"] for e in state["entries"] if e["id"])})]:
        (folder / f"{n or 'all'}.xml").write_text(atom(state, site, n), encoding="utf8", newline="\n")
    (folder / "state.json").write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf8", newline="\n")


def published(site: str) -> dict:
    """The last state. A missing one stops the run: starting over would silently lose the history."""
    import requests
    got = requests.get(f"{site}/feed/state.json", timeout=30)
    got.raise_for_status()
    return got.json()


if __name__ == "__main__":
    from radar.substrate import Chain
    folder, site = Path(sys.argv[1]), sys.argv[2].rstrip("/")
    last = None if "start" in sys.argv[3:] else published(site)
    state = advance(last, subnets.read(Chain()), int(time.time()))
    write(state, folder, site)
    new = [e for e in state["entries"] if e["block"] == state["seen"]["block"]]
    print(f"block {state['seen']['block']:,}: {len(new)} new", *(e["title"] for e in new), sep="\n  ")
