"""CoWoS-L MIP process in Blender: die placement (bond-head dynamics) -> compression mold ->
back-grind -> carrier debond / saw -> MIP attach on SiP substrate.

Run:  blender -b -P cowos_blender.py -- [--out DIR] [--anim] [--stills] [--samples N]
  or: python cowos_blender.py ...   (with the `bpy` wheel, Blender 5.x)
Units 1 BU = 1 mm.  Physics / clearance numbers come from cowos_core (SAT on OBBs);
Blender's BVHTree is used as an independent mesh-level interference check.
"""
import sys, os, math, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
from mathutils import Vector, Matrix, Euler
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
ap.add_argument('--anim_step', type=int, default=2)
args = ap.parse_args(argv)
os.makedirs(args.out, exist_ok=True)

P, D = C.P, C.derived()
RECTS = C.sip_rects()
SEQ = C.placement_sequence()
FPS = 24

# =========================================================================== analysis
print('[sim] placement dynamics (nominal)')
NOM, PLACED = C.placement_nominal()
resid = {}
for o in NOM:
    tr = o['traj']; ic = np.searchsorted(tr['t'], tr['t_contact'])
    r = next(r for r in SEQ if r['name'] == o['die'])
    resid[o['die']] = (tr['xy'][ic, 0] - r['x'], tr['xy'][ic, 1] - r['y'])
print('[sim] placement Monte-Carlo')
MC, ST = C.placement_mc(N=20000, resid=resid)
print('[sim] mold / grind / saw / SiP')
MG = C.mold_grind_mc(N=4000)
SAW = C.saw_mc()
SIP = C.sip_mc()
TIPS, TIPSW = C.sweep_tip_height()
GAPS, GAPSW = C.sweep_gap()


# ---- BVH (mesh) interference check, independent of SAT -------------------------------------
def box_bvh(c, h, R=np.eye(3)):
    v = [np.asarray(c) + R @ (np.array([sx, sy, sz]) * h) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return BVHTree.FromPolygons([Vector(x) for x in v], f, epsilon=0.0)


def bvh_contact_check(tip_h=None, order=None):
    q = dict(P); q.update({k: v for k, v in (('tip_h', tip_h), ('order', order)) if v is not None})
    dd = C.derived(q); seq = C.placement_sequence(q); hits = []
    for k, r in enumerate(seq):
        parts = C.tool_parts(r, q)
        for nb in seq[:k]:
            B = box_bvh([nb['x'], nb['y'], dd['zChip'] + nb['t'] / 2], np.array([nb['w'], nb['d'], nb['t']]) / 2)
            for nm, c0, h in parts:
                A = box_bvh(np.array([r['x'], r['y'], dd['zChip']]) + c0, h * (1 - 1e-9))
                if A.overlap(B):
                    hits.append((r['name'], nm, nb['name']))
                sat = C.obb_sep(np.array([r['x'], r['y'], dd['zChip']]) + c0, np.eye(3), h,
                                [nb['x'], nb['y'], dd['zChip'] + nb['t'] / 2], np.eye(3),
                                np.array([nb['w'], nb['d'], nb['t']]) / 2)
                if (sat < -1e-9) != bool(A.overlap(B)) and abs(sat) > 1e-6:
                    print('  !! SAT/BVH disagree', r['name'], nm, nb['name'], sat)
    return hits


BVH_NOM = bvh_contact_check()
BVH_NEG = bvh_contact_check(tip_h=0.010, order=('gpu', 'hbm'))        # negative control
BVH_NEG2 = bvh_contact_check(tip_h=0.010, order=('hbm', 'gpu'))
print(f'[bvh] nominal hits={len(BVH_NOM)}  neg-control(tip 10um, GPU->HBM) hits={len(BVH_NEG)}  (HBM->GPU) hits={len(BVH_NEG2)}')

# ---- summary --------------------------------------------------------------------------------
def q(a, p): return float(np.quantile(a, p))
summ = {'geometry': {'mip': P['mip'], 'sawn': SAW['sawn_size'], 'gpu': P['gpu'], 'hbm': P['hbm'], 'gpuT': P['gpuT'], 'hbmT': P['hbmT'],
                     'zIp': D['zIp'], 'zChip': D['zChip'], 'zMoldTop': D['zMoldTop'], 'zGrind': D['zTop'], 'sites_per_wafer': len(C.wafer_sites())},
        'placement_dynamic': [{k: (float(o[k]) if k != 'die' else o[k]) for k in ('die', 'resid_um', 'vib_peak_um', 'acc_peak_g', 't_contact')} |
                              {'min_clear_um': {f'{a}-{b}': float(v.min() * 1e3) for (a, b), v in o['hist'].items()}} for o in NOM]}
mcagg = {}
for (dname, part, nb), s in MC.items():
    kind = 'HBM' if dname.startswith('HBM') else 'GPU'
    key = f'{kind}:{part}-{nb[:3]}'
    mcagg.setdefault(key, []).append(s)
summ['placement_mc'] = {k: {'min_um': float(np.min(v) * 1e3), 'p1e-4_um': q(np.min(np.stack(v), 0), 1e-4) * 1e3,
                            'p_collision': float((np.min(np.stack(v), 0) < 0).mean())} for k, v in mcagg.items()}
for kind in ('hbm', 'gpu'):
    rr = [r for r in MG if r['kind'] == kind]
    summ[f'mold_grind_{kind}'] = {'film_clear_min_um': min(r['film_min'] for r in rr) * 1e3,
                                  'removed_mean_um': float(np.mean([r['rem_mean'] for r in rr]) * 1e3),
                                  'removed_min_um': min(r['rem_min'] for r in rr) * 1e3, 'removed_max_um': max(r['rem_max'] for r in rr) * 1e3,
                                  'p_unexposed': float(np.mean([r['p_unexposed'] for r in rr])), 'p_overground': float(np.mean([r['p_over'] for r in rr]))}
summ['saw'] = SAW; summ['sip'] = SIP
summ['bvh'] = {'nominal_hits': BVH_NOM, 'negative_control_tip10um_GPUfirst': BVH_NEG, 'negative_control_tip10um_HBMfirst': BVH_NEG2}
summ['sweep_tip_crit_mm'] = {f'{"->".join(o)} hbmT={h}': float(TIPS[np.argmax(v > 0)]) for (o, h), v in TIPSW.items()}
summ['sweep_gap_crit_mm'] = float(GAPS[np.argmax(GAPSW > 0)])
summ['assumed_params'] = {k: P[k] for k in ('collet_inset', 'tip_h', 'body_over', 'body_h', 'T_xy', 'zeta', 't_wait', 's_xy', 's_th', 's_tilt',
                                            's_hT_hbm', 's_hT_gpu', 'bow', 'overgrind', 's_grind', 'blade_w', 'blade_expo', 's_idx', 'cap_keep')}
summ['assumed_params'].update(wn_Hz=P['wn'] / 2 / math.pi, ws_Hz=P['ws'] / 2 / math.pi, zs=P['zs'])


def _js(o):
    if isinstance(o, dict): return {str(k): _js(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [_js(v) for v in o]
    if isinstance(o, (np.floating, np.integer)): o = o.item()
    if isinstance(o, float) and math.isnan(o): return None
    return o


with open(os.path.join(args.out, 'results.json'), 'w') as f:
    json.dump(_js(summ), f, indent=1, ensure_ascii=False)
print('[sim] results.json written')

# =========================================================================== plots
try:
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    C1, C2, C3, CRIT, INK, SUB = '#257de0', '#f47230', '#00b894', '#d03b3b', '#191919', '#666666'
    plt.rcParams.update({'font.size': 10, 'axes.edgecolor': '#bbbbbb', 'axes.labelcolor': INK, 'xtick.color': SUB, 'ytick.color': SUB,
                         'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'grid.color': '#eeeeee', 'grid.linewidth': 0.8})
    fig, ax = plt.subplots(2, 2, figsize=(13, 8.6), dpi=130)
    # (a) HBM placement time history
    o = next(o for o in NOM if o['kind'] == 'hbm' and o['die'] == 'HBM3')
    tr = o['traj']; t = tr['t'] * 1e3
    a = ax[0, 0]
    a.plot(t, (tr['z'] - D['zChip']) * 1e3, color=C1, lw=2, label='die bottom height above bump top [um]')
    a.plot(t, tr['vib'][:, 0] * 1e3, color=C2, lw=1.5, label='tool-tip vibration X [um]')
    for (pn, nb), v in o['hist'].items():
        if pn == 'body' and nb == 'GPU0':
            a.plot(o['t'] * 1e3, v * 1e3, color=C3, lw=2, label=f'clearance head-body vs {nb} [um]')
    a.axvline(o['t_xy_end'] * 1e3, color=SUB, lw=1, ls='--'); a.text(o['t_xy_end'] * 1e3 - 4, 1700, 'XY move end', color=SUB, fontsize=8, ha='right')
    a.axvline(o['t_contact'] * 1e3, color=SUB, lw=1, ls='--'); a.text(o['t_contact'] * 1e3 + 4, 1700, 'contact', color=SUB, fontsize=8)
    a.set_xlabel('time [ms]'); a.set_ylabel('[um]'); a.set_title('(a) HBM3 placement: servo + tool-mode dynamics', loc='left', fontsize=11)
    a.legend(frameon=False, fontsize=8, loc='center left'); a.set_ylim(-200, 2100)
    # (b) MC min clearance distributions
    a = ax[0, 1]
    for key, col in (('HBM:body-GPU', C1), ('HBM:die-GPU', C2), ('GPU:body-GPU', C3)):
        if key in mcagg:
            v = np.min(np.stack(mcagg[key]), 0) * 1e3
            a.hist(v, bins=80, color=col, alpha=0.85, label=f'{key}  min {v.min():.0f} um')
    a.set_xlabel('worst clearance per sequence (SAT) [um]'); a.set_ylabel('count (N=20000)')
    a.set_title('(b) Monte-Carlo clearance at bonding contact', loc='left', fontsize=11); a.legend(frameon=False, fontsize=8)
    # (c) tip-height sweep
    a = ax[1, 0]
    cols = [C1, C2, C3, '#6a4ce2']; ls = ['-', '--', '-', '--']
    for i, ((o_, h), v) in enumerate(TIPSW.items()):
        a.plot(TIPS * 1e3, v * 1e3, color=cols[i], lw=2, ls=ls[i], label=f'{"->".join(x.upper() for x in o_)}, HBM {h * 1e3:.0f} um')
    a.axhline(0, color=CRIT, lw=1.2); a.text(2, 8, 'collision', color=CRIT, fontsize=8)
    a.axvline(P['tip_h'] * 1e3, color=SUB, lw=1, ls=':')
    a.set_xlim(0, 300); a.set_xlabel('collet height (tool face -> head body) [um]'); a.set_ylabel('worst body-neighbour clearance, 3-sigma [um]')
    a.set_title(f'(c) Collet height window (design value {P["tip_h"]*1e3:.0f} um)', loc='left', fontsize=11); a.legend(frameon=False, fontsize=8)
    # (d) grind removal
    a = ax[1, 1]
    rng = np.random.default_rng(9)
    for kind, col, s in (('hbm', C1, P['s_hT_hbm']), ('gpu', C2, P['s_hT_gpu'])):
        rr = [r for r in MG if r['kind'] == kind]
        v = np.concatenate([r['rem_mean'] + rng.normal(0, math.hypot(s, P['s_bump'], P['s_grind']), 300) for r in rr]) * 1e3
        a.hist(v, bins=70, color=col, alpha=0.85, label=f'{kind.upper()}  P(unexposed)={np.mean([r["p_unexposed"] for r in rr]) * 100:.1f}%')
    a.axvline(0, color=CRIT, lw=1.2); a.text(-1, 0.93, 'EMC left on die <- ', color=CRIT, fontsize=8, ha='right', transform=a.get_xaxis_transform())
    a.set_xlabel('Si removed by back-grind [um]  (<0 : EMC residue)'); a.set_ylabel('count')
    a.set_title(f'(d) Back-grind: flush at min(HBM,GPU) - {P["overgrind"] * 1e3:.0f} um', loc='left', fontsize=11); a.legend(frameon=False, fontsize=8)
    fig.text(0.01, 0.005, 'Simulated: geometry = HBMSimulator v1.2.56 b300 preset; equipment / scatter values ASSUMED (see results.json).', color=SUB, fontsize=8)
    fig.tight_layout(rect=(0, 0.02, 1, 1)); fig.savefig(os.path.join(args.out, 'cowos_clearance_plots.png')); plt.close(fig)
    print('[plot] written')
except Exception as e:
    print('[plot] skipped:', e)

# =========================================================================== Blender scene
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = 0.001; sc.unit_settings.length_unit = 'MILLIMETERS'
sc.render.fps = FPS


def mat(name, col, metal=0.0, rough=0.4, alpha=1.0, trans=0.0, ior=1.45, emis=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Metallic'].default_value = metal; b.inputs['Roughness'].default_value = rough
    b.inputs['Alpha'].default_value = alpha
    if trans: b.inputs['Transmission Weight'].default_value = trans; b.inputs['IOR'].default_value = ior
    if emis: b.inputs['Emission Color'].default_value = (*emis, 1); b.inputs['Emission Strength'].default_value = 1.0
    return m


M = dict(si=mat('Si_backside', (0.22, 0.24, 0.30), 0.7, 0.18), hbm=mat('HBM_KGSD', (0.06, 0.065, 0.075), 0.3, 0.30),
         hbmtop=mat('HBM_topSi', (0.16, 0.17, 0.20), 0.8, 0.2),
         bump=mat('uBump_Cu', (0.85, 0.50, 0.30), 1.0, 0.30), ip=mat('Interposer_RDL', (0.36, 0.20, 0.08), 0.5, 0.32),
         glass=mat('Glass_carrier', (0.55, 0.70, 0.78), 0.0, 0.05, trans=0.85, ior=1.5), emc=mat('EMC', (0.02, 0.02, 0.025), 0.0, 0.5, alpha=0.42),
         emcg=mat('EMC_ground', (0.05, 0.05, 0.055), 0.0, 0.35), al=mat('Al_head', (0.80, 0.81, 0.83), 1.0, 0.28),
         collet=mat('Collet', (0.08, 0.08, 0.08), 0.0, 0.7), steel=mat('Steel', (0.6, 0.6, 0.62), 1.0, 0.35),
         dia=mat('Diamond_seg', (0.25, 0.25, 0.27), 0.2, 0.8), blade=mat('Ni_blade', (0.75, 0.74, 0.70), 1.0, 0.22),
         tape=mat('Dicing_tape', (0.55, 0.75, 0.95), 0.0, 0.3, alpha=0.6), pcb=mat('Substrate_SR', (0.02, 0.12, 0.05), 0.0, 0.3),
         cap=mat('MLCC', (0.75, 0.65, 0.45), 0.0, 0.5), tin=mat('Sn_term', (0.82, 0.82, 0.84), 1.0, 0.25),
         c4=mat('C4_SnAg', (0.78, 0.78, 0.80), 1.0, 0.3), wafer=mat('Wafer_frame', (0.55, 0.57, 0.6), 1.0, 0.3),
         film=mat('Release_film', (0.9, 0.9, 0.95), 0.0, 0.2, alpha=0.35))
COL = {}


def coll(name):
    if name not in COL:
        c = bpy.data.collections.new(name); sc.collection.children.link(c); COL[name] = c
    return COL[name]


def box(name, w, d, h, loc=(0, 0, 0), m=None, parent=None, col='MIP', origin='bottom'):
    """Box with origin at bottom centre (scale.z = thickness ratio)."""
    z0 = 0.0 if origin == 'bottom' else -h / 2
    v = [(sx * w / 2, sy * d / 2, z0 + sz * h) for sx in (-1, 1) for sy in (-1, 1) for sz in (0, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update()
    if m: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); coll(col).objects.link(ob)
    ob.location = loc
    if parent: ob.parent = parent
    return ob


def ring(name, r_in, r_out, h, n=192, m=None, col='Tools', seg=None):
    v, f = [], []
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    for a in ang:
        for r in (r_in, r_out):
            v += [(r * math.cos(a), r * math.sin(a), 0), (r * math.cos(a), r * math.sin(a), h)]
    for i in range(n):
        j = (i + 1) % n
        if seg and i % seg[0] >= seg[1]:
            continue
        a0, a1 = 4 * i, 4 * j   # (in0, in1, out0, out1)
        f += [(a0, a1, a1 + 2, a0 + 2)[::-1], (a0 + 1, a0 + 3, a1 + 3, a1 + 1)[::-1], (a0 + 2, a1 + 2, a1 + 3, a0 + 3), (a0, a0 + 1, a1 + 1, a1)]
        if seg:
            f += [(a0, a0 + 2, a0 + 3, a0 + 1), (a1, a1 + 1, a1 + 3, a1 + 2)]
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], f); me.update(); me.validate()
    if m: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); coll(col).objects.link(ob)
    return ob


def disk(name, r, h, n=128, m=None, col='Tools'):
    ob = ring(name, 0.001, r, h, n, m, col)
    return ob


def empty(name, loc=(0, 0, 0), col='MIP'):
    e = bpy.data.objects.new(name, None); e.empty_display_size = 2; coll(col).objects.link(e); e.location = loc
    return e


def kf(ob, frame, loc=None, rot=None, scale=None, hide=None):
    if loc is not None: ob.location = loc; ob.keyframe_insert('location', frame=frame)
    if rot is not None: ob.rotation_euler = rot; ob.keyframe_insert('rotation_euler', frame=frame)
    if scale is not None: ob.scale = scale; ob.keyframe_insert('scale', frame=frame)
    if hide is not None:
        ob.hide_render = hide; ob.hide_viewport = hide
        ob.keyframe_insert('hide_render', frame=frame); ob.keyframe_insert('hide_viewport', frame=frame)


def hide_between(ob, f_show, f_hide=None):
    kf(ob, 0, hide=True); kf(ob, f_show, hide=False)
    if f_hide is not None: kf(ob, f_hide, hide=True)


def hide_tree(ob, f_show, f_hide=None):
    for o in [ob] + list(ob.children_recursive):
        hide_between(o, f_show, f_hide)


# ---------------------------------------------------------------- MIP site (wafer level)
mw, md = P['mip']; pw, pd = mw + P['scribe'], md + P['scribe']
sawn_w, sawn_d = SAW['sawn_size']
ROOT = empty('MIP_root')
carrier = box('Glass_carrier', pw + 8, pd + 8, P['carrier_t'], (0, 0, -P['carrier_t']), M['glass'], col='Wafer')
ip = box('Interposer_CoWoS-L', sawn_w, sawn_d, P['ip_t'], (0, 0, 0), M['ip'], ROOT)
c4 = box('C4_layer', sawn_w - 1, sawn_d - 1, P['c4'], (0, 0, -P['c4']), M['c4'], ROOT)
# neighbour wafer material around the site (outside kerf) - visual context, removed at saw
kerf_in = SAW['sawn_size']
frame_parts = []
for nm_, w_, d_, x_, y_ in (('IP_street_N', pw + 8, 4 + P['scribe'] / 2 - P['blade_w'] / 2, 0, sawn_d / 2 + P['blade_w'] + (4 + P['scribe'] / 2 - P['blade_w'] / 2) / 2),
                            ('IP_street_S', pw + 8, 4 + P['scribe'] / 2 - P['blade_w'] / 2, 0, -(sawn_d / 2 + P['blade_w'] + (4 + P['scribe'] / 2 - P['blade_w'] / 2) / 2)),
                            ('IP_street_E', 4 + P['scribe'] / 2 - P['blade_w'] / 2, sawn_d + 2 * P['blade_w'], sawn_w / 2 + P['blade_w'] + (4 + P['scribe'] / 2 - P['blade_w'] / 2) / 2, 0),
                            ('IP_street_W', 4 + P['scribe'] / 2 - P['blade_w'] / 2, sawn_d + 2 * P['blade_w'], -(sawn_w / 2 + P['blade_w'] + (4 + P['scribe'] / 2 - P['blade_w'] / 2) / 2), 0)):
    frame_parts.append(box(nm_, w_, d_, P['ip_t'], (x_, y_, 0), M['ip'], col='Wafer'))
kerf_strips = []   # material removed by the blade (blade width)
for nm_, w_, d_, x_, y_ in (('Kerf_N', pw + 8, P['blade_w'], 0, sawn_d / 2 + P['blade_w'] / 2), ('Kerf_S', pw + 8, P['blade_w'], 0, -sawn_d / 2 - P['blade_w'] / 2),
                            ('Kerf_E', P['blade_w'], sawn_d, sawn_w / 2 + P['blade_w'] / 2, 0), ('Kerf_W', P['blade_w'], sawn_d, -sawn_w / 2 - P['blade_w'] / 2, 0)):
    kerf_strips.append(box(nm_, w_, d_, P['ip_t'], (x_, y_, 0), M['ip'], col='Wafer'))

DIES, BUMPS = {}, {}
for r in RECTS:
    m_ = M['si'] if r['k'] == 'gpu' else M['hbm']
    ob = box(r['name'], r['w'], r['d'], r['t'], (0, 0, 0), m_, ROOT)
    bm = box(r['name'] + '_ubump', r['w'] - 0.4, r['d'] - 0.4, P['bump'], (0, 0, -P['bump']), M['bump'], ob)
    if r['k'] == 'hbm':   # exposed top-die Si (visual, 2 um thin, on top)
        box(r['name'] + '_topSi', r['w'] - 1.6, r['d'] - 1.6, 0.002, (0, 0, r['t']), M['hbmtop'], ob)
    DIES[r['name']] = ob; BUMPS[r['name']] = bm

# ---------------------------------------------------------------- bond heads
HEADS = {}
for k, (w, d) in (('gpu', P['gpu']), ('hbm', P['hbm'])):
    e = empty(f'BondHead_{k.upper()}', col='Tools')
    r0 = next(r for r in RECTS if r['k'] == k)
    t0 = r0['t']
    box(f'Collet_{k}', w - 2 * P['collet_inset'], d - 2 * P['collet_inset'], P['tip_h'], (0, 0, t0), M['collet'], e, col='Tools')
    box(f'HeadBody_{k}', w + 2 * P['body_over'], d + 2 * P['body_over'], P['body_h'], (0, 0, t0 + P['tip_h']), M['al'], e, col='Tools')
    box(f'HeadShaft_{k}', 12, 12, 40, (0, 0, t0 + P['tip_h'] + P['body_h']), M['steel'], e, col='Tools')
    HEADS[k] = e

# ---------------------------------------------------------------- timeline: placement (from dynamic sim)
f = 1
PICK = (-110.0, 0.0)
SEG_IN, SEG_OUT = 30, 8
marks = {}
for r in RECTS:
    kf(DIES[r['name']], 0, loc=(PICK[0], PICK[1], D['zChip'] + 80))   # parked off-site
for o in NOM:
    r = next(r for r in SEQ if r['name'] == o['die'])
    ob, hd = DIES[r['name']], HEADS[r['k']]
    tr = o['traj']
    # sim was run from x-120 relative; re-base to the animation pick point
    ts = np.linspace(0, tr['t'][-1], SEG_IN)
    xi = np.interp(ts, tr['t'], tr['xy'][:, 0]); yi = np.interp(ts, tr['t'], tr['xy'][:, 1]); zi = np.interp(ts, tr['t'], tr['z'])
    if f > 2: kf(ob, f - 2, loc=(PICK[0], PICK[1], D['zChip'] + 80))
    kf(hd, f - 1, loc=(xi[0], yi[0], zi[0] + 8)); kf(ob, f - 1, loc=(xi[0], yi[0], zi[0] + 8))
    for i in range(SEG_IN):
        kf(hd, f + i, loc=(xi[i], yi[i], zi[i])); kf(ob, f + i, loc=(xi[i], yi[i], zi[i]))
    fc = f + SEG_IN - 1
    marks[r['name']] = fc
    kf(hd, fc + SEG_OUT // 2, loc=(xi[-1], yi[-1], zi[-1] + 3)); kf(hd, fc + SEG_OUT, loc=(xi[-1] - 60, yi[-1], zi[-1] + 8))
    kf(hd, fc + SEG_OUT + 1, loc=(PICK[0], 0, 40))
    f = fc + SEG_OUT + 2
for k, hd in HEADS.items():
    kf(hd, 0, loc=(PICK[0], 0, 40))
F_PLACED = f
# ---------------------------------------------------------------- compression mold
emc = box('EMC_mold', sawn_w + 2 * P['blade_w'] + 8, sawn_d + 2 * P['blade_w'] + 8, D['zMoldTop'] - D['zIp'], (0, 0, D['zIp']), M['emc'], col='Wafer')
emc_mip = box('EMC_MIP', sawn_w, sawn_d, D['zMoldTop'] - D['zIp'], (0, 0, D['zIp']), M['emc'], ROOT)
chase = empty('MoldChase', col='Tools')
box('Chase_top', pw + 30, pd + 30, 12, (0, 0, 0.05), M['steel'], chase, col='Tools')
box('Release_film', pw + 30, pd + 30, 0.05, (0, 0, 0), M['film'], chase, col='Tools')
F_M0 = F_PLACED + 2
kf(chase, 0, loc=(0, 0, 60)); kf(chase, F_M0, loc=(0, 0, 60)); kf(chase, F_M0 + 16, loc=(0, 0, D['zMoldTop']))
kf(chase, F_M0 + 34, loc=(0, 0, D['zMoldTop'])); kf(chase, F_M0 + 48, loc=(0, 0, 60))
for e_ in (emc, emc_mip):
    kf(e_, 0, scale=(1, 1, 0.001), hide=True); kf(e_, F_M0 + 16, scale=(1, 1, 0.001), hide=False); kf(e_, F_M0 + 30, scale=(1, 1, 1))
emc_mip.hide_render = True; emc_mip.keyframe_insert('hide_render', frame=F_M0 + 16)   # frame part shows wafer-level mold
F_G0 = F_M0 + 50
# ---------------------------------------------------------------- back-grind (cup wheel)
wheel = empty('GrindWheel', col='Tools')
WR = 100.0
seg = ring('Wheel_segments', WR - 3, WR, 5, n=240, m=M['dia'], seg=(4, 3)); seg.parent = wheel
hub = ring('Wheel_hub', WR - 9, WR - 1, 8, n=180, m=M['steel']); hub.parent = wheel; hub.location.z = 5
gz0 = D['zTop']
kf(wheel, 0, loc=(-WR + 10, 0, 40)); kf(wheel, F_G0, loc=(-WR + 10, 0, 40)); kf(wheel, F_G0 + 10, loc=(-WR + 10, 0, D['zMoldTop'] + 0.02))
kf(wheel, F_G0 + 40, loc=(-WR + 10, 0, gz0)); kf(wheel, F_G0 + 50, loc=(-WR + 10, 0, 40))
kf(wheel, F_G0, rot=(0, 0, 0)); kf(wheel, F_G0 + 50, rot=(0, 0, 6 * math.pi))
s_emc = (gz0 - D['zIp']) / (D['zMoldTop'] - D['zIp'])
for e_ in (emc, emc_mip):
    kf(e_, F_G0 + 10, scale=(1, 1, 1)); kf(e_, F_G0 + 40, scale=(1, 1, s_emc))
for r in RECTS:
    ob = DIES[r['name']]
    s_d = min(1.0, (gz0 - D['zChip']) / r['t'])
    kf(ob, F_G0 + 25, scale=(1, 1, 1)); kf(ob, F_G0 + 40, scale=(1, 1, s_d))
    BUMPS[r['name']].scale = (1, 1, 1)
# mold becomes "ground" material after grind (opaque so tops read flush)
F_S0 = F_G0 + 54
hide_tree(chase, F_M0, F_M0 + 49); hide_tree(wheel, F_G0, F_G0 + 51)
# ---------------------------------------------------------------- carrier debond + tape + saw
tape = box('Dicing_tape', pw + 30, pd + 30, 0.08, (0, 0, -P['c4'] - 0.08), M['tape'], col='Wafer')
hide_between(tape, F_S0)
kf(carrier, 0, loc=(0, 0, -P['carrier_t'])); kf(carrier, F_S0, loc=(0, 0, -P['carrier_t'])); kf(carrier, F_S0 + 8, loc=(0, 0, -40))
kf(carrier, 0, hide=False); kf(carrier, F_S0 + 9, hide=True)
blade = empty('SawBlade', col='Tools')
BR = 28.0
bd_ = disk('Blade_disk', BR, P['blade_w'], m=M['blade']); bd_.parent = blade; bd_.rotation_euler = (math.pi / 2, 0, 0); bd_.location.y = P['blade_w'] / 2
fl = disk('Blade_flange', BR - P['blade_expo'] - 0.0, 3.0, m=M['steel']); fl.parent = blade; fl.rotation_euler = (math.pi / 2, 0, 0); fl.location.y = 3.0 + P['blade_w'] / 2
fl2 = disk('Blade_flange2', BR - P['blade_expo'], 3.0, m=M['steel']); fl2.parent = blade; fl2.rotation_euler = (math.pi / 2, 0, 0); fl2.location.y = -P['blade_w'] / 2
zc = -P['c4'] - P['tape_cut'] + BR      # blade centre height for cut depth into tape
fs = F_S0 + 10
cuts = [('Kerf_N', 'y', sawn_d / 2 + P['blade_w'] / 2), ('Kerf_S', 'y', -sawn_d / 2 - P['blade_w'] / 2),
        ('Kerf_E', 'x', sawn_w / 2 + P['blade_w'] / 2), ('Kerf_W', 'x', -sawn_w / 2 - P['blade_w'] / 2)]
kf(blade, 0, loc=(-120, sawn_d / 2, zc + 30), rot=(0, 0, 0)); kf(blade, fs - 1, loc=(-120, sawn_d / 2, zc + 30), rot=(0, 0, 0))
for nm_, ax_, pos in cuts:
    ks = next(k for k in kerf_strips if k.name == nm_)
    if ax_ == 'y':
        kf(blade, fs, loc=(-70, pos, zc), rot=(0, 0, 0)); kf(blade, fs + 12, loc=(70, pos, zc), rot=(0, 0, 0))
    else:
        kf(blade, fs, loc=(pos, -75, zc), rot=(0, 0, math.pi / 2)); kf(blade, fs + 12, loc=(pos, 75, zc), rot=(0, 0, math.pi / 2))
    kf(ks, fs + 6, hide=False); kf(ks, fs + 7, hide=True)
    kf(blade, fs + 13, loc=tuple(blade.location[:2]) + (zc + 30,), rot=tuple(blade.rotation_euler))
    fs += 15
for ks in kerf_strips: kf(ks, 0, hide=False)
kf(blade, fs + 1, loc=(150, 0, zc + 60))
F_S1 = fs + 2
hide_tree(blade, F_S0 + 9, F_S1)
# street EMC (outside the MIP) disappears with the neighbour sites / frame ring after saw
for ob in frame_parts + [emc]:
    kf(ob, F_S1, hide=False); kf(ob, F_S1 + 1, hide=True)
emc_mip.hide_render = False; emc_mip.keyframe_insert('hide_render', frame=F_S1); emc_mip.hide_viewport = False
kf(tape, F_S1 + 10, hide=True)
# ---------------------------------------------------------------- SiP: MIP pick & place on substrate
SUBX = 0.0
sub_root = empty('SiP_root', (0, 0, 0), col='SiP')
SUB_Z = -P['c4'] - P['pcbT'] - 30       # substrate lies under the MIP site, lowered by 30 mm out of the wafer flow
sub = box('Substrate', P['sub'][0], P['sub'][1], P['pcbT'], (0, 0, 0), M['pcb'], sub_root, col='SiP')
caps = []
cw, cd, ch = P['cap']
for sx in (-1, 1):
    x0 = sx * (mw / 2 + P['cap_keep'] + cd / 2)
    for y in np.arange(-md / 2 + 2, md / 2 - 1.9, P['cap_pitch']):
        caps.append((x0, y, 90))
for sy in (-1, 1):
    y0 = sy * (md / 2 + P['cap_keep'] + cd / 2)
    for x in np.arange(-mw / 2 + 2, mw / 2 - 1.9, P['cap_pitch']):
        caps.append((x, y0, 0))
for i, (x, y, a) in enumerate(caps):
    cb = box(f'Cap{i}', cw - 0.3, cd, ch, (x, y, P['pcbT']), M['cap'], sub_root, col='SiP'); cb.rotation_euler.z = math.radians(a)
    for s in (-1, 1):
        tb = box(f'Cap{i}_t{s}', 0.15, cd * 1.02, ch * 1.02, (s * (cw / 2 - 0.075), 0, 0), M['tin'], cb, col='SiP')
F_P0 = F_S1 + 12
hide_between(sub_root, F_P0)
for ob in sub_root.children_recursive:
    hide_between(ob, F_P0)
kf(sub_root, 0, loc=(0, 0, SUB_Z)); kf(sub_root, F_P0, loc=(0, 0, SUB_Z - 20)); kf(sub_root, F_P0 + 14, loc=(0, 0, SUB_Z))
mhead = empty('MIP_BondHead', col='Tools')
box('MIP_collet', sawn_w - 2 * P['mip_collet_inset'], sawn_d - 2 * P['mip_collet_inset'], P['mip_tip_h'], (0, 0, 0), M['collet'], mhead, col='Tools')
box('MIP_headbody', sawn_w + 2 * P['mip_body_over'], sawn_d + 2 * P['mip_body_over'], 8, (0, 0, P['mip_tip_h']), M['al'], mhead, col='Tools')
box('MIP_shaft', 20, 20, 40, (0, 0, P['mip_tip_h'] + 8), M['steel'], mhead, col='Tools')
z_mip_top = D['zTop']
kf(mhead, 0, loc=(0, 0, 80)); kf(mhead, F_P0 + 14, loc=(0, 0, 80)); kf(mhead, F_P0 + 26, loc=(0, 0, z_mip_top))
kf(ROOT, 0, loc=(0, 0, 0)); kf(ROOT, F_P0 + 28, loc=(0, 0, 0))
z_on_sub = SUB_Z + P['pcbT'] + P['c4']
kf(ROOT, F_P0 + 52, loc=(0, 0, z_on_sub)); kf(mhead, F_P0 + 28, loc=(0, 0, z_mip_top)); kf(mhead, F_P0 + 52, loc=(0, 0, z_on_sub + z_mip_top))
kf(mhead, F_P0 + 60, loc=(0, 0, z_on_sub + z_mip_top + 25))
F_END = F_P0 + 66
hide_tree(mhead, F_P0 + 10)
for k_, hd_ in HEADS.items():
    hide_tree(hd_, 0, F_PLACED)
sc.frame_start, sc.frame_end = 1, F_END
for ob in bpy.data.objects:
    if ob.animation_data and ob.animation_data.action:
        for fc in getattr(ob.animation_data.action, 'fcurves', []):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT' if fc.data_path.startswith('hide') else 'BEZIER'

# ---------------------------------------------------------------- wafer overview scene (12 sites)
wsc = bpy.data.scenes.new('Wafer_overview'); wsc.unit_settings.scale_length = 0.001
wcol = bpy.data.collections.new('WaferSites'); wsc.collection.children.link(wcol)


def wbox(name, w, d, h, loc, m):
    ob = box(name, w, d, h, loc, m, col='MIP'); coll('MIP').objects.unlink(ob); wcol.objects.link(ob); return ob


g = ring('Glass_carrier_300', 0.001, 151.0, P['carrier_t'], n=256, m=M['glass']); coll('Tools').objects.unlink(g); wcol.objects.link(g); g.location.z = -P['carrier_t']
for (sx, sy) in C.wafer_sites():
    wbox('ip', pw - 0.05, pd - 0.05, P['ip_t'], (sx, sy, 0), M['ip'])
    for r in RECTS:
        wbox(r['name'], r['w'], r['d'], r['t'], (sx + r['x'], sy + r['y'], D['zChip']), M['si'] if r['k'] == 'gpu' else M['hbm'])

# ---------------------------------------------------------------- world, lights, cameras
def setup_render(s, res):
    s.render.engine = 'CYCLES'; s.cycles.device = 'CPU'; s.cycles.samples = args.samples
    s.cycles.use_denoising = True
    try: s.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    s.render.resolution_x, s.render.resolution_y = res; s.render.film_transparent = False
    s.view_settings.view_transform = 'AgX'
    w = bpy.data.worlds.new('W_' + s.name); w.use_nodes = True
    bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.16, 0.18, 0.21, 1); bg.inputs['Strength'].default_value = 0.6
    s.world = w


def light(s, name, typ, loc, rot, energy, size=None):
    L = bpy.data.lights.new(name, typ); L.energy = energy
    if size: L.size = size
    if typ == 'SUN': L.angle = math.radians(3)
    o = bpy.data.objects.new(name, L); s.collection.objects.link(o); o.location = loc; o.rotation_euler = rot
    return o


def camera(s, name, loc, target, lens=50):
    cd_ = bpy.data.cameras.new(name); cd_.lens = lens; cd_.clip_start = 0.5; cd_.clip_end = 5000
    o = bpy.data.objects.new(name, cd_); s.collection.objects.link(o); o.location = loc
    d = Vector(target) - Vector(loc); o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return o


setup_render(sc, args.res); setup_render(wsc, args.res)
for s in (sc, wsc):
    light(s, 'Sun', 'SUN', (0, 0, 100), (math.radians(38), math.radians(12), math.radians(-30)), 4.5)
    light(s, 'Key', 'AREA', (-120, -160, 160), (math.radians(50), 0, math.radians(-35)), 2.5e6, 120)
    light(s, 'Rim', 'AREA', (150, 140, 90), (math.radians(-60), math.radians(30), math.radians(140)), 8e5, 100)
CAM_SITE = camera(sc, 'Cam_site', (-62, -95, 62), (-2, 2, -2), 50)
CAM_DET = camera(sc, 'Cam_HBMdetail', (-17.5, -52, 2.2), (-13.5, -8, 0.7), 85)
CAM_SIP = camera(sc, 'Cam_SiP', (-88, -118, 30 + SUB_Z), (0, 0, SUB_Z + 2), 50)
CAM_W = camera(wsc, 'Cam_wafer', (-210, -300, 260), (0, 0, -10), 50)
wsc.camera = CAM_W
sc.camera = CAM_SITE
def bind_cameras():   # camera switch for the animation / viewport playback
    for fr, cam in ((1, CAM_SITE), (F_P0 + 2, CAM_SIP)):
        m_ = sc.timeline_markers.new(f'cam{fr}', frame=fr); m_.camera = cam

bind_cameras()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.out, 'cowos_mip_process.blend'))
print(f'[blend] saved; frames 1..{F_END}; placed@{F_PLACED} mold@{F_M0} grind@{F_G0} saw@{F_S0} sip@{F_P0}')
TL = dict(placed=F_PLACED, mold=F_M0, grind=F_G0, saw=F_S0, saw_end=F_S1, sip=F_P0, end=F_END, marks=marks)
with open(os.path.join(args.out, 'timeline.json'), 'w') as f_:
    json.dump(TL, f_)

# =========================================================================== renders
def still(scene, frame, cam, fn):
    bpy.context.window_manager  # noqa
    scene.frame_set(frame); scene.camera = cam
    scene.render.filepath = os.path.join(args.out, fn)
    bpy.ops.render.render(write_still=True, scene=scene.name)
    print('[render]', fn)


if args.stills:
    sc.timeline_markers.clear()
    m3 = marks['HBM3']
    still(sc, m3 - 6, CAM_SITE, '01_place_HBM_descent.png')
    still(sc, m3 - 1, CAM_DET, '02_HBM_contact_detail.png')
    still(sc, F_PLACED, CAM_SITE, '03_all_placed.png')
    still(sc, F_M0 + 49, CAM_SITE, '04_compression_mold.png')
    still(sc, F_G0 + 32, CAM_SITE, '05_back_grind.png')
    still(sc, F_S0 + 10 + 15 * 2 + 6, CAM_SITE, '06_saw.png')
    still(sc, F_P0 + 40, CAM_SIP, '07_SiP_attach.png')
    still(sc, F_END, CAM_SIP, '08_SiP_done.png')
    still(wsc, 1, CAM_W, '00_wafer_overview.png')

if args.anim:
    bind_cameras()
    sc.render.resolution_x, sc.render.resolution_y = args.anim_res
    sc.cycles.samples = max(8, args.samples // 3)
    fdir = os.path.join(args.out, 'frames'); os.makedirs(fdir, exist_ok=True)
    sc.frame_step = args.anim_step
    sc.render.filepath = os.path.join(fdir, 'f_')
    sc.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(animation=True, scene=sc.name)
    print('[anim] frames done')
