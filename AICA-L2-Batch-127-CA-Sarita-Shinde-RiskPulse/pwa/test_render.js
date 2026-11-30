// Runs the chart renderers over the real data without a browser:  node pwa/test_render.js [output-folder]
const fs = require('fs'), path = require('path');
const code = fs.readFileSync(path.join(__dirname, 'data/riskpulse_data.js'), 'utf8');
const D = new Function('window', code + '; return window.RISKPULSE_DATA;')({});
const R = require('./render.js');
const out = process.argv[2];
if (out) fs.mkdirSync(out, { recursive: true });
let heat = 0, nets = 0, tls = 0;
for (const cy of D.cycles) {
  const items = cy.register.map(r => {
    const p = cy.proposals.find(x => x.risk_id === r.id), mv = p && (p.action === 'Raise' || p.action === 'Cool');
    return { id: r.id, I: r.I, L: r.L, rating: r.rating, toL: mv ? p.new_L : null, toRating: mv ? p.new_rating : null };
  });
  for (const [name, list] of [['now', items.map(i => ({ ...i, toL: null, toRating: null }))], ['moved', items]]) {
    const svg = R.heatSVG(list); heat++;
    if (out) fs.writeFileSync(path.join(out, `heat_c${cy.n}_${name}.svg`), svg);
  }
  for (const c of cy.cases) {
    const n = R.networkSVG(c), t = R.timelineSVG(c);
    if (n) { nets++; if (out) fs.writeFileSync(path.join(out, `net_c${cy.n}_${c.id}.svg`), n); }
    if (t) { tls++; if (out) fs.writeFileSync(path.join(out, `tl_c${cy.n}_${c.id}.svg`), t); }
  }
}
console.log(JSON.stringify({ heat, networks: nets, timelines: tls }));
