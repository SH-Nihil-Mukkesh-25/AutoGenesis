// Draws what the routing code says. All routing happens in router.wasm (gateway/crates/web).
const $ = (s, p = document) => p.querySelector(s), $$ = (s, p = document) => [...p.querySelectorAll(s)];

// ---- light and dark
const root = document.documentElement, systemDark = matchMedia('(prefers-color-scheme: dark)');
const dark = () => (root.dataset.theme ?? (systemDark.matches ? 'dark' : 'light')) === 'dark';
let color = {};
function readTheme() {
  const s = getComputedStyle(root);
  for (const k of ['ink', 'soft', 'line', 'fill', 'moved', 'bad', 'dot', 'bg']) color[k] = s.getPropertyValue('--' + k).trim();
  $('#theme').textContent = dark() ? 'Light' : 'Dark';
}
$('#theme').onclick = () => {
  root.dataset.theme = dark() ? 'light' : 'dark';
  try { localStorage.setItem('theme', root.dataset.theme); } catch {}
  readTheme(); dirty = true;
};
systemDark.addEventListener('change', () => { readTheme(); dirty = true; });
let dirty = true;
readTheme();

// ---- the improvement table: bench/simulation.txt, "Hard day"
const steps = [
  ['Cheapest first, try the next on errors', '', 4068, 2.91],
  ['Stop using a provider that keeps failing', '', 4019, 2.93],
  ['Count waiting and risk, not only price', '', 4042, 2.93],
  ['Stay where the chat is already cached', 'Worse: chats stayed loyal to a provider that had gone silent', 10298, 3.10],
  ['Spread the cost of moving over the chat', '', 7159, 3.01],
  ['Treat silence as failure', '', 4917, 3.02],
  ['Ask a second provider when it is slow', 'Fast, but too expensive: every backup is a second bill', 1191, 3.81],
  ['Ask it only when that is worth the money', '', 2797, 3.16],
  ['Limit extra requests', 'No change here. It protects against storms of retries', 2787, 3.16],
];
const bar = (v, max, text, best) => `<span class="bar${best ? ' best' : ''}"><i style="width:${(v / max * 68).toFixed(1)}%"></i>${text}</span>`;
$('#steps').innerHTML = [...steps, ['OpenRouter’s old rule', 'As published before October 2026', 10057, 3.64]].map(([name, note, wait, cost], i) => {
  const best = i === steps.length - 1, other = i === steps.length;
  return `<tr class="${best ? 'best' : other ? 'other' : ''}"><th scope="row">${other ? '' : i + 1 + '. '}${name}${note ? `<small>${note}</small>` : ''}</th>` +
    `<td data-name="Slowest 1%">${bar(wait, 10298, (wait / 1000).toFixed(1) + ' s', best)}</td><td data-name="Cost">${bar(cost, 3.81, '$' + cost.toFixed(2), best)}</td></tr>`;
}).join('');

// ---- the demo
const providers = [['Cheap', 0.60], ['Middle', 0.75], ['Fast', 1.10]];
const moods = ['Fine', 'Slow', 'Silent', 'Errors'];
const said = [n => `${n} works again. It gets requests back once that pays off.`, n => `${n} now takes six times longer.`, n => `${n} accepts requests and never answers.`, n => `${n} answers every request with an error.`];
$('#providers').innerHTML = providers.map(([n, price], i) => `<fieldset class="row"><legend><b>${n}</b> <span data-share="${i}"></span></legend><div class="seg">` +
  moods.map((m, k) => `<label><input type="radio" name="p${i}" value="${k}"${k ? '' : ' checked'}><span>${m}</span></label>`).join('') + '</div></fieldset>').join('');

const START = 90_000, KEEP = 70_000;
let api, now = 0, mood = [0, 0, 0], faults = [], done = [[], [], []], waiting = [[], [], []], playing = true, visible = true, other = 1;
const read = n => new Float64Array(api.memory.buffer, api.buffer(), n);

function setMood(i, kind) {
  if (mood[i]) faults.findLast(f => f.provider === i).to = now;
  if (kind) faults.push({ provider: i, kind, from: now, to: Infinity });
  mood[i] = kind;
  api.fault(now, i, kind);
}
function advance(to) {
  now = to;
  for (const r of [0, 1, 2]) {
    const b = read(api.advance(r, now));
    for (let i = 0; i < b.length; i += 7) done[r].push({ start: b[i], end: b[i + 1], ok: b[i + 2] > 0, first: b[i + 3], last: b[i + 4], tries: b[i + 5], cost: b[i + 6], y: 0 });
    let old = 0;
    while (old < done[r].length && done[r][old].end < now - KEEP) old++;
    if (old > 500) done[r].splice(0, old);
    waiting[r] = [...read(api.waiting(r))];
  }
}
function begin() {
  api.start(100, 7);
  now = 0; mood = [0, 0, 0]; faults = []; done = [[], [], []];
  // Open on a fault that has just happened, so the picture explains itself.
  for (let t = 100; t <= START; t += 100) {
    advance(t);
    if (t === 55_000) setMood(0, 2);
    if (t === 71_000) setMood(0, 0);
  }
  $$('.controls input').forEach(x => x.checked = x.defaultChecked);
  $('#hint').textContent = 'Cheap went silent for a moment, just before you arrived. Now try it yourself.';
  numbers(); dirty = true;
}

const secs = ms => ms < 9_950 ? (ms / 1000).toFixed(1) + ' s' : Math.round(ms / 1000) + ' s';
function numbers() {
  $$('.trace').forEach((el, k) => {
    const r = k ? other : 0, recent = done[r].filter(d => d.end > now - 20_000), good = recent.filter(d => d.ok);
    // A request that is still waiting has waited at least this long.
    const waits = [...good.map(d => d.end - d.start), ...waiting[r].map(t => now - t)].sort((a, b) => a - b);
    const at = q => waits.length ? waits[Math.min(waits.length - 1, Math.floor(waits.length * q))] : 0;
    const share = recent.length ? 100 * good.length / recent.length : null;
    const cost = good.length ? recent.reduce((s, d) => s + d.cost, 0) / 1000 / good.length : null;
    const row = (name, v, hot) => `<div><dt>${name}</dt><dd${hot ? ' class="hot"' : ''}>${v}</dd></div>`;
    $('.stats', el).innerHTML = row('Typical wait', secs(at(.5)), at(.5) > 3000) + row('Slowest 1%', secs(at(.99)), at(.99) > 9000) +
      row('Answered', share === null ? 'none' : (share > 99.95 ? 100 : share.toFixed(share < 10 ? 1 : 0)) + '%', share === null || share < 99) + row('Per 1,000', cost === null ? 'none' : '$' + cost.toFixed(2));
  });
  const mine = done[0].filter(d => d.end > now - 10_000 && d.ok), d = read(api.decision());
  providers.forEach(([n, price], i) => {
    const share = mine.length ? Math.round(100 * mine.filter(x => x.last === i).length / mine.length) : 0;
    $(`[data-share="${i}"]`).textContent = d[i * 5] ? 'Resting, not used' : `Answers ${share}% of requests`;
  });
  $('#rate').textContent = Math.round(done[0].filter(x => x.end > now - 10_000).length / 10) + ' requests a second';
  $('#scores').innerHTML = providers.map(([n], i) => {
    const [resting, place, money, wait, risk] = d.slice(i * 5, i * 5 + 5), m = v => '$' + (v / 1000).toFixed(2);
    return place ? `<tr class="${place === 1 ? 'won' : ''}"><th scope="row">${n}</th><td>${m(money)}</td><td>${m(wait)}</td><td>${m(risk)}</td><td>${m(money + wait + risk)}</td></tr>`
      : `<tr class="out"><th scope="row">${n}</th><td colspan="4">${resting ? 'Resting after failures' : 'Not considered'}</td></tr>`;
  }).join('');
}

// ---- the pictures
const LOW = 120, HIGH = 32_000, EDGE = 20;
const plots = $$('.trace canvas').map(c => ({ c, g: c.getContext('2d'), w: 0, h: 0 }));
const yOf = (ms, h) => h - 8 - (h - 16) * Math.log(Math.min(HIGH, Math.max(LOW, ms)) / LOW) / Math.log(HIGH / LOW);
const span = w => w < 500 ? 32_000 : 50_000;
const xOf = (t, w) => w - EDGE - (now - t) / span(w) * (w - EDGE);
new ResizeObserver(() => {
  for (const p of plots) {
    const b = p.c.getBoundingClientRect(), k = Math.min(3, devicePixelRatio || 1);
    p.w = b.width; p.h = b.height; p.c.width = Math.round(b.width * k); p.c.height = Math.round(b.height * k);
    p.g.setTransform(k, 0, 0, k, 0, 0);
  }
  dirty = true;
}).observe($('.traces'));

function draw({ g, w, h }, r) {
  if (!w) return;
  g.clearRect(0, 0, w, h);
  g.font = `${w < 500 ? 11 : 13}px Archivo, sans-serif`;
  g.textBaseline = 'top';
 
  for (const f of faults) {
    const a = Math.max(0, xOf(f.from, w)), b = Math.min(w, f.to === Infinity ? w : xOf(f.to, w));
    if (b <= 0) continue;
    g.fillStyle = color.fill; g.fillRect(a, 0, b - a, h);
  }
  g.lineWidth = 1; g.strokeStyle = color.line; g.fillStyle = color.soft;
  for (const ms of [300, 1000, 3000, 10_000]) {
    const y = Math.round(yOf(ms, h)) + .5;
    g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke();
  }
  const R = w < 500 ? 2 : 2.6, many = done[r].length > 1500;
  for (const d of done[r]) {
    const x = xOf(d.end, w), y = yOf(d.end - d.start, h);
    d.x = x; d.y = y;
    if (x < 38) { d.x = -99; continue; }
    if (!d.ok) {
      g.globalAlpha = 1; g.strokeStyle = color.bad; g.lineWidth = 1.8; g.beginPath();
      g.moveTo(x - 3.4, y - 3.4); g.lineTo(x + 3.4, y + 3.4); g.moveTo(x + 3.4, y - 3.4); g.lineTo(x - 3.4, y + 3.4); g.stroke();
      continue;
    }
    g.globalAlpha = many && d.tries < 2 ? .45 : .9;
    g.fillStyle = d.tries > 1 ? color.moved : color.dot;
    g.beginPath(); g.arc(x, y, d.tries > 1 ? R + .5 : R, 0, 7); g.fill();
  }
  g.globalAlpha = 1; g.strokeStyle = color.dot; g.lineWidth = 1.3;
  // Unfinished requests climb the right edge until somebody answers.
  waiting[r].forEach((t, i) => { g.beginPath(); g.arc(w - EDGE + 7 + (t * 7 % 9), yOf(now - t, h), R, 0, 7); g.stroke(); });
  // Labels last. The scale gets a patch of background so grid lines do not run through it.
  const label = (text, x, y, ink, patch) => {
    const tw = g.measureText(text).width;
    g.globalAlpha = patch ? .82 : 0; g.fillStyle = color.bg; g.fillRect(x - 2, y - 1, tw + 4, 15); g.globalAlpha = 1;
    g.fillStyle = ink; g.fillText(text, x, y);
  };
  for (const ms of h < 150 ? [1000, 10_000] : [300, 1000, 3000, 10_000]) label(ms / 1000 + ' s', 2, yOf(ms, h) + 2, color.soft, true);
  let rows = [];
  for (const f of faults) {
    const a = Math.max(34, xOf(f.from, w) + 4), b = f.to === Infinity ? w : xOf(f.to, w);
    if (b < 20) continue;
    const text = `${providers[f.provider][0]}: ${moods[f.kind].toLowerCase()}`, tw = g.measureText(text).width, x = Math.min(a, w - tw - 4);
    let k = 0; while (rows[k] > x) k++;
    rows[k] = x + tw + 8;
    label(text, x, 3 + k * 15, color.ink);
  }
}

function frame(t) {
  const step = Math.min(100, t - (frame.last ?? t)); frame.last = t;
  if (playing && visible && step > 0) { advance(now + step); dirty = true; }
  if (dirty) { plots.forEach((p, k) => draw(p, k ? other : 0)); dirty = false; }
  if (playing && visible && t - (frame.told ?? 0) > 400) { numbers(); frame.told = t; }
  requestAnimationFrame(frame);
}

// ---- what a dot means
const tip = $('#tip');
function look(e, k) {
  const p = plots[k], b = p.c.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top;
  let best, near = 18 ** 2;
  for (const d of done[k ? other : 0]) { const q = (d.x - x) ** 2 + (d.y - y) ** 2; if (q < near) { near = q; best = d; } }
  tip.hidden = !best;
  if (!best) return;
  const a = providers[best.first][0], z = providers[best.last][0], ms = best.end - best.start, wait = ms < 1000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(1) + ' s';
  tip.textContent = !best.ok ? `Failed after ${wait}. Asked ${best.tries === 1 ? 'one provider' : best.tries + ' times'}.`
    : best.tries === 1 ? `${z} answered after ${wait}.` : a === z ? `Asked ${a} first, then another. ${z} answered after ${wait}.` : `${a} was asked first. ${z} answered after ${wait}.`;
  const home = $('.traces').getBoundingClientRect(), left = b.left - home.left + best.x;
  tip.style.left = Math.max(0, Math.min(home.width - tip.offsetWidth, left - tip.offsetWidth / 2)) + 'px';
  tip.style.top = b.top - home.top + best.y + (best.y > 60 ? -tip.offsetHeight - 10 : 12) + 'px';
}
plots.forEach((p, k) => {
  p.c.addEventListener('pointermove', e => look(e, k));
  p.c.addEventListener('pointerdown', e => look(e, k));
  p.c.addEventListener('pointerleave', () => { tip.hidden = true; });
});

// ---- controls
function play(on) { playing = on; $('#pause').textContent = on ? 'Pause' : 'Play'; }
$('#pause').onclick = () => play(!playing);
$('#reset').onclick = () => { begin(); play(true); };
$('#other').onchange = e => { other = +e.target.value; numbers(); dirty = true; };
$('.controls').addEventListener('change', e => {
  const { name, value } = e.target;
  if (name === 'traffic') {
    api.traffic(now, +value);
    $('#hint').textContent = +value > 100 ? 'Ten times more chats. Cheap allows only 60 requests a second, so it starts to refuse some.' : 'Back to normal traffic.';
  } else {
    const i = +name[1];
    setMood(i, +value);
    $('#hint').textContent = mood.every(m => m > 1) ? 'All three are down. No router can help now. Bring one back and watch it recover.' : said[+value](providers[i][0]);
  }
  play(true); dirty = true;
});
new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe($('#why').previousElementSibling);

try {
  const file = await fetch('router.wasm');
  if (!file.ok) throw new Error(file.status);
  api = (await WebAssembly.instantiate(await file.arrayBuffer())).instance.exports;
  begin();
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) play(false);
  requestAnimationFrame(frame);
} catch (e) {
  console.error(e);
  $('#hint').textContent = 'The demo could not start in this browser. The results below still work.';
}
