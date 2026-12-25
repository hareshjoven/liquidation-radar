// Runs the page's own maths on the page's own data and prints the answers for Python to check.
const fs = require("fs"), vm = require("vm");
const page = fs.readFileSync(process.argv[2], "utf8"), ask = JSON.parse(fs.readFileSync(0, "utf8"));
const D = JSON.parse(page.split('id="core">')[1].split("</script>")[0]);
const math = page.split("//<math>")[1].split("//</math>")[0];
const out = vm.runInNewContext(`const B=D.board;${math};({
  moves: ask.moves.map(m => ({ ...past(m), size: size(m), often: often(m) })),
  aims: ask.aims.map(k => ({ move: aim(k), left: left(k, aim(k)) })),
  weights: [...W], debt: [...owe], year: [...year] })`, { D, ask, atob });
console.log(JSON.stringify(out));
