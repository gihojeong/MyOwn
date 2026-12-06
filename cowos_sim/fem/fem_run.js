// Run HBMSimulator's own FEM (femProblem/femRun + wafer von-Karman NL post) for MI455X process stages.
const { chromium } = require('playwright'); const fs = require('fs');
const [html, out, only] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  p.on('pageerror', e => console.log('PAGEERR', e.message.slice(0, 300)));
  p.on('console', m => { if (m.text().startsWith('[fem]')) console.log(m.text()); });
  await p.goto('file://' + html); await p.waitForTimeout(3000);
  const cases = [
    { id: 'W1_attach', kind: 'wafer', stage: 'mdg', carrier: 'glass', keep: 'base', T: [25, 221], note: 'carrier + CoWoS-L interposer, before chip attach' },
    { id: 'W2_chips',  kind: 'wafer', stage: 'mdg', carrier: 'glass', keep: 'nomold', T: [25, 175], note: 'chips bonded (mass reflow, uF/flux), no EMC' },
    { id: 'W3_mold',   kind: 'wafer', stage: 'pre', carrier: 'glass', keep: 'all', T: [25, 175], note: 'after compression mold, overmold 130 um (before grind)' },
    { id: 'W4_grind',  kind: 'wafer', stage: 'mdg', carrier: 'glass', keep: 'all', T: [25], note: 'after back-grind (MDG), on carrier' },
    { id: 'W5_debond', kind: 'wafer', stage: 'mdg', carrier: 'off', keep: 'all', T: [25], note: 'carrier debonded, on dicing tape' },
    { id: 'M1_mip',    kind: 'sip', mount: 'pre', T: [25, 250], note: 'singulated MIP alone (SiP attach input)' },
    { id: 'S1_sip',    kind: 'sip', mount: 'post', T: [25, 250], note: 'MIP on 105 mm substrate (C4 joined)' },
  ].filter(c => !only || only.split(',').includes(c.id));
  const res = fs.existsSync(out) ? JSON.parse(fs.readFileSync(out)) : {};
  for (const c of cases) {
    const t0 = Date.now();
    const r = await p.evaluate(async (c) => {
      sipApply('mi455x');
      let d;
      if (c.kind === 'wafer') {
        MODEL.sip.wafer = Object.assign({}, HBM.WAFER_DEF, { stage: c.stage, carrier: c.carrier });
        d = fmBuild('wafer');
        const nm = e => d.ents[e].name || '', R = d.g.wafer.R;
        const isDisk = bx => bx.x0 === -R && bx.x1 === R;
        if (c.keep === 'base') d.g.boxes = d.g.boxes.filter(bx => isDisk(bx) && /CARRIER|^IP_|RDL|Glass|^Si$/.test(nm(bx.e)) && !/MOLD|EMC_MIP/.test(nm(bx.e)));
        if (c.keep === 'nomold') d.g.boxes = d.g.boxes.filter(bx => !/MOLD|EMC_MIP/.test(nm(bx.e)));
        d.g.top = Math.max(...d.g.boxes.map(bx => bx.z1));
      } else {
        MODEL.sip.stack.mount = c.mount; d = fmBuild('sip');
      }
      const ents = d.ents.map(e => e.name), boxNames = [...new Set(d.g.boxes.map(bx => d.ents[bx.e].name))];
      console.log('[fem] ' + c.id + ' boxes ' + d.g.boxes.length + ' mats ' + boxNames.join(','));
      const P = HBM.femProblem(d.g, d.ents, c.T, d.opt);
      const r = await HBM.femRun(P, () => {});
      const F = r.field, out = { id: c.id, note: c.note, T: c.T, warp_lin: r.warp, nEl: r.nEl, dof: r.dof, mats: boxNames, z: d.g.z, quarter: F && F.quarter };
      // bottom-surface uz map (um) relative to centre, linear, per T
      const bottom = (U) => { const k = 0, g = []; for (let j = 0; j < F.NY; j++) { const row = []; for (let i = 0; i < F.NX; i++) { const id = F.nid[i + F.NX * (j + F.NY * k)]; row.push(id < 0 ? null : +((U[3 * id + 2] - U[3 * F.center + 2]) * 1e3).toFixed(3)); } g.push(row); } return g; };
      const topK = F.zs.length - 1;
      const top = (U) => { const g = []; for (let j = 0; j < F.NY; j++) { const row = []; for (let i = 0; i < F.NX; i++) { let v = null; for (let k = topK; k >= 0; k--) { const id = F.nid[i + F.NX * (j + F.NY * k)]; if (id >= 0) { v = +((U[3 * id + 2] - U[3 * F.center + 2]) * 1e3).toFixed(3); break; } } row.push(v); } g.push(row); } return g; };
      out.xs = Array.from(F.xs); out.ys = Array.from(F.ys);
      out.w_lin = F.U.map(bottom); out.wtop_lin = F.U.map(top);
      if (c.kind === 'wafer') {
        const nl = await wafNLpost(P, d.g, F, c.T, null);
        out.warp_nl = nl.warp; out.nl_ok = nl.ok; out.branch = nl.branch;
        out.w_nl = F.Unl.map(bottom); out.wtop_nl = F.Unl.map(top);
        out.sites = d.g.wafer.sites; out.R = d.g.wafer.R;
      }
      return out;
    }, c);
    r.sec = (Date.now() - t0) / 1000;
    console.log(`[done] ${c.id} ${r.sec}s nEl ${r.nEl} warp_lin ${r.warp_lin} warp_nl ${r.warp_nl || '-'} quarter ${r.quarter} grid ${r.xs.length}x${r.ys.length}`);
    res[c.id] = r; fs.writeFileSync(out, JSON.stringify(res));
  }
  await b.close();
})();
