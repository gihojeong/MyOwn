"""CoWoS-L MIP process (MI455X) in Blender with HBMSimulator FEM warpage.

Scene 'Wafer_process' : 300 mm wafer, warpage evolution  (carrier -> interposer -> chips -> mold -> grind -> debond)
Scene 'Site_process'  : one MIP site, 20 die placements (bond-head dynamics) -> mass reflow -> compression mold ->
                        back-grind -> carrier debond / tape -> 4 saw cuts -> MIP pick / place / C4 reflow on the 105 mm substrate
Run:  blender -b -P cowos_blender.py -- [--out DIR] [--stills] [--anim] [--samples N]
  or: python cowos_blender.py ...   (bpy wheel, Blender 5.x)
1 BU = 1 mm.  Clearances from cowos_core (OBB SAT + warpage maps); Blender BVHTree as an independent check.
"""
import sys, os, math, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import cowos_core as C

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
ap = argparse.ArgumentParser()
ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out'))
ap.add_argument('--anim', action='store_true')
ap.add_argument('--stills', action='store_true')
ap.add_argument('--samples', type=int, default=48)
ap.add_argument('--res', type=int, nargs=2, default=(1600, 1000))
ap.add_argument('--anim_res', type=int, nargs=2, default=(960, 540))
ap.add_argument('--anim_samples', type=int, default=20)
ap.add_argument('--anim_step', type=int, default=2)
ap.add_argument('--exag_wafer', type=float, default=3.0)
ap.add_argument('--exag_mip', type=float, default=5.0)
ap.add_argument('--scenes', default='AB')
ap.add_argument('--chunk', type=int, nargs=2, default=(0, 1))
args = ap.parse_args(argv)
os.makedirs(args.out, exist_ok=True)

P, D = C.P, C.derived()
RECTS = C.sip_rects(); SEQ = C.placement_sequence()
FEM = C.load_fem()
SITES = C.wafer_sites()
FPS = 24
KO = '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'

# =========================================================================== analysis
print(f"[sim] {P['nm']}: {len(RECTS)} dies, {len(SITES)} sites/wafer")
NOM, _ = C.placement_nominal()
resid = {}
for o in NOM:
    tr = o['traj']; ic = np.searchsorted(tr['t'], tr['t_contact']); r = next(r for r in SEQ if r['name'] == o['die'])
    resid[o['die']] = (tr['xy'][ic, 0] - r['x'], tr['xy'][ic, 1] - r['y'])
MC, _ = C.placement_mc(N=20000, resid=resid)
W = {s['step']: C.Warp(FEM, s['case'], s['T']) for s in C.STAGES}
W_S1 = {T: C.Warp(FEM, 'S1_sip', T) for T in (25, 250)}
ETAS = [0.0, 0.9, 0.99, 0.995, 0.999, 1.0]


def place_stats(eta):
    rows = C.place_warp(W['place'], eta)
    return dict(body_min=min(r['body_clear'] for r in rows if r['nb']), nonplan_max=max(r['nonplan'] for r in rows),
                slope_max_deg=math.degrees(max(r['slope'] for r in rows)))


def grind_stats(eta, og=None):
    q = dict(P, overgrind=og) if og is not None else P
    rows = C.grind_mc(W['grind'], eta, q, N=3000)
    out = {}
    for k in ('hbm', 'gpu', 'iod', 'dum'):
        rr = [r for r in rows if r['kind'] == k]
        out[k] = dict(p_unexposed=float(np.mean([r['p_unexposed'] for r in rr])), rem_min=min(r['rem_min'] for r in rr), rem_max=max(r['rem_max'] for r in rr),
                      p_over=float(np.nanmean([r['p_over'] for r in rr])) if k == 'hbm' else None)
    return out, rows


warp_tab = {'place': [], 'mold': [], 'grind': [], 'saw': []}
for eta in ETAS:
    ps = place_stats(eta); warp_tab['place'].append(dict(eta=eta, body_min=ps['body_min'], nonplan_max=ps['nonplan_max'], slope_deg=ps['slope_max_deg']))
    warp_tab['mold'].append(dict(eta=eta, film_min=min(r['film_clear'] for r in C.mold_warp(W['mold'], eta))))
    gs, _ = grind_stats(eta); warp_tab['grind'].append(dict(eta=eta, p_unexp_gpu=gs['gpu']['p_unexposed'], p_unexp_hbm=gs['hbm']['p_unexposed'], p_over_hbm=gs['hbm']['p_over']))
    warp_tab['saw'].append(C.saw_mc(W=W['saw'], eta=eta, N=10)['warp'])
eta_req = {
    'place_nonplanarity<=10um': C.eta_required(lambda e: -place_stats(e)['nonplan_max'], -P['ubump_coplan']),
    'place_body_clear>=0': C.eta_required(lambda e: place_stats(e)['body_min'], 0.0),
    'mold_film_clear>=0': C.eta_required(lambda e: min(r['film_clear'] for r in C.mold_warp(W['mold'], e)), 0.0),
    'saw_lift<tape_cut': C.eta_required(lambda e: -C.saw_mc(W=W['saw'], eta=e, N=10)['warp']['lift_max'], -P['tape_cut']),
}
G1, G1rows = grind_stats(1.0)
og_req = None
for og in np.arange(0.005, 0.0301, 0.001):
    g, _ = grind_stats(1.0, og)
    if all(g[k]['p_unexposed'] < 1e-3 for k in ('gpu', 'iod', 'dum', 'hbm')):
        og_req = float(og); break
G2 = grind_stats(1.0, og_req)[0] if og_req else None
if og_req:
    eta_req['grind_P_unexposed<1e-3 @overgrind %.0f um' % (og_req * 1e3)] = C.eta_required(
        lambda e: -max(grind_stats(e, og_req + 0.002)[0][k]['p_unexposed'] for k in ('gpu', 'iod', 'dum', 'hbm')), -1e-3, lo=0.99, it=14)
SAW = C.saw_mc(); SIP = C.sip_warp(W['sip_pick'], W['sip_reflow'])
TIPS, TIPSW = C.sweep_tip_height()
meas = P['meas']
s1 = {T: dict(model_um=W_S1[T].warp_lin) for T in (25, 250)}
for i, T in enumerate(meas['T']):
    s1[T]['meas_um'] = meas['corner'][i] - meas['center'][i]


def box_bvh(c, h):
    v = [np.asarray(c) + np.array([sx, sy, sz]) * h for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return BVHTree.FromPolygons([Vector(x) for x in v], f, epsilon=0.0)


def bvh_check(**kw):
    q = dict(P); q.update(kw); dd = C.derived(q); seq = C.placement_sequence(q); hits = []
    for k, r in enumerate(seq):
        for nb in seq[:k]:
            B = box_bvh([nb['x'], nb['y'], dd['zChip'] + nb['t'] / 2], np.array([nb['w'], nb['d'], nb['t']]) / 2)
            for nm, c0, h in C.tool_parts(r, q):
                if box_bvh(np.array([r['x'], r['y'], dd['zChip']]) + c0, h * (1 - 1e-9)).overlap(B):
                    hits.append((r['name'], nm, nb['name']))
    return hits


BVH = dict(nominal=bvh_check(), neg_tip10_thin_first=bvh_check(tip_h=0.010), neg_tip10_hbm_first=bvh_check(tip_h=0.010, order=('hbm', 'gpu', 'iod', 'dum')))
print('[bvh]', {k: len(v) for k, v in BVH.items()})

mcagg = {}
for (dname, part, nb), s in MC.items():
    mcagg.setdefault(f"{dname[:3]}:{part}-{nb[:3]}", []).append(s)
summ = dict(
    preset=P['nm'], sites_per_wafer=len(SITES), dies=[(r['name'], r['x'], r['y'], r['w'], r['d'], r['t']) for r in RECTS],
    z=D, placement_order=list(P['order']),
    placement_dynamic=[dict(die=o['die'], resid_um=float(o['resid_um']), vib_peak_um=float(o['vib_peak_um']), acc_peak_g=float(o['acc_peak_g']),
                            min_clear_um=float(min([v.min() for v in o['hist'].values()] or [np.inf]) * 1e3)) for o in NOM],
    placement_mc={k: dict(min_um=float(np.min(v) * 1e3), p_collision=float((np.min(np.stack(v), 0) < 0).mean())) for k, v in mcagg.items()},
    fem={s['step']: dict(case=s['case'], T=s['T'], what=s['what'], warp_lin_um=W[s['step']].warp_lin, warp_nl_um=W[s['step']].warp_nl,
                         span_um=W[s['step']].span(147 if W[s['step']].R else None) * 1e3) for s in C.STAGES},
    sip_vs_meas=s1, warp_vs_eta=warp_tab, eta_required=eta_req,
    grind_flat=G1, grind_overgrind_req_um=(og_req or float('nan')) * 1e3, grind_flat_at_req=G2,
    saw=SAW, sip=SIP, bvh=BVH,
    sweep_tip_crit_um={f'{o} hbmT={h}': float(TIPS[np.argmax(v > 0)] * 1e3) for (o, h), v in TIPSW.items()},
    assumed={k: P[k] for k in ('collet_inset', 'tip_h', 'body_over', 'T_xy', 'zeta', 't_wait', 's_xy', 's_th', 's_tilt', 's_hT_hbm', 's_hT_si',
                               'overgrind', 's_grind', 'blade_w', 'blade_expo', 'tape_cut', 'cap_keep', 'ubump_coplan', 'c4_gap_max', 'chuck_capture')})


def _js(o):
    if isinstance(o, dict): return {str(k): _js(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [_js(v) for v in o]
    if isinstance(o, (np.floating, np.integer)): o = o.item()
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)): return None
    return o


with open(os.path.join(args.out, 'results.json'), 'w') as f:
    json.dump(_js(summ), f, indent=1, ensure_ascii=False)
print('[sim] results.json; eta_required', eta_req, 'overgrind req', og_req)

# =========================================================================== plots
try:
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    from matplotlib import font_manager
    font_manager.fontManager.addfont(KO); plt.rcParams['font.family'] = font_manager.FontProperties(fname=KO).get_name()
    C1, C2, C3, C4_, CRIT, INK, SUB = '#257de0', '#f47230', '#00b894', '#6a4ce2', '#d03b3b', '#191919', '#666666'
    plt.rcParams.update({'axes.unicode_minus': False, 'font.size': 10, 'axes.edgecolor': '#bbbbbb', 'axes.labelcolor': INK, 'xtick.color': SUB, 'ytick.color': SUB,
                         'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'grid.color': '#eeeeee', 'axes.unicode_minus': False})
    fig, ax = plt.subplots(2, 3, figsize=(15, 9), dpi=120)
    for a, s in zip(ax.ravel(), C.STAGES):
        w = W[s['step']]
        ext = w.R if w.R else max(w.xs[-1], w.ys[-1])
        xx = np.linspace(-ext, ext, 241); X, Y = np.meshgrid(xx, xx); Z = w(X, Y) * 1e3
        if w.R: Z[np.hypot(X, Y) > w.R] = np.nan
        else: Z[(np.abs(X) > w.xs[-1]) | (np.abs(Y) > w.ys[-1])] = np.nan
        vm = np.nanmax(np.abs(Z))
        im = a.imshow(Z, extent=(-ext, ext, -ext, ext), origin='lower', cmap='RdBu_r', vmin=-vm, vmax=vm)
        if w.R:
            for (sx, sy) in SITES:
                a.add_patch(plt.Rectangle((sx - P['mip'][0] / 2, sy - P['mip'][1] / 2), *P['mip'], fill=False, lw=0.7, ec='#333333'))
        lab = f"NL {w.warp_nl:.0f}" if w.warp_nl is not None else f"lin {w.warp_lin:.0f}"
        a.set_title(f"{s['step']}: {s['case']} @ {s['T']} °C\n휨 (edge-centre) {lab} µm", loc='left', fontsize=10)
        a.set_xlabel('x [mm]'); a.set_ylabel('y [mm]'); a.grid(False)
        fig.colorbar(im, ax=a, shrink=0.8, label='u_z - u_z(centre) [µm]')
    fig.suptitle(f"HBMSimulator v1.2.56 FEM ({P['nm']}): 공정 단계별 자유상태 휨 맵 (웨이퍼 = von Kármán 기하비선형)", x=0.01, ha='left', fontsize=12)
    fig.tight_layout(); fig.savefig(os.path.join(args.out, 'warp_maps.png')); plt.close(fig)

    fig, ax = plt.subplots(2, 2, figsize=(14, 9.4), dpi=120)
    a = ax[0, 0]
    hb = [o for o in NOM if o['kind'] == 'hbm' and o['hist']]
    o = min(hb, key=lambda o: min(v.min() for v in o['hist'].values()))
    tr = o['traj']; t = tr['t'] * 1e3
    a.plot(t, (tr['z'] - D['zChip']) * 1e3, color=C1, lw=2, label='다이 하면 높이 (bump 상단 기준) [µm]')
    a.plot(t, tr['vib'][:, 0] * 1e3, color=C2, lw=1.5, label='툴팁 진동 X [µm]')
    (pn, nb), v = min(o['hist'].items(), key=lambda kv: kv[1].min())
    a.plot(o['t'] * 1e3, v * 1e3, color=C3, lw=2, label=f'간격 {pn} ↔ {nb} [µm]')
    for tt, lb, ha in ((o['t_xy_end'], 'XY 이동 끝', 'right'), (o['t_contact'], '접촉', 'left')):
        a.axvline(tt * 1e3, color=SUB, lw=1, ls='--'); a.text(tt * 1e3 + (4 if ha == 'left' else -4), 1750, lb, color=SUB, fontsize=8, ha=ha)
    a.set_ylim(-200, 2100); a.set_xlabel('시간 [ms]'); a.set_ylabel('[µm]'); a.legend(frameon=False, fontsize=8, loc='center left')
    a.set_title(f"(a) {o['die']} 실장: 서보 + 툴팁 모드 동역학", loc='left', fontsize=11)
    a = ax[0, 1]
    for e_, col in ((0.0, CRIT), (0.99, C2), (1.0, C1)):
        rows = C.place_warp(W['place'], e_)
        v = np.array([r['body_clear'] for r in rows if r['nb']]) * 1e3
        a.hist(v, bins=60, color=col, alpha=0.8, label=f'η={e_:g}: 최소 {v.min():.0f} µm')
    a.axvline(0, color=CRIT, lw=1.2); a.set_xlabel('헤드 몸체 ↔ 인접 칩 수직 간격 (3σ 차감) [µm]'); a.set_ylabel('(site × die) 수')
    a.set_title(f'(b) 실장: 웨이퍼 휨 (1-η)·w 결합, {len(SITES)} site × {len(RECTS)} die', loc='left', fontsize=11); a.legend(frameon=False, fontsize=8)
    a = ax[1, 0]
    e_ = np.array(ETAS[:-1]); one_m = 1 - e_; one_m[0] = 1.0
    a.loglog(one_m, [max(1e-3, r['nonplan_max'] * 1e3) for r in warp_tab['place'][:-1]], 'o-', color=C1, lw=2, label='실장: 다이 아래 착지면 비평탄도 max')
    a.loglog(one_m, [max(1e-3, P['overmold'] * 1e3 - r['film_min'] * 1e3) for r in warp_tab['mold'][:-1]], 's-', color=C2, lw=2, label='Mold: 필름 쪽 칩 상면 융기 max (+3σ)')
    a.loglog(one_m, [max(1e-3, r['lift_max'] * 1e3) for r in warp_tab['saw'][:-1]], '^-', color=C3, lw=2, label='Saw: kerf 선 위 웨이퍼 들림 max')
    for y, lb, col in ((P['ubump_coplan'] * 1e3, 'µbump 허용 10 µm', C1), (P['overmold'] * 1e3, 'overmold 130 µm', C2), (P['tape_cut'] * 1e3, 'tape 절입 30 µm', C3)):
        a.axhline(y, color=col, lw=1, ls=':'); a.text(0.0011, y * 1.12, lb, color=col, fontsize=8)
    a.invert_xaxis(); a.set_xlabel('잔류 휨 비율 1-η  (η = 척 평탄화율; 1-η = 1 : 자유상태)'); a.set_ylabel('[µm]')
    a.set_title('(c) 척 평탄화율 η 에 따른 휨-기구 결합 지표', loc='left', fontsize=11); a.legend(frameon=False, fontsize=8, loc='lower left')
    a = ax[1, 1]
    rng = np.random.default_rng(9)
    for k, col in (('hbm', C1), ('gpu', C2), ('iod', C3), ('dum', C4_)):
        rr = [r for r in G1rows if r['kind'] == k]
        v = np.concatenate([r['rem_mean'] + rng.normal(0, math.hypot(C.s_t(k), P['s_bump'], P['s_grind']), 200) for r in rr]) * 1e3
        a.hist(v, bins=60, color=col, alpha=0.8, label=f"{k.upper()}  P(미노출)={G1[k]['p_unexposed'] * 100:.2f}%")
    a.axvline(0, color=CRIT, lw=1.2); a.text(-1, 0.93, 'EMC 잔류 ←', color=CRIT, fontsize=8, ha='right', transform=a.get_xaxis_transform())
    a.set_xlabel('Back-grind 제거 두께 [µm]  (<0 : 칩 상면에 EMC 잔류)'); a.set_ylabel('count')
    a.set_title(f"(d) Back-grind (η=1): 목표 750 - {P['overgrind'] * 1e3:.0f} µm → 필요 overgrind ≥ {og_req * 1e3:.0f} µm", loc='left', fontsize=11)
    a.legend(frameon=False, fontsize=8)
    fig.text(0.01, 0.004, 'Simulated. 형상·휨 = HBMSimulator v1.2.56 (MI455X); 장비·산포·η·허용치 = ASSUMED (results.json).', color=SUB, fontsize=8)
    fig.tight_layout(rect=(0, 0.02, 1, 1)); fig.savefig(os.path.join(args.out, 'cowos_clearance_plots.png')); plt.close(fig)
    print('[plot] written')
except Exception as e:
    import traceback; traceback.print_exc(); print('[plot] skipped:', e)

# =========================================================================== Blender helpers
bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, col, metal=0.0, rough=0.4, alpha=1.0, trans=0.0, ior=1.45, emis=None, es=1.0):
    m = bpy.data.materials.new(name)
    try: m.use_nodes = True
    except Exception: pass
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Metallic'].default_value = metal; b.inputs['Roughness'].default_value = rough
    b.inputs['Alpha'].default_value = alpha
    if trans: b.inputs['Transmission Weight'].default_value = trans; b.inputs['IOR'].default_value = ior
    if emis: b.inputs['Emission Color'].default_value = (*emis, 1); b.inputs['Emission Strength'].default_value = es
    return m


M = dict(si=mat('Si_backside', (0.22, 0.24, 0.30), 0.7, 0.18), hbm=mat('HBM_KGSD', (0.06, 0.065, 0.075), 0.3, 0.30),
         hbmtop=mat('HBM_topSi', (0.16, 0.17, 0.20), 0.8, 0.2), iod=mat('IOD_Si', (0.30, 0.22, 0.34), 0.7, 0.2),
         dum=mat('Dummy_Si', (0.34, 0.34, 0.34), 0.6, 0.3),
         bump=mat('uBump_Cu', (0.85, 0.50, 0.30), 1.0, 0.30), ip=mat('Interposer_RDL', (0.36, 0.20, 0.08), 0.5, 0.32),
         glass=mat('Glass_carrier', (0.55, 0.70, 0.78), 0.0, 0.05, trans=0.85, ior=1.5), emc=mat('EMC', (0.02, 0.02, 0.025), 0.0, 0.5, alpha=0.42),
         al=mat('Al_head', (0.80, 0.81, 0.83), 1.0, 0.28), collet=mat('Collet', (0.08, 0.08, 0.08), 0.0, 0.7),
         steel=mat('Steel', (0.6, 0.6, 0.62), 1.0, 0.35), dia=mat('Diamond_seg', (0.25, 0.25, 0.27), 0.2, 0.8),
         blade=mat('Ni_blade', (0.75, 0.74, 0.70), 1.0, 0.22), tape=mat('Dicing_tape', (0.55, 0.75, 0.95), 0.0, 0.3, alpha=0.6),
         pcb=mat('Substrate_SR', (0.02, 0.12, 0.05), 0.0, 0.3), cap=mat('MLCC', (0.75, 0.65, 0.45), 0.0, 0.5),
         tin=mat('Sn_term', (0.82, 0.82, 0.84), 1.0, 0.25), c4=mat('C4_SnAg', (0.78, 0.78, 0.80), 1.0, 0.3),
         film=mat('Release_film', (0.9, 0.9, 0.95), 0.0, 0.2, alpha=0.35), frame=mat('Tape_frame', (0.7, 0.72, 0.75), 1.0, 0.3),
         heat=mat('Reflow_glow', (0.9, 0.3, 0.05), 0.0, 0.5, emis=(1.0, 0.35, 0.05), es=0.0))
KMAT = dict(gpu=M['si'], iod=M['iod'], dum=M['dum'], hbm=M['hbm'])


def coll(sc, name):
    key = sc.name + '/' + name
    if key not in bpy.data.collections:
        c = bpy.data.collections.new(key); sc.collection.children.link(c)
    return bpy.data.collections[key]


def grid_box_mesh(name, w, d, h, hx=3.0):
    nx, ny = max(1, int(math.ceil(w / hx))), max(1, int(math.ceil(d / hx)))
    xs, ys = np.linspace(-w / 2, w / 2, nx + 1), np.linspace(-d / 2, d / 2, ny + 1)
    v, f = [], []
    idx = lambda lay, i, j: lay * (nx + 1) * (ny + 1) + j * (nx + 1) + i
    for z in (0.0, h):
        for y in ys:
            for x in xs: v.append((x, y, z))
    for j in range(ny):
        for i in range(nx):
            f.append((idx(0, i, j), idx(0, i, j + 1), idx(0, i + 1, j + 1), idx(0, i + 1, j)))
            f.append((idx(1, i, j), idx(1, i + 1, j), idx(1, i + 1, j + 1), idx(1, i, j + 1)))
    per = [(i, 0) for i in range(nx)] + [(nx, j) for j in range(ny)] + [(i, ny) for i in range(nx, 0, -1)] + [(0, j) for j in range(ny, 0, -1)]
    for a in range(len(per)):
        (i0, j0), (i1, j1) = per[a], per[(a + 1) % len(per)]
        f.append((idx(0, i0, j0), idx(0, i1, j1), idx(1, i1, j1), idx(1, i0, j0)))
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update(); return me


def disk_mesh(name, R, h, nr=24, nth=96, r_in=0.0):
    rs = np.linspace(r_in, R, nr + 1); th = np.linspace(0, 2 * np.pi, nth, endpoint=False)
    v, f = [], []
    def vid(lay, k, a): return lay * (len(rs) * nth) + k * nth + (a % nth)
    for z in (0.0, h):
        for r in rs:
            for a in th: v.append((r * math.cos(a), r * math.sin(a), z))
    for k in range(nr):
        for a in range(nth):
            f.append((vid(0, k, a), vid(0, k, a + 1), vid(0, k + 1, a + 1), vid(0, k + 1, a))[::-1])
            f.append((vid(1, k, a), vid(1, k, a + 1), vid(1, k + 1, a + 1), vid(1, k + 1, a)))
    for a in range(nth):
        f.append((vid(0, nr, a), vid(0, nr, a + 1), vid(1, nr, a + 1), vid(1, nr, a)))
        if r_in > 0: f.append((vid(0, 0, a), vid(1, 0, a), vid(1, 0, a + 1), vid(0, 0, a + 1)))
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update(); me.validate(); return me


def obj(sc, name, me, m=None, loc=(0, 0, 0), parent=None, col='Main'):
    if m: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); coll(sc, col).objects.link(ob); ob.location = loc
    if parent: ob.parent = parent
    return ob


def box(sc, name, w, d, h, loc=(0, 0, 0), m=None, parent=None, col='Main', hx=None):
    return obj(sc, name, grid_box_mesh(name, w, d, h, hx or max(w, d, 1e-3) * 2), m, loc, parent, col)


def empty(sc, name, loc=(0, 0, 0), col='Main'):
    e = bpy.data.objects.new(name, None); e.empty_display_size = 2; coll(sc, col).objects.link(e); e.location = loc; return e


def ring_mesh(name, r_in, r_out, h, n=192, seg=None):
    v, f = [], []
    for a in np.linspace(0, 2 * np.pi, n, endpoint=False):
        for r in (r_in, r_out):
            v += [(r * math.cos(a), r * math.sin(a), 0), (r * math.cos(a), r * math.sin(a), h)]
    for i in range(n):
        j = (i + 1) % n
        if seg and i % seg[0] >= seg[1]: continue
        a0, a1 = 4 * i, 4 * j
        f += [(a0, a1, a1 + 2, a0 + 2)[::-1], (a0 + 1, a0 + 3, a1 + 3, a1 + 1)[::-1], (a0 + 2, a1 + 2, a1 + 3, a0 + 3), (a0, a0 + 1, a1 + 1, a1)]
        if seg: f += [(a0, a0 + 2, a0 + 3, a0 + 1), (a1, a1 + 1, a1 + 3, a1 + 2)]
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update(); me.validate(); return me


def kf(ob, frame, loc=None, rot=None, scale=None, hide=None):
    if loc is not None: ob.location = loc; ob.keyframe_insert('location', frame=frame)
    if rot is not None: ob.rotation_euler = rot; ob.keyframe_insert('rotation_euler', frame=frame)
    if scale is not None: ob.scale = scale; ob.keyframe_insert('scale', frame=frame)
    if hide is not None:
        ob.hide_render = hide; ob.hide_viewport = hide
        ob.keyframe_insert('hide_render', frame=frame); ob.keyframe_insert('hide_viewport', frame=frame)


def vis(ob, f_show=None, f_hide=None, tree=True):
    for o in ([ob] + list(ob.children_recursive) if tree else [ob]):
        kf(o, 0, hide=bool(f_show))
        if f_show: kf(o, f_show, hide=False)
        if f_hide: kf(o, f_hide, hide=True)


def warp_keys(ob, fields, origin=(0.0, 0.0)):
    me = ob.data
    if me.shape_keys is None: ob.shape_key_add(name='Basis', from_mix=False)
    co = np.array([v.co[:] for v in me.vertices])
    wx, wy = co[:, 0] + origin[0], co[:, 1] + origin[1]
    for k, fn in fields.items():
        sk = ob.shape_key_add(name=k, from_mix=False)
        new = co.copy(); new[:, 2] += np.asarray(fn(wx, wy), float)
        sk.data.foreach_set('co', new.ravel())


def key_anim(obs, plan):
    for ob in obs:
        ks = ob.data.shape_keys if ob.type == 'MESH' else None
        if ks is None: continue
        names = [b.name for b in ks.key_blocks[1:]]
        for fr, vals in plan:
            for nm in names:
                b = ks.key_blocks[nm]; b.value = vals.get(nm, 0.0); b.keyframe_insert('value', frame=fr)


def setup_render(s, res, samples):
    s.render.engine = 'CYCLES'; s.cycles.device = 'CPU'; s.cycles.samples = samples; s.cycles.use_denoising = True
    try: s.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    s.render.resolution_x, s.render.resolution_y = res; s.view_settings.view_transform = 'AgX'
    s.unit_settings.system = 'METRIC'; s.unit_settings.scale_length = 0.001; s.unit_settings.length_unit = 'MILLIMETERS'
    s.render.fps = FPS
    w = bpy.data.worlds.new('W_' + s.name)
    try: w.use_nodes = True
    except Exception: pass
    bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.16, 0.18, 0.21, 1); bg.inputs['Strength'].default_value = 0.6
    s.world = w
    for nm, typ, loc, rt, en, sz in (('Sun', 'SUN', (0, 0, 100), (38, 12, -30), 4.5, None), ('Key', 'AREA', (-150, -200, 200), (50, 0, -35), 4e6, 150),
                                     ('Rim', 'AREA', (190, 170, 110), (-60, 30, 140), 1.2e6, 120)):
        L = bpy.data.lights.new(s.name + nm, typ); L.energy = en
        if sz: L.size = sz
        o = bpy.data.objects.new(s.name + nm, L); s.collection.objects.link(o); o.location = loc; o.rotation_euler = [math.radians(a) for a in rt]


def camera(s, name, loc, target, lens=50):
    cd_ = bpy.data.cameras.new(name); cd_.lens = lens; cd_.clip_start = 0.5; cd_.clip_end = 5000
    o = bpy.data.objects.new(name, cd_); s.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); return o


CAPS = {}


def cap(sc, f0, f1, text): CAPS.setdefault(sc.name, []).append((f0, f1, text))


# =========================================================================== scene A: wafer-level warpage
SA = bpy.context.scene; SA.name = 'Wafer_process'
setup_render(SA, args.res, args.samples)
EXW = args.exag_wafer
R0 = P['wafer_R']; mw, md = P['mip']
WKEYS = {'W1': ('W1_attach', 25), 'W2': ('W2_chips', 25), 'W3': ('W3_mold', 25), 'W4': ('W4_grind', 25), 'W5': ('W5_debond', 25)}
WOBJ = {k: C.Warp(FEM, *v) for k, v in WKEYS.items()}
FIELDS = {k: (lambda w_: (lambda x, y: EXW * w_(x, y)))(w_) for k, w_ in WOBJ.items()}
car = obj(SA, 'Carrier_glass', disk_mesh('Carrier_glass', R0, P['carrier_t'], 30, 120), M['glass'], (0, 0, -P['carrier_t']))
ipw = obj(SA, 'Interposer_wafer', disk_mesh('Interposer_wafer', R0 - 1, P['ip_t'], 30, 120), M['ip'], (0, 0, 0))
emcw = obj(SA, 'EMC_wafer', disk_mesh('EMC_wafer', R0 - 1.5, D['zMoldTop'] - D['zIp'], 30, 120), M['emc'], (0, 0, D['zIp'] + 0.02))
tapeW = obj(SA, 'Dicing_tape', disk_mesh('Dicing_tape', 190, 0.08, 20, 120), M['tape'], (0, 0, -0.08))
frameW = obj(SA, 'Tape_frame', disk_mesh('Tape_frame', 200, 1.2, 2, 120, r_in=175), M['frame'], (0, 0, -0.08))
chipsW = []
for (sx, sy) in SITES:
    for r in RECTS:
        chipsW.append(box(SA, f"{r['name']}@{sx:.0f},{sy:.0f}", r['w'], r['d'], r['t'], (sx + r['x'], sy + r['y'], D['zChip']), KMAT[r['k']], hx=3.0))
for ob in [car, ipw, emcw] + chipsW:
    warp_keys(ob, FIELDS, origin=(ob.location.x, ob.location.y))
warp_keys(tapeW, {'W5': FIELDS['W5']})
A = dict(bare=1, W1=40, W2=130, W3=220, W4=300, W5=380, end=480)
key_anim([car, ipw], [(1, {}), (A['W1'], {}), (A['W1'] + 40, {'W1': 1}), (A['W2'], {'W1': 1}), (A['W2'] + 30, {'W2': 1}), (A['W3'], {'W2': 1}),
                      (A['W3'] + 30, {'W3': 1}), (A['W4'], {'W3': 1}), (A['W4'] + 30, {'W4': 1}), (A['W5'], {'W4': 1}), (A['W5'] + 50, {'W5': 1})])
key_anim(chipsW, [(A['W2'] - 40, {'W1': 1}), (A['W2'], {'W1': 1}), (A['W2'] + 30, {'W2': 1}), (A['W3'], {'W2': 1}), (A['W3'] + 30, {'W3': 1}), (A['W4'], {'W3': 1}),
                  (A['W4'] + 30, {'W4': 1}), (A['W5'], {'W4': 1}), (A['W5'] + 50, {'W5': 1})])
key_anim([emcw], [(A['W3'], {'W2': 1}), (A['W3'] + 30, {'W3': 1}), (A['W4'], {'W3': 1}), (A['W4'] + 30, {'W4': 1}), (A['W5'], {'W4': 1}), (A['W5'] + 50, {'W5': 1})])
key_anim([tapeW], [(A['W5'], {}), (A['W5'] + 50, {'W5': 1})])
vis(ipw, A['W1'] - 10)
for i, ob in enumerate(chipsW):
    f0 = A['W2'] - 45 + (i // len(RECTS)) * 4
    x0, y0 = ob.location.x, ob.location.y
    vis(ob, f0); kf(ob, f0, loc=(x0, y0, D['zChip'] + 25)); kf(ob, f0 + 10, loc=(x0, y0, D['zChip']))
vis(emcw, A['W3'] - 25)
kf(emcw, A['W3'] - 25, scale=(1, 1, 0.01)); kf(emcw, A['W3'], scale=(1, 1, 1)); kf(emcw, A['W4'], scale=(1, 1, 1))
kf(emcw, A['W4'] + 25, scale=(1, 1, (D['zTop'] - D['zIp']) / (D['zMoldTop'] - D['zIp'])))
for ob in chipsW:
    t = next(r['t'] for r in RECTS if ob.name.startswith(r['name'] + '@'))
    kf(ob, A['W4'], scale=(1, 1, 1)); kf(ob, A['W4'] + 25, scale=(1, 1, min(1, (D['zTop'] - D['zChip']) / t)))
vis(tapeW, A['W5'] - 20); vis(frameW, A['W5'] - 20)
kf(car, A['W5'] - 5, loc=(0, 0, -P['carrier_t'])); kf(car, A['W5'] + 25, loc=(0, 0, -80)); vis(car, None, A['W5'] + 26, tree=False)
SA.frame_start, SA.frame_end = 1, A['end']
for (a_, b_, s_) in ((1, A['W1'] - 10, 'Glass carrier 300 mm (775 µm)'),
                     (A['W1'] - 10, A['W2'] - 45, f"① CoWoS-L 인터포저 (RDL+EMC-LSI 90 µm) 형성 후 25 °C: 원통형 분기 휨 {WOBJ['W1'].warp_nl / 1e3:.1f} mm"),
                     (A['W2'] - 45, A['W3'] - 25, f"② {len(SITES)} site × {len(RECTS)} die 실장·reflow 후 25 °C: 휨 {WOBJ['W2'].warp_nl:.0f} µm"),
                     (A['W3'] - 25, A['W4'], f"③ Compression mold (overmold 130 µm) 후 25 °C: 휨 {WOBJ['W3'].warp_nl / 1e3:.2f} mm"),
                     (A['W4'], A['W5'] - 20, f"④ Back-grind (MDG) 후 25 °C: 휨 {WOBJ['W4'].warp_nl / 1e3:.2f} mm"),
                     (A['W5'] - 20, A['end'] + 1, f"⑤ Carrier debond → dicing tape, 25 °C: 휨 {WOBJ['W5'].warp_nl / 1e3:.1f} mm (cry)")):
    cap(SA, a_, b_, s_ + f'   [HBMSimulator FEM, 휨 ×{EXW:g}]')
CAM_W = camera(SA, 'Cam_wafer', (-250, -330, 150), (0, 0, -5), 45); SA.camera = CAM_W

# =========================================================================== scene B: site process
SB = bpy.data.scenes.new('Site_process'); setup_render(SB, args.res, args.samples)
sawn_w, sawn_d = SAW['sawn_size']; pw, pd = mw + P['scribe'], md + P['scribe']
EXM = args.exag_mip
ROOT = empty(SB, 'MIP_root')
carrier = box(SB, 'Glass_carrier', pw + 10, pd + 10, P['carrier_t'], (0, 0, -P['carrier_t']), M['glass'])
ip = box(SB, 'Interposer', sawn_w, sawn_d, P['ip_t'], (0, 0, 0), M['ip'], ROOT, hx=3)
c4 = box(SB, 'C4_layer', sawn_w - 1, sawn_d - 1, P['c4'], (0, 0, -P['c4']), M['c4'], ROOT, hx=3)
hs = 5 + P['scribe'] / 2 - P['blade_w'] / 2
frame_parts = [box(SB, n_, w_, d_, P['ip_t'], (x_, y_, 0), M['ip']) for n_, w_, d_, x_, y_ in (
    ('Street_N', pw + 10, hs, 0, sawn_d / 2 + P['blade_w'] + hs / 2), ('Street_S', pw + 10, hs, 0, -(sawn_d / 2 + P['blade_w'] + hs / 2)),
    ('Street_E', hs, sawn_d + 2 * P['blade_w'], sawn_w / 2 + P['blade_w'] + hs / 2, 0), ('Street_W', hs, sawn_d + 2 * P['blade_w'], -(sawn_w / 2 + P['blade_w'] + hs / 2), 0))]
kerfs = {n_: box(SB, n_, w_, d_, P['ip_t'], (x_, y_, 0), M['ip']) for n_, w_, d_, x_, y_ in (
    ('Kerf_N', pw + 10, P['blade_w'], 0, sawn_d / 2 + P['blade_w'] / 2), ('Kerf_S', pw + 10, P['blade_w'], 0, -sawn_d / 2 - P['blade_w'] / 2),
    ('Kerf_E', P['blade_w'], sawn_d, sawn_w / 2 + P['blade_w'] / 2, 0), ('Kerf_W', P['blade_w'], sawn_d, -sawn_w / 2 - P['blade_w'] / 2, 0))}
DIES, BUMPS, TOPS = {}, {}, {}
for r in RECTS:
    ob = box(SB, r['name'], r['w'], r['d'], r['t'], (0, 0, 0), KMAT[r['k']], ROOT, hx=2.5)
    BUMPS[r['name']] = box(SB, r['name'] + '_ubump', r['w'] - 0.4, r['d'] - 0.4, P['bump'], (0, 0, -P['bump']), M['bump'], ob, hx=2.5)
    if r['k'] == 'hbm':
        TOPS[r['name']] = box(SB, r['name'] + '_topSi', r['w'] - 1.6, r['d'] - 1.6, 0.002, (0, 0, r['t']), M['hbmtop'], ob, hx=2.5)
    DIES[r['name']] = ob
emc_site = box(SB, 'EMC_site', pw + 10, pd + 10, D['zMoldTop'] - D['zIp'], (0, 0, D['zIp']), M['emc'])
emc_mip = box(SB, 'EMC_MIP', sawn_w, sawn_d, D['zMoldTop'] - D['zIp'], (0, 0, D['zIp']), M['emc'], ROOT, hx=3)
HEADS = {}
for k in ('gpu', 'iod', 'dum', 'hbm'):
    r0 = next(r for r in RECTS if r['k'] == k); e = empty(SB, f'BondHead_{k.upper()}')
    box(SB, f'Collet_{k}', r0['w'] - 2 * P['collet_inset'], r0['d'] - 2 * P['collet_inset'], P['tip_h'], (0, 0, r0['t']), M['collet'], e)
    box(SB, f'HeadBody_{k}', r0['w'] + 2 * P['body_over'], r0['d'] + 2 * P['body_over'], P['body_h'], (0, 0, r0['t'] + P['tip_h']), M['al'], e)
    box(SB, f'HeadShaft_{k}', 12, 12, 40, (0, 0, r0['t'] + P['tip_h'] + P['body_h']), M['steel'], e)
    HEADS[k] = e
PICK = (-130.0, 0.0)
f = 30
SEG_IN, SEG_HOLD, SEG_OUT = 38, 8, 14
marks = {}
for r in RECTS:
    kf(DIES[r['name']], 0, loc=(PICK[0], PICK[1], D['zChip'] + 80))
for hd in HEADS.values():
    kf(hd, 0, loc=(PICK[0], 0, 60))
cap(SB, 1, f, f"{P['nm']} MIP site {mw:g} × {md:g} mm (CoWoS-L, glass carrier, vacuum chuck) — 20 die: GPU 2 · IOD 2 · dummy 4 · HBM3E-12H 12")
for n_, o in enumerate(NOM):
    r = next(r for r in SEQ if r['name'] == o['die']); ob, hd = DIES[r['name']], HEADS[r['k']]; tr = o['traj']
    ts = np.linspace(0, tr['t'][-1], SEG_IN)
    xi, yi, zi = np.interp(ts, tr['t'], tr['xy'][:, 0]), np.interp(ts, tr['t'], tr['xy'][:, 1]), np.interp(ts, tr['t'], tr['z'])
    if f > 2: kf(ob, f - 2, loc=(PICK[0], PICK[1], D['zChip'] + 80))
    kf(hd, f - 1, loc=(xi[0], yi[0], zi[0] + 8)); kf(ob, f - 1, loc=(xi[0], yi[0], zi[0] + 8))
    for i in range(SEG_IN):
        kf(hd, f + i, loc=(xi[i], yi[i], zi[i])); kf(ob, f + i, loc=(xi[i], yi[i], zi[i]))
    fc = f + SEG_IN - 1; marks[r['name']] = fc
    kf(hd, fc + SEG_HOLD, loc=(xi[-1], yi[-1], zi[-1])); kf(ob, fc + SEG_HOLD, loc=(xi[-1], yi[-1], zi[-1]))
    kf(hd, fc + SEG_HOLD + SEG_OUT // 2, loc=(xi[-1], yi[-1], zi[-1] + 4)); kf(hd, fc + SEG_HOLD + SEG_OUT, loc=(xi[-1] - 70, yi[-1], zi[-1] + 10))
    kf(hd, fc + SEG_HOLD + SEG_OUT + 1, loc=(PICK[0], 0, 60))
    mins = [float(np.min(s)) for (dn, pn, nb), s in MC.items() if dn == r['name']]
    cap(SB, f, fc + SEG_HOLD + SEG_OUT + 2, f"[{n_ + 1}/{len(NOM)}] {r['name']} 실장 ({r['k'].upper()} {r['w']:g}×{r['d']:g}×{r['t'] * 1e3:.0f} µm)"
        + (f" — 헤드↔인접 칩 최소 간격 {min(mins) * 1e3:.0f} µm (MC 3σ)" if mins else ' — 첫 실장'))
    f = fc + SEG_HOLD + SEG_OUT + 2
F_PLACED = f
for k, hd in HEADS.items():
    vis(hd, None, F_PLACED)
glow = box(SB, 'Reflow_glow', pw + 10, pd + 10, 0.02, (0, 0, -P['carrier_t'] - 0.05), M['heat'])
F_R0 = F_PLACED + 4
bs = M['heat'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength']
for fr, v in ((1, 0.0), (F_R0, 0.0), (F_R0 + 20, 30.0), (F_R0 + 50, 30.0), (F_R0 + 70, 0.0)):
    bs.default_value = v; bs.keyframe_insert('default_value', frame=fr)
vis(glow, F_R0, F_R0 + 71)
cap(SB, F_PLACED, F_R0 + 72, f"Mass reflow 250 °C: µbump 접합 — 척 위 잔류휨 비평탄도 ≤ 10 µm 이려면 η ≥ {eta_req['place_nonplanarity<=10um']:.3f}")
F_M0 = F_R0 + 74
chase = empty(SB, 'MoldChase')
box(SB, 'Chase_top', pw + 30, pd + 30, 12, (0, 0, 0.05), M['steel'], chase); box(SB, 'Release_film', pw + 30, pd + 30, 0.05, (0, 0, 0), M['film'], chase)
kf(chase, 0, loc=(0, 0, 70)); kf(chase, F_M0, loc=(0, 0, 70)); kf(chase, F_M0 + 40, loc=(0, 0, D['zMoldTop']))
kf(chase, F_M0 + 150, loc=(0, 0, D['zMoldTop'])); kf(chase, F_M0 + 185, loc=(0, 0, 70)); vis(chase, F_M0, F_M0 + 186)
for e_ in (emc_site, emc_mip):
    kf(e_, 0, scale=(1, 1, 0.001)); kf(e_, F_M0 + 40, scale=(1, 1, 0.001)); kf(e_, F_M0 + 100, scale=(1, 1, 1))
mold_free = min(r['film_clear'] for r in C.mold_warp(W['mold'], 0.0)); mold_chk = min(r['film_clear'] for r in C.mold_warp(W['mold'], 1.0))
cap(SB, F_M0, F_M0 + 40, 'Compression mold 175 °C: chase + release film 하강')
cap(SB, F_M0 + 40, F_M0 + 150, f"EMC 충전·경화 — 필름↔칩 상면 최소 간격: 평탄 {mold_chk * 1e3:.0f} µm / 자유휨(175 °C) {mold_free * 1e3:.0f} µm")
cap(SB, F_M0 + 150, F_M0 + 190, 'Chase 개방 — overmold 130 µm')
F_G0 = F_M0 + 192
wheel = empty(SB, 'GrindWheel'); WR = 100.0
obj(SB, 'Wheel_segments', ring_mesh('Wheel_segments', WR - 3, WR, 5, 240, seg=(4, 3)), M['dia'], (0, 0, 0), wheel)
obj(SB, 'Wheel_hub', ring_mesh('Wheel_hub', WR - 9, WR - 1, 8, 180), M['steel'], (0, 0, 5), wheel)
gz0 = D['zTop']
kf(wheel, 0, loc=(-WR + 14, 0, 50)); kf(wheel, F_G0, loc=(-WR + 14, 0, 50)); kf(wheel, F_G0 + 30, loc=(-WR + 14, 0, D['zMoldTop'] + 0.02))
kf(wheel, F_G0 + 150, loc=(-WR + 14, 0, gz0)); kf(wheel, F_G0 + 180, loc=(-WR + 14, 0, 50))
kf(wheel, F_G0, rot=(0, 0, 0)); kf(wheel, F_G0 + 180, rot=(0, 0, 24 * math.pi)); vis(wheel, F_G0, F_G0 + 181)
s_emc = (gz0 - D['zIp']) / (D['zMoldTop'] - D['zIp'])
for e_ in (emc_site, emc_mip):
    kf(e_, F_G0 + 30, scale=(1, 1, 1)); kf(e_, F_G0 + 150, scale=(1, 1, s_emc))
for r in RECTS:
    ob = DIES[r['name']]; s_d = min(1.0, (gz0 - D['zChip']) / r['t'])
    f_hit = F_G0 + 30 + int(120 * (D['zMoldTop'] - (D['zChip'] + r['t'])) / (D['zMoldTop'] - gz0))
    kf(ob, min(f_hit, F_G0 + 149), scale=(1, 1, 1)); kf(ob, F_G0 + 150, scale=(1, 1, s_d))
cap(SB, F_G0, F_G0 + 30, 'Back-grind: cup wheel 하강 (porous vacuum chuck)')
cap(SB, F_G0 + 30, F_G0 + 150, f"EMC 연삭 → HBM(770) 노출 → 750 - {P['overgrind'] * 1e3:.0f} µm 평탄화 (HBM {(P['hbmT'] - D['mipT'] + P['overgrind']) * 1e3:.0f} µm 연삭)")
cap(SB, F_G0 + 150, F_G0 + 182, f"GPU/IOD/dummy 미노출 {G1['gpu']['p_unexposed'] * 100:.1f}% → 필요 overgrind ≥ {og_req * 1e3:.0f} µm")
F_S0 = F_G0 + 184
tape = box(SB, 'Dicing_tape', pw + 30, pd + 30, 0.08, (0, 0, -P['c4'] - 0.08), M['tape'])
kf(carrier, 0, loc=(0, 0, -P['carrier_t'])); kf(carrier, F_S0, loc=(0, 0, -P['carrier_t'])); kf(carrier, F_S0 + 28, loc=(0, 0, -50))
vis(carrier, None, F_S0 + 29)
cap(SB, F_S0, F_S0 + 50, f"Carrier debond → dicing tape: 자유휨 {W['saw'].warp_nl / 1e3:.1f} mm — kerf 들림 < 30 µm 이려면 η ≥ {eta_req['saw_lift<tape_cut']:.4f}")
blade = empty(SB, 'SawBlade'); BR = 28.0
bd_ = obj(SB, 'Blade_disk', disk_mesh('Blade_disk', BR, P['blade_w'], 4, 128), M['blade'], (0, P['blade_w'] / 2, 0), blade); bd_.rotation_euler = (math.pi / 2, 0, 0)
for nm_, yy in (('Flange1', 3.0 + P['blade_w'] / 2), ('Flange2', -P['blade_w'] / 2)):
    fl = obj(SB, nm_, disk_mesh(nm_, BR - P['blade_expo'], 3.0, 3, 96), M['steel'], (0, yy, 0), blade); fl.rotation_euler = (math.pi / 2, 0, 0)
zc = -P['c4'] - P['tape_cut'] + BR
fs = F_S0 + 52
kf(blade, 0, loc=(-130, sawn_d / 2, zc + 30), rot=(0, 0, 0)); kf(blade, fs - 1, loc=(-130, sawn_d / 2, zc + 30), rot=(0, 0, 0))
for nm_, ax_, pos in (('Kerf_N', 'y', sawn_d / 2 + P['blade_w'] / 2), ('Kerf_S', 'y', -sawn_d / 2 - P['blade_w'] / 2),
                      ('Kerf_E', 'x', sawn_w / 2 + P['blade_w'] / 2), ('Kerf_W', 'x', -sawn_w / 2 - P['blade_w'] / 2)):
    if ax_ == 'y':
        kf(blade, fs, loc=(-75, pos, zc + 10), rot=(0, 0, 0)); kf(blade, fs + 8, loc=(-75, pos, zc), rot=(0, 0, 0)); kf(blade, fs + 40, loc=(75, pos, zc), rot=(0, 0, 0))
    else:
        kf(blade, fs, loc=(pos, -95, zc + 10), rot=(0, 0, math.pi / 2)); kf(blade, fs + 8, loc=(pos, -95, zc), rot=(0, 0, math.pi / 2)); kf(blade, fs + 40, loc=(pos, 95, zc), rot=(0, 0, math.pi / 2))
    vis(kerfs[nm_], None, fs + 24)
    kf(blade, fs + 44, loc=tuple(blade.location[:2]) + (zc + 20,), rot=tuple(blade.rotation_euler))
    fs += 48
kf(blade, fs + 2, loc=(160, 0, zc + 60)); vis(blade, F_S0 + 50, fs + 3)
F_S1 = fs + 4
cap(SB, F_S0 + 50, F_S1, f"Saw: blade {P['blade_w'] * 1e3:.0f} µm, scribe {P['scribe'] * 1e3:.0f} µm — kerf↔다이 최소 {min(SAW['x']['clr_min'], SAW['y']['clr_min']):.2f} mm, flange 여유 {SAW['flange']['clr'] * 1e3:.0f} µm")
for ob in frame_parts:
    vis(ob, None, F_S1 + 1, tree=False)
vis(emc_site, F_M0 + 40, F_S1 + 1, tree=False); vis(emc_mip, F_S1, tree=False); vis(tape, F_S0 + 30, F_S1 + 30, tree=False)
# ---- SiP
SUB_Z = -P['c4'] - P['pcbT'] - 30
sub_root = empty(SB, 'SiP_root')
subs = box(SB, 'Substrate', P['sub'][0], P['sub'][1], P['pcbT'], (0, 0, 0), M['pcb'], sub_root, hx=3)
cw, cd, ch = P['cap']; caps_l = []
for sx in (-1, 1):
    for y in np.arange(-md / 2 + 2, md / 2 - 1.9, P['cap_pitch']): caps_l.append(((sx * (mw / 2 + P['cap_keep'] + cd / 2), y), 90))
for sy in (-1, 1):
    for x in np.arange(-mw / 2 + 2, mw / 2 - 1.9, P['cap_pitch']): caps_l.append(((x, sy * (md / 2 + P['cap_keep'] + cd / 2)), 0))
for i, ((x, y), a) in enumerate(caps_l):
    cb = box(SB, f'Cap{i}', cw - 0.3, cd, ch, (x, y, P['pcbT']), M['cap'], sub_root); cb.rotation_euler.z = math.radians(a)
    for s in (-1, 1): box(SB, f'Cap{i}_t{s}', 0.15, cd * 1.02, ch * 1.02, (s * (cw / 2 - 0.075), 0, 0), M['tin'], cb)
F_P0 = F_S1 + 32
vis(sub_root, F_P0)
kf(sub_root, 0, loc=(0, 0, SUB_Z)); kf(sub_root, F_P0, loc=(0, 0, SUB_Z - 25)); kf(sub_root, F_P0 + 30, loc=(0, 0, SUB_Z))
mhead = empty(SB, 'MIP_BondHead')
box(SB, 'MIP_collet', sawn_w - 2 * P['mip_collet_inset'], sawn_d - 2 * P['mip_collet_inset'], P['mip_tip_h'], (0, 0, 0), M['collet'], mhead)
box(SB, 'MIP_headbody', sawn_w + 2 * P['mip_body_over'], sawn_d + 2 * P['mip_body_over'], 8, (0, 0, P['mip_tip_h']), M['al'], mhead)
box(SB, 'MIP_shaft', 20, 20, 40, (0, 0, P['mip_tip_h'] + 8), M['steel'], mhead)
z_on_sub = SUB_Z + P['pcbT'] + P['c4']
WM = {'pick': W['sip_pick'], 'reflow': W['sip_reflow'], 'joined': W_S1[25]}
mip_parts = [ip, c4, emc_mip]
for r in RECTS:
    for ob in [DIES[r['name']], BUMPS[r['name']]] + ([TOPS[r['name']]] if r['name'] in TOPS else []):
        warp_keys(ob, {k: (lambda w_: (lambda x, y: EXM * w_(x, y)))(w_) for k, w_ in WM.items()}, origin=(r['x'], r['y'])); mip_parts.append(ob)
for ob in (ip, c4, emc_mip):
    warp_keys(ob, {k: (lambda w_: (lambda x, y: EXM * w_(x, y)))(w_) for k, w_ in WM.items()})
warp_keys(subs, {'joined': (lambda x, y: EXM * W_S1[25](x, y))})
fp = F_P0 + 30
kf(mhead, 0, loc=(0, 0, 90)); kf(mhead, fp, loc=(0, 0, 90)); kf(mhead, fp + 30, loc=(0, 0, gz0))
kf(ROOT, 0, loc=(0, 0, 0)); kf(ROOT, fp + 34, loc=(0, 0, 0)); kf(ROOT, fp + 60, loc=(0, 0, 12))
kf(mhead, fp + 34, loc=(0, 0, gz0)); kf(mhead, fp + 60, loc=(0, 0, 12 + gz0))
kf(ROOT, fp + 100, loc=(0, 0, z_on_sub + 6)); kf(mhead, fp + 100, loc=(0, 0, z_on_sub + 6 + gz0))
kf(ROOT, fp + 130, loc=(0, 0, z_on_sub)); kf(mhead, fp + 130, loc=(0, 0, z_on_sub + gz0))
kf(mhead, fp + 160, loc=(0, 0, z_on_sub + gz0 + 30)); vis(mhead, F_P0, fp + 161)
key_anim(mip_parts, [(fp + 30, {}), (fp + 60, {'pick': 1}), (fp + 130, {'pick': 1}), (fp + 160, {}), (fp + 190, {'reflow': 1}), (fp + 240, {'reflow': 1}), (fp + 290, {'joined': 1})])
key_anim([subs], [(fp + 240, {}), (fp + 290, {'joined': 1})])
glow2 = box(SB, 'Reflow_glow2', P['sub'][0], P['sub'][1], 0.02, (0, 0, -0.1), M['heat'], sub_root)
for fr, v in ((fp + 160, 0.0), (fp + 180, 30.0), (fp + 240, 30.0), (fp + 260, 0.0)):
    bs.default_value = v; bs.keyframe_insert('default_value', frame=fr)
vis(glow2, fp + 160, fp + 261, tree=False)
F_END = fp + 330
cap(SB, F_S1, F_P0 + 30, f"SiP 기판 {P['sub'][0]:g} mm 투입 (DSC keep-out {P['cap_keep']:g} mm)")
cap(SB, F_P0 + 30, fp + 100, f"MIP pick 25 °C — MIP 단품 휨 {SIP['warp_pick']:.0f} µm (cry): 평탄 collet 에 중앙만 접촉  [휨 ×{EXM:g}]")
cap(SB, fp + 100, fp + 160, f"MIP 실장 — MIP↔캡 최소 {SIP['lat_min']:.2f} mm, 헤드몸체↔캡 {SIP['body_clear']:.2f} mm")
cap(SB, fp + 160, fp + 240, f"C4 reflow 250 °C — MIP 휨 +{SIP['warp_reflow']:.0f} µm (smile): 평탄 기판 기준 C4 gap max {SIP['c4_gap_max'] * 1e3:.0f} µm  [×{EXM:g}]")
cap(SB, fp + 240, F_END + 1, f"냉각·접합 25 °C: SiP 휨 모델 {s1[25]['model_um']:.0f} µm / 실측 {s1[25]['meas_um']:.0f} µm  [×{EXM:g}]")
SB.frame_start, SB.frame_end = 1, F_END
CAM_SITE = camera(SB, 'Cam_site', (-92, -140, 88), (-2, 2, -2), 45)
CAM_DET = camera(SB, 'Cam_HBMdetail', (-13.0, -72, 2.4), (-11.0, -20, 0.7), 100)
CAM_SIP = camera(SB, 'Cam_SiP', (-110, -150, 36 + SUB_Z), (0, 0, SUB_Z + 2), 45)
CAM_SAW = camera(SB, 'Cam_saw', (-75, -110, 55), (-5, 8, -2), 45)
SB.camera = CAM_SITE


def bind_cameras():
    SB.timeline_markers.clear()
    for fr, cam in ((1, CAM_SITE), (F_S0 + 40, CAM_SAW), (F_S1 + 2, CAM_SIP)):
        m_ = SB.timeline_markers.new(f'cam{fr}', frame=fr); m_.camera = cam


bind_cameras()
TL = dict(A=A, B=dict(placed=F_PLACED, reflow=F_R0, mold=F_M0, grind=F_G0, saw=F_S0, saw_end=F_S1, sip=F_P0, fp=fp, end=F_END, marks=marks), caps=CAPS)
with open(os.path.join(args.out, 'timeline.json'), 'w') as f_:
    json.dump(TL, f_, ensure_ascii=False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.out, 'cowos_mip_process.blend'))
print(f'[blend] saved; A 1..{A["end"]}, B 1..{F_END}')


# =========================================================================== renders
def caption_png(path, text):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(path).convert('RGB'); W_, H_ = im.size; dr = ImageDraw.Draw(im, 'RGBA')
    fs = max(13, W_ // 64); ft = ImageFont.truetype(KO, fs)
    dr.rectangle((0, H_ - int(fs * 2.1), W_, H_), fill=(10, 12, 16, 175)); dr.text((int(fs * 0.8), H_ - int(fs * 1.6)), text, font=ft, fill=(240, 242, 245))
    im.save(path)


def cap_at(sc, fr):
    for a_, b_, t in CAPS.get(sc.name, []):
        if a_ <= fr < b_: return t
    return ''


BLEND = os.path.join(args.out, 'cowos_mip_process.blend')
NAMES = dict(site=CAM_SITE.name, det=CAM_DET.name, sip=CAM_SIP.name, saw=CAM_SAW.name, w=CAM_W.name)
MARKS_B = [(fr, cam.name) for fr, cam in ((1, CAM_SITE), (F_S0 + 40, CAM_SAW), (F_S1 + 2, CAM_SIP))]


def open_only(name):
    # bpy (module, background) evaluates animation only for the context scene -> reopen and keep one scene
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    for s_ in list(bpy.data.scenes):
        if s_.name != name: bpy.data.scenes.remove(s_)
    sc = bpy.context.scene; sc.timeline_markers.clear(); return sc


def still(sc, fr, cam, fn):
    sc.frame_set(fr); sc.camera = bpy.data.objects[NAMES[cam]]
    sc.render.filepath = os.path.join(args.out, fn); bpy.ops.render.render(write_still=True)
    caption_png(sc.render.filepath, cap_at(sc, fr)); print('[render]', fn, flush=True)


hb_det = next(r['name'] for r in SEQ if r['k'] == 'hbm' and r['x'] < 0 and r['y'] == -25)
JOBS_A = [(A['W1'] + 42, 'w', '00a_wafer_W1_interposer.png'), (A['W3'] + 60, 'w', '00b_wafer_W3_molded.png'), (A['end'], 'w', '00c_wafer_W5_debond.png')]
JOBS_B = [(marks[SEQ[10]['name']] - 8, 'site', '01_place_HBM_descent.png'), (marks[hb_det] + 3, 'det', '02_HBM_contact_detail.png'),
          (F_PLACED, 'site', '03_all_placed.png'), (F_M0 + 189, 'site', '04_compression_mold.png'), (F_G0 + 100, 'site', '05_back_grind.png'),
          (F_S0 + 52 + 48 * 2 + 20, 'saw', '06_saw.png'), (fp + 80, 'sip', '07_SiP_pick_warp.png'), (fp + 230, 'sip', '08_SiP_reflow_warp.png'),
          (F_END, 'sip', '09_SiP_done.png')]
SCN = {'A': 'Wafer_process', 'B': 'Site_process'}
if args.stills:
    for tag, jobs in (('A', JOBS_A), ('B', JOBS_B)):
        if tag not in args.scenes: continue
        sc = open_only(SCN[tag])
        for fr, cam, fn in jobs: still(sc, fr, cam, fn)

if args.anim:
    fdir = os.path.join(args.out, 'frames'); os.makedirs(fdir, exist_ok=True)
    ci, cn = args.chunk
    for tag in args.scenes:
        sc = open_only(SCN[tag])
        sc.render.resolution_x, sc.render.resolution_y = args.anim_res; sc.cycles.samples = args.anim_samples
        frs = list(range(sc.frame_start, sc.frame_end + 1, args.anim_step))[ci::cn]
        for fr in frs:
            fn = os.path.join(fdir, f'{tag}_{fr:05d}.png')
            if os.path.exists(fn): continue
            sc.frame_set(fr)
            if tag == 'B':
                sc.camera = bpy.data.objects[[c for f_, c in MARKS_B if f_ <= fr][-1]]
            sc.render.filepath = fn; bpy.ops.render.render(write_still=True)
            caption_png(fn, cap_at(sc, fr))
        print('[anim] scene', tag, 'chunk', ci, 'done', flush=True)
