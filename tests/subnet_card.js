// Draws the card for other sites with the page's own code, for each case the test sends.
const fs = require("fs"), vm = require("vm");
const page = fs.readFileSync(process.argv[2], "utf8"), ask = JSON.parse(fs.readFileSync(0, "utf8"));
const D = JSON.parse(page.split('id="data">')[1].split("</script>")[0]);
const line = name => page.split("\n").find(l => l.startsWith(`const ${name}=`));
const math = page.split("//<math>")[1].split("//</math>")[0], card = page.split("// The card for other sites.")[1].split("\n").slice(1).join("\n").split("const own=")[0];
const need = ["MONTHS", "nth", "nice", "esc", "num", "tao", "date"].filter(n => !math.includes(`const ${n}=`) && !math.includes(`,${n}=`)).map(line).filter(Boolean);
const out = vm.runInNewContext(`${math}\nlet S=D.record,live=true;\n${need.join("\n")}\n${card};ask.map(c => { S = { ...D.record, ...c.change, name: D.record.name.map((n, i) => c.name && i === c.at ? c.name : n) }; return card(c.at) })`,
  { D, ask, URL, location: { href: "https://example.org/subnets.html?badge#1" }, TextDecoder, TextEncoder, Uint8Array, Intl, console });
console.log(JSON.stringify(out));
