"""CoWoS-L MIP process - mechanics core (numpy only, no bpy).

Units: mm, s.  z = 0 at carrier top (wafer level).
Geometry = HBMSimulator v1.2.56 SIP_PRESETS (default 'mi455x') + SIP_STACK_DEF + WAFER_DEF
(scr 0.8, edge 3, overmold 130 um) + its default HBM3E-12H stack (770 um, ground 20 um to the 750 um GPU).
Warpage = HBMSimulator FEM (femRun + wafer von-Karman NL post), extracted by fem/fem_run.js.
Equipment / scatter values are marked ASSUMED.
"""
import math, json, os
import numpy as np

# --------------------------------------------------------------------------- presets (HBMSimulator SIP_PRESETS)
PRESETS = {
    'mi455x': dict(nm='AMD MI455X', mip=(54.0, 88.0), sub=(105.0, 105.0), gpu=(21.0, 33.0), hbm=(11.0, 9.0), iod=(20.0, 5.0),
                   dum=(11.0, 9.0), gpuGap=1.6, hbmX=17.0, hbmP=10.0, iodZ=37.0, dumZ=35.0, nDUM=4, nGPU=2, nHBM=12, nIOD=2,
                   hbmRule='even', dumAuto=True, hbmT=0.770, meas=dict(T=(25, 250), center=(146.0, -56.3), corner=(-204.6, 63.7))),
    'b300': dict(nm='NVIDIA B300', mip=(50.0, 58.0), sub=(77.5, 77.5), gpu=(26.0, 28.0), hbm=(11.0, 11.0), iod=(16.0, 4.0),
                 dum=(11.0, 11.0), gpuGap=1.0, hbmX=19.5, hbmP=12.5, iodZ=26.0, dumZ=30.0, nDUM=0, nGPU=2, nHBM=8, nIOD=0,
                 hbmRule='gpu', dumAuto=True, hbmT=0.720, meas=None),
}

P = dict(
    preset='mi455x',
    pcbT=2.5, c4=0.080,
    ip_t=0.010 + 0.060 + 0.020,            # CoWoS-L: RDL_BK + EMC_LSI + RDL_FR
    carrier_t=0.775,                        # glass carrier (WAFER_DEF.tc)
    gpuT=0.750, bump=0.040,
    wafer_R=150.0, wafer_edge=3.0, scribe=0.8,
    overmold=0.130,                         # WAFER_DEF.overT
    # --- bond head (ASSUMED, generic flip-chip / TCB bonder) ---
    collet_inset=0.10, tip_h=0.50, body_over=2.0, body_h=6.0, z_travel=2.0,
    order=('gpu', 'iod', 'dum', 'hbm'),     # thinnest first (750 um parts, then 770 um HBM)
    # servo / structure (ASSUMED)
    T_xy=0.20, wn=2 * math.pi * 25, zeta=0.7, ws=2 * math.pi * 60, zs=0.02,
    t_wait=0.020, T_z=0.060, z_search=0.10, v_search=2.0,
    # placement scatter (ASSUMED, 1 sigma)
    s_xy=0.002, s_th=math.radians(0.005), s_tilt=math.radians(0.01),
    s_hT_hbm=0.0033, s_hT_si=0.0017, s_bump=0.001,
    # mold / grind (ASSUMED)
    overgrind=0.005, s_grind=0.0015, top_si_allow=0.040,
    # saw (ASSUMED)
    blade_w=0.30, blade_expo=1.20, tape_cut=0.030, s_idx=0.003, s_wander=0.002, chip=0.020,
    # SiP attach (ASSUMED)
    cap=(1.0, 0.5, 0.55), cap_keep=1.5, cap_pitch=2.0,
    mip_collet_inset=0.5, mip_tip_h=1.0, mip_body_over=3.0, s_xy_mip=0.005, s_th_mip=math.radians(0.01),
    # warpage coupling (ASSUMED limits)
    ubump_coplan=0.010,     # site non-planarity under a die a ~15 um SnAg cap can still close
    c4_gap_max=0.025,       # C4 (80 um SnAg) gap that still wets at reflow
    chuck_capture=1.0,      # vacuum chuck capture limit, |corner - centre| [mm]
)
P.update(PRESETS[P['preset']])


def set_preset(name, p=P):
    p.update(PRESETS[name]); p['preset'] = name
    return p


def tkind(k, p=P):
    return p['hbmT'] if k == 'hbm' else p['gpuT']


def s_t(k, p=P):
    return p['s_hT_hbm'] if k == 'hbm' else p['s_hT_si']


def derived(p=P):
    d = {}
    d['zIp'] = p['ip_t']
    d['zChip'] = d['zIp'] + p['bump']
    d['mipT'] = min(p['hbmT'], p['gpuT'])          # HBMSimulator: flush back-grind at min(HBM, GPU)
    d['zTop'] = d['zChip'] + d['mipT'] - p['overgrind']
    d['zMoldTop'] = d['zChip'] + max(p['hbmT'], p['gpuT']) + p['overmold']
    return d


def sip_rects(p=P):
    """Port of HBMSimulator sipRects(): GPU / IOD / HBM ('even' or 'gpu' rule) / dummies."""
    R, nG = [], p['nGPU']
    gp = p['gpu'][1] + p['gpuGap']
    gy = lambda i: 0 if nG == 1 else (i - (nG - 1) / 2) * gp
    for i in range(nG):
        R.append(dict(k='gpu', x=0.0, y=gy(i), w=p['gpu'][0], d=p['gpu'][1]))
    if p['nIOD'] > 0:
        for s in (-1, 1):
            R.append(dict(k='iod', x=0.0, y=s * p['iodZ'], w=p['iod'][0], d=p['iod'][1]))
    n = 0
    if p['hbmRule'] == 'gpu' and nG > 0:
        per = max(1, round(p['nHBM'] / (2 * nG)))
        for sx in (-1, 1):
            for i in range(nG):
                for j in range(per):
                    if n >= p['nHBM']: break
                    n += 1
                    R.append(dict(k='hbm', x=sx * p['hbmX'], y=gy(i) + (0 if per == 1 else (j - (per - 1) / 2) * p['hbmP']), w=p['hbm'][0], d=p['hbm'][1]))
    else:
        per = max(1, round(p['nHBM'] / 2))
        for sx in (-1, 1):
            for j in range(per):
                if n >= p['nHBM']: break
                n += 1
                R.append(dict(k='hbm', x=sx * p['hbmX'], y=0 if per == 1 else (j - (per - 1) / 2) * p['hbmP'], w=p['hbm'][0], d=p['hbm'][1]))
    hy = [abs(r['y']) for r in R if r['k'] == 'hbm']
    dz = p['dumZ'] if (not p.get('dumAuto', True) or not hy) else max(hy) + p['hbmP']
    n = 0
    for sx in (-1, 1):
        for sy in (-1, 1):
            if n >= p.get('nDUM', 0): break
            n += 1
            R.append(dict(k='dum', x=sx * p['hbmX'], y=sy * dz, w=p['dum'][0], d=p['dum'][1]))
    cnt = {}
    for r in R:
        r['t'] = tkind(r['k'], p)
        cnt[r['k']] = cnt.get(r['k'], 0) + 1
        r['name'] = f"{r['k'].upper()}{cnt[r['k']] - 1}"
    return R


def placement_sequence(p=P):
    R = sip_rects(p)
    seq = []
    for k in p['order']:
        seq += sorted([r for r in R if r['k'] == k], key=lambda r: (abs(r['y']), r['x']))   # centre-out
    return seq


def wafer_sites(p=P):
    """HBMSimulator waferLayout(): grid offsets 0 / 0.5, maximise site count (then the smaller r_max)."""
    w, d = p['mip']; px, py = w + p['scribe'], d + p['scribe']; Rm = p['wafer_R'] - p['wafer_edge']
    best = None
    for ox in (0, 0.5):
        for oy in (0, 0.5):
            out = []
            for i in range(-9, 10):
                for j in range(-9, 10):
                    x, y = (i + ox) * px, (j + oy) * py
                    if all(math.hypot(x + a * w / 2, y + b * d / 2) <= Rm + 1e-9 for a in (-1, 1) for b in (-1, 1)):
                        out.append((x, y))
            if not out: continue
            rmax = max(math.hypot(*s) for s in out)
            if best is None or len(out) > len(best[0]) or (len(out) == len(best[0]) and rmax < best[1] - 0.2):
                best = (out, rmax)
    return best[0] if best else []


# --------------------------------------------------------------------------- warpage maps (HBMSimulator FEM)
class Warp:
    """Bottom-surface u_z map of one FEM case / temperature, relative to the centre, in mm.
    Quarter model (x, y >= 0) mirrored.  Wafer cases use the geometric-nonlinear (von Karman) map."""

    def __init__(self, fem, case, T, nl=True):
        c = fem[case]
        it = c['T'].index(T)
        key = 'w_nl' if (nl and 'w_nl' in c) else 'w_lin'
        self.case, self.T, self.kind = case, T, key
        self.xs, self.ys = np.array(c['xs']), np.array(c['ys'])
        g = np.array([[np.nan if v is None else v for v in row] for row in c[key][it]], float) * 1e-3
        self.R = c.get('R')
        if self.R:   # keep only the disk (finite-cell cut cells outside r = R carry extrapolated values)
            X, Y = np.meshgrid(self.xs, self.ys)
            g[np.hypot(X, Y) > self.R + 1e-6] = np.nan
        self.g = g
        self.warp_lin = c['warp_lin'][it]; self.warp_nl = (c.get('warp_nl') or [None] * len(c['T']))[it]
        self.note = c['note']
        # fill NaN by nearest valid (for bilinear stencils touching the edge)
        if np.isnan(g).any():
            from scipy.ndimage import distance_transform_edt
            idx = distance_transform_edt(np.isnan(g), return_distances=False, return_indices=True)
            self.gf = g[tuple(idx)]
        else:
            self.gf = g

    def __call__(self, x, y):
        x, y = np.abs(np.asarray(x, float)), np.abs(np.asarray(y, float))
        x = np.clip(x, self.xs[0], self.xs[-1]); y = np.clip(y, self.ys[0], self.ys[-1])
        i = np.clip(np.searchsorted(self.xs, x) - 1, 0, len(self.xs) - 2)
        j = np.clip(np.searchsorted(self.ys, y) - 1, 0, len(self.ys) - 2)
        tx = (x - self.xs[i]) / (self.xs[i + 1] - self.xs[i]); ty = (y - self.ys[j]) / (self.ys[j + 1] - self.ys[j])
        G = self.gf
        return (G[j, i] * (1 - tx) * (1 - ty) + G[j, i + 1] * tx * (1 - ty) + G[j + 1, i] * (1 - tx) * ty + G[j + 1, i + 1] * tx * ty)

    def span(self, r_max=None):
        """max - min of w inside r_max (default: R - edge or whole plate)."""
        X, Y = np.meshgrid(self.xs, self.ys)
        m = ~np.isnan(self.g)
        if r_max: m &= np.hypot(X, Y) <= r_max
        return float(np.nanmax(self.g[m]) - np.nanmin(self.g[m]))


def load_fem(path=None):
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fem', 'fem_mi455x.json')
    with open(path) as f:
        return json.load(f)


# process step -> FEM case / temperature (process temperatures ASSUMED)
STAGES = [
    dict(step='place', case='W1_attach', T=25, what='CoW placement on carrier + interposer (flux P&P at RT)'),
    dict(step='mold', case='W2_chips', T=175, what='compression mold, chips bonded, no EMC (175 C)'),
    dict(step='grind', case='W3_mold', T=25, what='molded wafer on grind chuck (25 C)'),
    dict(step='saw', case='W5_debond', T=25, what='carrier debonded wafer on dicing tape (25 C)'),
    dict(step='sip_pick', case='M1_mip', T=25, what='singulated MIP picked / placed (25 C)'),
    dict(step='sip_reflow', case='M1_mip', T=250, what='MIP alone at C4 reflow peak (250 C), pre-join'),
]


# --------------------------------------------------------------------------- OBB SAT
def rot(rx, ry, rz):
    rx, ry, rz = np.broadcast_arrays(np.asarray(rx, float), np.asarray(ry, float), np.asarray(rz, float))
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    R = np.empty(rx.shape + (3, 3))
    R[..., 0, 0] = cz * cy; R[..., 0, 1] = cz * sy * sx - sz * cx; R[..., 0, 2] = cz * sy * cx + sz * sx
    R[..., 1, 0] = sz * cy; R[..., 1, 1] = sz * sy * sx + cz * cx; R[..., 1, 2] = sz * sy * cx - cz * sx
    R[..., 2, 0] = -sy;     R[..., 2, 1] = cy * sx;                R[..., 2, 2] = cy * cx
    return R


def obb_sep(cA, RA, hA, cB, RB, hB):
    """Signed separation of two OBBs (separating-axis theorem, 15 axes); <0 = penetration depth."""
    cA, RA, hA, cB, RB, hB = [np.asarray(a, float) for a in (cA, RA, hA, cB, RB, hB)]
    axes = [RA[..., :, i] for i in range(3)] + [RB[..., :, i] for i in range(3)]
    for i in range(3):
        for j in range(3):
            axes.append(np.cross(RA[..., :, i], RB[..., :, j]))
    t = cB - cA
    best = None
    for L in axes:
        n = np.linalg.norm(L, axis=-1); ok = n > 1e-9
        Ln = L / np.where(ok, n, 1.0)[..., None]
        rA = sum(hA[..., i] * np.abs(np.einsum('...k,...k', RA[..., :, i], Ln)) for i in range(3))
        rB = sum(hB[..., i] * np.abs(np.einsum('...k,...k', RB[..., :, i], Ln)) for i in range(3))
        s = np.where(ok, np.abs(np.einsum('...k,...k', t, Ln)) - rA - rB, -np.inf)
        best = s if best is None else np.maximum(best, s)
    return best


def tool_parts(r, p=P):
    w, d, t = r['w'], r['d'], r['t']
    ci, th, bo, bh = p['collet_inset'], p['tip_h'], p['body_over'], p['body_h']
    return [('die', np.array([0, 0, t / 2]), np.array([w / 2, d / 2, t / 2])),
            ('collet', np.array([0, 0, t + th / 2]), np.array([w / 2 - ci, d / 2 - ci, th / 2])),
            ('body', np.array([0, 0, t + th + bh / 2]), np.array([w / 2 + bo, d / 2 + bo, bh / 2]))]


# --------------------------------------------------------------------------- head dynamics
def minjerk(D, T, t):
    s = np.clip(t / T, 0, 1)
    pos = D * (10 * s**3 - 15 * s**4 + 6 * s**5)
    vel = D / T * (30 * s**2 - 60 * s**3 + 30 * s**4) * (t <= T)
    acc = D / T**2 * (60 * s - 180 * s**2 + 120 * s**3) * (t <= T)
    return pos, vel, acc


def head_trajectory(start, goal, p=P, dt=2e-4):
    """XY servo (wn, zeta, vel+acc feed-forward) on a min-jerk set-point + tool-tip mode (ws, zs)
    driven by the gantry acceleration; Z: min-jerk to z_search, then constant-velocity search."""
    p0, g = np.asarray(start, float), np.asarray(goal, float)
    Dxy = g[:2] - p0[:2]
    T, wn, ze, ws, zs = p['T_xy'], p['wn'], p['zeta'], p['ws'], p['zs']
    zt = g[2] + p['z_travel']; tz0 = T + p['t_wait']; t_search = p['z_search'] / p['v_search']
    t_end = tz0 + p['T_z'] + t_search + 0.010
    t = np.arange(0, t_end + dt, dt)
    r = np.zeros((len(t), 2)); rv = np.zeros_like(r); ra = np.zeros_like(r)
    for k in range(2):
        r[:, k], rv[:, k], ra[:, k] = minjerk(Dxy[k], T, t)
    x = np.zeros(2); v = np.zeros(2); q = np.zeros(2); qd = np.zeros(2)
    X = np.zeros((len(t), 2)); Qs = np.zeros((len(t), 2)); A = np.zeros((len(t), 2))
    for i in range(len(t)):
        a = ra[i] + 2 * ze * wn * (rv[i] - v) + wn**2 * (r[i] - x)
        v += a * dt; x += v * dt
        qa = -a - 2 * zs * ws * qd - ws**2 * q
        qd += qa * dt; q += qd * dt
        X[i], Qs[i], A[i] = x, q, a
    xy = p0[:2] + X + Qs
    z = np.full(len(t), zt)
    m1 = (t >= tz0) & (t < tz0 + p['T_z'])
    zs1, _, _ = minjerk(-(p['z_travel'] - p['z_search']), p['T_z'], t[m1] - tz0)
    z[m1] = zt + zs1
    m2 = t >= tz0 + p['T_z']
    z[m2] = np.maximum(g[2], g[2] + p['z_search'] - p['v_search'] * (t[m2] - tz0 - p['T_z']))
    return dict(t=t, xy=xy, z=z, vib=Qs, acc=A, t_contact=tz0 + p['T_z'] + t_search, t_xy_end=T)


def placement_nominal(p=P, start_off=(-130.0, 0.0), dt=5e-4):
    dd = derived(p); seq = placement_sequence(p); placed, out = [], []
    for r in seq:
        goal = (r['x'], r['y'], dd['zChip'])
        tr = head_trajectory((r['x'] + start_off[0], r['y'] + start_off[1], dd['zChip']), goal, p)
        idx = np.arange(0, len(tr['t']), max(1, int(round(dt / 2e-4))))
        hist = {}
        for nb in placed:
            cB = np.array([nb['xf'], nb['yf'], dd['zChip'] + nb['t'] / 2]); hB = np.array([nb['w'] / 2, nb['d'] / 2, nb['t'] / 2])
            for nm, c0, h in tool_parts(r, p):
                C = np.stack([tr['xy'][idx, 0] + c0[0], tr['xy'][idx, 1] + c0[1], tr['z'][idx] + c0[2]], -1)
                hist[(nm, nb['name'])] = obb_sep(C, np.eye(3), h, cB, np.eye(3), hB)
        ic = np.searchsorted(tr['t'], tr['t_contact'])
        xf, yf = tr['xy'][ic]
        placed.append(dict(r, xf=xf, yf=yf))
        out.append(dict(die=r['name'], kind=r['k'], t=tr['t'][idx], z=tr['z'][idx], xy=tr['xy'][idx], hist=hist,
                        t_contact=tr['t_contact'], t_xy_end=tr['t_xy_end'],
                        resid_um=1e3 * np.hypot(*(tr['xy'][ic] - np.array([r['x'], r['y']]))),
                        vib_peak_um=1e3 * np.abs(tr['vib']).max(), acc_peak_g=np.abs(tr['acc']).max() / 9810, traj=tr))
    return out, placed


def placement_mc(p=P, N=20000, seed=1, resid=None):
    """Monte-Carlo at bonding contact (chucked, flat site).  Random XY, theta, tool tilt, thickness, bump."""
    rng = np.random.default_rng(seed); dd = derived(p); seq = placement_sequence(p); st = {}
    for r in seq:
        e = dict(dx=rng.normal(0, p['s_xy'], N), dy=rng.normal(0, p['s_xy'], N), th=rng.normal(0, p['s_th'], N),
                 rx=rng.normal(0, p['s_tilt'], N), ry=rng.normal(0, p['s_tilt'], N),
                 t=r['t'] + rng.normal(0, s_t(r['k'], p), N), b=p['bump'] + rng.normal(0, p['s_bump'], N))
        if resid and r['name'] in resid:
            e['dx'] = e['dx'] + resid[r['name']][0]; e['dy'] = e['dy'] + resid[r['name']][1]
        st[r['name']] = e
    res = {}
    for k, r in enumerate(seq):
        e = st[r['name']]; Rm = rot(e['rx'], e['ry'], e['th'])
        base = np.stack([r['x'] + e['dx'], r['y'] + e['dy'], dd['zIp'] + e['b']], -1)
        near = [nb for nb in seq[:k] if max(abs(r['x'] - nb['x']) - (r['w'] + nb['w']) / 2, abs(r['y'] - nb['y']) - (r['d'] + nb['d']) / 2) < p['body_over'] + 3]
        for nb in near:
            f = st[nb['name']]; RB = rot(np.zeros(N), np.zeros(N), f['th'])
            cB = np.stack([nb['x'] + f['dx'], nb['y'] + f['dy'], dd['zIp'] + f['b'] + f['t'] / 2], -1)
            hB = np.stack([np.full(N, nb['w'] / 2), np.full(N, nb['d'] / 2), f['t'] / 2], -1)
            for nm, c0, h in tool_parts(dict(r, t=1.0), p):
                c0 = np.broadcast_to(c0, (N, 3)).copy(); hh = np.broadcast_to(h, (N, 3)).copy()
                if nm == 'die':
                    c0[:, 2] = e['t'] / 2; hh[:, 2] = e['t'] / 2
                else:
                    c0[:, 2] += e['t'] - 1.0
                cA = base + np.einsum('nij,nj->ni', Rm, c0)
                res[(r['name'], nm, nb['name'])] = obb_sep(cA, Rm, hh, cB, RB, hB)
    return res, st


# --------------------------------------------------------------------------- warpage-coupled checks
def _grid_pts(x0, x1, y0, y1, h=0.5):
    xs = np.linspace(x0, x1, max(2, int(math.ceil((x1 - x0) / h)) + 1)); ys = np.linspace(y0, y1, max(2, int(math.ceil((y1 - y0) / h)) + 1))
    X, Y = np.meshgrid(xs, ys); return X.ravel(), Y.ravel()


def place_warp(W, eta, p=P, sites=None):
    """Placement on a wafer whose residual shape is (1-eta)*w(x,y).
    Head is rigid & horizontal: die bottom lands on the highest point of the site under its footprint.
    Returns per (site, die): head-body clearance to every neighbour (3-sigma thickness/tilt deducted)
    and site non-planarity under the die footprint."""
    sites = sites if sites is not None else wafer_sites(p)
    seq = placement_sequence(p); f = 1 - eta; rows = []
    tilt3 = 3 * p['s_tilt']
    for (sx, sy) in sites:
        for k, r in enumerate(seq):
            X, Y = _grid_pts(r['x'] - r['w'] / 2, r['x'] + r['w'] / 2, r['y'] - r['d'] / 2, r['y'] + r['d'] / 2, 0.5)
            wf = f * W(sx + X, sy + Y)
            z_land = wf.max()
            nonplan = wf.max() - wf.min()
            body_bot = z_land + (r['t'] - 3 * s_t(r['k'], p)) + p['tip_h']
            bx0, bx1 = r['x'] - r['w'] / 2 - p['body_over'], r['x'] + r['w'] / 2 + p['body_over']
            by0, by1 = r['y'] - r['d'] / 2 - p['body_over'], r['y'] + r['d'] / 2 + p['body_over']
            worst, wnb = np.inf, None
            for nb in seq[:k]:
                ox0, ox1 = max(bx0, nb['x'] - nb['w'] / 2), min(bx1, nb['x'] + nb['w'] / 2)
                oy0, oy1 = max(by0, nb['y'] - nb['d'] / 2), min(by1, nb['y'] + nb['d'] / 2)
                if ox1 <= ox0 or oy1 <= oy0: continue
                Xo, Yo = _grid_pts(ox0, ox1, oy0, oy1, 0.25)
                nb_top = (f * W(sx + Xo, sy + Yo)).max() + nb['t'] + 3 * s_t(nb['k'], p)
                lever = max(abs(Xo - r['x']).max(), abs(Yo - r['y']).max())
                c = body_bot - nb_top - tilt3 * lever
                if c < worst: worst, wnb = c, nb['name']
            cx, cy = sx + r['x'], sy + r['y']
            slope = f * math.hypot((W(cx + 1, cy) - W(cx - 1, cy)) / 2, (W(cx, cy + 1) - W(cx, cy - 1)) / 2)
            rows.append(dict(site=(sx, sy), die=r['name'], kind=r['k'], body_clear=worst, nb=wnb, nonplan=nonplan, slope=float(slope)))
    return rows


def mold_warp(W, eta, p=P, sites=None):
    """Compression mold: flat chase, wafer rests on its lowest support; chip tops raised by (1-eta)(w - min w)."""
    sites = sites if sites is not None else wafer_sites(p)
    dd = derived(p); f = 1 - eta; R = sip_rects(p); tmax = max(r['t'] for r in R)
    X, Y = np.meshgrid(np.linspace(-147, 147, 99), np.linspace(-147, 147, 99)); m = np.hypot(X, Y) <= 147
    wmin = (f * W(X[m], Y[m])).min()
    rows = []
    for (sx, sy) in sites:
        for r in R:
            Xd, Yd = _grid_pts(sx + r['x'] - r['w'] / 2, sx + r['x'] + r['w'] / 2, sy + r['y'] - r['d'] / 2, sy + r['y'] + r['d'] / 2, 1.0)
            raise_ = (f * W(Xd, Yd)).max() - wmin
            clr = p['overmold'] + (tmax - r['t']) - raise_ - 3 * s_t(r['k'], p)
            rows.append(dict(site=(sx, sy), die=r['name'], kind=r['k'], film_clear=clr, raise_=raise_))
    return rows


def grind_mc(W, eta, p=P, N=4000, seed=2, sites=None):
    """Back-grind on a vacuum chuck: residual (1-eta)(w - mean) shifts each chip top relative to the
    flat grind plane.  Removal per chip, P(unexposed) and P(HBM top-die over-ground)."""
    rng = np.random.default_rng(seed); sites = sites if sites is not None else wafer_sites(p)
    dd = derived(p); f = 1 - eta; R = sip_rects(p); rows = []
    cen = [(sx + r['x'], sy + r['y']) for (sx, sy) in sites for r in R]
    wbar = np.mean([f * W(x, y) for x, y in cen])
    for (sx, sy) in sites:
        for r in R:
            res = f * W(sx + r['x'], sy + r['y']) - wbar
            top = r['t'] + rng.normal(0, s_t(r['k'], p), N) + rng.normal(0, p['s_bump'], N) + res
            zg = dd['mipT'] - p['overgrind'] + rng.normal(0, p['s_grind'], N)
            rem = top - zg
            planned = r['t'] - (dd['mipT'] - p['overgrind'])
            rows.append(dict(site=(sx, sy), die=r['name'], kind=r['k'], res=res, rem_mean=rem.mean(), rem_min=rem.min(), rem_max=rem.max(),
                             p_unexposed=(rem < 0).mean(),
                             p_over=(rem - planned > p['top_si_allow'] - 0.0).mean() if r['k'] == 'hbm' else float('nan')))
    return rows


def saw_mc(p=P, N=200000, seed=3, W=None, eta=1.0, sites=None):
    """Kerf vs die outer edge (both axes) + blade flange; with warp: wafer lift above the tape plane on
    the kerf lines (residual (1-eta)(w - min)) must stay below the tape cut-in depth or the cut is incomplete."""
    rng = np.random.default_rng(seed); R = sip_rects(p); mw, md = p['mip']; out = {}
    for ax, half in (('x', mw / 2), ('y', md / 2)):
        kerf_nom = half + p['scribe'] / 2 - p['blade_w'] / 2
        ext = [abs(r[ax]) + (r['w'] if ax == 'x' else r['d']) / 2 for r in R]
        edge = max(ext); kind = R[int(np.argmax(ext))]['k']
        kerf = kerf_nom + rng.normal(0, p['s_idx'], N) + rng.normal(0, p['s_wander'], N)
        clr = kerf - (edge + rng.normal(0, p['s_xy'], N)) - p['chip']
        out[ax] = dict(die=kind, die_edge=edge, kerf_nom=kerf_nom, clr_nom=kerf_nom - edge - p['chip'], clr_min=float(clr.min()),
                       p_hit=float((clr < 0).mean()), mip_edge_margin=half - edge)
    t_cut = derived(p)['zTop'] + p['tape_cut']
    out['flange'] = dict(cut_depth=t_cut, expo=p['blade_expo'], clr=p['blade_expo'] - t_cut)
    out['sawn_size'] = (mw + p['scribe'] - p['blade_w'], md + p['scribe'] - p['blade_w'])
    if W is not None:
        sites = sites if sites is not None else wafer_sites(p)
        f = 1 - eta; pts = []
        for (sx, sy) in sites:
            for s in (-1, 1):
                xs = np.linspace(sx - mw / 2, sx + mw / 2, 60)
                pts += [(x, sy + s * (md / 2 + p['scribe'] / 2)) for x in xs]
                ys = np.linspace(sy - md / 2, sy + md / 2, 90)
                pts += [(sx + s * (mw / 2 + p['scribe'] / 2), y) for y in ys]
        pts = np.array(pts); X, Y = np.meshgrid(np.linspace(-147, 147, 99), np.linspace(-147, 147, 99)); m = np.hypot(X, Y) <= 147
        lift = f * W(pts[:, 0], pts[:, 1]) - (f * W(X[m], Y[m])).min()
        out['warp'] = dict(eta=eta, lift_max=float(lift.max()), uncut_frac=float((lift > p['tape_cut']).mean()))
    return out


def sip_warp(Wpick, Wreflow, p=P, N=50000, seed=4):
    """MIP pick (flat collet) and C4 reflow on a flat substrate (substrate warpage not in the HBMSimulator model)."""
    rng = np.random.default_rng(seed); sw, sd = saw_mc(p)['sawn_size']; dd = derived(p)
    mipH = p['ip_t'] + p['bump'] + dd['mipT'] - p['overgrind']
    X, Y = _grid_pts(-p['mip'][0] / 2, p['mip'][0] / 2, -p['mip'][1] / 2, p['mip'][1] / 2, 1.0)
    wp, wr = Wpick(X, Y), Wreflow(X, Y)
    dx, dy, th = rng.normal(0, p['s_xy_mip'], N), rng.normal(0, p['s_xy_mip'], N), rng.normal(0, p['s_th_mip'], N)
    gx = (p['mip'][0] / 2 + p['cap_keep']) - (sw / 2 + np.abs(dx) + np.abs(th) * sd / 2)
    gy = (p['mip'][1] / 2 + p['cap_keep']) - (sd / 2 + np.abs(dy) + np.abs(th) * sw / 2)
    z_mip_top = p['pcbT'] + p['c4'] + mipH
    # the MIP edge droops / lifts by the pick-stage warp: the hanging edge must still clear the caps' top?
    edge_drop = max(0.0, -(wp.min()))           # cry (centre up): edges hang below the collet contact plane
    return dict(lat_min=float(min(gx.min(), gy.min())), body_clear=z_mip_top + p['mip_tip_h'] - (p['pcbT'] + p['cap'][2]),
                mipH=mipH, pick_span=float(wp.max() - wp.min()), pick_edge_drop=edge_drop,
                c4_gap_max=float(wr.max() - wr.min()), c4_gap_frac=float(((wr - wr.min()) > p['c4_gap_max']).mean()),
                warp_pick=float(Wpick.warp_lin), warp_reflow=float(Wreflow.warp_lin))


def eta_required(fun, target, lo=0.0, hi=1.0, it=40):
    """Smallest flattening ratio eta with fun(eta) >= target (fun monotone increasing in eta)."""
    if fun(hi) < target: return None
    if fun(lo) >= target: return lo
    for _ in range(it):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if fun(m) < target else (lo, m)
    return hi


# --------------------------------------------------------------------------- sensitivity (flat site)
def sweep_tip_height(p=P, tips=np.linspace(0, 0.3, 61), hbmTs=(0.720, 0.770, 0.775)):
    out = {}
    for order in (('gpu', 'iod', 'dum', 'hbm'), ('hbm', 'gpu', 'iod', 'dum')):
        for hT in hbmTs:
            cl = []
            for th in tips:
                q = dict(p, tip_h=th, hbmT=hT, order=order); seq = placement_sequence(q); worst = np.inf
                for k, r in enumerate(seq):
                    for nb in seq[:k]:
                        gx = abs(r['x'] - nb['x']) - (r['w'] + nb['w']) / 2; gy = abs(r['y'] - nb['y']) - (r['d'] + nb['d']) / 2
                        if max(gx, gy) >= q['body_over']: continue
                        tilt = 3 * q['s_tilt'] * (max(r['w'], r['d']) / 2 + q['body_over'])
                        worst = min(worst, (r['t'] - 3 * s_t(r['k'], q)) + th - (nb['t'] + 3 * s_t(nb['k'], q)) - tilt)
                cl.append(worst)
            out[(order[0] + '-first', hT)] = np.array(cl)
    return tips, out
