#!/usr/bin/env python3
"""
ESD(HBM) 전류 → 필라멘트 발열 → 온도 → Co 이동(확산 + 전자풍 표류) 1차 모델
대상: DRAM 주변회로 NMOS, 소스 CoSi2 / W contact

계산 흐름
  1) HBM 전류 파형 I_HBM(t) [JS-001 RC 모델], 필라멘트 분담분 I_f = f * I_HBM
  2) 발열 P(t) = I_f(t) * V_hold  (snapback 유지 전압)
  3) 온도: 반무한 Si 표면의 반구형 열원(반지름 a)의 계단 응답
        G(t) = erfc(a / (2*sqrt(alpha*t))) / (2*pi*k0*a)          [Carslaw & Jaeger]
     Duhamel 적분 U(t) = T0 + sum dP(tau) * G(t - tau)
     k(T)의 온도 의존성은 Kirchhoff 변환으로 반영: k(T) = k0 (T0/T)^n
        T = T0 * [1 - (n-1)(U-T0)/T0]^(-1/(n-1))      (고상, T <= T_mp)
        T = T_mp + (U - U_mp) * k0 / k_liq              (액상; 잠열 무시 → T를 높게 잡음)
  4) Co 이동
     고상: D_s = D0 exp(-Ea/kT),  용해도 C_s = C0 exp(-dH/kT)
           L_s = 2 sqrt(∫ D_s dt)   ※ 이동 가능한 양은 C_s로 제한(EDS 한계보다 훨씬 작음)
     액상: T >= T_eu (CoSi2/Si 공정점)일 때만
           L_diff = 2 sqrt(∫ D_l dt)
           x_drift = ∫ v dt,  v = D_l * Z* * E / (kT/q),  E = rho_liq * J,  J = I_f / (pi a^2)

────────────────────────────────────────────────────────────────────────────
파라미터 출처   [V] 원문 서지 확인   [P] 2차 문헌으로만 확인   [U] 미확인 → 원문 대조 필요
                [A] 가정(모델 입력), 데이터 없음
────────────────────────────────────────────────────────────────────────────
HBM 파형       R=1500 Ω, C=100 pF, tr 2–10 ns, td 130–170 ns
               ANSI/ESDA/JEDEC JS-001 (HBM test standard)                     [V]
Wunsch–Bell    D.C. Wunsch, R.R. Bell, IEEE Trans. Nucl. Sci. 15(6), 244 (1968),
               doi:10.1109/TNS.1968.4325054 (펄스 발열 파괴 모델의 기원)        [V]
열원 해        H.S. Carslaw, J.C. Jaeger, "Conduction of Heat in Solids",
               2nd ed., Oxford (1959), 연속 점열원/구형열원 해                   [V: 교과서]
k(T) of Si     C.J. Glassbrenner, G.A. Slack, Phys. Rev. 134, A1058 (1964)       [V]
               k0=1.48 W/cm·K @300 K, n=1.3은 이 데이터를 근사한 멱함수 fit(±20%) [A]
k_liq of Si    0.56 W/cm·K — Yamasue et al., J. Cryst. Growth 234, 121 (2002)  [U]
T_mp (Si)      1687 K (1414 °C) — CRC Handbook; Sasaki et al. 응고점 ≈1415 °C   [V]
rho_liq (Si)   72 µΩ·cm @ 응고점 — H. Sasaki et al., Jpn. J. Appl. Phys. 34,
               3426 (1995), doi:10.1143/JJAP.34.3426                             [P: 초록]
T_eu           CoSi2+(Si) 공정점 1259 °C (1532 K), 77.5 at% Si
               조성: K. Ishida, T. Nishizawa, M.E. Schlesinger, J. Phase Equilib.
               12, 578 (1991) [V];  온도 1259 °C: US Patent 4,755,256 [P]
D0, Ea (Co,i)  9.2e-4 cm²/s, 0.43 eV — R. Utzig, J. Appl. Phys. 65, 3868 (1989);
               A.A. Istratov, E.R. Weber, Appl. Phys. A 66, 123 (1998) 인용      [U]
dH (Co 용해도) ≈2.8 eV — H. Wiehl, U. Herpers, E. Weber (1982), 3d 금속 공통값    [P]
C0 (Co 용해도) 4.8e25 cm⁻³ — E.R. Weber, Appl. Phys. A 30, 1 (1983)             [U]
D_liq          1e-4 cm²/s — Si 융액 내 불순물 확산 1e-4~5e-4 cm²/s 범위
               (H. Kodera, Jpn. J. Appl. Phys. 2, 212 (1963), 도펀트 기준);
               Co 고유값은 데이터 없음                                          [U]/[A]
Z* (Co in liq.)  데이터 없음 → 1, 5, 10 스윕                                      [A]
V_hold         5 V — 실리사이드 NMOS snapback 유지 전압 3–6 V 대역
               (A. Amerasekera, C. Duvvury, "ESD in Silicon ICs", 2nd ed., Wiley 2002) [A]
a, f           필라멘트 반지름 50 nm, HBM 전류 중 필라멘트 분담 0.3 %             [A]
────────────────────────────────────────────────────────────────────────────
주의: 잠열·용융 풀 확장·전류 재분배 무시. 결과는 '자릿수' 판단용.
"""
import math
import numpy as np
import matplotlib.pyplot as plt

KB = 8.617333e-5  # eV/K

PAR = dict(
    # HBM
    V_hbm=2000.0, R_hbm=1500.0, tau_r=2e-9, tau_d=150e-9, f_fil=0.003,
    # 소자/열
    V_hold=5.0, a=50e-7, T0=300.0, k0=1.48, n_k=1.3, alpha=0.3, k_liq=0.56,
    T_mp=1687.0, T_eu=1532.0, rho_liq=72e-6,
    # Co
    D0=9.2e-4, Ea=0.43, C0=4.8e25, dH=2.8, D_liq=1e-4, Zstar=5.0,
    C_eds=5e20,  # EDS 검출 한계 ~1 at% (Si 원자밀도 5e22 cm⁻³ 기준)
    # 시간
    t_end=500e-9, dt=0.05e-9,
)

_erfc = np.frompyfunc(math.erfc, 1, 1)


def hbm_current(t, p):
    """JS-001 RC 방전 근사: 이중지수, 피크 = V/R."""
    w = (1 - np.exp(-t / p["tau_r"])) * np.exp(-t / p["tau_d"])
    return p["V_hbm"] / p["R_hbm"] * w / w.max()


def temperature(P, t, p):
    a, al, k0, T0, n = p["a"], p["alpha"], p["k0"], p["T0"], p["n_k"]
    tt = np.maximum(t, 1e-18)
    G = _erfc(a / (2 * np.sqrt(al * tt))).astype(float) / (2 * math.pi * k0 * a)
    G[0] = 0.0
    dP = np.diff(P, prepend=0.0)
    U = T0 + np.convolve(dP, G)[: len(t)]               # 선형화 온도 (Kirchhoff)
    m = n - 1
    U_mp = T0 + T0 / m * (1 - (T0 / p["T_mp"]) ** m)    # T = T_mp 에 해당하는 U
    T = np.empty_like(U)
    sol = U <= U_mp
    T[sol] = T0 * (1 - m * (U[sol] - T0) / T0) ** (-1 / m)
    T[~sol] = p["T_mp"] + (U[~sol] - U_mp) * k0 / p["k_liq"]
    return T


def simulate(p):
    t = np.arange(0, p["t_end"], p["dt"])
    I = p["f_fil"] * hbm_current(t, p)
    P = I * p["V_hold"]
    T = temperature(P, t, p)
    kT = KB * T
    liq = T >= p["T_eu"]
    D_s = p["D0"] * np.exp(-p["Ea"] / kT)
    C_s = p["C0"] * np.exp(-p["dH"] / kT)
    D_l = np.where(liq, p["D_liq"], 0.0)
    J = I / (math.pi * p["a"] ** 2)
    E = p["rho_liq"] * J
    v = D_l * p["Zstar"] * E / kT                     # kT[eV] = kT/q [V]
    dt = p["dt"]
    L_s = 2 * np.sqrt(np.cumsum(D_s) * dt)
    L_l = 2 * np.sqrt(np.cumsum(D_l) * dt)
    x_d = np.cumsum(v) * dt
    return dict(t=t, I=I, P=P, T=T, liq=liq, D_s=D_s, C_s=C_s, D_l=D_l,
                J=J, E=E, v=v, L_s=L_s, L_l=L_l, x_d=x_d)


def main():
    p = PAR
    r = simulate(p)
    ns, nm = 1e9, 1e7
    t = r["t"] * ns

    fig, ax = plt.subplots(2, 3, figsize=(16, 9.2))
    fig.suptitle(f"ESD (HBM {p['V_hbm']/1e3:.1f} kV) → filament heating → Co transport   "
                 f"[a={p['a']*nm:.0f} nm, f={p['f_fil']*100:.1f}%, V_hold={p['V_hold']:.0f} V, Z*={p['Zstar']:.0f}]",
                 fontsize=12)

    # (a) 전류·전력
    a0 = ax[0, 0]
    a0.plot(t, r["I"] * 1e3, c="C0", label="I_filament")
    a0.set(xlabel="t (ns)", ylabel="I_filament (mA)", title="(a) Current & power")
    a0b = a0.twinx()
    a0b.plot(t, r["P"] * 1e3, c="C3", ls="--", label="P = I·V_hold")
    a0b.set_ylabel("P (mW)", color="C3")
    a0.text(0.97, 0.95, f"J_peak = {r['J'].max():.1e} A/cm²\nE_peak(liq) = {(r['E'].max()):.1e} V/cm",
            transform=a0.transAxes, ha="right", va="top", fontsize=9)

    # (b) 온도
    a1 = ax[0, 1]
    a1.plot(t, r["T"], c="C1")
    a1.axhline(p["T_eu"], c="m", ls="--", lw=1, label="CoSi₂/Si eutectic 1532 K")
    a1.axhline(p["T_mp"], c="k", ls=":", lw=1, label="Si m.p. 1687 K")
    a1.fill_between(t, 0, 1, where=r["liq"], color="orange", alpha=.15,
                    transform=a1.get_xaxis_transform(), label="liquid window")
    a1.set(xlabel="t (ns)", ylabel="T (K)", title="(b) Hot-spot temperature")
    a1.legend(fontsize=8, loc="upper right")

    # (c) 확산계수·용해도
    a2 = ax[0, 2]
    a2.semilogy(t, r["D_s"], c="C2", label="D_s (Co_i, solid)")
    a2.semilogy(t, np.where(r["liq"], r["D_l"], np.nan), c="C1", lw=3, label="D_liq")
    a2.set(xlabel="t (ns)", ylabel="D (cm²/s)", title="(c) Diffusivity & Co solubility")
    a2b = a2.twinx()
    a2b.semilogy(t, r["C_s"], c="gray", ls="--", label="C_s (Co in solid Si)")
    a2b.axhline(p["C_eds"], c="r", ls=":", lw=1)
    a2b.text(t[-1], p["C_eds"] * 1.4, "EDS limit ~1 at%", color="r", ha="right", fontsize=8)
    a2b.set_ylabel("C_s (cm⁻³)", color="gray")
    a2b.set_ylim(1e8, 1e22)
    h1, l1 = a2.get_legend_handles_labels(); h2, l2 = a2b.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, fontsize=8, loc="center right")

    # (d) 누적 이동 거리
    a3 = ax[1, 0]
    a3.plot(t, r["L_s"] * nm, c="C2", label="solid: 2√∫D_s dt  (trace only, ≤C_s)")
    a3.plot(t, r["L_l"] * nm, c="C1", label="liquid diffusion: 2√∫D_l dt")
    a3.plot(t, r["x_d"] * nm, c="C3", label="liquid EM drift: ∫v dt")
    a3.plot(t, (r["L_l"] + r["x_d"]) * nm, c="k", lw=2, label="liquid total (EDS-visible)")
    a3.axhspan(30, 60, color="b", alpha=.07)
    a3.text(2, 45, "S→gate / S→D span", fontsize=8, color="b", va="center")
    a3.set(xlabel="t (ns)", ylabel="distance (nm)", title="(d) Cumulative Co transport")
    a3.legend(fontsize=8, loc="upper left")

    # (e) HBM 전압 스윕
    a4 = ax[1, 1]
    Vs = np.linspace(250, 4000, 31)
    for Z, c in [(1, "C0"), (5, "C3"), (10, "C4")]:
        out = [simulate({**p, "V_hbm": V, "Zstar": Z}) for V in Vs]
        a4.plot(Vs / 1e3, [(o["L_l"][-1] + o["x_d"][-1]) * nm for o in out], c=c, label=f"liquid total, Z*={Z}")
    outS = [simulate({**p, "V_hbm": V}) for V in Vs]
    a4.plot(Vs / 1e3, [o["L_s"][-1] * nm for o in outS], c="C2", ls="--", label="solid (trace)")
    a4.axhspan(30, 60, color="b", alpha=.07)
    a4.set(xlabel="HBM voltage (kV)", ylabel="final distance (nm)", title="(e) Distance vs ESD level",
           yscale="symlog")
    a4.legend(fontsize=8, loc="upper left")

    # (f) Arrhenius
    a5 = ax[1, 2]
    Tg = np.linspace(300, 1800, 400)
    a5.semilogy(1e3 / Tg, p["D0"] * np.exp(-p["Ea"] / (KB * Tg)), c="C2", label=f"D_s: Ea={p['Ea']} eV")
    flux = p["D0"] * p["C0"] * np.exp(-(p["Ea"] + p["dH"]) / (KB * Tg))
    a5.semilogy(1e3 / Tg, flux / p["C_eds"], c="C2", ls="--",
                label=f"D_s·C_s/C_EDS: Ea_eff={p['Ea']+p['dH']:.2f} eV")
    a5.axhline(p["D_liq"], c="C1", lw=3, label="D_liq (T>T_eu)")
    a5.axvspan(1e3 / p["T_mp"], 1e3 / p["T_eu"], color="orange", alpha=.2, label="eutectic → Si m.p.")
    a5.axvline(1e3 / 358, c="gray", ls=":", lw=1); a5.text(1e3 / 358, 1e-25, " 85°C", fontsize=8)
    need = (40e-7) ** 2 / (4 * 100e-9)
    a5.axhline(need, c="r", ls=":", lw=1)
    a5.text(1.0, need * 1e-3, "D needed: 40 nm in 100 ns", color="r", fontsize=8)
    a5.set(xlabel="1000/T (1/K)", ylabel="D or D_eff (cm²/s)", title="(f) Arrhenius view", ylim=(1e-40, 1e-2))
    a5.legend(fontsize=8, loc="lower left")

    for a_ in ax.flat:
        a_.grid(alpha=.3)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    out = "esd_co_diffusion.png"
    fig.savefig(out, dpi=150)

    T_pk = r["T"].max()
    t_liq = r["liq"].sum() * p["dt"] * ns
    print(f"T_peak={T_pk:.0f} K, liquid time={t_liq:.1f} ns, J_peak={r['J'].max():.2e} A/cm^2")
    print(f"solid L={r['L_s'][-1]*nm:.1f} nm (C_s,max={r['C_s'].max():.1e} cm^-3)")
    print(f"liquid diff={r['L_l'][-1]*nm:.1f} nm, drift={r['x_d'][-1]*nm:.1f} nm  → saved {out}")


if __name__ == "__main__":
    main()
