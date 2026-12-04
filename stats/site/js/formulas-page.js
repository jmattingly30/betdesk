import { header, glossary } from './common.js';
import { FORMULAS } from './formulas.js';
header('formulas');
glossary();
document.getElementById('main').innerHTML = `<div class="wrap"><div class="phead"><div><h1>Formulas</h1><div class="sub">How every stat on the site is calculated.</div></div></div>
  ${FORMULAS.map((s) => `<div class="card" style="margin:20px 0"><h2>${s.section}</h2>${s.rows.map((r) => `<div class="frow"><div class="fname">${r.name}</div><div class="fform">${r.formula}</div></div>`).join('')}</div>`).join('')}</div>`;
