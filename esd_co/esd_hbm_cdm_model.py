#!/usr/bin/env python3
"""
HBM vs CDM: ESD 전류 → 필라멘트 발열 → 액상 Co 이동(확산 + 전자풍 표류) 비교 모델
대상: DRAM 주변회로 NMOS, 소스 CoSi2 → 게이트 산화막 아래 채널 → 드레인

계산 흐름
 1) 펄스 전류 (이중지수 근사)
      HBM : JS-001, 피크 V/1500 Ω, τr 2 ns, τd 150 ns
      CDM : JS-002, 500 V 소형 검증모듈 피크 약 8.3 A, FWHM ≥ 0.5 ns → τr 0.1 ns, τd 0.45 ns (FWHM ≈ 0.55 ns)
    필라멘트 분담 I_f = f · I_pulse,  발열 P = I_f · V_hold
 2) 온도: 반무한 Si 표면 반구 열원(반지름 a)의 계단 응답 (Carslaw & Jaeger)
      G(t) = erfc(a / 2√(αt)) / (2π k0 a),  U(t) = T0 + Σ dP(τ) G(t−τ)   (Duhamel)
    k(T) = k0 (T0/T)^n 을 Kirchhoff 변환으로 반영, 액상은 k_liq (잠열 무시 → T 과대평가)
 3) Co 이동: T ≥ T_eu(CoSi2/Si 공정점)일 때만 액상 이동
      Dt(t) = ∫ D_liq dt,   X(t) = ∫ v dt,   v = D_liq · Z* · E / (kT/q),   E = ρ_liq · J,   J = I_f / (π a²)
    소스 CoSi2 경계(x=0)를 일정 농도원으로 둔 이류-확산 해:
      C/C0 = ½[erfc((x−X)/2√Dt) + exp(Xx/Dt)·erfc((x+X)/2√Dt)]
    EDS 가시 전단 = C/C0 = c_eds (≈1 at% / 33 at%) 위치
 4) 고상 확산은 Co 용해도(≲10¹⁷ cm⁻³)로 EDS 한계 미만 → 모델에서 제외

파라미터 출처 등급: [V] 원문 서지 확인 [P] 2차 문헌 확인 [U] 미확인 [A] 가정
 JS-001 HBM 파형 (ANSI/ESDA/JEDEC JS-001)                                   [V]
 JS-002 CDM: FWHM 최소 500 ps (ADI Analog Dialogue, JS-002 해설) [P];
   500 V 소형 검증모듈 피크 약 8.3 A (Industry Council on ESD, White Paper 2 rev3.0, 2021) [P]
 Wunsch & Bell, IEEE TNS 15, 244 (1968) — 펄스 발열 파괴 모델                [V]
 Carslaw & Jaeger, Conduction of Heat in Solids (1959) — 열원 해              [V]
 k(T): Glassbrenner & Slack, Phys. Rev. 134, A1058 (1964); n=1.3 멱함수 근사   [V]/[A]
 k_liq 0.56 W/cm·K: Yamasue et al., J. Cryst. Growth (2002)                   [U]
 T_mp 1687 K, Si 끓는점 T_b 3538 K (3265 °C): CRC Handbook                          [V]
   (상한 전 온도가 T_b를 넘으면 기화 → void 예상으로 판정)
 ρ_liq 72 µΩ·cm: Sasaki et al., JJAP 34, 3426 (1995)                           [P]
 T_eu 1532 K(1259 °C), 77.5 at% Si: Ishida et al., J. Phase Equilib. 12, 578 (1991)
   (조성 [V], 온도는 US 4,755,256 [P])
 D_liq: Si 융액 내 불순물 측정값 1.5e-4–3.9e-4 cm²/s
   (B 1.46e-8 m²/s, P 2.8–3.9e-8 m²/s @1450–1550 °C: Metall. Mater. Trans. B (2025),
   doi:10.1007/s11663-025-03511-0 [P]; Kodera, JJAP 2, 212 (1963) [V]; Garandet 재평가 [P])
   Co 고유값은 없음 → 기본 1e-4, 민감도 스윕 1e-4–4e-4
 Z*, a, f, V_hold, L_SD: 데이터 없음 → 가정, 실측/설계값으로 교체               [A]
"""
import json
import math
import numpy as np

KB = 8.617333e-5  # eV/K

BASE = dict(
    T0=300.0, k0=1.48, n_k=1.3, alpha=0.3, k_liq=0.56, T_mp=1687.0, T_eu=1532.0,
    T_cap=3000.0, T_boil=3538.0, rho_liq=72e-6, D_liq=1e-4, Zstar=5.0, a=50e-7, V_hold=5.0,
    c_eds=0.03, L_SD=50.0,  # nm, 소스 CoSi2 끝 ~ 드레인 CoSi2 끝
)
MODES = {
    "HBM": dict(label="HBM 2 kV", I_pk=2000 / 1500, tau_r=2e-9, tau_d=150e-9, t_end=600e-9, dt=50e-12, f=0.005),
    "CDM": dict(label="CDM 500 V", I_pk=8.3, tau_r=0.1e-9, tau_d=0.45e-9, t_end=30e-9, dt=5e-12, f=0.005),
}
_erfc = np.frompyfunc(math.erfc, 1, 1)


def pulse(t, m, I_f_pk):
    w = (1 - np.exp(-t / m["tau_r"])) * np.exp(-t / m["tau_d"])
    return I_f_pk * w / w.max()


def temperature(P, t, p):
    a, k0, T0, n = p["a"], p["k0"], p["T0"], p["n_k"]
    tt = np.maximum(t, 1e-18)
    G = _erfc(a / (2 * np.sqrt(p["alpha"] * tt))).astype(float) / (2 * math.pi * k0 * a)
    G[0] = 0.0
    U = T0 + np.convolve(np.diff(P, prepend=0.0), G)[: len(t)]
    m = n - 1
    U_mp = T0 + T0 / m * (1 - (T0 / p["T_mp"]) ** m)
    T = np.empty_like(U)
    s = U <= U_mp
    T[s] = T0 * (1 - m * (U[s] - T0) / T0) ** (-1 / m)
    T[~s] = p["T_mp"] + (U[~s] - U_mp) * k0 / p["k_liq"]
    temperature.raw_max = float(T.max())  # 상한 적용 전 최고 온도
    return np.minimum(T, p["T_cap"])


def profile(x, Dt, X):
    """C/C0 at x (cm) for constant source at x=0 with drift X and ∫D dt = Dt."""
    if Dt <= 0:
        return 0.0
    s = 2 * math.sqrt(Dt)
    t1 = math.erfc((x - X) / s)
    B = (x + X) / s
    if B < 5:
        t2 = math.exp(X * x / Dt) * math.erfc(B)
    else:  # exp(A)·erfc(B) ≈ exp(-(x-X)²/4Dt)/(B√π)
        t2 = math.exp(-((x - X) ** 2) / (4 * Dt)) / (B * math.sqrt(math.pi))
    return 0.5 * (t1 + t2)


def front(Dt, X, c):
    """EDS 가시 전단 위치 (cm): C/C0 = c."""
    if Dt <= 0:
        return 0.0
    lo, hi = 0.0, 1e-4
    if profile(lo, Dt, X) < c:
        return 0.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if profile(mid, Dt, X) >= c else (lo, mid)
    return lo


def simulate(mode, I_f_pk=None, p=BASE):
    m = MODES[mode]
    if I_f_pk is None:
        I_f_pk = m["f"] * m["I_pk"]
    t = np.arange(0, m["t_end"], m["dt"])
    I = pulse(t, m, I_f_pk)
    P = I * p["V_hold"]
    T = temperature(P, t, p)
    liq = T >= p["T_eu"]
    kT = KB * T
    D = np.where(liq, p["D_liq"], 0.0)
    E = p["rho_liq"] * I / (math.pi * p["a"] ** 2)
    v = D * p["Zstar"] * E / kT
    Dt = np.cumsum(D) * m["dt"]
    X = np.cumsum(v) * m["dt"]
    return dict(t=t, I=I, P=P, T=T, liq=liq, Dt=Dt, X=X, I_f_pk=I_f_pk,
                t_liq=liq.sum() * m["dt"], T_pk=T.max(), T_raw_pk=temperature.raw_max,
                vapor=temperature.raw_max >= p["T_boil"],
                front=front(Dt[-1], X[-1], p["c_eds"]))


def run_all(p=BASE):
    nm = 1e7
    res = {k: simulate(k, p=p) for k in MODES}
    figs = {}
    # F1 파형
    figs["F1"] = dict(
        title="ESD 펄스: 필라멘트 전류", xlabel="Time (ns)", ylabel="Filament current (mA)",
        xlog=True, ylog=False, xlim=[0.01, 1000], ylim=[0, None],
        series=[dict(name=MODES[k]["label"], key=k, x=(res[k]["t"][1:] * 1e9).tolist(),
                     y=(res[k]["I"][1:] * 1e3).tolist()) for k in MODES],
        hlines=[], vlines=[], notes=[],
        caption="CDM은 피크 전류가 크지만 약 1 ns 안에 끝나고, HBM은 약 150 ns 동안 이어진다.")
    # F2 온도
    figs["F2"] = dict(
        title="핫스팟 온도", xlabel="Time (ns)", ylabel="Temperature (K)",
        xlog=True, ylog=False, xlim=[0.01, 1000], ylim=[300, 3200],
        series=[dict(name=MODES[k]["label"], key=k, x=(res[k]["t"][1:] * 1e9).tolist(),
                     y=res[k]["T"][1:].tolist()) for k in MODES],
        hlines=[dict(y=p["T_eu"], label="CoSi₂/Si 공정점 1532 K"), dict(y=p["T_mp"], label="Si 녹는점 1687 K")],
        vlines=[], notes=[f"{MODES[k]['label']}: 액상 {res[k]['t_liq']*1e9:.1f} ns" for k in MODES],
        caption="공정점(1532 K)을 넘는 시간 동안만 Co가 액상으로 이동한다. 3000 K 평탄부는 모델 상한(잠열 무시)이다.")
    # F3 전단 진행
    f3 = []
    for k in MODES:
        r = res[k]
        idx = np.unique(np.geomspace(1, len(r["t"]) - 1, 220).astype(int))
        xx = (r["t"][idx] * 1e9).tolist()
        yy = [front(r["Dt"][i], r["X"][i], p["c_eds"]) * nm for i in idx]
        xx.append(1000.0); yy.append(yy[-1])  # 펄스 후 전단 고정
        f3.append(dict(name=MODES[k]["label"], key=k, x=xx, y=yy))
    figs["F3"] = dict(
        title="Co 전단(EDS 1 at%) 진행", xlabel="Time (ns)", ylabel="Co front from source (nm)",
        xlog=True, ylog=False, xlim=[0.01, 1000], ylim=[0, 120],
        series=f3, hlines=[dict(y=p["L_SD"], label=f"드레인 CoSi₂ 끝 ({p['L_SD']:.0f} nm)")], vlines=[],
        notes=[f"{MODES[k]['label']}: 최종 {res[k]['front']*nm:.0f} nm" for k in MODES],
        caption="Co 전단은 액상 시간 동안만 전진한다. 드레인까지 닿아야 S/D short가 된다.")
    # F4 최종 농도 프로파일
    xs = np.linspace(0, 80, 161)
    f4 = []
    for k in MODES:
        r = res[k]
        f4.append(dict(name=MODES[k]["label"], key=k, x=xs.tolist(),
                       y=[max(profile(x / nm, r["Dt"][-1], r["X"][-1]), 1e-4) for x in xs]))
    figs["F4"] = dict(
        title="펄스 후 Co 농도 프로파일", xlabel="Distance from source CoSi₂ edge (nm)", ylabel="C / C₀",
        xlog=False, ylog=True, xlim=[0, 80], ylim=[1e-3, 1.2],
        series=f4, hlines=[dict(y=p["c_eds"], label="EDS 한계 ~1 at%")],
        vlines=[dict(x=p["L_SD"], label="드레인")], notes=[],
        caption="농도는 소스에서 드레인 쪽으로 단조 감소한다. TEM의 '드레인 쪽으로 갈수록 얇아짐'과 같은 모양이다.")
    # F5 전류 스윕
    Is = np.geomspace(1e-3, 10.0, 41)
    f5, need = [], {}
    for k in MODES:
        ys = [simulate(k, I_f_pk=I, p=p)["front"] * nm for I in Is]
        f5.append(dict(name=MODES[k]["label"], key=k, x=(Is * 1e3).tolist(), y=ys))
        hit = [I for I, y in zip(Is, ys) if y >= p["L_SD"]]
        need[k] = hit[0] if hit else None
    figs["F5"] = dict(
        title="필라멘트 피크 전류 vs Co 도달 거리", xlabel="Filament peak current (mA)", ylabel="Final Co front (nm)",
        xlog=True, ylog=False, xlim=[1, 10000], ylim=[0, 150],
        series=f5, hlines=[dict(y=p["L_SD"], label=f"S/D short 기준 {p['L_SD']:.0f} nm")], vlines=[],
        notes=[f"{MODES[k]['label']}: short 필요 전류 ≥ {need[k]*1e3:.0f} mA" if need[k] else
               f"{MODES[k]['label']}: 10 A 이하에서 short 불가" for k in MODES],
        caption="같은 거리를 옮기려면 CDM은 HBM보다 훨씬 큰 필라멘트 전류가 필요하다.")
    # 반복 펄스: 대표 조건 펄스 N회 누적 (Dt, X 가산 근사)
    nrep = {}
    for k in MODES:
        r = res[k]; N = 1
        while N < 10000 and front(N * r["Dt"][-1], N * r["X"][-1], p["c_eds"]) * nm < p["L_SD"]:
            N += 1
        nrep[k] = N
    summary = {k: dict(label=MODES[k]["label"], I_f_pk_mA=res[k]["I_f_pk"] * 1e3, T_pk=res[k]["T_pk"],
                       t_liq_ns=res[k]["t_liq"] * 1e9, front_nm=res[k]["front"] * nm,
                       diff_nm=2 * math.sqrt(res[k]["Dt"][-1]) * nm, drift_nm=res[k]["X"][-1] * nm,
                       I_need_mA=(need[k] * 1e3 if need[k] else None), N_pulses=nrep[k]) for k in MODES}
    return figs, summary


COLORS = {"HBM": "#1f5fbf", "CDM": "#d9480f"}


def plot_png(fig, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f, ax = plt.subplots(figsize=(6.4, 4.0), dpi=200)
    for s in fig["series"]:
        ax.plot(s["x"], s["y"], color=COLORS[s["key"]], lw=2, label=s["name"].replace("₂", "2"))
    for h in fig["hlines"]:
        ax.axhline(h["y"], color="#666", ls="--", lw=1)
    for v in fig["vlines"]:
        ax.axvline(v["x"], color="#666", ls=":", lw=1)
    if fig["xlog"]:
        ax.set_xscale("log")
    if fig["ylog"]:
        ax.set_yscale("log")
    ax.set_xlim(*fig["xlim"])
    ax.set_ylim(*[v for v in fig["ylim"]])
    ax.set_xlabel(fig["xlabel"]); ax.set_ylabel(fig["ylabel"].replace("₀", "0"))
    ax.grid(alpha=.25); ax.legend(frameon=False, fontsize=9)
    f.tight_layout(); f.savefig(path); plt.close(f)


if __name__ == "__main__":
    import os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(out, exist_ok=True)
    figs, summary = run_all()
    for k, fg in figs.items():
        plot_png(fg, os.path.join(out, f"{k}.png"))
    with open(os.path.join(out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(figs=figs, summary=summary, params=BASE,
                       modes={k: {kk: vv for kk, vv in v.items()} for k, v in MODES.items()}), fh, ensure_ascii=False)
    for k, s in summary.items():
        print(k, {kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in s.items()})
