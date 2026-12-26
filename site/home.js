const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const icon = id => `<svg class="i" aria-hidden="true"><use href="icons.svg#${id}"/></svg>`;

// ---- the picture: an app, AutoGenesis and three companies that can be switched off
const firms = [{ name: 'Groq', id: 'groq' }, { name: 'Together', id: 'together' }, { name: 'Ollama', id: 'ollama' }].map(f => ({ ...f, on: true }));
const titles = ['Ten Quiet Mornings', 'What the Rain Taught Me', 'Small Steps, Long Road', 'Notes from a Slow Week'];
$('#firms').innerHTML = firms.map((f, i) => `<button type="button" role="switch" aria-checked="true" class="firm glass" data-i="${i}">${icon(f.id)}<span class="text"><b>${f.name}</b><small></small></span><span class="sw"></span></button>`).join('');
const roads = $('#roads'), stage = $('#stage'), calm = matchMedia('(prefers-reduced-motion: reduce)');
let lines = [], known = 0, turn = 0;
const best = () => firms.findIndex(f => f.on);

function lay() {
  const o = stage.getBoundingClientRect(), box = e => { const r = e.getBoundingClientRect(); return { l: r.left - o.left, r: r.right - o.left, t: r.top - o.top, b: r.bottom - o.top, x: (r.left + r.right) / 2 - o.left, y: (r.top + r.bottom) / 2 - o.top }; };
  const a = box($('#app')), h = box($('#hub')), side = a.r < h.l;
  const curve = (p, q) => side ? `M${p.r} ${p.y}C${(p.r + q.l) / 2} ${p.y} ${(p.r + q.l) / 2} ${q.y} ${q.l} ${q.y}` : `M${p.x} ${p.b}C${p.x} ${(p.b + q.t) / 2} ${q.x} ${(p.b + q.t) / 2} ${q.x} ${q.t}`;
  roads.innerHTML = [curve(a, h), ...$$('.firm').map(f => curve(h, box(f)))].map(d => `<path d="${d}"/>`).join('');
  lines = [...roads.children];
  paint();
}
function paint() {
  const b = best();
  $$('.firm').forEach((el, i) => {
    el.setAttribute('aria-checked', firms[i].on);
    el.classList.toggle('use', i === b);
    el.querySelector('small').textContent = !firms[i].on ? 'Not working' : i === b ? 'Answering' : 'Ready';
  });
  lines.forEach((l, i) => l.setAttribute('class', i === 0 ? 'on' : !firms[i - 1].on ? 'off' : i - 1 === b ? 'on' : ''));
}
function answer(i) {
  $('#reply').innerHTML = i < 0 ? 'Sorry, nobody can answer right now.' : `“${titles[turn++ % titles.length]}”<small>${icon(firms[i].id)}Answered by ${firms[i].name}</small>`;
}
$('#firms').onclick = e => {
  const el = e.target.closest('.firm');
  if (!el) return;
  const f = firms[el.dataset.i], before = best();
  f.on = !f.on;
  const b = best();
  $('#say').textContent = b < 0 ? 'All three are off, so nobody can answer. Switch one back on.'
    : !f.on && b !== before ? `${f.name} stopped, so ${firms[b].name} answers now. Your app didn’t change.`
    : !f.on ? `${f.name} is off, but it wasn’t needed. ${firms[b].name} still answers.`
    : b !== before ? `${f.name} is back and gets the questions again.` : `${f.name} is back and ready to help.`;
  paint();
  if (calm.matches) answer(b);
};

let seen = false;
new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(stage);
new ResizeObserver(lay).observe(stage);
const pause = ms => new Promise(r => setTimeout(r, ms));
/** Moves a dot along road n. `until` is how far it gets, from 0 to 1. */
function ride(n, back, kind = '', until = 1) {
  return new Promise(done => {
    const dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    dot.setAttribute('r', 7); dot.setAttribute('class', kind);
    let start;
    requestAnimationFrame(function step(t) {
      start ??= t;
      const line = lines[n], k = Math.min(1, (t - start) / 620), ease = k < .5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2;
      const p = line.getPointAtLength(line.getTotalLength() * (back ? until - ease * until : ease * until));
      dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y);
      if (!dot.isConnected || dot.parentNode !== roads) roads.append(dot);
      if (k < 1) requestAnimationFrame(step); else { dot.remove(); done(); }
    });
  });
}
async function run() {
  for (;;) {
    if (!seen || document.hidden || calm.matches || !lines.length) { await pause(300); continue; }
    await ride(0, false);
    // It still believes in the last company that worked. If that one just died, it finds out here.
    if (known >= 0 && !firms[known].on) { await ride(known + 1, false, '', .82); await ride(known + 1, true, 'lost', .82); }
    known = best();
    const b = known;
    if (b >= 0) { await ride(b + 1, false); await ride(b + 1, true, 'back'); }
    await ride(0, true, b < 0 ? 'lost' : 'back');
    answer(b);
    await pause(900);
  }
}
answer(0); lay(); run();

// ---- the setup guide
const sellers = [
  { id: 'ollama', name: 'Ollama, on your computer', url: 'http://127.0.0.1:11434/v1', free: true, link: ['https://ollama.com/library', 'Find a model'], on: true },
  { id: 'groq', name: 'Groq', url: 'https://api.groq.com/openai/v1', key: 'GROQ_API_KEY', link: ['https://console.groq.com/docs/models', 'Find the name, and the price in dollars per million tokens'], on: true },
  { id: 'together', name: 'Together', url: 'https://api.together.ai/v1', key: 'TOGETHER_API_KEY', link: ['https://docs.together.ai/docs/serverless/models', 'Find the name, and the price in dollars per million tokens'] },
  { id: 'openai', name: 'OpenAI', url: 'https://api.openai.com/v1', key: 'OPENAI_API_KEY', link: ['https://platform.openai.com/docs/pricing', 'Find the name, and the price in dollars per million tokens'] },
].map(s => ({ model: '', input: '', output: '', ...s }));
$('#pick').innerHTML = sellers.map((s, i) => `<div class="firmset" data-i="${i}"><label>${icon(s.id)}${s.name}<input type="checkbox" data-f="on"${s.on ? ' checked' : ''}></label>
  <div class="fields"${s.on ? '' : ' hidden'}><label${s.free ? ' style="grid-column:1/-1"' : ''}>Model name<input data-f="model" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Copy it exactly"></label>${s.free ? '' : '<label>Price in<input data-f="input" inputmode="decimal" autocomplete="off" placeholder="0.00"></label><label>Price out<input data-f="output" inputmode="decimal" autocomplete="off" placeholder="0.00"></label>'}
  <a href="${s.link[0]}">${s.link[1]}</a></div></div>`).join('');

const safe = t => t.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const text = t => t.trim().replace(/[\\"\u0000-\u001f]/g, '');
// Rust reads 0.15, not ".15" or "0,15".
const money = t => { const n = Number(t.trim().replace(',', '.').replace('$', '')); return t.trim() && Number.isFinite(n) && n >= 0 ? (Number.isInteger(n) ? n + '.0' : String(n)) : null; };
function write() {
  const used = sellers.filter(s => s.on), fill = (v, k) => v === null ? `<span class="new">0.0</span>   # put the price here` : v;
  $('#toml').innerHTML = used.length ? `[[model]]
name = "my-model"        # the name your app will use
` + used.map(s => `
[[model.target]]
provider = "${s.id}"
base_url = "${s.url}"
model = "${text(s.model) ? safe(text(s.model)) : '<span class="new">put-the-model-name-here</span>'}"
` + (s.key ? `key_env = "${s.key}"
input = ${fill(money(s.input))}
output = ${fill(money(s.output))}
` : `input = 0.0
output = 0.0
max_in_flight = 2        # a laptop can’t answer many at once
`)).join('') : 'Tick at least one company.';
  const win = $('[name=os]:checked').value === 'win', keys = used.filter(s => s.key);
  $('#start').innerHTML = keys.map(s => win ? `$env:${s.key} = "<span class="new">your-key</span>"` : `export ${s.key}="<span class="new">your-key</span>"`).concat('cargo run --release').join('\n');
  $$('[data-os]').forEach(e => { e.hidden = (e.dataset.os === 'win') !== win; });
  $('#use').innerHTML = $('[name=lang]:checked').value === 'py' ? `from openai import OpenAI

client = OpenAI(
    <span class="new">base_url="http://127.0.0.1:8787/v1",</span>
    api_key="not-needed",
)
reply = client.chat.completions.create(
    model="my-model",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(reply.choices[0].message.content)` : `import OpenAI from "openai";

const client = new OpenAI({
  <span class="new">baseURL: "http://127.0.0.1:8787/v1",</span>
  apiKey: "not-needed",
});
const reply = await client.chat.completions.create({
  model: "my-model",
  messages: [{ role: "user", content: "Hello!" }],
});
console.log(reply.choices[0].message.content);`;
}
$('#pick').addEventListener('input', e => {
  const box = e.target.closest('.firmset'), s = sellers[box.dataset.i], f = e.target.dataset.f;
  s[f] = f === 'on' ? e.target.checked : e.target.value;
  if (f === 'on') box.querySelector('.fields').hidden = !s.on;
  write();
});
$$('[name=os],[name=lang]').forEach(e => { e.onchange = write; });
if (!/Win/.test(navigator.userAgent)) $('[name=os][value=unix]').checked = true;
write();
$$('.code').forEach(c => {
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = 'Copy';
  b.onclick = async () => {
    try { await navigator.clipboard.writeText(c.querySelector('code').textContent); b.textContent = 'Copied'; }
    catch { getSelection().selectAllChildren(c.querySelector('code')); b.textContent = 'Press Ctrl+C'; }
    setTimeout(() => { b.textContent = 'Copy'; }, 1600);
  };
  c.append(b);
});
