// Decodes a saved raw reading with the page's own code and prints the page's answers for Python to check.
const fs = require("fs"), vm = require("vm");
const page = fs.readFileSync(process.argv[2], "utf8"), ask = JSON.parse(fs.readFileSync(0, "utf8"));
const D = JSON.parse(page.split('id="data">')[1].split("</script>")[0]);
const math = page.split("//<math>")[1].split("//</math>")[0];
const out = vm.runInNewContext(`${math};(() => {
  const s = decode(ask.changes, D.keys, D.top, ask.block, 0, ask.loans), every = s.id.map((_, i) => i), safe_ = v => v === Infinity ? -1 : v;
  return { s, price: every.map(i => spot(s, i)), payout: every.map(i => payout(s, i)), bare: every.map(i => payout(lend(s, {}), i)), lock: ask.blocks.map(b => lock(s, b)), soonest: soonest(s),
    accounts: ask.addresses.map(account), stakes: ask.stakes.map(x => [...stakes(x)]), sold: every.map(i => proceeds(s, i, ask.sold[i])),
    lure: [0, 1].map(k => every.map(i => s.started[i] === null ? null : lure(under(s, k), i))), feared: ask.blocks.map(b => feared(s, b)), rush: every.map(i => s.started[i] === null ? null : rush(s, i)), stay: every.map(i => payout(s, i, (s.held[i] - s.basket[i]) * .3)),
    ahead: ask.blocks.map(b => every.map(i => ahead(s, i, b))), queue: ask.blocks.map(b => queue(s, b).map(i => s.id[i])),
    fallen: ask.caps.map(c => fallen(s, 216000, c)), shorted: ask.caps.map(c => every.map(i => shorted(s, i, c))), lastBy: every.map(i => safe_(lastBy(s, i, 216000))),
    push: ask.push.map(([i, x, b]) => pusher(s, i, b).at(x)), climb: ask.climb.map(([i, n, b]) => safe_(pusher(s, i, b).climb(n))),
    needed: ask.blocks.map(b => every.map(i => safe_(needed(s, i, b)))) } })()`, { D, ask, TextDecoder, TextEncoder, Uint8Array });
console.log(JSON.stringify(out));
