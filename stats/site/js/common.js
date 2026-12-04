// Shared helpers: percentile colors, header, search, glossary footer.
import { GLOSSARY } from './glossary.js';

export const SITE = document.body.classList.contains('college') ? 'college' : 'nfl';
export const DATA = `data/${SITE}`;

// blue (low) -> white -> red (high); mid can be grey for slider fills
export function pctColor(p, mid = [255, 255, 255]) {
  const lo = [51, 102, 178], hi = [194, 59, 50];
  const [a, b, t] = p < 50 ? [lo, mid, p / 50] : [mid, hi, (p - 50) / 50];
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * t)).join(',')})`;
}
export const pctInk = (p) => (p >= 80 || p <= 20 ? '#FFFFFF' : '#15171A');
export const shade = (p) => (p == null ? '' : `background:${pctColor(p)};color:${pctInk(p)}`);
export const ord = (n) => { const s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };

export function fmt(v, dec) {
  if (v == null) return '–';
  if (dec === 3) { const s = v.toFixed(3); return (v >= 0 ? s.replace('0.', '.') : s.replace('-0.', '-.')); }
  return v.toFixed(dec);
}
// rates stored 0-1 that read better as percents
export const PCT_KEYS = new Set(['succ_db', 'sack_rate', 'catch', 'succ_car']);
export function fmtStat(k, v, dec) {
  if (v == null) return '–';
  if (PCT_KEYS.has(k)) return (v * 100).toFixed(1) + '%';
  if (k.startsWith('epa')) return (v >= 0 ? '+' : '') + fmt(v, 3);
  return fmt(v, dec);
}

export function slider(label, value, p) {
  const c = p == null ? '#B9BBB5' : pctColor(p, [168, 172, 166]), pp = p == null ? 50 : p;
  return `<div class="pr"><div class="lb">${label}</div><div class="tr"><div class="rail"></div>
    <div class="fill" style="width:calc(${pp}% + 13px);background:${c}"></div>
    <div class="knob" style="left:${pp}%;background:${c}">${p == null ? '–' : p}</div></div><div class="val">${value}</div></div>`;
}

export async function getJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

export function header(active) {
  const el = document.getElementById('nav');
  el.className = 'nav';
  el.innerHTML = `<div class="wrap"><a class="brand" href="index.html">[SITE NAME]</a><span class="badge">${SITE === 'nfl' ? 'NFL' : 'COLLEGE'}</span>
    <nav><a href="index.html" class="${active === 'leaders' ? 'on' : ''}">Leaderboards</a><a href="formulas.html" class="${active === 'formulas' ? 'on' : ''}">Formulas</a></nav>
    <div class="search"><input type="search" placeholder="Search players" aria-label="Search players"><div class="res" hidden></div></div></div>`;
  const inp = el.querySelector('input'), res = el.querySelector('.res');
  let idx = null;
  inp.addEventListener('focus', async () => { if (!idx) idx = await getJSON(`${DATA}/index.json`); });
  inp.addEventListener('input', () => {
    const q = inp.value.trim().toLowerCase();
    if (!idx || q.length < 2) { res.hidden = true; return; }
    const hits = idx.filter((x) => x[1].toLowerCase().includes(q)).sort((a, b) => b[5] - a[5]).slice(0, 10);
    res.innerHTML = hits.map((x) => `<a href="player.html?id=${x[0]}">${x[1]}<span>${x[2]} · ${x[3]} · ${x[4]}-${x[5]}</span></a>`).join('') || '<a>No match</a>';
    res.hidden = false;
  });
  document.addEventListener('click', (e) => { if (!el.contains(e.target)) res.hidden = true; });
}

export function glossary() {
  const el = document.getElementById('glossary');
  el.className = 'wrap gloss';
  el.innerHTML = `<div class="card"><h2>Glossary</h2><div class="note">Every shaded number on this site is a league percentile: same position, same season. <a href="formulas.html">See every formula on the Formulas page →</a></div>
    <dl>${GLOSSARY.map((g) => `<div class="item"><dt>${g.term}.</dt> <dd>${g.def}</dd></div>`).join('')}</dl></div>`;
}
