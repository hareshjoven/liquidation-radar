// Takes the pictures in the README from the real pages: node tools/pictures.mjs
// Needs Node 22 and Edge or Chrome (set BROWSER to its path).
import http from 'node:http'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { spawn } from 'node:child_process';
const root = path.resolve(import.meta.dirname, '..'), out = path.join(root, 'docs/pictures');
const browser = process.env.BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const shots = {
  subnets: ['subnets.html', 1280, 800, `await sleep(3000);return [0,0,1280,800]`],
  market: ['index.html', 1280, 760, `await sleep(5000);[...document.querySelectorAll('button')].find(b=>b.textContent==='Our best').click();await sleep(3500);return [0,0,1280,760]`],
  rules: ['subnets.html', 1280, 1000, `await sleep(1500);const all=document.createElement('main');all.style.cssText='position:absolute;inset:0;z-index:9;background:#0e2168;padding:30px 64px;height:1000px;box-sizing:border-box';
    for(const b of document.querySelectorAll('.rules button')){b.click();await sleep(900);const h=document.createElement('h2');h.textContent=b.textContent;h.style.margin='14px 0 0';const m=document.getElementById('ruleMap').cloneNode(true);m.removeAttribute('id');m.style.marginTop='-20px';
      for(const c of m.querySelectorAll('circle'))c.style.transition='none';all.append(h,m)}
    const k=[...all.querySelectorAll('.key')];k.slice(0,-1).forEach(e=>e.remove());document.body.append(all);all.style.background=getComputedStyle(document.getElementById('rule').closest('section')).backgroundColor;scrollTo(0,0);await sleep(300);const e=all.lastElementChild.getBoundingClientRect();return [0,0,1280,Math.ceil(e.bottom)+24]`],
};
const server = http.createServer((q, r) => { const f = q.url.slice(1).split(/[?#]/)[0]; if (!/^(index|subnets)\.html$/.test(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); r.end(fs.readFileSync(path.join(root, 'dashboard', f))); }).listen(0, '127.0.0.1');
await new Promise(r => server.on('listening', r));
const home = fs.mkdtempSync(path.join(os.tmpdir(), 'radar-pictures-'));
const edge = spawn(browser, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${home}`, '--no-first-run', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const port = await new Promise(r => { let t = ''; edge.stderr.on('data', d => { t += d; const m = t.match(/ws:\/\/127\.0\.0\.1:(\d+)/); if (m) r(m[1]); }); });
setTimeout(() => { console.error('gave up'); edge.kill(); process.exit(1); }, 60000).unref();
fs.mkdirSync(out, { recursive: true });
for (const [name, [file, width, height, script]] of Object.entries(shots)) {
  const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json(), sock = new WebSocket(page.webSocketDebuggerUrl); await new Promise(r => sock.onopen = r);
  let id = 0; const wait = new Map; sock.onmessage = e => { const m = JSON.parse(e.data); wait.get(m.id)?.(m); wait.delete(m.id); };
  const send = (method, params = {}) => new Promise(r => { wait.set(++id, r); sock.send(JSON.stringify({ id, method, params })); });
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 2, mobile: false });
  await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/${file}` });
  await new Promise(r => setTimeout(r, 1500));
  const said = (await send('Runtime.evaluate', { awaitPromise: true, returnByValue: true, expression: `(async()=>{const sleep=ms=>new Promise(r=>setTimeout(r,ms));document.documentElement.style.scrollbarWidth='none';await document.fonts.ready;${script}})()` })).result;
  if (said.exceptionDetails) throw Error(name + ': ' + said.exceptionDetails.exception.description);
  const [x, y, w, h] = said.result.value;
  const { data } = (await send('Page.captureScreenshot', { format: 'webp', quality: 82, clip: { x, y, width: w, height: h, scale: 1 } })).result;
  fs.writeFileSync(path.join(out, name + '.webp'), Buffer.from(data, 'base64')); console.log(name, w, h, Buffer.from(data, 'base64').length); sock.close();
}
edge.kill(); server.close(); setTimeout(() => { try { fs.rmSync(home, { recursive: true, force: true }); } catch {} process.exit(); }, 600);
