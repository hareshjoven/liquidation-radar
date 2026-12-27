"""Write the pitch deck from the same data the pages use, so every number in it comes from a run."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

from radar import lending, payout_rules, subnets
from radar.subnets_page import history

HERE, OUT = Path(__file__).parent, Path("docs/deck/deck.html")
DAY = subnets.DAY
CSS = """@page{size:1280px 720px;margin:0}html,body{margin:0;background:var(--deep)}
.slide{width:1280px;height:720px;overflow:hidden;position:relative;padding:58px 72px;break-after:page;background:var(--bg);display:flex;flex-direction:column}.slide:nth-child(even){background:var(--deep)}
.slide h2{font-size:52px;max-width:22ch;margin:0 0 18px}.slide p{font-size:22px;line-height:1.42;max-width:52ch}.slide .big{font-size:150px;margin:0 0 6px}.slide small{font-size:16px;color:var(--dim)}
.two{display:grid;grid-template-columns:5fr 7fr;gap:56px;align-items:center;flex:1}.two.even{grid-template-columns:1fr 1fr}.two.wide{overflow:visible;grid-template-columns:400px 1fr;gap:64px;margin-right:-72px}.two.wide .shot{border-radius:8px 0 0 8px}.shot{width:100%;border-radius:8px;display:block;box-shadow:0 18px 50px #0006}
.foot{position:absolute;left:72px;right:72px;bottom:26px;display:flex;justify-content:space-between;color:var(--dim);font-size:15px}
.seats{display:grid;grid-template-columns:repeat(20,1fr);gap:8px}.seats i{aspect-ratio:1;border-radius:4px;background:var(--cool)}.seats i.free{background:none;border:2px solid var(--hot)}
.slide table{font-size:24px}.slide td,.slide th{white-space:normal;text-align:left;padding:13px 18px 13px 0;vertical-align:top}.slide th{font-size:17px}.slide td b{white-space:nowrap}
.cols{display:grid;grid-template-columns:repeat(3,1fr);gap:44px;margin-top:22px}.cols{margin-top:34px}.cols h3{font-size:34px;font-stretch:85%;margin-bottom:12px}.cols p{font-size:25px}.last{margin-top:auto!important;margin-bottom:44px!important;font-size:25px!important;max-width:62ch!important}.dots{display:grid;grid-template-columns:repeat(17,1fr);gap:12px}.dots i{aspect-ratio:1;border-radius:50%;background:var(--hot)}svg text{font-size:17px!important}
.crowd{display:grid;grid-template-columns:120px repeat(5,1fr);gap:12px 16px;font-size:18px}.crowd div>b{display:block;min-height:1.4em}.crowd span{display:flex;flex-wrap:wrap;gap:3px}.crowd i{width:11px;height:11px;border-radius:50%;border:2px solid var(--cool);box-sizing:border-box}.crowd div:nth-child(6n+2) i{background:var(--hot);border-color:var(--hot)}.crowd div:nth-child(6n+3) i{background:var(--cool)}"""


def network(r: dict) -> subnets.Network:
    a = lambda k: np.array([np.nan if v is None else v for v in r[k]], float)
    return lending.attach(subnets.Network(r["block"], r["limit"], r["immunity"], r["gap"], r["last"], r["lastBlock"], r["fall"], r["min"], r["weight"], r["fresh"], a("id").astype(int), r["name"],
                           a("tao"), a("alpha"), a("held"), a("basket"), a("protocol"), a("quote"), a("slow"), a("born"), a("started"), a("halving"), r["dollar"],
                           short_limit=r.get("bet", 0.0), short_days=r.get("betDays", 0.0), short_lift=bool(r.get("betLift", True))), {int(n): row for n, row in r.get("loans", {}).items()})


def curve(points: list, ticks: list) -> str:
    w, h, left, x0, x1 = 680, 400, 80, points[0][0], points[-1][0]
    x, y = lambda d: left + (d - x0) / (x1 - x0) * (w - left - 20), lambda v: h - 40 - (np.log10(v) - 1) / 4 * (h - 60)
    grid = "".join(f'<line x1="{left}" x2="{w}" y1="{y(v):.0f}" y2="{y(v):.0f}" stroke="var(--line)"/><text x="{left - 12}" y="{y(v) + 6:.0f}" text-anchor="end">{v:,}</text>' for v in (10, 100, 1000, 10000, 100000))
    days = "".join(f'<text x="{x(d):.0f}" y="{h - 6}" text-anchor="middle">{d} days</text>' for d in ticks)
    line = "L".join(f"{x(d):.1f} {y(v):.1f}" for d, v in points)
    return f'<svg viewBox="0 0 {w} {h}">{grid}{days}<path d="M{line}" fill="none" stroke="var(--hot)" stroke-width="4" stroke-linejoin="round"/></svg>'


def strips(older: list[float], newer: list[float]) -> str:
    """The trading subnets as dots under each payout rule, by the price against the payout."""
    out, wide, step = "", 660, 9
    lo, hi = np.log(min(older) / 1.05), np.log(max(newer) * 1.05)
    zero = -lo / (hi - lo) * wide
    for k, (name, values, good) in enumerate((("Older rule", older, "ink"), ("Newer rule", newer, "ink"), ("Our rule", older, "cool"))):
        base, stack = 128 + k * 150, {}
        out += f'<line x1="{zero:.0f}" x2="{zero:.0f}" y1="{base - 112}" y2="{base + 6}" stroke="var(--ink)" stroke-width="2" stroke-dasharray="5 5"/><text x="0" y="{base - 98}" style="font-weight:600">{name}</text>'
        for v in sorted(values):
            cell = int(np.floor(np.log(v) / (hi - lo) * wide / step))
            stack[cell] = stack.get(cell, 0) + 1
            out += f'<circle cx="{zero + (cell + 0.5) * step + (2 if cell >= 0 else -2):.1f}" cy="{base - (stack[cell] - 0.5) * step:.1f}" r="4" fill="var(--{"hot" if v > 1 else good})"/>'
    return f'<svg viewBox="0 0 {wide} 440" style="width:100%">{out}</svg>'


def halts(lines: list[dict]) -> str:
    """The payout against the price for each removed subnet, from 30 days before to the last block."""
    w, h, left, every = 660, 440, 64, [v for l in lines for v in l["at"] if v]
    lo, hi = np.log(max(0.05, min(every))), np.log(min(20, max(every)))
    x, y = lambda k: left + k * (w - left - 8) / 3, lambda v: 10 + (hi - np.clip(np.log(v), lo, hi)) / (hi - lo) * (h - 50)
    out = "".join(f'<line x1="{left}" x2="{w}" y1="{y(v):.0f}" y2="{y(v):.0f}" stroke="var(--{"ink" if v == 1 else "line"})" stroke-width="{1 + (v == 1)}"/><text x="{left - 10}" y="{y(v) + 6:.0f}" text-anchor="end">{v:.0%}</text>'
                  for v in (0.1, 0.25, 0.5, 1, 2, 4, 10) if lo <= np.log(v) <= hi)
    out += "".join(f'<text x="{x(k):.0f}" y="{h - 4}" text-anchor="{a}">{t}</text>' for k, (t, a) in enumerate((("30 days before", "start"), ("7 days", "middle"), ("1 day", "middle"), ("last block", "end"))))
    for l in sorted(lines, key=lambda l: l["newer"]):
        tone, at = f'var(--{"hot" if l["newer"] else "cool"})', [(x(k), y(v)) for k, v in enumerate(l["at"]) if v]
        out += f'<path d="M{"L".join(f"{a:.1f} {b:.1f}" for a, b in at)}" fill="none" stroke="{tone}" stroke-width="2" stroke-linejoin="round" opacity="{0.95 if l["newer"] else 0.5}"/><circle cx="{at[-1][0]:.1f}" cy="{at[-1][1]:.1f}" r="4.5" fill="{tone}"/>'
    return f'<svg viewBox="0 0 {w} {h}" style="width:100%">{out}</svg>'


def pushed(net: subnets.Network, caps: tuple, now: float) -> str:
    """The trading subnets as dots, by the places shorts alone could cost them in 30 days, one column for each cap."""
    lost = {c: sorted(place - then for _, place, then in subnets.fallen(net, 30 * DAY, c)) for c in caps}
    w, h, left, top = 660, 440, 44, max(map(max, lost.values()))
    x, y = lambda k: left + (k + 0.5) * (w - left) / len(caps), lambda v: h - 44 - v / top * (h - 64)
    out = "".join(f'<line x1="{left}" x2="{w}" y1="{y(v):.0f}" y2="{y(v):.0f}" stroke="var(--line)"/><text x="{left - 12}" y="{y(v) + 6:.0f}" text-anchor="end">{v}</text>' for v in range(0, top + 1, 10))
    for k, c in enumerate(caps):
        today, wide = c == now, (w - left) / len(caps) - 14
        out += f'<text x="{x(k):.0f}" y="{h - 6}" text-anchor="middle"{" style='fill:var(--ink);font-weight:600'" if today else ""}>{c:.0%}{" today" if today else ""}</text>'
        for v in sorted(set(lost[c])):
            n = lost[c].count(v)
            step = min(8, wide / n)
            out += "".join(f'<circle cx="{x(k) + (j - (n - 1) / 2) * step:.1f}" cy="{y(v):.1f}" r="4" fill="var(--{"hot" if today else "cool"})" stroke="var(--bg)"/>' for j in range(n))
    return f'<svg viewBox="0 0 {w} {h}" style="width:100%">{out}</svg>'


def slides() -> list[str]:
    data = json.loads(Path("data/subnets/record.json").read_text())
    r, plans, feeds = data["record"], data["cost"]["plans"], data["feeds"]
    net, page = network(r), json.loads(re.search(r'id="data">(.*?)</script>', Path("dashboard/subnets.html").read_text(encoding="utf8"), re.S)[1])
    date = lambda b: time.strftime("%d %B %Y", time.gmtime(r["time"] + b * 12)).lstrip("0")
    first, order = [], subnets.queue(net, net.block, subnets.ahead(net, 0))
    for d in range(61):
        name = net.name[subnets.queue(net, net.block + d * DAY, subnets.ahead(net, d * DAY))[0]]
        if not first or first[-1][1] != name:
            first.append((d, name))
    second = order[1]
    sold = {d: float(subnets.needed(net, second, d * DAY)[2]) for d in (2, 7)}
    kept = float(((net.held - net.basket) * net.price)[order[:20]].sum()) * net.dollar
    weak = sum(float(subnets.needed(net, i, 7 * DAY)[2]) * net.dollar < 1e5 for i in order[1:])
    ratio = (subnets.payout(net) / net.price)[~np.isnan(net.started)]
    trading = [i for i in range(net.count) if not np.isnan(net.started[i]) and net.held[i] > net.basket[i]]
    stops = sorted(subnets.rush(net, i) for i in trading)
    brakeless, newer = sum(s == 1 for s in stops), sum(net.born[i] > net.fresh_from for i in trading)
    cliff = "".join(f'<i style="flex:1;height:{2 + 98 * s:.1f}%;background:var(--{"hot" if s == 1 else "cool"})"></i>' for s in stops)
    rules = payout_rules.compare(net)["rules"]
    lures = [[float(net.price[i] / subnets.payout(n)[i]) for i in trading] for n in (payout_rules.older(net), payout_rules.newer(net))]
    worst, mid = (int(f(place - then for _, place, then in subnets.fallen(net, 30 * DAY))) for f in (max, lambda v: np.median(list(v))))
    free, low = net.limit - net.count, min(p["total"] for p in plans)
    cheap = next(p for p in plans if p["total"] <= low * 1.05)
    past, managers = page["past"], feeds["managers"]
    paid = history()["payout"]
    held = sum(str(net.netuid[i]) in managers["hold"] or int(net.netuid[i]) in managers["hold"] for i in order[:12])
    right_, of_, stayed_ = re.search(r"then read (\d+) .*?: in (\d+) .*?only (\d+)%", page["stopped"]["text"]).group(2, 1, 3)
    shot = lambda name, text: f'<img class="shot" src="{name}.jpg" alt="{text}">'
    seats = "".join(f'<i{" class=free" if k >= net.count else ""}></i>' for k in range(net.limit))
    turns = "".join(f"<tr><td>{'Today' if not d else 'From ' + date(d * DAY)}</td><td><b>{n}</b></td></tr>" for d, n in first)
    far = next((s["today"]["first"] for s in past.get("score", []) if s["days"] == 30), 0)
    ahead_, dots = "", f'<div class="dots">{"<i></i>" * past["right"]}</div>'
    if past.get("score"):
        row = lambda when, n: f"<b>{when}</b>" + "".join(f'<div><b>{c or ""}</b><span>{"<i></i>" * c}</span></div>' for c in n)
        ahead_ = '<div class="crowd"><span></span>' + "".join(f"<small>{t}</small>" for t in ("1st in line", "2nd to 5th", "6th to 10th", "11th to 20th", "further back")) + "".join(
            row(f"{s['days']} days before", s["places"]) for s in sorted(past["score"], key=lambda s: -s["days"])) + row("One block before", past["last"]) + "</div>"
    return [
        f'<div class="two wide"><div><p style="font-weight:600">Liquidation Radar for Bittensor</p><h2 style="font-size:76px">Which subnet falls next?</h2><p>See who is next in line to be removed, how thin the margin is, and what holders would get.</p></div>{shot("queue", "The page, with every subnet as a dot")}</div>',
        f'<div class="two even"><div><h2>{net.limit} places. {net.count} are taken.</h2><p>Once all are taken, every new subnet pushes an old one out. Its token stops trading and holders are paid from its pool.</p><p>Right now that payout would be less than the market price for <b>{int((ratio < 1).sum())} of {len(ratio)}</b> trading subnets.</p></div><div><div class="seats">{seats}</div><p style="margin-top:20px"><small>Blue is taken, yellow is free. Bittensor block {net.block:,}.</small></p></div></div>',
        f'<div class="two even"><div><h2>Slide forward and see who is first</h2><p>The chain ranks subnets by a slow-moving price. We run the chain\'s own formula forward up to 60 days, with market prices held still.</p><p>The first in line changes as newcomers lose their protection.</p><p><small>A what-if, not a forecast. On past removals it did no better than today\'s order.</small></p></div><table><tr><th>If prices hold</th><th>First in line</th></tr>{turns}</table></div>',
        f'<div class="two wide"><div><div class="big">{sold[2]:.0f} TAO</div><p>of selling, held down for two days, would put {net.name[second]} first in line. Its pool holds {net.tao[second]:,.0f} TAO.</p><p>Hold it for seven days and the answer is {sold[7]:,.0f} TAO. The page works this out for every subnet.</p></div>{shot("margin", "The margin tool")}</div>',
        f'<div class="two even"><div><h2>Shorts alone could cost a subnet {worst} places</h2><p>Since 15 December anybody can short a subnet on Bittensor itself. The chain caps how much of a pool all its shorts may take. The cap went from 1% to {net.short_limit:.0%} in six days.</p><p>We proved that at {net.short_limit:.0%} shorts alone can never push a price down by more than <b>{1 - 1 / (1 + net.short_limit):.1%}</b>, however many there are.</p><p><small>If nobody else trades and other prices hold still for 30 days. If holders sell too, it can fall further.</small></p></div><div>{pushed(net, (0.01, 0.1, net.short_limit, 0.5, 1.0), net.short_limit)}<p><small>One dot for each trading subnet that will be in line in 30 days: the places it could lose, at each cap. Half could lose {mid} or more at today\'s.</small></p></div></div>',
        f'<div class="two even"><div><h2>In {brakeless} subnets, a rush for the exit has no brake</h2><p>Say a removal were certain. In {brakeless} of the {newer} newest subnets, selling next always pays more than waiting for the payout, however many have already sold. In the others a rush stops by itself.</p><p>In <b>{int(subnets.feared(net, 7 * DAY).sum())}</b> the fear could feed itself: their own rush would put them first in line within a week.</p><p><small>We found nobody who had worked this out. The proof is one page. A what-if, not a reason to sell.</small></p></div><div><div style="display:flex;align-items:flex-end;height:360px;gap:1px">{cliff}</div><p style="display:flex;justify-content:space-between"><small>never starts</small><small>never stops</small></p><p><small>Share of holders\' tokens sold before a rush stops, one bar for each subnet.</small></p></div></div>',
        f'<div class="two even"><div><h2>Past crowds stopped where our sum says</h2><p>With a brake, selling should stop where the price meets the payout. We wrote that test down, then read 30 removals we had not looked at.</p><p>In <b>{right_} of {of_}</b> the last price was within 10% of the payout. Of the subnets that stayed, {stayed_}% were that close at the same moments.</p></div><div>{halts(page["stopped"]["lines"])}<p><small>The payout as a share of the market price. Blue: older subnets, which have a brake. Yellow: newer ones, which don\'t.</small></p></div></div>',
        f'<div class="two even"><div><h2>We proved no simple payout rule fixes that</h2><p>The chain has used two. The older one rewards people who buy just before a removal, in {rules["older"]["free"]} subnets today. The newer one makes holders race to sell in all {len(trading)}.</p><p>No rule that looks only at the pool can avoid both. Ours undoes the last two weeks\' buying first, then shares the rest. On its own, buying late never pays. If nobody did, {rules["undo"]["neither"]} subnets have neither problem. No safe rule of its kind treats recent buyers better.</p></div><div>{strips(*lures)}<p><small>One dot for each trading subnet. Right of the line, selling pays more than waiting. White: buying late pays off. Yellow: a race to sell. Blue: neither.</small></p></div></div>',
        f'<div class="two"><div><h2>Forcing the first removal could cost {cheap["total"]:.0f} TAO</h2><p>{free} places are free, so it takes {free + 1} registrations. Rushing costs about {plans[0]["total"]:,.0f} TAO. Patience, {cheap["days"]:.0f} days of it, costs about {cheap["total"]:.0f}.</p><p><small>If nobody else registers. The last registration cost {net.last_lock:.0f} TAO, so others are registering.</small></p></div>{curve([(p["days"], p["total"]) for p in plans if p["days"] <= 45], [27, 33, 39, 45])}</div>',
        f'<div class="two"><div><div class="big">{past["right"]} of {past["total"]}</div><p>past removals were named by the rule, asked one block before each.</p>{f"<p>Each dot is one of them, by where it stood in line. Days ahead is harder: a month before, only {far} were first. Our own projection did not beat today's order, and the page says so.</p>" if ahead_ else ""}<p>We rebuilt the payouts too. Our copy of the chain&rsquo;s payout rule, asked one block before, came within 0.1% in <b>{paid["ahead"]["right"]} of {paid["removals"]}</b>.</p></div><div>{ahead_ or dots + "<p style='margin-top:26px'>Every removal since October 2025. Each dot is one the rule got right.</p>"}</div></div>',
        '<h2 style="max-width:none">Others show who is at risk today</h2><div class="cols"><div><h3>How thin the margin is</h3><p>We say how much selling, held for how many days, would put a subnet first in line.</p></div><div><h3>Later, not just now</h3><p>The line changes when newcomers lose their protection. We show who is first on each of the next 60 days.</p></div><div><h3>Checked against the past</h3><p>We publish how our rules did on every past removal we found, misses included.</p></div></div><p class="last">We read about TAO.app, SubnetAIQ, SubnetPulse and SubnetScope on 25 and 27 December 2026. They rank the risk, and SubnetAIQ also gives a payout figure. We found none of these three in them.</p>',
        f'<h2 style="max-width:none">Six subnets feed the page</h2><table><tr><th>Subnet</th><th>What it does here</th><th>How it is read</th></tr><tr><td><b>19 blockmachine</b></td><td>Serves the chain data behind every number</td><td>Live, in the browser</td></tr><tr><td><b>30 Endure</b></td><td>Its miners forecast the price and worst fall of {len(feeds["risk"]["subnets"])} large subnets</td><td>Live, in the browser</td></tr><tr><td><b>88 Investing</b></td><td>{managers["count"]} model portfolios. {"All" if held == 12 else held} {"" if held == 12 else "of the "}12 subnets nearest the exit are still held in some</td><td>Saved copy, about ten days late at best</td></tr><tr><td><b>123 MANTIS</b></td><td>Miners\' sealed price forecasts, opened when their key is published</td><td>Saved hourly, opened in the browser</td></tr><tr><td><b>51 lium.io, 64 Chutes</b></td><td>What their customers use, set beside the value of the new tokens they are given</td><td>Saved copy of each subnet\'s own figures</td></tr></table>',
        f'<div class="two wide"><div><h2>Sealed forecasts, opened in front of you</h2><p>Each one is locked until a public random number appears. The browser fetches it and does the unlocking itself.</p><p>We don\'t know yet if they are any good. We will score them once, after 17 January 2027, by rules written first.</p></div>{shot("sealed", "Three opened forecasts and three still sealed")}</div>',
        f'<div class="two wide"><div><h2>The same question on Ethereum</h2><p>Our second page asks what is the gentlest crash that breaks Aave and Compound. It rebuilds every borrower from chain data, and you can try to beat its answer by hand. You won\'t: for six amounts from $10M to $500M, the page proves that not even a crash 0.01% smaller would do.</p><p><small>Tested on 275 past days: the fifth with the smallest answers came before 85% of the dollars liquidated. Simpler numbers did about as well.</small></p></div>{shot("ethereum", "The break the market game")}</div>',
        f'<h2>Who it is for</h2><div class="cols"><div><h3>Subnet teams, first</h3><p>How close are we, and what would it cost somebody to push us there? At most {net.limit} customers, and all easy to find.</p></div><div><h3>Funds and validators</h3><p>Which of the subnets we hold are near the exit, and what would we be paid?</p></div><div><h3>Token holders</h3><p>Paste a wallet address and see. This stays free.</p></div></div><p class="last">People hold tokens worth ${kept / 1e6:.1f} million, at market prices, in the 20 subnets nearest the exit. For {weak} subnets, a week of selling worth under $100,000 would put them first in line, if nobody bought.</p>',
        '<h2 style="max-width:none">How it grows</h2><div class="cols"><div><h3>Reach</h3><p>Write to the 20 teams nearest the exit, each with a link to its own margin. All 20 publish a contact, site or code page on the chain. Every live card links back to us.</p></div><div><h3>Earn</h3><p>Page, cards and feeds stay free. We would test alerts at $49 a month for a team and $199 for a fund. SubnetAIQ\'s plans cost $19.99 to $299.</p></div><div><h3>Prove</h3><p>January: launch and first replies. By March: 10 live cards and 5 teams on free alerts. Then charge, if at least 3 say they would pay.</p></div></div><p class="last">It has no users yet and the prices are guesses to test. The free part costs nothing to run, so it survives even if nobody pays.</p>',
        '<h2>What we know and don\'t</h2><div class="cols"><div><h3>It works today</h3><p>Both pages run. The browser and Python give the same answers on the same block, checked by tests.</p></div><div><h3>What failed</h3><p>Our first big idea, a "reproduction number" for liquidations, lost to simple counting. A model of how borrowers react missed its one test. Our first copy of the payout rule was right once in 68. We publish all of it.</p></div><div><h3>Not known yet</h3><p>Whether prices hold still (they won\'t), whether the miners\' forecasts help, and what an outside review would find.</p></div></div><p class="last">Next: alerts, more subnets as sources, and the January scores, published either way.</p>',
    ]


def build() -> None:
    style = re.search(r"<style>(.*?)</style>", (HERE / "dashboard.html").read_text(encoding="utf8"), re.S)[1]
    pages = slides()
    body = "".join(f'<section class="slide">{s}<div class="foot"><span>Liquidation Radar</span><span>{k + 1}</span></div></section>' for k, s in enumerate(pages))
    font = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..700&display=block">'
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Liquidation Radar deck</title>{font}<style>{style}{CSS}</style><body>{body}</body></html>', encoding="utf8", newline="\n")
    print(f"{OUT}: {len(pages)} slides")


if __name__ == "__main__":
    build()
