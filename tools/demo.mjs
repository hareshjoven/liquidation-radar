// Records the captioned demo video from the real pages: node tools/demo.mjs [out.mp4]
// With `pitch` it records the pitch video instead, from tools/pitch.html and the numbers of `python -m radar.facts`: node tools/demo.mjs pitch [out.mp4]
// Needs Node 22, ffmpeg and Edge or Chrome (set BROWSER to its path). Every number in a caption is read off the page while recording.
import http from 'node:http'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { spawn, spawnSync } from 'node:child_process';
const root = path.resolve(import.meta.dirname, '..'), pitch = process.argv[2] === 'pitch', out = path.resolve(process.argv[pitch ? 3 : 2] || path.join(root, `data/preview/${pitch ? 'pitch' : 'demo'}.mp4`));
const browser = process.env.BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const facts = pitch && Object.fromEntries(spawnSync('python', ['-m', 'radar.facts'], { cwd: root, encoding: 'utf8', env: { ...process.env, PYTHONUTF8: '1' } }).stdout.trim().split(/\r?\n/).map(l => l.split(/ {2,}|(?<=^.{55}) /)));
const stage = pitch ? fs.readFileSync(path.join(root, 'tools/pitch.html')) : `<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..700&display=swap"><style>
*{box-sizing:border-box}body{margin:0;width:1280px;height:720px;overflow:hidden;background:#071233;color:#fff;font-family:Archivo,Arial,sans-serif}
iframe{transition:opacity .35s;position:absolute;left:0;top:0;width:1600px;height:760px;border:0;transform:scale(.8);transform-origin:0 0}
#say{position:absolute;left:0;right:0;top:608px;height:112px;background:#071233;display:flex;align-items:center;padding:0 48px;font-size:29px;line-height:1.25;font-weight:600;letter-spacing:-.01em;text-wrap:balance}
#say span{transition:opacity .22s}#hand{position:absolute;left:0;top:0;width:30px;height:30px;z-index:3;transform:translate(640px,520px)}
#ring{position:absolute;width:44px;height:44px;margin:-22px;border:3px solid #ffd130;border-radius:50%;opacity:0;z-index:2}</style>
<iframe src="/index.html"></iframe><iframe src="/subnets.html" id="page"></iframe><div id="say"><span></span></div><div id="ring"></div>
<svg id="hand" viewBox="0 0 24 24"><path d="M4 2l15 12-7 .8L8.600 22z" fill="#fff" stroke="#071233" stroke-width="1.6" stroke-linejoin="round"/></svg>
<script>
let page=document.getElementById('page');const other=document.querySelector('iframe'),first=page,hand=document.getElementById('hand'),ring=document.getElementById('ring'),line=document.querySelector('#say span');
const sleep=ms=>new Promise(r=>setTimeout(r,ms)),D=()=>page.contentDocument,W=()=>page.contentWindow,$=q=>D().querySelector(q),text=q=>$(q).innerText.trim();
const ease=t=>t<.5?4*t*t*t:1-(2-2*t)**3/2,tween=(ms,f)=>new Promise(r=>{let a;requestAnimationFrame(function go(t){a??=t;const k=Math.min(1,(t-a)/ms);f(ease(k));k<1?requestAnimationFrame(go):r()})});
let at=[640,520];
// Long enough to read aloud: 2.7 words a second, and never under three seconds.
const said=[],began=()=>performance.now()/1e3;async function say(s,extra=0){said.push([began(),s]);line.style.opacity=0;await sleep(230);line.textContent=s;line.style.opacity=1;await sleep(Math.max(3000,s.split(' ').length/2.7*1000)+extra)}
async function show(q,gap=36){line.style.opacity=0;const a=W().scrollY,b=Math.max(0,Math.min(D().documentElement.scrollHeight-W().innerHeight,a+(typeof q=='string'?$(q):q).getBoundingClientRect().top-gap));await tween(900,k=>W().scrollTo({top:a+(b-a)*k,behavior:'instant'}));await sleep(250)}
async function point(e){e=typeof e=='string'?$(e):e;const r=e.getBoundingClientRect(),b=[(r.left+Math.min(r.width/2,220))*.8,(r.top+r.height/2)*.8],a=at;await tween(650,k=>hand.style.transform='translate('+(a[0]+(b[0]-a[0])*k-5)+'px,'+(a[1]+(b[1]-a[1])*k-3)+'px)');at=b;return e}
async function press(e){e=await point(e);ring.style.left=at[0]+'px';ring.style.top=at[1]+'px';ring.animate([{opacity:1,transform:'scale(.3)'},{opacity:0,transform:'scale(1.3)'}],450);await sleep(120);e.click();await sleep(300)}
const button=(q,t)=>[...D().querySelectorAll(q+' button')].find(b=>b.innerText.trim()==t);
const need=(s,re)=>{const m=s.match(re);if(!m)throw Error('caption number missing: '+re+' in '+s);return m.slice(1)};
async function turn(to){line.style.opacity=0;first.style.opacity=to==first?1:0;first.style.pointerEvents=to==first?'':'none';page=to;await sleep(500)}
async function film(){
  const [free,all]=need(text('#places'),/(\\d+) of (\\d+) places are free/),live=/^Live/.test(text('#state'));
  await say('Bittensor has '+all+' places for subnets. '+(all-free)+' are taken. Once they run out, every new subnet pushes an old one out.');
  await point('#who');await say('First in line today is '+text('#who')+'. '+(live?'The browser just read that from the chain itself, through subnet 19.':'This is a saved reading of the chain.'));
  await press('#play');await say('Now run the chain\\u2019s own formula 60 days ahead, with prices held still. It\\u2019s a what-if: on the past, it did no better than today\\u2019s order.');
  await show('#one');const who=need(text('#needText'),/make (.+?) first in line/)[0];await point('#need');
  await say('How safe is one subnet? Selling worth '+text('#need')+', held down for '+need(text('#needText'),/held down for (\\d+ days?)/)[0]+', would put '+who+' first in line.');
  await show('#mine');await press('#sample');await sleep(500);
  await say('Paste a wallet address to see what it holds near the exit. This one is invented.');
  const iota=[...$('#pick').options].find(o=>/iota/i.test(o.text));$('#pick').value=iota.value;$('#pick').dispatchEvent(new (W().Event)('change',{bubbles:true}));await show('#views');
  await point('#held');await say(text('#held')+' model portfolios on subnet 88 hold iota. Miners on subnet 30 expect its worst fall this month to be about '+need(text('#expect'),/([\\d.]+ ?%)/)[0]+'.');
  if(!$('#limitBox').hidden){await show('#limitBox',20);const cap=$('#limit'),today=+cap.value,set=v=>{cap.value=v;cap.dispatchEvent(new (W().Event)('input',{bubbles:true}))};const r=cap.getBoundingClientRect(),knob=v=>[(r.left+13+(r.width-26)*v/cap.max)*.8,(r.top+r.height/2)*.8],put=b=>{at=b;hand.style.transform='translate('+(b[0]-5)+'px,'+(b[1]-3)+'px)'};set(0);{const a=at,b=knob(0);await tween(650,k=>put([a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k]))}
    await tween(2200,k=>{const v=Math.round(today*k);if(v!=cap.value)set(v);put(knob(v))});
    await say('Since 15 December anyone can short a subnet. We proved how far shorts alone can push at today\\u2019s cap: at most '+need(text('#limitText'),/more than ([\\d.]+%) lower/)[0]+' off the price, and '+need(text('#limitTitle'),/up to (\\d+) place/)[0]+' places in line.')}
  await show('#run',20);await say('If a removal were certain, should holders sell first or wait for the payout? '+text('#runTitle')+'.');
  const crowd=$('#crowd');crowd.scrollIntoView({block:'center',behavior:'smooth'});await sleep(600);await point(crowd);await tween(2600,k=>{crowd.value=99*k;crowd.dispatchEvent(new (W().Event)('input',{bubbles:true}))});
  await say(text('#runSay')+'');
  if($('#stopTitle')){await show('#stopTitle',20);const seen=text('#stopText');await say('Past prices agree. In '+need(seen,/: in (\\d+) the last/)[0]+' of '+need(seen,/then read (\\d+)/)[0]+' removals we tested, the last price was within a tenth of the payout.')}
  await show('#rule',20);const law=k=>button('.rules',['Older rule','Newer rule','Our rule'][k]);await press(law(0));
  await say('Could a better payout rule stop that? The older of Bittensor\\u2019s two pays people for buying just before a removal, in '+need(text('#ruleSay'),/In (\\d+) subnets/)[0]+' subnets.');
  await press(law(1));await say('The newer one makes holders race to sell in every subnet. We proved that no rule which looks only at the pool can avoid both.');
  await press(law(2));await say('Our rule undoes the last two weeks of buying before it pays. In '+need(text('#ruleSay'),/holders in (\\d+) subnets/)[0]+' subnets, that leaves neither problem.');
  await show('#pastTitle');const [right,tried]=need(text('#pastTitle'),/(\\d+) out of (\\d+)/);
  await say('Is the rule right? It named the correct subnet in '+right+' of '+tried+' removals since October 2025.');
  await show('#sealText',20);const locked=button('#seals','Try it early'),ready=button('#seals','Open it');
  if(locked){await press(locked);await say('These are sealed price forecasts from subnet 123. The key to this one hasn\\u2019t been published yet.')}
  await press(ready);await say('The key to this one has. The browser fetches it and opens the forecast.',300);
  W().scrollTo(0,0);await turn(other);await press(button('#goal','$100M'));await press(button('#tries','Our best'));
  await say('The same question on Ethereum: the gentlest crash that breaks $100 million of loans. Can you beat ours?');
  const day=first.contentDocument.getElementById('day');day.value=0;day.dispatchEvent(new (first.contentWindow.Event)('input',{bubbles:true}));first.contentWindow.scrollTo(0,0);await turn(first);

  await say('Liquidation Radar for Bittensor. One free page, no server.',300);
}
</script>`;
const kinds = { '.html': 'text/html; charset=utf-8', '.json': 'application/json', '.js': 'text/javascript' };
const server = http.createServer((q, r) => {
  const name = path.basename(q.url.split('?')[0]);
  const body = q.url == '/' ? stage : q.url == '/facts' ? facts && JSON.stringify(facts) : fs.existsSync(path.join(root, 'dashboard', name)) && name && fs.readFileSync(path.join(root, 'dashboard', name));
  r.writeHead(body ? 200 : 404, { 'content-type': kinds[path.extname(name)] || kinds['.html'] }); r.end(body || '');
}).listen(0, '127.0.0.1');
await new Promise(r => server.on('listening', r));
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'radar-demo-'));
const edge = spawn(browser, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${path.join(temp, 'profile')}`, '--no-first-run', '--mute-audio', '--hide-scrollbars', '--force-device-scale-factor=1.5', '--window-size=1280,720', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const port = await new Promise(r => { let t = ''; edge.stderr.on('data', d => { t += d; const m = t.match(/ws:\/\/127\.0\.0\.1:(\d+)/); if (m) r(m[1]); }); });
const tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json(), socket = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise(r => socket.onopen = r);
let id = 0; const waiting = new Map, frames = [];
const send = (method, params = {}) => new Promise(r => { waiting.set(++id, r); socket.send(JSON.stringify({ id, method, params })); });
socket.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id) { waiting.get(m.id)?.(m); waiting.delete(m.id); }
  else if (m.method == 'Page.screencastFrame') {
    const file = path.join(temp, `${frames.length}.jpg`); fs.writeFileSync(file, Buffer.from(m.params.data, 'base64'));
    frames.push([file, m.params.metadata.timestamp]); send('Page.screencastFrameAck', { sessionId: m.params.sessionId });
  } else if (m.method == 'Runtime.exceptionThrown') console.log('page error:', m.params.exceptionDetails.exception?.description);
};
const run = async code => { const r = await send('Runtime.evaluate', { expression: `(async()=>{${code}})()`, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw Error(r.result.exceptionDetails.exception.description); return r.result.result.value; };
let failed;
try {
  await send('Page.enable'); await send('Runtime.enable'); await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1.5, mobile: false });
  await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/` });
  await run(`await new Promise(r=>setTimeout(r,9000));await document.fonts.ready;if(window.ready)await ready()`);
  await send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 1920, maxHeight: 1080 });
  const start = Date.now() / 1e3; const said = await run('const a=began();await film();return said.map(([t,s])=>[t-a,s])'); const end = Date.now() / 1e3;
  await send('Page.stopScreencast'); for (const [t, s] of said) console.log(`${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}  ${s}`);
  const list = frames.map(([file, at], i) => `file '${file.replaceAll('\\', '/')}'\nduration ${Math.max(0.001, (frames[i + 1]?.[1] ?? end) - Math.max(at, i ? 0 : start)).toFixed(4)}`).join('\n');
  fs.writeFileSync(path.join(temp, 'list.txt'), `${list}\nfile '${frames.at(-1)[0].replaceAll('\\', '/')}'\n`);
  const made = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', path.join(temp, 'list.txt'), '-vf', 'fps=30,scale=1920:1080:flags=lanczos,format=yuv420p', '-c:v', 'libx264', '-threads', '4', '-preset', 'medium', '-crf', '21', '-movflags', '+faststart', out], { stdio: 'inherit' });
  if (made.status) throw Error('ffmpeg failed');
  const long = +spawnSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', out]).stdout; if (!(long < 178)) throw Error(`${long} seconds: too long, the limit is three minutes`);
  console.log(`${out}: ${long.toFixed(0)} seconds, ${frames.length} frames captured, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB`);
} catch (e) { failed = e; }
edge.kill(); server.close(); socket.close();
await new Promise(r => setTimeout(r, 800)); try { fs.rmSync(temp, { recursive: true, force: true }); } catch {}
if (failed) { console.error(failed.message); process.exit(1); }
process.exit();
