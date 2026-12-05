"""CoWoS-L MIP process - mechanics core (numpy only, no bpy).

Units: mm, s, kg.  z = 0 at carrier top (wafer level) / PCB bottom (SiP).
Geometry defaults = HBMSimulator v1.2.56  SIP_PRESETS.b300 + SIP_STACK_DEF + MIP-wafer
(scr 0.8, edge 3) + Micron HBM3E-12H (PKG 720 um).  Equipment values marked ASSUMED.
"""
import math
import numpy as np

# --------------------------------------------------------------------------- parameters
P = dict(
    # MIP (b300 preset, CoWoS-L)
    mip=(50.0, 58.0), sub=(77.5, 77.5), pcbT=2.5, c4=0.080,
    ip_t=(0.010 + 0.060 + 0.020),          # RDL_BK + EMC_LSI + RDL_FR
    carrier_t=0.775,                        # glass carrier (COW_DEF.tc)
    gpu=(26.0, 28.0), gpuT=0.750, gpuGap=1.0, nGPU=2,
    hbm=(11.0, 11.0), hbmT=0.720, hbmX=19.5, hbmP=12.5, nHBM=8,
    bump=0.040,
    wafer_R=150.0, wafer_edge=3.0, scribe=0.8,
    overmold=0.100,
    # --- bond head (ASSUMED, generic TCB / flip-chip bonder) ---
    collet_inset=0.10,    # collet face = die - 2*inset
    tip_h=0.50,           # collet height (tool face -> head body bottom)
    body_over=2.0,        # head body overhang beyond die edge (each side)
    body_h=6.0,
    z_travel=2.0,         # die-bottom height above bump top during XY travel
    order=('gpu', 'hbm'), # placement order
    # servo / structure (ASSUMED)
    T_xy=0.20, wn=2 * math.pi * 25, zeta=0.7,         # XY servo with vel+acc feed-forward
    ws=2 * math.pi * 60, zs=0.02,                      # tool-tip structural mode (head on gantry)
    t_wait=0.020,                                      # XY in-position -> Z start
    T_z=0.060, z_search=0.10, v_search=2.0,            # fast Z then 2 mm/s search
    # placement scatter (ASSUMED, 1 sigma)
    s_xy=0.002, s_th=math.radians(0.005), s_tilt=math.radians(0.01),
    s_hT_hbm=0.0033, s_hT_gpu=0.0017, s_bump=0.001,
    # mold / grind (ASSUMED)
    bow=0.040, overgrind=0.005, s_grind=0.0015, top_si_allow=0.030,
    # saw (ASSUMED)
    blade_w=0.30, blade_expo=1.20, tape_cut=0.030, s_idx=0.003, s_wander=0.002, chip=0.020,
    # SiP attach (ASSUMED)
    cap=(1.0, 0.5, 0.55), cap_keep=1.5, cap_pitch=2.0,
    mip_collet_inset=0.5, mip_tip_h=1.0, mip_body_over=3.0,
    s_xy_mip=0.005, s_th_mip=math.radians(0.01),
)


def derived(p=P):
    d = {}
    d['zIp'] = p['ip_t']                           # bump bottom (interposer top), carrier top = 0
    d['zChip'] = d['zIp'] + p['bump']              # die bottom
    d['mipT'] = min(p['hbmT'], p['gpuT'])          # HBMSimulator: flush grind at min(HBM, GPU)
    d['zTop'] = d['zChip'] + d['mipT'] - p['overgrind']
    d['zMoldTop'] = d['zChip'] + max(p['hbmT'], p['gpuT']) + p['overmold']
    return d


def sip_rects(p=P):
    """sipRects() of HBMSimulator ('gpu' rule): list of dict(k,x,y,w,d,t)."""
    R, nG = [], p['nGPU']
    gp = p['gpu'][1] + p['gpuGap']
    gy = lambda i: 0 if nG == 1 else (i - (nG - 1) / 2) * gp
    for i in range(nG):
        R.append(dict(k='gpu', x=0.0, y=gy(i), w=p['gpu'][0], d=p['gpu'][1], t=p['gpuT']))
    per = max(1, round(p['nHBM'] / (2 * nG)))
    n = 0
    for sx in (-1, 1):
        for i in range(nG):
            for j in range(per):
                if n >= p['nHBM']:
                    break
                n += 1
                y = gy(i) + (0 if per == 1 else (j - (per - 1) / 2) * p['hbmP'])
                R.append(dict(k='hbm', x=sx * p['hbmX'], y=y, w=p['hbm'][0], d=p['hbm'][1], t=p['hbmT']))
    for i, r in enumerate(R):
        r['name'] = f"{r['k'].upper()}{i}"
    return R


def placement_sequence(p=P):
    R = sip_rects(p)
    return [r for k in p['order'] for r in R if r['k'] == k]


def wafer_sites(p=P):
    px, py = p['mip'][0] + p['scribe'], p['mip'][1] + p['scribe']
    Rm = p['wafer_R'] - p['wafer_edge']
    out = []
    n = int(math.ceil(Rm / min(px, py)))
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = (i + 0.5) * px, (j + 0.5) * py      # even grid (4 sites around centre)
            cs = [(x + sx * px / 2, y + sy * py / 2) for sx in (-1, 1) for sy in (-1, 1)]
            if all(math.hypot(*c) <= Rm for c in cs):
                out.append((x, y))
    return out


# --------------------------------------------------------------------------- rotations / OBB SAT
def rot(rx, ry, rz):
    """R = Rz @ Ry @ Rx ; rx,ry,rz scalars or (N,) arrays -> (...,3,3)."""
    rx, ry, rz = np.broadcast_arrays(np.asarray(rx, float), np.asarray(ry, float), np.asarray(rz, float))
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    R = np.empty(rx.shape + (3, 3))
    R[..., 0, 0] = cz * cy; R[..., 0, 1] = cz * sy * sx - sz * cx; R[..., 0, 2] = cz * sy * cx + sz * sx
    R[..., 1, 0] = sz * cy; R[..., 1, 1] = sz * sy * sx + cz * cx; R[..., 1, 2] = sz * sy * cx - cz * sx
    R[..., 2, 0] = -sy;     R[..., 2, 1] = cy * sx;                R[..., 2, 2] = cy * cx
    return R


def obb_sep(cA, RA, hA, cB, RB, hB):
    """Signed separation of two OBBs by the separating-axis theorem (15 axes).
    >0 : separated, value = largest gap along an SAT axis (= Euclidean distance for face-type
         separations, lower bound otherwise -> conservative clearance);
    <0 : interpenetration depth along the axis of least overlap.
    Vectorised: c (...,3), R (...,3,3) (columns = local axes), h (...,3)."""
    cA, RA, hA, cB, RB, hB = [np.asarray(a, float) for a in (cA, RA, hA, cB, RB, hB)]
    axes = [RA[..., :, i] for i in range(3)] + [RB[..., :, i] for i in range(3)]
    for i in range(3):
        for j in range(3):
            axes.append(np.cross(RA[..., :, i], RB[..., :, j]))
    t = cB - cA
    best = None
    for L in axes:
        n = np.linalg.norm(L, axis=-1)
        ok = n > 1e-9
        Ln = L / np.where(ok, n, 1.0)[..., None]
        rA = sum(hA[..., i] * np.abs(np.einsum('...k,...k', RA[..., :, i], Ln)) for i in range(3))
        rB = sum(hB[..., i] * np.abs(np.einsum('...k,...k', RB[..., :, i], Ln)) for i in range(3))
        s = np.abs(np.einsum('...k,...k', t, Ln)) - rA - rB
        s = np.where(ok, s, -np.inf)
        best = s if best is None else np.maximum(best, s)
    return best


def tool_parts(r, p=P):
    """Moving assembly in its own frame (origin = die bottom centre): list of (name, centre, half)."""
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
    """Time history of the die-bottom-centre of the moving assembly.
    XY: servo (wn, zeta) with vel+acc feed-forward tracking a min-jerk set-point, plus a
    lightly damped tool-tip mode (ws, zs) driven by the gantry acceleration -> residual vibration.
    Z : min-jerk to z_search, constant-velocity search to contact (z = goal z)."""
    p0, g = np.asarray(start, float), np.asarray(goal, float)
    Dxy = g[:2] - p0[:2]
    T, wn, ze, ws, zs = p['T_xy'], p['wn'], p['zeta'], p['ws'], p['zs']
    zt = g[2] + p['z_travel']
    tz0 = T + p['t_wait']
    t_search = p['z_search'] / p['v_search']
    t_end = tz0 + p['T_z'] + t_search + 0.010
    t = np.arange(0, t_end + dt, dt)
    # set-point
    r = np.zeros((len(t), 2)); rv = np.zeros_like(r); ra = np.zeros_like(r)
    for k in range(2):
        r[:, k], rv[:, k], ra[:, k] = minjerk(Dxy[k], T, t)
    # integrate (semi-implicit Euler, dt small)
    x = np.zeros(2); v = np.zeros(2); q = np.zeros(2); qd = np.zeros(2)
    X = np.zeros((len(t), 2)); Qs = np.zeros((len(t), 2)); A = np.zeros((len(t), 2))
    for i in range(len(t)):
        a = ra[i] + 2 * ze * wn * (rv[i] - v) + wn**2 * (r[i] - x)      # gantry
        v += a * dt; x += v * dt
        qa = -a - 2 * zs * ws * qd - ws**2 * q                          # tool-tip relative mode
        qd += qa * dt; q += qd * dt
        X[i], Qs[i], A[i] = x, q, a
    xy = p0[:2] + X + Qs
    # Z
    z = np.full(len(t), zt)
    m1 = (t >= tz0) & (t < tz0 + p['T_z'])
    zs1, _, _ = minjerk(-(p['z_travel'] - p['z_search']), p['T_z'], t[m1] - tz0)
    z[m1] = zt + zs1
    m2 = t >= tz0 + p['T_z']
    z[m2] = np.maximum(g[2], g[2] + p['z_search'] - p['v_search'] * (t[m2] - tz0 - p['T_z']))
    t_contact = tz0 + p['T_z'] + t_search
    return dict(t=t, xy=xy, z=z, vib=Qs, acc=A, t_contact=t_contact, t_xy_end=T)


# --------------------------------------------------------------------------- placement study
def placement_nominal(p=P, start_off=(-120.0, 0.0), dt=5e-4):
    """Nominal sequence (no random error, with dynamic vibration).  For every placement,
    clearance history of each moving part vs every already placed die."""
    dd = derived(p)
    seq = placement_sequence(p)
    placed, out = [], []
    for r in seq:
        goal = (r['x'], r['y'], dd['zChip'])
        tr = head_trajectory((r['x'] + start_off[0], r['y'] + start_off[1], dd['zChip']), goal, p, dt=2e-4)
        stride = max(1, int(round(dt / 2e-4)))
        idx = np.arange(0, len(tr['t']), stride)
        parts = tool_parts(r, p)
        hist = {}
        for nb in placed:
            cB = np.array([nb['xf'], nb['yf'], dd['zChip'] + nb['t'] / 2]); hB = np.array([nb['w'] / 2, nb['d'] / 2, nb['t'] / 2])
            for nm, c0, h in parts:
                C = np.stack([tr['xy'][idx, 0] + c0[0], tr['xy'][idx, 1] + c0[1], tr['z'][idx] + c0[2]], -1)
                s = obb_sep(C, np.eye(3), h, cB, np.eye(3), hB)
                hist[(nm, nb['name'])] = s
        ic = np.searchsorted(tr['t'], tr['t_contact'])
        xf, yf = tr['xy'][ic]
        placed.append(dict(r, xf=xf, yf=yf))
        out.append(dict(die=r['name'], kind=r['k'], t=tr['t'][idx], z=tr['z'][idx], xy=tr['xy'][idx],
                        hist=hist, t_contact=tr['t_contact'], t_xy_end=tr['t_xy_end'],
                        resid_um=1e3 * np.hypot(*(tr['xy'][ic] - np.array([r['x'], r['y']]))),
                        vib_peak_um=1e3 * np.abs(tr['vib']).max(), acc_peak_g=np.abs(tr['acc']).max() / 9810,
                        traj=tr))
    return out, placed


def placement_mc(p=P, N=20000, seed=1, resid=None):
    """Monte-Carlo at the critical instant (tool at contact = lowest point).
    Random: XY, theta, tool tilt (rx, ry), die thickness, bump height.  resid = dict(name -> (dx,dy))
    dynamic residual at contact from placement_nominal (deterministic)."""
    rng = np.random.default_rng(seed)
    dd = derived(p)
    seq = placement_sequence(p)
    st = {}
    for r in seq:
        s_t = p['s_hT_hbm'] if r['k'] == 'hbm' else p['s_hT_gpu']
        e = dict(dx=rng.normal(0, p['s_xy'], N), dy=rng.normal(0, p['s_xy'], N), th=rng.normal(0, p['s_th'], N),
                 rx=rng.normal(0, p['s_tilt'], N), ry=rng.normal(0, p['s_tilt'], N),
                 t=r['t'] + rng.normal(0, s_t, N), b=p['bump'] + rng.normal(0, p['s_bump'], N))
        if resid and r['name'] in resid:
            e['dx'] = e['dx'] + resid[r['name']][0]; e['dy'] = e['dy'] + resid[r['name']][1]
        st[r['name']] = e
    res = {}
    for k, r in enumerate(seq):
        e = st[r['name']]
        Rm = rot(e['rx'], e['ry'], e['th'])
        base = np.stack([r['x'] + e['dx'], r['y'] + e['dy'], dd['zIp'] + e['b']], -1)
        rr = dict(r, t=0.0)
        for nb in seq[:k]:
            f = st[nb['name']]
            RB = rot(np.zeros(N), np.zeros(N), f['th'])
            cB = np.stack([nb['x'] + f['dx'], nb['y'] + f['dy'], dd['zIp'] + f['b'] + f['t'] / 2], -1)
            hB = np.stack([np.full(N, nb['w'] / 2), np.full(N, nb['d'] / 2), f['t'] / 2], -1)
            for nm, c0, h in tool_parts(dict(r, t=1.0), p):
                # re-build with sampled thickness: shift z of collet/body by (t_sampled - 1.0)
                c0 = np.broadcast_to(c0, (N, 3)).copy()
                hh = np.broadcast_to(h, (N, 3)).copy()
                if nm == 'die':
                    c0[:, 2] = e['t'] / 2; hh[:, 2] = e['t'] / 2
                else:
                    c0[:, 2] += e['t'] - 1.0
                cA = base + np.einsum('nij,nj->ni', Rm, c0)
                s = obb_sep(cA, Rm, hh, cB, RB, hB)
                key = (nm, nb['k'])
                res.setdefault((r['name'], nm, nb['name']), s)
    return res, st


# --------------------------------------------------------------------------- mold / grind / saw / SiP
def mold_grind_mc(p=P, N=20000, seed=2):
    rng = np.random.default_rng(seed)
    dd = derived(p)
    sites = np.array(wafer_sites(p))
    R = sip_rects(p)
    rows = []
    cav = dd['zMoldTop']            # flat chase + release film, cavity depth from nominal tallest die
    for (sx, sy) in sites:
        for r in R:
            rad = math.hypot(sx + r['x'], sy + r['y'])
            warp = p['bow'] * (1 - (rad / p['wafer_R'])**2)       # dome (centre up), edge = 0
            s_t = p['s_hT_hbm'] if r['k'] == 'hbm' else p['s_hT_gpu']
            top = dd['zChip'] + r['t'] + rng.normal(0, s_t, N) + rng.normal(0, p['s_bump'], N) + warp
            film_clear = cav + warp * 0 - top                    # chase is flat: compare against warped die top
            zg = dd['zTop'] + rng.normal(0, p['s_grind'], N) + warp   # grinder follows the chucked surface (warp flattened)
            zg = zg - warp
            top_flat = top - warp
            removed = top_flat - zg                               # >0 die Si ground, <0 mold residue on die
            rows.append(dict(site=(sx, sy), die=r['name'], kind=r['k'], rad=rad,
                             film_min=film_clear.min(), film_p001=np.quantile(film_clear, 1e-3),
                             rem_mean=removed.mean(), rem_min=removed.min(), rem_max=removed.max(),
                             p_unexposed=(removed < 0).mean(),
                             p_over=(removed > p['top_si_allow']).mean() if r['k'] == 'hbm' else float('nan')))
    return rows


def saw_mc(p=P, N=200000, seed=3):
    """Kerf edge vs die outer edge, both axes.  Street centre at MIP edge + scribe/2."""
    rng = np.random.default_rng(seed)
    R = sip_rects(p)
    mw, md = p['mip']
    out = {}
    for ax, half in (('x', mw / 2), ('y', md / 2)):
        kerf_nom = half + p['scribe'] / 2 - p['blade_w'] / 2     # inner kerf edge
        edge = max(abs(r[ax]) + (r['w'] if ax == 'x' else r['d']) / 2 for r in R)
        kind = [r['k'] for r in R if abs(abs(r[ax]) + (r['w'] if ax == 'x' else r['d']) / 2 - edge) < 1e-9][0]
        kerf = kerf_nom + rng.normal(0, p['s_idx'], N) + rng.normal(0, p['s_wander'], N)
        die = edge + rng.normal(0, p['s_xy'], N)
        clr = kerf - die - p['chip']
        out[ax] = dict(die=kind, die_edge=edge, kerf_nom=kerf_nom, clr_nom=kerf_nom - edge - p['chip'],
                       clr_min=clr.min(), p_hit=(clr < 0).mean(),
                       mip_edge_margin=half - edge)
    t_cut = derived(p)['zTop'] + p['tape_cut']
    out['flange'] = dict(cut_depth=t_cut, expo=p['blade_expo'], clr=p['blade_expo'] - t_cut)
    out['sawn_size'] = (mw + p['scribe'] - p['blade_w'], md + p['scribe'] - p['blade_w'])
    return out


def sip_mc(p=P, N=50000, seed=4):
    rng = np.random.default_rng(seed)
    sw, sd = p['sawn'] if 'sawn' in p else saw_mc(p)['sawn_size']
    dd = derived(p)
    mipH = p['ip_t'] + p['bump'] + dd['mipT'] - p['overgrind']
    dx, dy, th = rng.normal(0, p['s_xy_mip'], N), rng.normal(0, p['s_xy_mip'], N), rng.normal(0, p['s_th_mip'], N)
    # lateral: MIP sawn outline vs cap ring (keep-out measured from design MIP outline)
    gx = (p['mip'][0] / 2 + p['cap_keep']) - (sw / 2 + np.abs(dx) + np.abs(th) * sd / 2)
    gy = (p['mip'][1] / 2 + p['cap_keep']) - (sd / 2 + np.abs(dy) + np.abs(th) * sw / 2)
    z_mip_top = p['pcbT'] + p['c4'] + mipH
    body_clear = z_mip_top + p['mip_tip_h'] - (p['pcbT'] + p['cap'][2])
    return dict(lat_min=min(gx.min(), gy.min()), lat_nom=min((p['mip'][0] - sw) / 2, (p['mip'][1] - sd) / 2) + p['cap_keep'],
                body_clear=body_clear, mipH=mipH, z_mip_top=z_mip_top)


# --------------------------------------------------------------------------- sensitivity
def sweep_tip_height(p=P, tips=np.linspace(0, 0.3, 61), hbmTs=(0.720, 0.775)):
    """Worst head-body vs neighbour vertical clearance at contact (nominal, + 3-sigma thickness/tilt)."""
    out = {}
    dd = derived(p)
    for order in (('gpu', 'hbm'), ('hbm', 'gpu')):
        for hT in hbmTs:
            cl = []
            for th in tips:
                q = dict(p, tip_h=th, hbmT=hT, order=order)
                seq = placement_sequence(q)
                worst = np.inf
                for k, r in enumerate(seq):
                    for nb in seq[:k]:
                        # overhang reaches neighbour?  body edge beyond die edge by body_over > gap
                        gapx = abs(r['x'] - nb['x']) - (r['w'] + nb['w']) / 2
                        gapy = abs(r['y'] - nb['y']) - (r['d'] + nb['d']) / 2
                        if max(gapx, gapy) >= q['body_over']:
                            continue
                        s_r = 3 * (q['s_hT_hbm'] if r['k'] == 'hbm' else q['s_hT_gpu'])
                        s_n = 3 * (q['s_hT_hbm'] if nb['k'] == 'hbm' else q['s_hT_gpu'])
                        tilt = 3 * q['s_tilt'] * (max(r['w'], r['d']) / 2 + q['body_over'])
                        c = (r['t'] - s_r) + th - (nb['t'] + s_n) - tilt
                        worst = min(worst, c)
                cl.append(worst)
            out[(order, hT)] = np.array(cl)
    return tips, out


def sweep_gap(p=P, gaps=np.linspace(0.0, 1.0, 101)):
    """HBM-GPU lateral gap: die-die clearance at 3-sigma (XY + theta corner sweep + tilt)."""
    worst_lat = []
    for g in gaps:
        hx = p['gpu'][0] / 2 + g + p['hbm'][0] / 2
        e = 3 * (math.sqrt(2) * p['s_xy']) + 3 * p['s_th'] * math.hypot(*p['hbm']) / 2 \
            + 3 * p['s_th'] * math.hypot(*p['gpu']) / 2 + 3 * p['s_tilt'] * p['hbmT']
        worst_lat.append(g - e)
    return gaps, np.array(worst_lat)
