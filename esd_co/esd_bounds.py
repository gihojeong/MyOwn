#!/usr/bin/env python3
"""
가정값에 의존하지 않는 논거 (esd_hbm_cdm_model.py 결과에 추가)

B1  경계 계산: 확산만으로 Co(EDS 1 at% 전단)가 거리 L에 닿는 데 필요한 액상 시간
      C/C0 = erfc(x / 2√(Dt)) = c  →  t_req = [L / (2·erfcinv(c))]² / D
    입력은 측정된 Si 융액 내 불순물 D 범위와 표준 펄스 폭뿐이다.
B2  분포 모양: 이류-확산 해를 Péclet 수 Pe = X / 2√(Dt) 로 무차원화.
      Pe ≲ 1 (확산 지배) → 완만히 감소하는 테이퍼, Pe ≫ 1 (표류 지배) → 평탄부 + 급격한 끝
B3  민감도: 가정값(a, f, V_hold, Z*, D_liq)을 넓은 범위에서 무작위 추출해
    HBM/CDM 각각 '드레인 도달 & 테이퍼(Pe ≤ 1)'를 만족하는 비율을 센다.
"""
import json
import math
import os
import numpy as np
import esd_hbm_cdm_model as M

C_EDS = M.BASE["c_eds"]
L_SD = M.BASE["L_SD"]
D_MEAS = (1.5e-4, 3.9e-4)   # Si 융액 내 B, P 측정값 범위 (cm²/s)
D_UPPER = 1e-3               # 측정 상한의 약 2.5배 (안전 여유)
T_CDM = (0.5, 1.0)           # ns, JS-002 FWHM 최소 0.5 ns ~ 약 1 ns
T_HBM = (100.0, 150.0)       # ns, JS-001 감쇠 시간 대역


def erfcinv(c):
    lo, hi = 0.0, 6.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if math.erfc(mid) > c else (lo, mid)
    return lo


K = 2 * erfcinv(C_EDS)  # ≈ 3.07


def t_req_ns(L_nm, D):
    return (L_nm * 1e-7 / K) ** 2 / D * 1e9


def fig_B1():
    Ls = np.linspace(10, 100, 91)
    series = [
        dict(name=f"D = {D_MEAS[0]:.1e} (측정 하한)", key="d_lo", color="#1f5fbf", x=Ls.tolist(), y=[t_req_ns(L, D_MEAS[0]) for L in Ls]),
        dict(name=f"D = {D_MEAS[1]:.1e} (측정 상한)", key="d_hi", color="#2b8a3e", x=Ls.tolist(), y=[t_req_ns(L, D_MEAS[1]) for L in Ls]),
        dict(name="D = 1e-3 (상한×2.5)", key="d_up", color="#868e96", x=Ls.tolist(), y=[t_req_ns(L, D_UPPER) for L in Ls]),
    ]
    at = {k: t_req_ns(L_SD, D) for k, D in [("lo", D_MEAS[0]), ("hi", D_MEAS[1]), ("up", D_UPPER)]}
    return dict(
        title="확산만으로 드레인까지 가는 데 필요한 액상 시간",
        xlabel="S–D distance L (nm)", ylabel="Required liquid time (ns)",
        xlog=False, ylog=True, xlim=[10, 100], ylim=[0.1, 1000], series=series,
        hspans=[dict(y0=T_CDM[0], y1=T_CDM[1], label="CDM 펄스 폭 (JS-002)", color="#d9480f"),
                dict(y0=T_HBM[0], y1=T_HBM[1], label="HBM 감쇠 시간 (JS-001)", color="#1f5fbf")],
        hlines=[], vlines=[dict(x=L_SD, label=f"L = {L_SD:.0f} nm")],
        notes=[f"L = {L_SD:.0f} nm: 필요 시간 {at['hi']:.1f}–{at['lo']:.0f} ns (측정 D 범위)",
               f"D를 1e-3까지 올려도 {at['up']:.1f} ns > CDM 펄스 폭 1 ns"],
        caption="입력은 측정된 Si 융액 내 확산계수와 표준 펄스 폭뿐이다. "
                "모든 곡선이 CDM 대역보다 위에 있으므로 CDM 한 번 안에 확산만으로 드레인까지 가는 것은 불가능하다.",
        at=at)


def fig_B2():
    xs = np.linspace(0, 1.6, 161)
    series, cols = [], {0.0: "#1f5fbf", 1.0: "#2b8a3e", 3.0: "#e67700", 10.0: "#d9480f"}
    for Pe, col in cols.items():
        # 전단이 x/L = 1 에 오도록 Dt 결정 (실제 길이 Lc = 100 nm로 풀고 x/L로 표시)
        Lc = 1e-5
        lo, hi = 1e-20, 1e-8
        for _ in range(200):
            mid = math.sqrt(lo * hi)
            f = M.front(mid, 2 * Pe * math.sqrt(mid), C_EDS)
            lo, hi = (mid, hi) if f < Lc else (lo, mid)
        Dt = math.sqrt(lo * hi); X = 2 * Pe * math.sqrt(Dt)
        series.append(dict(name=f"Pe = {Pe:g}" + (" (확산 지배)" if Pe == 0 else " (표류 지배)" if Pe >= 3 else ""),
                           key=f"pe{Pe:g}", color=col, x=xs.tolist(),
                           y=[max(M.profile(x * Lc, Dt, X), 1e-3) for x in xs]))
    return dict(
        title="Co 분포 모양: 확산 지배 vs 표류 지배", xlabel="Distance / S–D distance (x / L)", ylabel="C / C₀",
        xlog=False, ylog=False, xlim=[0, 1.6], ylim=[0, 1.05], series=series,
        hspans=[], hlines=[], vlines=[dict(x=1.0, label="드레인")], notes=[],
        caption="모든 곡선은 EDS 전단이 드레인(x/L = 1)에 오도록 맞췄다. 확산 지배(Pe ≲ 1)는 드레인 쪽으로 완만히 감소하고, "
                "표류 지배(Pe ≫ 1)는 평탄하다가 끝에서 급격히 끊긴다. TEM의 '드레인 쪽으로 갈수록 얇아짐'은 확산 지배에 해당한다.")


def fig_B3(n=300, seed=1):
    rng = np.random.default_rng(seed)
    pts, stats = [], {}
    for mode in ("HBM", "CDM"):
        ok = melt = vapn = 0
        for _ in range(n):
            a = 10 ** rng.uniform(math.log10(20e-7), math.log10(200e-7))
            f = 10 ** rng.uniform(math.log10(1e-3), math.log10(0.2))
            p = dict(M.BASE, a=a, V_hold=rng.uniform(3, 7), Zstar=rng.uniform(1, 10),
                     D_liq=10 ** rng.uniform(math.log10(1e-4), math.log10(4e-4)))
            r = M.simulate(mode, I_f_pk=f * M.MODES[mode]["I_pk"], p=p)
            Dt, X = r["Dt"][-1], r["X"][-1]
            if Dt <= 0:
                continue
            melt += 1
            Pe = X / (2 * math.sqrt(Dt))
            fr = min(r["front"] * 1e7, 1000.0)
            vap = bool(r["vapor"])
            vapn += vap
            good = fr >= L_SD and Pe <= 1.0 and not vap
            ok += int(bool(good))
            pts.append(dict(key=mode, x=max(Pe, 1e-3), y=max(fr, 1.0), hollow=vap))
        stats[mode] = dict(n=n, melt=melt, ok=ok, vapor=vapn)
    return dict(
        title="가정값 민감도: 드레인 도달 & 테이퍼를 만족하는 조건", xlabel="Péclet number  X / 2√(Dt)",
        ylabel="Final Co front (nm)", xlog=True, ylog=True, xlim=[1e-3, 100], ylim=[1, 1000],
        series=[], points=pts,
        legend_items=[dict(name="HBM 2 kV", key="HBM", color="#1f5fbf"), dict(name="CDM 500 V", key="CDM", color="#d9480f")],
        rects=[dict(x0=1e-3, x1=1.0, y0=L_SD, y1=1000, label="관찰과 일치 (도달 & 테이퍼)", color="#2b8a3e")],
        hspans=[], hlines=[dict(y=L_SD, label=f"드레인 {L_SD:.0f} nm")], vlines=[dict(x=1.0, label="Pe = 1")],
        notes=[f"HBM: 일치 {stats['HBM']['ok']} / 용융 {stats['HBM']['melt']} (기화 {stats['HBM']['vapor']})",
               f"CDM: 일치 {stats['CDM']['ok']} / 용융 {stats['CDM']['melt']} (기화 {stats['CDM']['vapor']})"],
        caption=f"반지름 20–200 nm, 분담 0.1–20 %, V_hold 3–7 V, Z* 1–10, D_liq 1.0–4.0e-4 cm²/s를 무작위로 {n}회씩 추출했다. "
                "점 하나가 가정 조합 하나다. 속이 빈 점은 최고 온도가 Si 끓는점(3538 K)을 넘는 경우로, void가 예상되어 '일치'에서 뺐다.",
        stats=stats)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    path = os.path.join(out, "results.json")
    R = json.load(open(path, encoding="utf-8"))
    R["figs"]["B1"], R["figs"]["B2"], R["figs"]["B3"] = fig_B1(), fig_B2(), fig_B3()
    json.dump(R, open(path, "w", encoding="utf-8"), ensure_ascii=False, default=float)
    print("B1 at L_SD:", R["figs"]["B1"]["at"])
    print("B3 stats:", R["figs"]["B3"]["stats"])
