import { DATA, getJSON, header, glossary, slider, fmt, fmtStat, shade, pctColor, ord } from './common.js';
import { drawField, zoneGeo, laneX, hash, legendHTML } from './field.js';

header('players');
glossary();
const id = new URLSearchParams(location.search).get('id');
const main = document.getElementById('main');
const st = { season: null, kind: 'pass' };
let P;

const POSNAME = { QB: 'Quarterback', RB: 'Running back', WR: 'Wide receiver', TE: 'Tight end', EDGE: 'Edge rusher', IDL: 'Interior lineman', LB: 'Linebacker', CB: 'Cornerback', S: 'Safety' };
const DEPTH = ['Deep (20+ air yds)', 'Intermediate (10-19)', 'Short (0-9)', 'Behind the LOS'];
const SIDE = ['left', 'middle', 'right'];
const GAPS = ['Left end', 'Left tackle', 'Left guard', 'Middle', 'Right guard', 'Right tackle', 'Right end'];

async function load() {
  if (!id) { main.innerHTML = '<p class="wrap">Pick a player from the search box.</p>'; return; }
  try { P = await getJSON(`${DATA}/p/${id}.json`); } catch (e) { main.innerHTML = `<p class="wrap">No player with id ${id}.</p>`; return; }
  document.title = `${P.name} stats`;
  st.season = P.seasons[P.seasons.length - 1].season;
  render();
}

function rowFor(season) { const rs = P.seasons.filter((s) => s.season === season); return rs[rs.length - 1]; }

function render() {
  const S = rowFor(st.season), pos = S.pos, prod = P.prod[pos] || [];
  const years = [...new Set(P.seasons.map((s) => s.season))];
  const teams = P.seasons.filter((s) => s.season === st.season).map((s) => s.team).join(', ');
  const val = P.value.filter(([k]) => S[k] != null);
  main.innerHTML = `
  <div class="wrap">
    <div class="phead"><div><h1>${P.name}</h1>
      <div class="sub">${POSNAME[pos] || pos} · ${teams} · ${P.college ? P.college + ' · ' : ''}${P.draft ? 'Pick ' + P.draft + ', ' + (P.rookie || '') : 'Undrafted'}</div></div>
      <label class="note">Season <select id="season">${years.map((y) => `<option ${y === st.season ? 'selected' : ''}>${y}</option>`).join('')}</select></label></div>
    <div class="note">${S.games} games · ${S.vol ?? 0} plays · ${S.q ? 'percentiles vs qualified ' + pos + 's in ' + st.season : 'below the qualifying minimum; percentiles compare against the qualified pool'}</div>
    <div class="grid">
      <div class="card" style="flex:1 1 420px"><h2>Value</h2><div class="note">APV+ and APAR remove the offensive line's share; "line dependent" leaves it in.</div>
        ${val.map(([k, l]) => slider(l, fmt(S[k], 1), S[k + '_p'])).join('') || '<p class="note">No value stats this season.</p>'}</div>
      <div class="card" style="flex:1 1 420px"><h2>Production</h2><div class="note">From the play-by-play, regular season.</div>
        ${prod.filter(([k]) => S[k] != null).map(([k, l, d]) => slider(l, fmtStat(k, S[k], d), S[k + '_p'])).join('') || '<p class="note">No play-by-play stats this season.</p>'}</div>
    </div>
    <div id="mapcard"></div>
    <div class="card" style="margin:24px 0"><h2>Season by season</h2><div class="note">Each shaded cell is that season's percentile within the position. Tap a season to load it above.</div>
      <div class="tbl">${seasonTable(prod)}</div></div>
  </div>`;
  main.querySelector('#season').addEventListener('change', (e) => { st.season = +e.target.value; render(); });
  main.querySelectorAll('tr[data-y]').forEach((tr) => tr.addEventListener('click', () => { st.season = +tr.dataset.y; render(); scrollTo({ top: 0, behavior: 'smooth' }); }));
  renderMap();
}

function seasonTable(prod) {
  const cols = [...P.value.filter(([k]) => P.seasons.some((s) => s[k] != null)).map(([k, l]) => [k, l, 1]), ...prod.map(([k, l, d]) => [k, l, d])];
  const head = `<tr><th class="l">Season</th><th class="l">Team</th><th>G</th><th>Plays</th>${cols.map(([, l]) => `<th>${l}</th>`).join('')}</tr>`;
  const body = P.seasons.map((s) => `<tr data-y="${s.season}" class="${s.season === st.season ? 'sel' : ''}" style="cursor:pointer"><td class="l">${s.season}</td><td class="l">${s.team}</td><td>${s.games}</td><td>${s.vol ?? '–'}</td>${
    cols.map(([k, , d]) => `<td style="${shade(s[k + '_p'])}">${fmtStat(k, s[k], d)}</td>`).join('')}</tr>`).join('');
  return `<table>${head}${body}</table>`;
}

function renderMap() {
  const el = main.querySelector('#mapcard'), M = P.maps[String(st.season)];
  if (!M) { el.innerHTML = ''; return; }
  const kinds = [M.pass ? 'pass' : null, M.run ? 'run' : null].filter(Boolean);
  if (!kinds.includes(st.kind)) st.kind = kinds[0];
  const k = st.kind, isQB = M.passRole === 'qb';
  let plays, zones;
  if (k === 'pass') {
    plays = M.pass.map((t, i) => {
      const h = hash(i, t[1] + 50, t[3] * 7 + t[4].length), big = t[3] <= 1 && t[1] + t[2] >= 20;
      return { t: 'pass', x: laneX('pass', t[0], h), d: t[1], tail: t[2], dr: ((h >> 3) % 11 - 5) / 5, cls: big ? 'b' : t[3] === 3 ? 'i' : t[3] === 2 ? 'f' : 'c', dot: true, td: t[3] === 1, lab: isQB ? t[4].replace(': Catch', ': Completion') : t[4] };
    });
    zones = zoneGeo('pass').map((g, i) => { const [v, n, p] = M.zp[i]; return { ...g, p, txt: `${DEPTH[Math.floor(i / 3)]}, ${SIDE[i % 3]}: ` + (n ? `${v >= 0 ? '+' : ''}${v.toFixed(2)} EPA per ${isQB ? 'throw' : 'target'} on ${n}. ` + (p == null ? 'Too few to rank (5+ needed).' : `${ord(p)} percentile among ${isQB ? 'QBs' : 'pass catchers'} in that zone.`) : 'none.') }; });
  } else {
    plays = M.run.map((t, i) => {
      const h = hash(i, t[0] + 3, t[1] + 50);
      return { t: 'run', x: laneX('run', t[0], h), d: t[1], dr: ((h >> 3) % 11 - 5) / 5, cls: t[1] >= 10 ? 'b' : t[1] >= 4 ? 'c' : 'f', dot: true, td: t[2] === 1, lab: t[3] };
    });
    zones = zoneGeo('run').map((g, i) => { const [v, n, p] = M.zr[i]; return { ...g, p, txt: `${GAPS[i]}: ` + (n ? `${v >= 0 ? '+' : ''}${v.toFixed(2)} EPA per carry on ${n}. ` + (p == null ? 'Too few to rank (5+ needed).' : `${ord(p)} percentile among runners in that gap.`) : 'none.') }; });
  }
  const nb = plays.filter((p) => p.cls === 'b').length;
  el.innerHTML = `<div class="card"><h2>Play map, ${st.season}</h2>
    <div class="note">${plays.length} ${k === 'pass' ? (isQB ? 'throws' : 'targets') : 'carries'}, ${nb} big plays in gold. ${k === 'pass' ? 'Each line is the ball in the air, then the run after the catch.' : 'Each line goes through the listed gap, then upfield to where the run ended.'}</div>
    ${kinds.length > 1 ? `<div class="pills" style="margin-top:10px">${kinds.map((x) => `<button class="pill" data-k="${x}" aria-pressed="${x === k}">${x === 'pass' ? 'Targets' : 'Runs'}</button>`).join('')}</div>` : ''}
    <div class="fieldwrap"></div><div class="selbox">Tap a glowing zone or a dot on the field to read it here.</div>
    <div class="legend">${legendHTML(k === 'pass'
      ? [[isQB ? 'Completion' : 'Catch', 'line', 'rgba(255,255,255,.8)', 2], ['Incomplete', 'line', 'rgba(255,255,255,.5)', 2, 'dashed'], ['Interception', 'dot', '#8EC5FF', 9], ['Big play (20+ yds)', 'dot', '#FFC233', 11], ['Touchdown', 'dot', '#fff', 11, '2px solid #15171A'], ['League percentile glow: red high, blue low', 'glow']]
      : [['Run of 4+ yds', 'line', 'rgba(255,255,255,.8)', 2], ['Run under 4 yds', 'line', 'rgba(255,255,255,.35)', 2], ['Big run (10+ yds)', 'dot', '#FFC233', 11], ['Touchdown', 'dot', '#FFC233', 11, '2px solid #15171A'], ['League percentile glow: red high, blue low', 'glow']])}</div>
    <div class="note" style="margin-top:8px">Glow color is the EPA percentile in that area among players with 5+ plays there; dashed gold ring = top 10%. Side of field and gap come from the play-by-play, so each line's left-right spot within its third is spread out for readability, not measured.</div></div>`;
  el.querySelectorAll('button[data-k]').forEach((b) => b.addEventListener('click', () => { st.kind = b.dataset.k; renderMap(); }));
  const box = el.querySelector('.selbox');
  drawField(el.querySelector('.fieldwrap'), plays, zones, {
    aria: `Play map of ${plays.length} plays`, color: (p) => pctColor(p),
    onSelect: (txt, c) => { box.textContent = txt; box.style.borderLeftColor = c; box.style.color = '#15171A'; },
  });
}

load();
