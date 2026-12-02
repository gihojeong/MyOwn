#!/usr/bin/env python3
"""
results.json(esd_hbm_cdm_model.py 출력) → PPTX(모든 그래프 요소를 개별 도형으로) + DOCX 보고서
실행: python3 esd_hbm_cdm_model.py && python3 make_report.py
"""
import json
import math
import os
import datetime

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from docx import Document
from docx.shared import Pt as DPt, Cm, RGBColor as DRGB
from docx.oxml.ns import qn as dqn

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
R = json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8"))
FIGS, SUM, PAR = R["figs"], R["summary"], R["params"]
FONT = "맑은 고딕"
COL = {"HBM": RGBColor(0x1F, 0x5F, 0xBF), "CDM": RGBColor(0xD9, 0x48, 0x0F)}
INK, MUTE, GRID, REF = RGBColor(0x1A, 0x1F, 0x2B), RGBColor(0x5A, 0x62, 0x75), RGBColor(0xE3, 0xE6, 0xEC), RGBColor(0x6B, 0x72, 0x80)
TODAY = datetime.date.today().isoformat()
H, C = SUM["HBM"], SUM["CDM"]
LSD = PAR["L_SD"]

# ───────────────────────── 공통 문안 ─────────────────────────
OBS = [
    "소스 CoSi₂의 Co가 게이트 산화막 아래 채널을 지나 드레인까지 연속 분포 (TEM 단면)",
    "Co 분포 두께가 드레인 쪽으로 갈수록 얇아짐",
    "Co 분포 영역에 void 없음",
    "전기적으로 S/D short 확인",
    "사람 손 접촉 이력 없음 → HBM 직접 원인 배제",
]
CONC = [
    f"단일 CDM 펄스로는 short 재현이 어렵다: 액상 유지 {C['t_liq_ns']:.1f} ns, Co 전단 {C['front_nm']:.0f} nm < {LSD:.0f} nm. "
    f"한 번에 잇으려면 50 nm 필라멘트 하나에 ≥ {C['I_need_mA']/1e3:.1f} A가 몰려야 하는데, 이 정도 전력이면 기화·void가 예상되어 'void 없음'과 맞지 않는다.",
    f"수십~100 ns 동안 액상이 유지되는 펄스(HBM형)는 필라멘트 {H['I_need_mA']:.0f} mA 이상에서 short를 만든다. "
    f"{H['I_f_pk_mA']:.1f} mA에서 Co 전단 {H['front_nm']:.0f} nm, 농도는 드레인 쪽으로 단조 감소해 TEM의 테이퍼 모양과 일치한다.",
    "사람 손이 배제된 상황에서 긴 펄스의 후보: 대전된 보드·케이블 방전(CBE/CDE), 테스터·핸들러 전원 인가 순간의 EOS, "
    f"또는 CDM 반복(현 조건 약 {C['N_pulses']}회 누적 시 도달, 가산 근사).",
    "결정적 확인: 같은 NMOS에 TLP(100 ns)와 vf-TLP(1–5 ns)를 걸어 Co 분포를 TEM으로 비교한다.",
]
FLOW = ["펄스 전류\nHBM / CDM", "필라멘트 발열\nP = I·V_hold", "핫스팟 온도\nT > 1532 K → 액상", "Co 이동\n확산 + 전자풍"]
EQS = [
    "열:  G(t) = erfc(a / 2√(αt)) / (2πk₀a),   U(t) = T₀ + Σ ΔP(τ)·G(t−τ)   (k(T)는 Kirchhoff 변환)",
    "이동:  Dt = ∫D_liq dt,   X = ∫v dt,   v = D_liq·Z*·ρ_liq·J / (kT/q),   J = I_f / πa²",
    "농도:  C/C₀ = ½[erfc((x−X)/2√Dt) + e^{Xx/Dt}·erfc((x+X)/2√Dt)],   EDS 전단: C/C₀ = 0.03",
]
COND = (f"조건: HBM 2 kV(피크 1.33 A), CDM 500 V(피크 약 5 A, 가정), 필라멘트 분담 0.5 %, 반지름 a = {PAR['a']*1e7:.0f} nm, "
        f"V_hold = {PAR['V_hold']:.0f} V, Z* = {PAR['Zstar']:.0f}, S–D CoSi₂ 간격 {LSD:.0f} nm")
CMP_HEAD = ["항목", "관찰", f"단일 CDM ({C['I_f_pk_mA']:.0f} mA)", f"HBM형 ({H['I_f_pk_mA']:.1f} mA)"]
CMP_ROWS = [
    ["드레인까지 연속 Co", "있음 (short)", f"없음 ({C['front_nm']:.0f} nm)", f"있음 ({H['front_nm']:.0f} nm)"],
    ["드레인 쪽으로 얇아짐", "있음", "급격히 끊김", "완만한 감소 (일치)"],
    ["void", "없음", "short 조건(≥3 A)에선 기화 우려", "액상 이동, void 불필요"],
    ["액상 유지 시간", "–", f"{C['t_liq_ns']:.1f} ns", f"{H['t_liq_ns']:.0f} ns"],
    ["확산 / 표류 거리", "–", f"{C['diff_nm']:.0f} / {C['drift_nm']:.1f} nm", f"{H['diff_nm']:.0f} / {H['drift_nm']:.0f} nm"],
]
SRC_HEAD = ["파라미터", "값", "출처", "등급"]
SRC = [
    ["HBM 파형", "1500 Ω, 100 pF, τd ≈ 150 ns", "ANSI/ESDA/JEDEC JS-001", "V"],
    ["CDM 파형", "피크 약 5 A @500 V, 폭 약 1 ns", "ANSI/ESDA/JEDEC JS-002 (피크값은 표 대조 필요)", "A/U"],
    ["펄스 발열 모델", "–", "Wunsch & Bell, IEEE TNS 15, 244 (1968)", "V"],
    ["열원 해", "반구 열원", "Carslaw & Jaeger, Conduction of Heat in Solids (1959)", "V"],
    ["Si 열전도도 k(T)", "1.48 W/cm·K·(300/T)^1.3", "Glassbrenner & Slack, Phys. Rev. 134, A1058 (1964) + 멱함수 근사", "V/A"],
    ["액상 Si 열전도도", "0.56 W/cm·K", "Yamasue et al., J. Cryst. Growth (2002)", "U"],
    ["Si 녹는점", "1687 K", "CRC Handbook", "V"],
    ["액상 Si 비저항", "72 µΩ·cm", "Sasaki et al., JJAP 34, 3426 (1995)", "P"],
    ["CoSi₂/Si 공정점", "1259 °C, 77.5 at% Si", "Ishida et al., J. Phase Equilib. 12, 578 (1991); US 4,755,256", "V/P"],
    ["액상 Co 확산계수", "1×10⁻⁴ cm²/s", "Kodera, JJAP 2, 212 (1963) 도펀트 값으로 대체", "U"],
    ["Z*, a, 분담 f, V_hold, S–D 간격", "5, 50 nm, 0.5 %, 5 V, 50 nm", "데이터 없음 (설계·실측값으로 교체)", "A"],
]
LIMITS = [
    "잠열·기화 무시 → 고전력에서 온도 과대평가 (3000 K 상한).",
    "용융 영역의 크기 변화, 전류 재분배, 대류·분출(유동) 이동은 넣지 않음.",
    "액상 Co 확산계수와 Z*는 실측값 없음 → 결론은 자릿수 수준.",
    "반복 펄스는 Dt, X 단순 가산 근사 (재응고 중 석출·재용해 무시).",
]
GRADE = "등급: V 원문 서지 확인 · P 2차 문헌으로만 확인 · U 미확인(원문 대조 필요) · A 가정"


# ───────────────────────── PPTX ─────────────────────────
def set_font(run, size, bold=False, color=INK):
    f = run.font
    f.size, f.bold, f.name = Pt(size), bold, FONT
    f.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {})
            rPr.append(el)
        el.set("typeface", FONT)


def tb(sl, x, y, w, h, text, size=14, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, name=None):
    s = sl.shapes.add_textbox(Emu(int(x)), Emu(int(y)), Emu(int(w)), Emu(int(h)))
    tf = s.text_frame
    tf.word_wrap, tf.vertical_anchor = True, anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        set_font(p.add_run(), size, bold, color)
        p.runs[0].text = line
    if name:
        s.name = name
    return s


def ln(sl, x1, y1, x2, y2, color=REF, w=1.0, dash=None, name=None):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(int(x1)), Emu(int(y1)), Emu(int(x2)), Emu(int(y2)))
    c.line.color.rgb, c.line.width = color, Pt(w)
    if dash:
        c.line.dash_style = dash
    try:
        c.shadow.inherit = False
    except AttributeError:
        pass
    if name:
        c.name = name
    return c


def nice_ticks(lo, hi, n=5):
    span = hi - lo
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=mag * 10)
    t0 = math.ceil(lo / step) * step
    return [round(t0 + i * step, 10) for i in range(int((hi - t0) / step + 1e-9) + 1)]


def fmt(v):
    if v == 0:
        return "0"
    if abs(v) >= 1:
        return f"{v:g}"
    return f"{v:g}"


def chart(sl, fg, X0, Y0, W, Hh, legend="tr"):
    """그래프 한 장을 개별 도형으로 그린다. (X0,Y0,W,Hh): 전체 영역 EMU."""
    xl, yl = fg["xlim"], list(fg["ylim"])
    if yl[1] is None:
        yl[1] = max(max(s["y"]) for s in fg["series"]) * 1.15
    L, Rm, T, B = Inches(1.0), Inches(0.2), Inches(0.2), Inches(0.75)
    px0, py0, pw, ph = X0 + L, Y0 + T, W - L - Rm, Hh - T - B

    def mx(v):
        if fg["xlog"]:
            return px0 + pw * (math.log10(v) - math.log10(xl[0])) / (math.log10(xl[1]) - math.log10(xl[0]))
        return px0 + pw * (v - xl[0]) / (xl[1] - xl[0])

    def my(v):
        if fg["ylog"]:
            return py0 + ph * (1 - (math.log10(v) - math.log10(yl[0])) / (math.log10(yl[1]) - math.log10(yl[0])))
        return py0 + ph * (1 - (v - yl[0]) / (yl[1] - yl[0]))

    xt = ([10 ** e for e in range(math.ceil(math.log10(xl[0])), math.floor(math.log10(xl[1])) + 1)]
          if fg["xlog"] else nice_ticks(*xl))
    yt = ([10 ** e for e in range(math.ceil(math.log10(yl[0])), math.floor(math.log10(yl[1])) + 1)]
          if fg["ylog"] else nice_ticks(*yl))
    tick = Inches(0.06)
    for v in xt:  # 세로 격자 + 눈금 + 라벨
        x = mx(v)
        ln(sl, x, py0, x, py0 + ph, GRID, 0.75, name=f"grid_x_{fmt(v)}")
        ln(sl, x, py0 + ph, x, py0 + ph + tick, INK, 1, name=f"tick_x_{fmt(v)}")
        tb(sl, x - Inches(0.5), py0 + ph + Inches(0.08), Inches(1.0), Inches(0.25), fmt(v), 12, color=MUTE,
           align=PP_ALIGN.CENTER, name=f"ticklabel_x_{fmt(v)}")
    for v in yt:
        y = my(v)
        ln(sl, px0, y, px0 + pw, y, GRID, 0.75, name=f"grid_y_{fmt(v)}")
        ln(sl, px0 - tick, y, px0, y, INK, 1, name=f"tick_y_{fmt(v)}")
        tb(sl, px0 - Inches(0.9), y - Inches(0.12), Inches(0.8), Inches(0.25), fmt(v), 12, color=MUTE,
           align=PP_ALIGN.RIGHT, name=f"ticklabel_y_{fmt(v)}")
    ln(sl, px0, py0 + ph, px0 + pw, py0 + ph, INK, 1.25, name="axis_x")
    ln(sl, px0, py0, px0, py0 + ph, INK, 1.25, name="axis_y")
    tb(sl, px0, py0 + ph + Inches(0.4), pw, Inches(0.3), fg["xlabel"], 13, color=INK, align=PP_ALIGN.CENTER, name="axis_title_x")
    yt_box = tb(sl, X0 - Inches(1.05), py0 + ph / 2 - Inches(0.16), ph, Inches(0.32), fg["ylabel"], 13,
                align=PP_ALIGN.CENTER, name="axis_title_y")
    yt_box.left = Emu(int(X0 + Inches(0.15) - ph / 2))
    yt_box.rotation = 270
    # 기준선
    for i, h in enumerate(fg["hlines"]):
        y = my(h["y"])
        ln(sl, px0, y, px0 + pw, y, REF, 1.25, MSO_LINE_DASH_STYLE.DASH, name=f"ref_h_{i}")
        dy = -Inches(0.27) if i == len(fg["hlines"]) - 1 else Inches(0.04)
        tb(sl, px0 + Inches(0.08), y + dy, Inches(3.2), Inches(0.24), h["label"], 11, color=REF, name=f"ref_h_label_{i}")
    for i, v in enumerate(fg["vlines"]):
        x = mx(v["x"])
        ln(sl, x, py0, x, py0 + ph, REF, 1.25, MSO_LINE_DASH_STYLE.ROUND_DOT, name=f"ref_v_{i}")
        tb(sl, x + Inches(0.06), py0 + Inches(0.05), Inches(1.0), Inches(0.24), v["label"], 11, color=REF, name=f"ref_v_label_{i}")
    # 데이터 곡선 (freeform, 축 범위로 클리핑)
    for s in fg["series"]:
        pts = []
        for xv, yv in zip(s["x"], s["y"]):
            if xv < xl[0] or xv > xl[1] or (fg["xlog"] and xv <= 0):
                continue
            yv = min(max(yv, yl[0]), yl[1])
            pts.append((int(mx(xv)), int(my(yv))))
        thin, mind = [pts[0]] if pts else [], Inches(0.015)
        for q in pts[1:]:
            if math.hypot(q[0] - thin[-1][0], q[1] - thin[-1][1]) >= mind:
                thin.append(q)
        if pts and thin[-1] != pts[-1]:
            thin.append(pts[-1])
        pts = thin
        if len(pts) < 2:
            continue
        fb = sl.shapes.build_freeform(pts[0][0], pts[0][1], scale=1.0)
        fb.add_line_segments(pts[1:], close=False)
        shp = fb.convert_to_shape()
        shp.fill.background()
        shp.shadow.inherit = False
        shp.line.color.rgb, shp.line.width = COL[s["key"]], Pt(2.5)
        shp.name = f"series_{s['key']}"
    # 범례 (선 + 글자 각각)
    lx = px0 + pw - Inches(1.9) if legend == "tr" else px0 + Inches(0.2)
    ly = py0 + Inches(0.12)
    for i, s in enumerate(fg["series"]):
        y = ly + i * Inches(0.3)
        ln(sl, lx, y + Inches(0.12), lx + Inches(0.4), y + Inches(0.12), COL[s["key"]], 2.5, name=f"legend_line_{s['key']}")
        tb(sl, lx + Inches(0.48), y, Inches(1.4), Inches(0.26), s["name"], 12, name=f"legend_text_{s['key']}")


def slide_title(sl, text, sub=None):
    tb(sl, Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.6), text, 26, True, name="title")
    if sub:
        tb(sl, Inches(0.6), Inches(0.95), Inches(12.1), Inches(0.35), sub, 13, color=MUTE, name="subtitle")


def table(sl, head, rows, x, y, w, colw, size=12):
    t = sl.shapes.add_table(len(rows) + 1, len(head), Emu(int(x)), Emu(int(y)), Emu(int(w)), Inches(0.4 * (len(rows) + 1))).table
    for j, cw in enumerate(colw):
        t.columns[j].width = Emu(int(w * cw))
    for i, row in enumerate([head] + rows):
        for j, v in enumerate(row):
            cell = t.cell(i, j)
            cell.text = ""
            r = cell.text_frame.paragraphs[0].add_run()
            r.text = str(v)
            set_font(r, size, i == 0, RGBColor(0xFF, 0xFF, 0xFF) if i == 0 else INK)
            cell.margin_left = cell.margin_right = Inches(0.06)
    return t


def make_pptx(path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    sl = prs.slides.add_slide(blank)  # 1 표지
    tb(sl, Inches(0.8), Inches(2.3), Inches(11.7), Inches(1.2), "ESD에 의한 Co 확산 검토: HBM vs CDM", 36, True, name="title")
    tb(sl, Inches(0.8), Inches(3.5), Inches(11.7), Inches(0.5), "H1c DRAM 주변회로 NMOS · 소스 CoSi₂ → 드레인 S/D short", 18, color=MUTE, name="subtitle")
    tb(sl, Inches(0.8), Inches(4.2), Inches(11.7), Inches(0.4), TODAY, 14, color=MUTE, name="date")

    sl = prs.slides.add_slide(blank)  # 2 관찰과 결론
    slide_title(sl, "요약: 단일 CDM보다 수십 ns 이상 액상이 유지된 펄스가 관찰과 맞는다")
    tb(sl, Inches(0.6), Inches(1.5), Inches(5.6), Inches(0.4), "관찰 (TEM · 전기)", 16, True, name="obs_head")
    for i, o in enumerate(OBS):
        tb(sl, Inches(0.6), Inches(2.0 + i * 0.85), Inches(5.6), Inches(0.8), "• " + o, 14, name=f"obs_{i}")
    tb(sl, Inches(6.7), Inches(1.5), Inches(6.0), Inches(0.4), "모델 결론", 16, True, name="conc_head")
    for i, c in enumerate(CONC):
        tb(sl, Inches(6.7), Inches(2.0 + i * 1.25), Inches(6.0), Inches(1.2), f"{i+1}. " + c, 13, name=f"conc_{i}")

    sl = prs.slides.add_slide(blank)  # 3 모델
    slide_title(sl, "모델: 전류 → 발열 → 액상 → Co 이동", COND)
    bw, bh, gap = Inches(2.6), Inches(1.2), Inches(0.5)
    for i, t in enumerate(FLOW):
        x = Inches(0.8) + i * (bw + gap)
        b = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.9), bw, bh)
        b.fill.solid(); b.fill.fore_color.rgb = RGBColor(0xEE, 0xF2, 0xFA); b.line.color.rgb = RGBColor(0x9A, 0xA8, 0xC4)
        b.name = f"flow_box_{i}"
        tb(sl, x, Inches(1.9), bw, bh, t, 15, True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, name=f"flow_text_{i}")
        if i < len(FLOW) - 1:
            a = sl.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, x + bw + Inches(0.08), Inches(2.35), gap - Inches(0.16), Inches(0.3))
            a.fill.solid(); a.fill.fore_color.rgb = REF; a.line.fill.background(); a.name = f"flow_arrow_{i}"
    for i, e in enumerate(EQS):
        tb(sl, Inches(0.8), Inches(3.6 + i * 0.6), Inches(11.8), Inches(0.5), e, 14, name=f"eq_{i}")
    tb(sl, Inches(0.8), Inches(5.6), Inches(11.8), Inches(1.2),
       "고상 확산은 Co 용해도(≲10¹⁷ cm⁻³)가 EDS 한계(~5×10²⁰ cm⁻³)보다 1000배 이상 낮아 제외했다.\n"
       "EDS 전단 기준 C/C₀ = 0.03 은 CoSi₂의 Co 33 at% 대비 1 at%에 해당한다.", 13, color=MUTE, name="note")

    order = ["F5", "F3", "F4", "F2", "F1"]
    heads = {
        "F5": f"short에 필요한 필라멘트 전류: CDM이 HBM형의 약 {C['I_need_mA']/H['I_need_mA']:.0f}배",
        "F3": f"CDM은 {C['front_nm']:.0f} nm에서 멈추고, HBM형은 드레인({LSD:.0f} nm)을 넘는다",
        "F4": "HBM형 Co 분포는 드레인 쪽으로 완만히 얇아진다 (TEM과 일치)",
        "F2": f"액상 유지: CDM {C['t_liq_ns']:.1f} ns vs HBM {H['t_liq_ns']:.0f} ns",
        "F1": "CDM은 피크가 크지만 약 1 ns, HBM은 약 150 ns 지속",
    }
    for k in order:
        fg = FIGS[k]
        sl = prs.slides.add_slide(blank)
        slide_title(sl, heads[k], fg["title"])
        chart(sl, fg, Inches(0.5), Inches(1.45), Inches(8.6), Inches(5.7), legend="tl" if k == "F3" else "tr")
        tb(sl, Inches(9.4), Inches(1.6), Inches(3.5), Inches(0.35), "설명", 15, True, name="side_head")
        tb(sl, Inches(9.4), Inches(2.0), Inches(3.5), Inches(1.6), fg["caption"], 13, name="caption")
        for i, n in enumerate(fg["notes"]):
            tb(sl, Inches(9.4), Inches(3.8 + i * 0.55), Inches(3.5), Inches(0.5), n, 13, True,
               color=COL["HBM" if "HBM" in n else "CDM"], name=f"note_{i}")
        tb(sl, Inches(9.4), Inches(6.5), Inches(3.5), Inches(0.6),
           f"분담 0.5 %, a = 50 nm, V_hold = 5 V, Z* = 5", 11, color=MUTE, name="cond")

    sl = prs.slides.add_slide(blank)  # 관찰 vs 모델
    slide_title(sl, "관찰과 모델 비교")
    table(sl, CMP_HEAD, CMP_ROWS, Inches(0.6), Inches(1.4), Inches(12.1), [0.2, 0.2, 0.3, 0.3], 14)

    sl = prs.slides.add_slide(blank)  # 권고
    slide_title(sl, "후속 확인 권고")
    recs = [
        "TLP(100 ns)와 vf-TLP(1–5 ns)로 같은 NMOS를 스트레스 → Co 분포·테이퍼·void를 TEM으로 비교 (결정적 실험)",
        "핸들러·테스터·보드 단계의 접지/대전 관리, 전원 인가 순서(hot plug) 로그 확인 → CBE/EOS 가능성 판별",
        "해당 NMOS가 외부 핀·전원 영역 경계에 있는지 회로 확인",
        "게이트 누설(I_g–V_g)로 산화막 파괴 여부 확인 → CDM 동반 여부 판단",
        "모델 입력(a, f, V_hold, S–D 간격)을 설계·실측값으로 교체해 재계산",
    ]
    for i, r in enumerate(recs):
        tb(sl, Inches(0.6), Inches(1.5 + i * 0.95), Inches(12.1), Inches(0.9), f"{i+1}. {r}", 16, name=f"rec_{i}")

    sl = prs.slides.add_slide(blank)  # 출처
    slide_title(sl, "파라미터와 출처", GRADE)
    table(sl, SRC_HEAD, SRC, Inches(0.4), Inches(1.4), Inches(12.5), [0.18, 0.22, 0.52, 0.08], 11)

    sl = prs.slides.add_slide(blank)  # 한계
    slide_title(sl, "모델 한계")
    for i, l in enumerate(LIMITS):
        tb(sl, Inches(0.6), Inches(1.5 + i * 0.8), Inches(12.1), Inches(0.7), "• " + l, 16, name=f"limit_{i}")
    prs.save(path)


# ───────────────────────── DOCX ─────────────────────────
def dfont(run, size=10.5, bold=False):
    run.font.size, run.font.bold, run.font.name = DPt(size), bold, FONT
    run._element.get_or_add_rPr().get_or_add_rFonts().set(dqn("w:eastAsia"), FONT)


def para(doc, text, size=10.5, bold=False, style=None):
    p = doc.add_paragraph(style=style)
    dfont(p.add_run(text), size, bold)
    return p


def dtable(doc, head, rows):
    t = doc.add_table(rows=1, cols=len(head))
    t.style = "Light Grid Accent 1"
    for j, h in enumerate(head):
        t.rows[0].cells[j].text = ""
        dfont(t.rows[0].cells[j].paragraphs[0].add_run(h), 9.5, True)
    for r in rows:
        cells = t.add_row().cells
        for j, v in enumerate(r):
            cells[j].text = ""
            dfont(cells[j].paragraphs[0].add_run(str(v)), 9.5)


def make_docx(path):
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.0)
    h = doc.add_heading(level=0); dfont(h.add_run("ESD에 의한 Co 확산 검토: HBM vs CDM"), 20, True)
    para(doc, f"H1c DRAM 주변회로 NMOS · 소스 CoSi₂ → 드레인 S/D short · {TODAY}", 10, False)

    def head(t):
        hh = doc.add_heading(level=1); dfont(hh.add_run(t), 14, True)

    head("1. 결론")
    for i, c in enumerate(CONC):
        para(doc, f"{i+1}. {c}")
    head("2. 관찰 사실")
    for o in OBS:
        para(doc, o, style="List Bullet")
    head("3. 모델")
    para(doc, " → ".join(f.replace("\n", " ") for f in FLOW))
    for e in EQS:
        para(doc, e, 10)
    para(doc, COND, 10)
    para(doc, "고상 확산은 Co 용해도(≲10¹⁷ cm⁻³)가 EDS 한계보다 1000배 이상 낮아 제외했다. EDS 전단 기준 C/C₀ = 0.03(1 at% / 33 at%).", 10)
    head("4. 결과")
    caps = {"F1": "그림 1", "F2": "그림 2", "F3": "그림 3", "F4": "그림 4", "F5": "그림 5"}
    for k in ["F1", "F2", "F3", "F4", "F5"]:
        fg = FIGS[k]
        doc.add_picture(os.path.join(OUT, f"{k}.png"), width=Cm(15))
        para(doc, f"{caps[k]}. {fg['title']} — {fg['caption']}" + (" " + " / ".join(fg["notes"]) if fg["notes"] else ""), 9.5)
    head("5. 관찰과 모델 비교")
    dtable(doc, CMP_HEAD, CMP_ROWS)
    head("6. 후속 확인 권고")
    for r in ["TLP(100 ns)와 vf-TLP(1–5 ns)로 같은 NMOS를 스트레스해 Co 분포·테이퍼·void를 TEM으로 비교 (결정적 실험)",
              "핸들러·테스터·보드 단계의 접지/대전 관리와 전원 인가 순서 로그 확인 (CBE/EOS 판별)",
              "해당 NMOS의 외부 핀·전원 영역 경계 여부 확인",
              "게이트 누설(I_g–V_g)로 산화막 파괴 여부 확인",
              "모델 입력(a, f, V_hold, S–D 간격)을 설계·실측값으로 교체해 재계산"]:
        para(doc, r, style="List Number")
    head("7. 파라미터와 출처")
    para(doc, GRADE, 9.5)
    dtable(doc, SRC_HEAD, SRC)
    head("8. 모델 한계")
    for l in LIMITS:
        para(doc, l, style="List Bullet")
    doc.save(path)


if __name__ == "__main__":
    make_pptx(os.path.join(OUT, "ESD_Co_HBM_vs_CDM.pptx"))
    make_docx(os.path.join(OUT, "ESD_Co_HBM_vs_CDM.docx"))
    print("saved pptx, docx in", OUT)
