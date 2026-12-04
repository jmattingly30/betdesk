// Leaderboard: one season, one position, sortable; every value cell shaded by its percentile.
import { DATA, getJSON, header, glossary, fmt, shade } from './common.js';

header('leaders');
glossary();
const main = document.getElementById('main');
const POS = ['QB', 'RB', 'WR', 'TE', 'EDGE', 'IDL', 'LB', 'CB', 'S'];
const q = new URLSearchParams(location.search);
const st = { season: +q.get('season') || null, pos: q.get('pos') || 'QB', sort: 'apvp', desc: true, all: false };
let meta, board;

async function load() {
  meta = await getJSON(`${DATA}/meta.json`);
  st.season = st.season || meta.last;
  await loadSeason();
}
async function loadSeason() { board = await getJSON(`${DATA}/leaders/${st.season}.json`); render(); }

function render() {
  const C = board.cols, at = (row, k) => row[C.indexOf(k)];
  const keys = Object.keys(board.labels).filter((k) => board.rows.some((r) => r[C.indexOf('pos')] === st.pos && at(r, k) != null));
  let rows = board.rows.filter((r) => at(r, 'pos') === st.pos && (st.all || at(r, 'q')));
  rows.sort((a, b) => ((at(b, st.sort) ?? -1e9) - (at(a, st.sort) ?? -1e9)) * (st.desc ? 1 : -1));
  main.innerHTML = `<div class="wrap">
    <div class="phead"><div><h1>${st.season} ${st.pos} leaderboard</h1><div class="sub">Regular season. ${rows.length} players${st.all ? '' : ' who met the qualifying minimum'}.</div></div>
      <div class="pills"><label class="note">Season <select id="season">${meta.seasons.slice().reverse().map((y) => `<option ${y === st.season ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
      <label class="note"><input type="checkbox" id="all" ${st.all ? 'checked' : ''}> Show unqualified</label></div></div>
    <div class="pills" style="margin:10px 0 18px">${POS.map((p) => `<button class="pill" data-pos="${p}" aria-pressed="${p === st.pos}">${p}</button>`).join('')}</div>
    <div class="card"><div class="tbl"><table>
      <tr><th class="l">#</th><th class="l">Player</th><th class="l">Team</th><th data-k="games">G</th><th data-k="vol">Plays</th>${keys.map((k) => `<th data-k="${k}">${board.labels[k]}${st.sort === k ? (st.desc ? ' ▾' : ' ▴') : ''}</th>`).join('')}</tr>
      ${rows.map((r, i) => `<tr><td class="l">${i + 1}</td><td class="l"><a href="player.html?id=${at(r, 'pid')}">${at(r, 'name')}</a></td><td class="l">${at(r, 'team')}</td><td>${at(r, 'games')}</td><td>${at(r, 'vol') ?? '–'}</td>${
        keys.map((k) => `<td style="${shade(at(r, k + '_p'))}">${fmt(at(r, k), 1)}</td>`).join('')}</tr>`).join('')}
    </table></div><div class="note" style="margin-top:10px">Shading = percentile among qualified ${st.pos}s that season. Tap a column to sort.</div></div></div>`;
  main.querySelector('#season').addEventListener('change', (e) => { st.season = +e.target.value; loadSeason(); });
  main.querySelector('#all').addEventListener('change', (e) => { st.all = e.target.checked; render(); });
  main.querySelectorAll('[data-pos]').forEach((b) => b.addEventListener('click', () => { st.pos = b.dataset.pos; st.sort = 'apvp'; st.desc = true; render(); }));
  main.querySelectorAll('th[data-k]').forEach((th) => th.addEventListener('click', () => { const k = th.dataset.k; st.desc = st.sort === k ? !st.desc : true; st.sort = k; render(); }));
}

load().catch((e) => { main.innerHTML = `<p class="wrap">Could not load leaderboards (${e.message}). Run stats/build/build_nfl.py first.</p>`; });
