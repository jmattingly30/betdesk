// Play map: a top-down football field with every play drawn as a line from the snap.
// Offense moves up. 10 yards behind the line of scrimmage (LOS) to 45 past it, sideline to sideline.
// Glows behind the plays are league percentiles for that area (red = high, blue = low);
// a dashed gold ring marks the top 10%. Big plays are gold. Tap a glow or a dot to read it.

const L = 36, R = 504, U = 8.775, TOP = 28, LOSY = TOP + 45 * U, MID = 270;
const Y = (yd) => Math.round((LOSY - Math.max(-9.5, Math.min(44, yd)) * U) * 10) / 10;
const r1 = (v) => Math.round(v * 10) / 10;
const PASS_X = [114, 270, 426];
const RUN_X = [96, 172, 224, 270, 316, 368, 444];
let uid = 0;

// deterministic spread so the same play always lands in the same place
export function hash(i, a, b) { return Math.abs((i * 2654435761 + a * 97 + b * 131) % 1000003); }
export function laneX(kind, lane, h) {
  if (kind === 'run') return RUN_X[lane] + ((h % 21) - 10) * ((lane === 0 || lane === 6) ? 3 : 1.4);
  return PASS_X[lane] + ((h % 121) - 60);
}

// zone ellipses: pass/end = 4 depth bands x 3 sides (deep first); run = 7 gaps left to right
export function zoneGeo(kind) {
  if (kind === 'run') return RUN_X.map((x, i) => ({ cx: x, cy: Y(4), rx: (i === 0 || i === 6) ? 58 : 34, ry: 7 * U }));
  const bands = kind === 'end' ? [[14, 4.5], [6.5, 2.5], [1.5, 1.5], [-3, 2.5]] : [[30, 10], [14.5, 5], [4.5, 4.5], [-3.5, 3]];
  const out = [];
  bands.forEach(([c, h]) => PASS_X.forEach((x) => out.push({ cx: x, cy: Y(c), rx: 72, ry: h * U })));
  return out;
}

function fieldBase(id) {
  const o = [];
  o.push(`<defs><filter id="glow-${id}" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="13"/></filter></defs>`);
  o.push('<rect width="540" height="540" fill="#2C5A29"/>');
  let i = 0;
  for (let yd = -10; yd < 45; yd += 5, i++) o.push(`<rect x="${L}" y="${Y(yd + 5)}" width="${R - L}" height="${r1(5 * U)}" fill="${i % 2 ? '#3F7D39' : '#468642'}"/>`);
  for (let yd = -10; yd <= 45; yd += 5) if (yd) o.push(`<line x1="${L}" y1="${Y(yd)}" x2="${R}" y2="${Y(yd)}" stroke="#fff" stroke-opacity=".8" stroke-width="${yd % 10 ? 1.2 : 1.8}"/>`);
  const hl = L + 23.58 * U, hr = R - 23.58 * U;
  for (let yd = -10; yd <= 45; yd++) {
    if (yd % 5 === 0) continue;
    const y = Y(yd);
    for (const [a, b] of [[L + 3, L + 10], [R - 10, R - 3], [hl - 4, hl + 4], [hr - 4, hr + 4]]) o.push(`<line x1="${r1(a)}" y1="${y}" x2="${r1(b)}" y2="${y}" stroke="#fff" stroke-opacity=".75" stroke-width="1.2"/>`);
  }
  o.push(`<rect x="${L}" y="${TOP - 4}" width="${R - L}" height="${r1(55 * U + 8)}" fill="none" stroke="#fff" stroke-width="4"/>`);
  const xl = r1(L + 12 * U), xr = r1(R - 12 * U);
  for (const yd of [10, 20, 30, 40]) {
    const y = Y(yd);
    for (const [x, rot] of [[xl, 90], [xr, -90]]) o.push(`<text x="${x}" y="${y}" transform="rotate(${rot} ${x} ${y})" text-anchor="middle" dominant-baseline="central" class="fnum">${yd}</text>`);
  }
  for (const [x, a, t] of [[L + 8, 'start', 'LEFT'], [MID, 'middle', 'MIDDLE'], [R - 8, 'end', 'RIGHT']]) o.push(`<text x="${x}" y="${TOP - 7}" text-anchor="${a}" class="fside">${t}</text>`);
  o.push(`<text x="${MID}" y="${Y(-10) + 16}" text-anchor="middle" class="fnote">offense moving up · numbers = yards past the LOS</text>`);
  return o.join('');
}

// P: [{t:'pass'|'run'|'end', x, d, tail, dr, cls:'c'|'f'|'i'|'b', dot, td, lab}], Z: [{cx,cy,rx,ry,p,txt}]
export function drawField(el, P, Z, opts = {}) {
  const id = 'f' + (++uid);
  const lines = [], big = [], dots = [];
  P.forEach((p, i) => {
    const x = r1(p.x), dr = p.dr || 0;
    let d, ex, ey;
    if (p.t === 'run') {
      const y0 = Y(-6.5), yg = Y(0), ye = Y(p.d);
      if (p.d <= 0) { d = `M${MID} ${y0} Q${x} ${y0} ${x} ${ye}`; ex = x; ey = ye; }
      else { ex = r1(x + dr * Math.min(p.d, 30) * 1.6); ey = ye; d = `M${MID} ${y0} C${MID} ${Y(-3)} ${x} ${Y(-3)} ${x} ${yg} Q${x} ${r1((yg + ye) / 2)} ${ex} ${ey}`; }
    } else {
      const y0 = Y(-6), y1 = Y(p.d);
      d = `M${MID} ${y0} Q${r1(MID + (x - MID) * 0.2)} ${r1((y0 + y1) / 2 - 8)} ${x} ${y1}`; ex = x; ey = y1;
      if (p.tail) { ex = r1(x + dr * Math.min(p.tail, 30) * 1.5); ey = Y(p.d + p.tail); d += ` Q${x} ${r1((y1 + ey) / 2)} ${ex} ${ey}`; }
    }
    if (p.cls === 'b') big.push(`<path d="${d}" class="pl-big"/>`);
    else lines.push(`<path d="${d}" class="pl-${p.cls}${p.t === 'pass' && p.cls === 'f' ? ' dash' : ''}"/>`);
    if (p.dot) dots.push({ i, ex, ey, gold: p.cls === 'b', p });
  });
  dots.sort((a, b) => a.gold - b.gold);
  const zs = Z.map((z, i) => {
    const p = z.p, hot = p != null && p >= 50;
    const op = p == null ? 0 : r1((hot ? (p - 50) / 50 * 0.95 : (50 - p) / 50 * 0.85) * 100) / 100;
    return { ...z, i, fill: hot ? '#FF4B2B' : '#2F8BFF', op };
  });
  const o = [`<svg viewBox="0 0 540 540" class="field" role="img" aria-label="${opts.aria || 'Play map'}">`, fieldBase(id)];
  zs.forEach((z) => o.push(`<ellipse cx="${z.cx}" cy="${z.cy}" rx="${z.rx}" ry="${z.ry}" fill="${z.fill}" fill-opacity="${z.op}" filter="url(#glow-${id})"/>`));
  zs.filter((z) => z.p != null && z.p >= 90).forEach((z) => o.push(`<ellipse cx="${z.cx}" cy="${z.cy}" rx="${z.rx}" ry="${z.ry}" class="hotring"/>`));
  o.push(`<line x1="${L}" y1="${Y(0)}" x2="${R}" y2="${Y(0)}" stroke="#2F7BFF" stroke-width="3.5"/>`);
  o.push(`<rect x="${L + 6}" y="${Y(0) - 12}" width="44" height="24" rx="3" fill="#2F7BFF"/><text x="${L + 28}" y="${Y(0)}" text-anchor="middle" dominant-baseline="central" class="flos">LOS</text>`);
  o.push('<g class="plays">', lines.join(''), big.join(''), '</g>');
  o.push(`<ellipse cx="${MID}" cy="${Y(-6)}" rx="7" ry="4.5" fill="#7A4A23" stroke="#fff" stroke-width="1.2" transform="rotate(-90 ${MID} ${Y(-6)})"/>`);
  zs.forEach((z) => o.push(`<ellipse cx="${z.cx}" cy="${z.cy}" rx="${r1(z.rx * 0.8)}" ry="${r1(z.ry * 0.8)}" class="hit" data-z="${z.i}"/>`));
  dots.forEach((t) => {
    const fill = t.gold ? '#FFC233' : t.p.cls === 'i' ? '#8EC5FF' : t.p.cls === 'f' ? 'rgba(255,255,255,.35)' : '#fff';
    o.push(`<circle cx="${t.ex}" cy="${t.ey}" r="${t.gold ? 5.5 : 3.4}" fill="${fill}" stroke="${t.p.td ? '#15171A' : 'rgba(0,0,0,.35)'}" stroke-width="${t.p.td ? 2 : 0.8}" class="dot" data-p="${t.i}"/>`);
  });
  o.push('<g class="sel"></g></svg>');
  el.innerHTML = o.join('');
  const svg = el.querySelector('svg'), selG = svg.querySelector('.sel');
  svg.addEventListener('click', (e) => {
    const t = e.target;
    if (t.dataset.p != null) {
      const p = P[+t.dataset.p];
      selG.innerHTML = `<circle cx="${t.getAttribute('cx')}" cy="${t.getAttribute('cy')}" r="12" fill="none" stroke="#fff" stroke-width="3"/>`;
      opts.onSelect && opts.onSelect(p.lab, p.cls === 'b' ? '#E0A100' : '#15171A');
    } else if (t.dataset.z != null) {
      const z = zs[+t.dataset.z];
      selG.innerHTML = `<ellipse cx="${z.cx}" cy="${z.cy}" rx="${r1(z.rx * 0.8)}" ry="${r1(z.ry * 0.8)}" fill="none" stroke="#fff" stroke-width="2.5" stroke-dasharray="3 4"/>`;
      opts.onSelect && opts.onSelect(Z[z.i].txt, z.p == null ? '#B9BBB5' : opts.color(z.p));
    }
  });
}

// legend chips: [label, 'line'|'dot', color, size, border/style]
export function legendHTML(items) {
  return items.map(([name, kind, c, s, extra]) => {
    const sw = kind === 'line' ? `width:22px;height:0;border-top:${s}px ${extra || 'solid'} ${c}`
      : kind === 'glow' ? 'width:22px;height:12px;border-radius:50%;background:radial-gradient(#FF4B2B,rgba(255,75,43,0))'
      : `width:${s}px;height:${s}px;border-radius:50%;box-sizing:border-box;background:${c};border:${extra || '1px solid rgba(0,0,0,.35)'}`;
    return `<span class="lg"><span class="chip"><span style="${sw}"></span></span>${name}</span>`;
  }).join('');
}
