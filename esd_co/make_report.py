#!/usr/bin/env python3
"""
results.json → PPTX(그래프 요소 전부 개별 도형) + DOCX 보고서
실행 순서:
  python3 esd_hbm_cdm_model.py   # 예시 시뮬레이션(F1–F5)
  python3 esd_bounds.py          # 가정값에 의존하지 않는 논거(B1–B3)
  python3 make_report.py

보고서 구조: 출처 있는 사실 → 경계 계산(B1) → 분포 모양(B2) → 민감도(B3) → 참고용 예시 시뮬레이션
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
from docx.shared import Pt as DPt, Cm
from docx.oxml.ns import qn as dqn

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
R = json.load(open(os.path.join(OUT, "results.json"), encoding="utf-8"))
FIGS, SUM, PAR = R["figs"], R["summary"], R["params"]
FONT = "맑은 고딕"
KEYCOL = {"HBM": "#1f5fbf", "CDM": "#d9480f"}
INK, MUTE, GRID, REF = RGBColor(0x1A, 0x1F, 0x2B), RGBColor(0x5A, 0x62, 0x75), RGBColor(0xE3, 0xE6, 0xEC), RGBColor(0x6B, 0x72, 0x80)
TODAY = datetime.date.today().isoformat()
H, C = SUM["HBM"], SUM["CDM"]
LSD = PAR["L_SD"]
B1, B3 = FIGS["B1"], FIGS["B3"]
S3 = B3["stats"]


def hexrgb(h):
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def tint(h, a=0.15):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return RGBColor(*[round(255 - (255 - v) * a) for v in c])


def scol(s):
    return s.get("color") or KEYCOL[s["key"]]


# ───────────────────────── 문안 ─────────────────────────
OBS = [
    "소스 CoSi₂의 Co가 게이트 산화막 아래 채널을 지나 드레인까지 연속 분포 (TEM 단면)",
    "Co 분포 두께가 드레인 쪽으로 갈수록 얇아짐",
    "Co 분포 영역에 void 없음",
    "전기적으로 S/D short 확인",
    "사람 손 접촉 이력 없음",
]
HEADLINE = "단일 CDM 펄스로는 관찰을 설명할 수 없다. 액상이 수 ns~수십 ns 이상 유지된 사건이 필요하다."
ARGS = [
    ("① 경계 계산 (출처 있는 값만 사용)",
     f"측정된 Si 융액 내 확산계수(1.5–3.9×10⁻⁴ cm²/s)로 Co가 확산만으로 {LSD:.0f} nm를 가려면 액상이 "
     f"{B1['at']['hi']:.1f}–{B1['at']['lo']:.0f} ns 유지되어야 한다. CDM 펄스 폭은 0.5–1 ns(JS-002)다. "
     f"확산계수를 측정 상한의 2.5배로 잡아도 {B1['at']['up']:.1f} ns가 필요하다."),
    ("② 분포 모양 (수학적 해, 가정 없음)",
     "드레인 쪽으로 완만히 얇아지는 분포는 확산 지배(Pe ≲ 1)에서만 나온다. 전자풍 표류로 빨리 옮기면(Pe ≫ 1) "
     "평탄하다가 끝에서 끊기는 모양이 되어 관찰과 다르다. 따라서 '빠른 표류'로 시간 부족을 메울 수 없다."),
    ("③ 민감도 (가정값을 넓게 흔듦)",
     f"반지름·분담·V_hold·Z*·D를 무작위로 300회씩 추출했다. '드레인 도달 + 테이퍼 + 기화 없음'을 만족한 경우는 "
     f"HBM {S3['HBM']['ok']}건, CDM {S3['CDM']['ok']}건이다. CDM에서 도달과 테이퍼만 만족한 경우는 모두 최고 온도가 "
     "5×10⁴ K 이상(기화, void 예상)이었다."),
]
REMAIN = ("남는 불확실성: 녹은 물질의 유동·분출에 의한 이동은 모델에 없다. 다만 이 경우 void가 동반되는 것이 일반적이어서 "
          "'void 없음' 관찰과는 덜 맞는다. 최종 판정은 TLP(100 ns)와 vf-TLP(1–5 ns) 재현 실험으로 한다.")
CANDS = ("사람 손이 배제된 상태에서 수 ns~수십 ns 이상의 펄스 후보: 대전된 보드·케이블 방전(CBE/CDE), "
         "테스터·핸들러 전원 인가 순간의 EOS. CDM 여러 번의 누적은 각 펄스가 녹았다 굳기를 반복하므로 테이퍼 연속 분포를 만들기 어렵다.")
LEVELS = [
    ("1. 출처 있는 사실", "펄스 폭 (JS-001/002)\nSi 융액 확산계수 측정값\n공정점·끓는점"),
    ("2. 경계 계산 B1", "확산에 필요한 액상 시간\n> CDM 펄스 폭"),
    ("3. 모양·민감도 B2, B3", "테이퍼 = 확산 지배\n가정값 흔들어도 CDM 0건"),
    ("4. 실험 (미실시)", "TLP vs vf-TLP\nTEM 재현 비교"),
]
CMP_HEAD = ["관찰", "단일 CDM", "수십 ns 펄스", "근거"]
CMP_ROWS = [
    ["드레인까지 연속 Co", f"확산 시간 부족 (필요 ≥{B1['at']['up']:.1f} ns)", "가능", "B1"],
    ["드레인 쪽으로 얇아짐", "표류로 보완 시 모양 불일치", "확산 지배 모양과 일치", "B2"],
    ["void 없음", "도달·테이퍼 조건은 기화 (≥5×10⁴ K)", "기화 없이 가능한 조건 존재", "B3"],
    ["S/D short", f"0 / {S3['CDM']['melt']} 조건", f"{S3['HBM']['ok']} / {S3['HBM']['melt']} 조건", "B3"],
]
SRC_HEAD = ["파라미터", "값", "출처", "등급", "영향"]
SRC = [
    ["HBM 파형", "1500 Ω, 100 pF, 감쇠 약 150 ns", "ANSI/ESDA/JEDEC JS-001", "V", "B1, 예시"],
    ["CDM 펄스 폭", "FWHM 최소 500 ps", "JS-002 (Analog Devices, Analog Dialogue 해설)", "P", "B1"],
    ["CDM 피크 전류", "500 V 소형 모듈 약 8.3 A", "Industry Council on ESD, White Paper 2 rev3.0 (2021)", "P", "B3, 예시"],
    ["Si 융액 확산계수", "B 1.46, P 2.8–3.9 ×10⁻⁴ cm²/s", "Metall. Mater. Trans. B (2025) doi:10.1007/s11663-025-03511-0; Kodera, JJAP 2, 212 (1963); Garandet 재평가", "P", "B1, B3"],
    ["Co의 융액 확산계수", "데이터 없음", "도펀트 값으로 대체", "A", "B1, B3"],
    ["확산 해", "erfc, 이류-확산 해", "Crank, The Mathematics of Diffusion (1975); Ogata & Banks, USGS Prof. Paper 411-A (1961)", "V", "B1, B2"],
    ["EDS 검출 한계", "1 at% (C/C₀ = 0.03)", "일반값 (가정)", "A", "B1"],
    ["Si 녹는점·끓는점", "1687 K, 3538 K", "CRC Handbook", "V", "B3"],
    ["CoSi₂/Si 공정점", "1259 °C, 77.5 at% Si", "Ishida et al., J. Phase Equilib. 12, 578 (1991); US 4,755,256", "V/P", "B3, 예시"],
    ["Si 열전도도", "1.48 W/cm·K·(300/T)^1.3", "Glassbrenner & Slack, Phys. Rev. 134, A1058 (1964) + 근사", "V/A", "B3, 예시"],
    ["액상 Si 열전도도·비저항", "0.56 W/cm·K, 72 µΩ·cm", "Yamasue et al. (2002) [U]; Sasaki et al., JJAP 34, 3426 (1995) [P]", "U/P", "B3, 예시"],
    ["반지름, 분담, V_hold, Z*", "20–200 nm, 0.1–20 %, 3–7 V, 1–10", "데이터 없음 → B3에서 범위로 스윕", "A", "B3, 예시"],
]
GRADE = "등급: V 원문 서지 확인 · P 2차 문헌·초록으로 확인 · U 미확인 · A 가정.  영향: 해당 값이 들어가는 분석"
LIMITS = [
    "B1은 확산만 고려한다. 표류가 섞이면 모양이 바뀌므로 B2로 따로 확인했다.",
    "EDS 한계를 0.1 at%로 낮춰도 B1의 필요 시간은 약 0.5배(3.6–9.4 ns)로, CDM 펄스 폭보다 길다.",
    "B3와 예시 시뮬레이션은 잠열·기화를 무시해 온도를 높게 잡는다. CDM 기화 판정은 5×10⁴ K 이상으로 여유가 크다.",
    "Co 고유의 융액 확산계수와 Z*는 실측값이 없다.",
    "TEM의 '두께'를 농도 분포와 대응시킨 것은 정성적 비교다.",
    "녹은 물질의 유동·분출에 의한 이동은 다루지 않았다.",
]
RECS = [
    "TLP(100 ns)와 vf-TLP(1–5 ns)로 같은 NMOS를 스트레스해 Co 분포·테이퍼·void를 TEM으로 비교 (결정적 실험)",
    "핸들러·테스터·보드 단계의 접지/대전 관리와 전원 인가 순서 로그 확인 → CBE/EOS 판별",
    "해당 NMOS가 외부 핀·전원 영역 경계에 있는지 회로 확인",
    "게이트 누설(I_g–V_g)로 산화막 파괴 여부 확인",
    "U 등급 출처(Co 융액 확산계수, 액상 Si 열전도도)를 원문으로 확인",
]
FIG_HEADS = {
    "B1": f"CDM 펄스(≤1 ns)는 확산에 필요한 시간({B1['at']['up']:.1f}–{B1['at']['lo']:.0f} ns)보다 짧다",
    "B2": "드레인 쪽으로 얇아지는 분포는 확산 지배에서만 나온다",
    "B3": f"가정값을 넓게 흔들어도 CDM은 관찰과 맞는 조건이 {S3['CDM']['ok']}건",
    "F2": f"[예시] 액상 유지 시간: CDM 약 {C['t_liq_ns']:.1f} ns vs HBM 약 {H['t_liq_ns']:.0f} ns",
    "F3": f"[예시] Co 전단 진행: CDM은 약 {C['front_nm']:.0f} nm에서 멈춘다",
}
EX_NOTE = "예시 조건: 분담 0.5 %, a = 50 nm, V_hold = 5 V, Z* = 5 (가정값 의존 — 근거로 쓰지 않음)"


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
        r = p.add_run()
        set_font(r, size, bold, color)
        r.text = line
    if name:
        s.name = name
    return s


def noshadow(shp):
    try:
        shp.shadow.inherit = False
    except AttributeError:
        pass


def ln(sl, x1, y1, x2, y2, color=REF, w=1.0, dash=None, name=None):
    c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(int(x1)), Emu(int(y1)), Emu(int(x2)), Emu(int(y2)))
    c.line.color.rgb, c.line.width = color, Pt(w)
    if dash:
        c.line.dash_style = dash
    noshadow(c)
    if name:
        c.name = name
    return c


def box(sl, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, name=None):
    b = sl.shapes.add_shape(shape, Emu(int(x)), Emu(int(y)), Emu(int(max(w, 1))), Emu(int(max(h, 1))))
    b.fill.solid(); b.fill.fore_color.rgb = fill
    if line is None:
        b.line.fill.background()
    else:
        b.line.color.rgb = line
    noshadow(b)
    if name:
        b.name = name
    return b


def nice_ticks(lo, hi, n=5):
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=mag * 10)
    t0 = math.ceil(lo / step) * step
    return [round(t0 + i * step, 10) for i in range(int((hi - t0) / step + 1e-9) + 1)]


def fmt(v):
    return f"{v:g}"


def chart(sl, fg, X0, Y0, W, Hh, legend="tr"):
    xl, yl = fg["xlim"], list(fg["ylim"])
    if yl[1] is None:
        yl[1] = max(max(s["y"]) for s in fg["series"]) * 1.15
    L, Rm, T, B = Inches(1.0), Inches(0.2), Inches(0.2), Inches(0.75)
    px0, py0, pw, ph = X0 + L, Y0 + T, W - L - Rm, Hh - T - B
    lg = lambda v: math.log10(v)

    def mx(v):
        v = min(max(v, xl[0]), xl[1])
        if fg["xlog"]:
            return px0 + pw * (lg(v) - lg(xl[0])) / (lg(xl[1]) - lg(xl[0]))
        return px0 + pw * (v - xl[0]) / (xl[1] - xl[0])

    def my(v):
        v = min(max(v, yl[0]), yl[1])
        if fg["ylog"]:
            return py0 + ph * (1 - (lg(v) - lg(yl[0])) / (lg(yl[1]) - lg(yl[0])))
        return py0 + ph * (1 - (v - yl[0]) / (yl[1] - yl[0]))

    # 음영 영역 (맨 아래)
    for i, s in enumerate(fg.get("hspans", [])):
        y1, y0 = my(s["y1"]), my(s["y0"])
        box(sl, px0, y1, pw, y0 - y1, tint(s["color"], .18), name=f"band_{i}")
        tb(sl, px0 + Inches(0.08), y1 - Inches(0.26), Inches(3.5), Inches(0.24), s["label"], 11, True,
           hexrgb(s["color"]), name=f"band_label_{i}")
    for i, s in enumerate(fg.get("rects", [])):
        x0, x1, y1, y0 = mx(s["x0"]), mx(s["x1"]), my(s["y1"]), my(s["y0"])
        box(sl, x0, y1, x1 - x0, y0 - y1, tint(s["color"], .15), name=f"region_{i}")
        tb(sl, x0 + Inches(0.1), y1 + Inches(0.08), Inches(3.0), Inches(0.26), s["label"], 12, True,
           hexrgb(s["color"]), name=f"region_label_{i}")
    xt = ([10 ** e for e in range(math.ceil(lg(xl[0])), math.floor(lg(xl[1])) + 1)] if fg["xlog"] else nice_ticks(*xl))
    yt = ([10 ** e for e in range(math.ceil(lg(yl[0])), math.floor(lg(yl[1])) + 1)] if fg["ylog"] else nice_ticks(*yl))
    tick = Inches(0.06)
    for v in xt:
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
    tb(sl, px0, py0 + ph + Inches(0.4), pw, Inches(0.3), fg["xlabel"], 13, align=PP_ALIGN.CENTER, name="axis_title_x")
    yb = tb(sl, 0, py0 + ph / 2 - Inches(0.16), ph, Inches(0.32), fg["ylabel"], 13, align=PP_ALIGN.CENTER, name="axis_title_y")
    yb.left = Emu(int(X0 + Inches(0.15) - ph / 2))
    yb.rotation = 270
    hl = fg.get("hlines", [])
    for i, h in enumerate(hl):
        y = my(h["y"])
        ln(sl, px0, y, px0 + pw, y, REF, 1.25, MSO_LINE_DASH_STYLE.DASH, name=f"ref_h_{i}")
        dy = -Inches(0.27) if i == len(hl) - 1 else Inches(0.04)
        tb(sl, px0 + pw - Inches(2.6), y + dy, Inches(2.5), Inches(0.24), h["label"], 11, color=REF,
           align=PP_ALIGN.RIGHT, name=f"ref_h_label_{i}")
    for i, v in enumerate(fg.get("vlines", [])):
        x = mx(v["x"])
        ln(sl, x, py0, x, py0 + ph, REF, 1.25, MSO_LINE_DASH_STYLE.ROUND_DOT, name=f"ref_v_{i}")
        tb(sl, x + Inches(0.06), py0 + ph - Inches(0.3), Inches(1.2), Inches(0.24), v["label"], 11, color=REF, name=f"ref_v_label_{i}")
    for j, s in enumerate(fg["series"]):
        pts = [(int(mx(xv)), int(my(yv))) for xv, yv in zip(s["x"], s["y"])
               if xl[0] <= xv <= xl[1] and not (fg["xlog"] and xv <= 0)]
        if len(pts) < 2:
            continue
        thin = [pts[0]]
        for q in pts[1:]:
            if math.hypot(q[0] - thin[-1][0], q[1] - thin[-1][1]) >= Inches(0.015):
                thin.append(q)
        if thin[-1] != pts[-1]:
            thin.append(pts[-1])
        fb = sl.shapes.build_freeform(thin[0][0], thin[0][1], scale=1.0)
        fb.add_line_segments(thin[1:], close=False)
        shp = fb.convert_to_shape()
        shp.fill.background(); noshadow(shp)
        shp.line.color.rgb, shp.line.width = hexrgb(scol(s)), Pt(2.5)
        shp.name = f"series_{s['key']}"
    d = Inches(0.09)
    for i, pt in enumerate(fg.get("points", [])):
        o = sl.shapes.add_shape(MSO_SHAPE.OVAL, Emu(int(mx(pt["x"]) - d / 2)), Emu(int(my(pt["y"]) - d / 2)), d, d)
        col = hexrgb(KEYCOL[pt["key"]])
        if pt.get("hollow"):
            o.fill.background()
        else:
            o.fill.solid(); o.fill.fore_color.rgb = col
        o.line.color.rgb, o.line.width = col, Pt(0.75)
        noshadow(o)
        o.name = f"point_{pt['key']}_{i}"
    items = fg.get("legend_items") or [dict(name=s["name"], key=s["key"], color=scol(s)) for s in fg["series"]]
    lx = px0 + pw - Inches(2.6) if legend == "tr" else px0 + Inches(0.2)
    ly = py0 + Inches(0.12)
    for i, it in enumerate(items):
        y = ly + i * Inches(0.3)
        if fg.get("points"):
            o = sl.shapes.add_shape(MSO_SHAPE.OVAL, Emu(int(lx + Inches(0.15))), Emu(int(y + Inches(0.07))), Inches(0.11), Inches(0.11))
            o.fill.solid(); o.fill.fore_color.rgb = hexrgb(it["color"]); o.line.fill.background(); noshadow(o)
            o.name = f"legend_marker_{it['key']}"
        else:
            ln(sl, lx, y + Inches(0.12), lx + Inches(0.4), y + Inches(0.12), hexrgb(it["color"]), 2.5, name=f"legend_line_{it['key']}")
        tb(sl, lx + Inches(0.48), y, Inches(2.1), Inches(0.26), it["name"], 12, name=f"legend_text_{it['key']}")
    if fg.get("points"):
        y = ly + len(items) * Inches(0.3)
        o = sl.shapes.add_shape(MSO_SHAPE.OVAL, Emu(int(lx + Inches(0.15))), Emu(int(y + Inches(0.07))), Inches(0.11), Inches(0.11))
        o.fill.background(); o.line.color.rgb = MUTE; noshadow(o); o.name = "legend_marker_vapor"
        tb(sl, lx + Inches(0.48), y, Inches(2.1), Inches(0.26), "속 빈 점: 기화(void 예상)", 12, name="legend_text_vapor")


def slide_title(sl, text, sub=None):
    tb(sl, Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.6), text, 24, True, name="title")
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


def fig_slide(prs, key, legend="tr"):
    fg = FIGS[key]
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    slide_title(sl, FIG_HEADS[key], fg["title"])
    chart(sl, fg, Inches(0.5), Inches(1.45), Inches(8.6), Inches(5.7), legend)
    tb(sl, Inches(9.4), Inches(1.6), Inches(3.5), Inches(0.35), "설명", 15, True, name="side_head")
    tb(sl, Inches(9.4), Inches(2.0), Inches(3.5), Inches(2.4), fg["caption"], 13, name="caption")
    for i, n in enumerate(fg["notes"]):
        c = KEYCOL["HBM"] if n.startswith("HBM") else KEYCOL["CDM"] if n.startswith("CDM") else "#1a1f2b"
        tb(sl, Inches(9.4), Inches(4.6 + i * 0.7), Inches(3.5), Inches(0.65), n, 13, True, hexrgb(c), name=f"note_{i}")
    if key.startswith("F"):
        tb(sl, Inches(9.4), Inches(6.4), Inches(3.5), Inches(0.8), EX_NOTE, 11, color=MUTE, name="cond")


def make_pptx(path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    sl = prs.slides.add_slide(blank)
    tb(sl, Inches(0.8), Inches(2.3), Inches(11.7), Inches(1.2), "ESD에 의한 Co 확산 검토: HBM vs CDM", 36, True, name="title")
    tb(sl, Inches(0.8), Inches(3.5), Inches(11.7), Inches(0.5), "H1c DRAM 주변회로 NMOS · 소스 CoSi₂ → 드레인 S/D short", 18, color=MUTE, name="subtitle")
    tb(sl, Inches(0.8), Inches(4.2), Inches(11.7), Inches(0.4), f"{TODAY} · 개정 2: 출처 있는 값 기반으로 재구성", 14, color=MUTE, name="date")

    sl = prs.slides.add_slide(blank)
    slide_title(sl, "요약")
    tb(sl, Inches(0.6), Inches(1.1), Inches(12.1), Inches(0.6), HEADLINE, 18, True, hexrgb(KEYCOL["CDM"]), name="headline")
    for i, (h, t) in enumerate(ARGS):
        tb(sl, Inches(0.6), Inches(1.9 + i * 1.3), Inches(3.4), Inches(1.2), h, 15, True, name=f"arg_head_{i}")
        tb(sl, Inches(4.1), Inches(1.9 + i * 1.3), Inches(8.6), Inches(1.2), t, 13, name=f"arg_{i}")
    tb(sl, Inches(0.6), Inches(5.95), Inches(12.1), Inches(0.6), REMAIN, 12, color=MUTE, name="remain")
    tb(sl, Inches(0.6), Inches(6.6), Inches(12.1), Inches(0.6), CANDS, 12, color=MUTE, name="cands")

    sl = prs.slides.add_slide(blank)
    slide_title(sl, "관찰 사실과 근거의 구조", "아래 단계일수록 가정이 적고, 4단계(실험)가 최종 판정이다")
    tb(sl, Inches(0.6), Inches(1.5), Inches(5.0), Inches(0.4), "관찰 (TEM · 전기)", 16, True, name="obs_head")
    for i, o in enumerate(OBS):
        tb(sl, Inches(0.6), Inches(2.0 + i * 0.75), Inches(5.0), Inches(0.7), "• " + o, 14, name=f"obs_{i}")
    bw, bh = Inches(6.4), Inches(1.05)
    for i, (h, t) in enumerate(LEVELS):
        y = Inches(1.5) + i * (bh + Inches(0.25))
        box(sl, Inches(6.3), y, bw, bh, RGBColor(0xEE, 0xF2, 0xFA) if i < 3 else RGBColor(0xFF, 0xF4, 0xE6),
            RGBColor(0x9A, 0xA8, 0xC4), MSO_SHAPE.ROUNDED_RECTANGLE, name=f"level_box_{i}")
        tb(sl, Inches(6.5), y, Inches(2.4), bh, h, 14, True, anchor=MSO_ANCHOR.MIDDLE, name=f"level_head_{i}")
        tb(sl, Inches(9.0), y, Inches(3.6), bh, t, 12, anchor=MSO_ANCHOR.MIDDLE, name=f"level_text_{i}")

    fig_slide(prs, "B1")
    fig_slide(prs, "B2")
    fig_slide(prs, "B3")
    fig_slide(prs, "F2")
    fig_slide(prs, "F3", legend="tl")

    sl = prs.slides.add_slide(blank)
    slide_title(sl, "관찰과 분석 비교")
    table(sl, CMP_HEAD, CMP_ROWS, Inches(0.6), Inches(1.4), Inches(12.1), [0.22, 0.32, 0.3, 0.16], 14)

    sl = prs.slides.add_slide(blank)
    slide_title(sl, "후속 확인 권고")
    for i, r in enumerate(RECS):
        tb(sl, Inches(0.6), Inches(1.5 + i * 0.95), Inches(12.1), Inches(0.9), f"{i+1}. {r}", 16, name=f"rec_{i}")

    sl = prs.slides.add_slide(blank)
    slide_title(sl, "파라미터와 출처", GRADE)
    table(sl, SRC_HEAD, SRC, Inches(0.3), Inches(1.4), Inches(12.7), [0.16, 0.2, 0.46, 0.07, 0.11], 10)

    sl = prs.slides.add_slide(blank)
    slide_title(sl, "한계")
    for i, l in enumerate(LIMITS):
        tb(sl, Inches(0.6), Inches(1.5 + i * 0.8), Inches(12.1), Inches(0.7), "• " + l, 15, name=f"limit_{i}")
    prs.save(path)


# ───────────────────────── PNG (DOCX용) ─────────────────────────
def plot_png(fg, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    f, ax = plt.subplots(figsize=(6.6, 4.0), dpi=200)
    for s in fg.get("hspans", []):
        ax.axhspan(s["y0"], s["y1"], color=s["color"], alpha=.15, lw=0)
    for s in fg.get("rects", []):
        ax.fill_between([s["x0"], s["x1"]], s["y0"], s["y1"], color=s["color"], alpha=.12, lw=0)
    for s in fg["series"]:
        ax.plot(s["x"], s["y"], color=scol(s), lw=2, label=s["key"])
    for pt in fg.get("points", []):
        c = KEYCOL[pt["key"]]
        ax.plot(pt["x"], pt["y"], "o", ms=3.5, mfc="none" if pt.get("hollow") else c, mec=c, mew=.7)
    for h in fg.get("hlines", []):
        ax.axhline(h["y"], color="#666", ls="--", lw=1)
    for v in fg.get("vlines", []):
        ax.axvline(v["x"], color="#666", ls=":", lw=1)
    if fg["xlog"]:
        ax.set_xscale("log")
    if fg["ylog"]:
        ax.set_yscale("log")
    ax.set_xlim(*fg["xlim"]); ax.set_ylim(*fg["ylim"])
    ax.set_xlabel(fg["xlabel"].replace("–", "-")); ax.set_ylabel(fg["ylabel"].replace("₀", "0"))
    ax.grid(alpha=.25)
    if fg["series"]:
        ax.legend(frameon=False, fontsize=8)
    f.tight_layout(); f.savefig(path); plt.close(f)


# ───────────────────────── DOCX ─────────────────────────
def dfont(run, size=10.5, bold=False):
    run.font.size, run.font.bold, run.font.name = DPt(size), bold, FONT
    run._element.get_or_add_rPr().get_or_add_rFonts().set(dqn("w:eastAsia"), FONT)


def para(doc, text, size=10.5, bold=False, style=None):
    p = doc.add_paragraph(style=style)
    dfont(p.add_run(text), size, bold)
    return p


def dtable(doc, head, rows, size=9.5):
    t = doc.add_table(rows=1, cols=len(head))
    t.style = "Light Grid Accent 1"
    for j, h in enumerate(head):
        t.rows[0].cells[j].text = ""
        dfont(t.rows[0].cells[j].paragraphs[0].add_run(h), size, True)
    for r in rows:
        cells = t.add_row().cells
        for j, v in enumerate(r):
            cells[j].text = ""
            dfont(cells[j].paragraphs[0].add_run(str(v)), size)


def make_docx(path):
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.0)
    h = doc.add_heading(level=0); dfont(h.add_run("ESD에 의한 Co 확산 검토: HBM vs CDM"), 20, True)
    para(doc, f"H1c DRAM 주변회로 NMOS · 소스 CoSi₂ → 드레인 S/D short · {TODAY} · 개정 2", 10)

    def head(t):
        hh = doc.add_heading(level=1); dfont(hh.add_run(t), 14, True)

    def fig(key, n):
        fg = FIGS[key]
        png = os.path.join(OUT, f"{key}.png")
        plot_png(fg, png)
        doc.add_picture(png, width=Cm(15))
        para(doc, f"그림 {n}. {FIG_HEADS[key]} — {fg['caption']}" + (" " + " / ".join(fg["notes"]) if fg["notes"] else ""), 9.5)

    head("1. 결론")
    para(doc, HEADLINE, 11, True)
    for hd, t in ARGS:
        para(doc, hd, 10.5, True)
        para(doc, t)
    para(doc, REMAIN, 10)
    para(doc, CANDS, 10)
    head("2. 관찰 사실")
    for o in OBS:
        para(doc, o, style="List Bullet")
    head("3. 근거의 구조")
    for hd, t in LEVELS:
        para(doc, f"{hd}: {t.replace(chr(10), ', ')}")
    head("4. 경계 계산 (B1)")
    para(doc, "EDS 전단(C/C₀ = 0.03)이 거리 L에 닿는 시간: erfc(L / 2√(Dt)) = 0.03 → t = [L / (2·erfc⁻¹(0.03))]² / D = (L / 3.07)² / D")
    para(doc, f"L = {LSD:.0f} nm에 대입하면 D = 3.9×10⁻⁴에서 {B1['at']['hi']:.1f} ns, D = 1.5×10⁻⁴에서 {B1['at']['lo']:.0f} ns, "
              f"D = 1×10⁻³(측정 상한의 2.5배)에서 {B1['at']['up']:.1f} ns. CDM 펄스 폭 0.5–1 ns보다 모두 길다.")
    fig("B1", 1)
    head("5. 분포 모양 (B2)")
    para(doc, "소스를 일정 농도원으로 둔 이류-확산 해(Ogata–Banks): C/C₀ = ½[erfc((x−X)/2√Dt) + exp(Xx/Dt)·erfc((x+X)/2√Dt)], "
              "Péclet 수 Pe = X / 2√(Dt). X는 표류 거리, Dt는 ∫D dt.")
    fig("B2", 2)
    head("6. 민감도 (B3)")
    fig("B3", 3)
    head("7. 참고: 예시 시뮬레이션 (가정값 의존)")
    para(doc, EX_NOTE, 10)
    fig("F2", 4)
    fig("F3", 5)
    head("8. 관찰과 분석 비교")
    dtable(doc, CMP_HEAD, CMP_ROWS)
    head("9. 후속 확인 권고")
    for r in RECS:
        para(doc, r, style="List Number")
    head("10. 파라미터와 출처")
    para(doc, GRADE, 9.5)
    dtable(doc, SRC_HEAD, SRC, 8.5)
    head("11. 한계")
    for l in LIMITS:
        para(doc, l, style="List Bullet")
    doc.save(path)


if __name__ == "__main__":
    make_pptx(os.path.join(OUT, "ESD_Co_HBM_vs_CDM.pptx"))
    make_docx(os.path.join(OUT, "ESD_Co_HBM_vs_CDM.docx"))
    print("saved pptx, docx in", OUT)
