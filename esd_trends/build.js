// 고속 D2D 인터페이스 ESD 보호 기술 추세 — pptxgenjs structured deck
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.APPLY_THEME || "./apply_theme.js");

const THEME = {
  name: "ESD Copper",
  headFontFace: "Malgun Gothic",
  bodyFontFace: "Malgun Gothic",
  colors: {
    dk1: "1B2430", lt1: "FFFFFF", dk2: "2E3B4A", lt2: "EEF1F4",
    accent1: "C8702A", // TSV copper
    accent2: "3A6EA5", // steel blue
    accent3: "2A9D8F", // teal (good)
    accent4: "D1495B", // risk red
    accent5: "8A96A3", // gray
    accent6: "E9B44C", // amber
    hlink: "3A6EA5", folHlink: "6D597A",
  },
};
const HEX = THEME.colors;

// ── 참고문헌 (IEEE 양식). 번호는 슬라이드 등장 순서대로 자동 부여 ──
const REFS = {
  icwp2p2: `Industry Council on ESD Target Levels, "White Paper 2: A Case for Lowering Component-level CDM ESD Specifications and Requirements, Part II: Die-to-Die Interfaces," Rev. 1.0, Aug. 2023 (published as JEDEC JEP196, Nov. 2023). [Online]. Available: https://esdindustrycouncil.org/ic/en/shared/industry-council-white-paper-2-pii-rev-1.0-final.pdf`,
  icwp2: `Industry Council on ESD Target Levels, "White Paper 2: A Case for Lowering Component-level CDM ESD Specifications and Requirements," Rev. 3.0, May 2021. [Online]. Available: https://www.esdindustrycouncil.org/ic/en/shared/industry-council-white-paper-2-rev3.0-may-2021-final.pdf`,
  esdaroad: `EOS/ESD Association, Inc., "Electrostatic Discharge (ESD) Technology Roadmap," Rome, NY, USA, Sep. 2026. [Online]. Available: https://www.esda.org/assets/Documents/EOS-ESD-Association-Inc.-Technology-Roadmap-2027.pdf`,
  ucieHC: `UCIe Consortium, "Electrical, Form-Factor, and Compliance," in Hot Chips 35 (HC35) UCIe Tutorial, 2023, slides 52–69. [Online]. Available: https://www.hc2023.hotchips.org/assets/program/tutorials/ucie/Electrical%20Form%20Factor%20and%20Compliance.pdf`,
  ucieSNIA: `D. Das Sharma, "Updates on UCIe Technology," presented at the SNIA Storage Developer Conf. (SDC), Santa Clara, CA, USA, Sep. 2024. [Online]. Available: https://www.snia.org/sites/default/files/2025-05/SNIA-SDC2024-DasSharma-Updates-on-UCIe-Technology.pdf`,
  natel: `D. Das Sharma, G. Pasdast, S. Tiagaraj, and K. Aygün, "High-performance, power-efficient three-dimensional system-in-package designs with universal chiplet interconnect express," Nat. Electron., vol. 7, no. 3, pp. 244–254, Mar. 2024, doi: 10.1038/s41928-024-01126-y.`,
  lin23: `S.-H. Lin, M. Simicic, N. Pantano, S.-H. Chen, P. Roussel, G. Van der Plas, E. Beyne, and P. Wambacq, "ESD mitigation for 3D IC hybrid bonding," in Proc. 45th Annu. EOS/ESD Symp., Riverside, CA, USA, Oct. 2023, pp. 1–9, doi: 10.23919/EOS/ESD58195.2023.10287746.`,
  lin24: `S.-H. Lin, M. Simicic, N. Pantano, S.-H. Chen, G. Van der Plas, E. Beyne, and P. Wambacq, "Toward 0 V ESD protection in 2.5D/3D advanced bonding technology," in Proc. IEEE Symp. VLSI Technol. Circuits, Jun. 2024, pp. 1–2, doi: 10.1109/VLSITechnologyandCir46783.2024.10631467.`,
  krilcic: `M. Krilcic, A. Baric, S.-H. Lin, T. Markovic, N. Pantano, and M. Simicic, "I/O circuit and sub-5V ESD protection for advanced bonding interfaces," in Proc. IEEE Int. Reliability Physics Symp. (IRPS), 2025, doi: 10.1109/IRPS48204.2025.10983395.`,
  simSem: `M. Simicic, "Toward a trillion transistors: ESD perspectives on emerging IC technologies," presented at the 46th Annu. EOS/ESD Symp., Oct. 29, 2024. [Online]. Available: https://www.ieee.hr/_download/repository/1T_transistors_seminar_msimicic.pdf`,
  haque: `E. Haque, P. S. Nalla, J. Zhang, S. S. Sapatnekar, C. Chakrabarti, and Y. Cao, "Tiny chiplets enabled by packaging scaling: Opportunities in ESD protection and signal integrity," arXiv:2511.10760, Nov. 2025.`,
  dejong: `P. de Jong, "ESD co-design for high-speed SerDes in FinFET technologies," In Compliance Magazine, Nov. 2023. [Online]. Available: https://incompliancemag.com/esd-co-design-for-high-speed-serdes-in-finfet-technologies/`,
  ito: `C. Ito, K. Banerjee, and R. W. Dutton, "Analysis and design of distributed ESD protection circuits for high-speed mixed-signal and RF ICs," IEEE Trans. Electron Devices, vol. 49, no. 8, pp. 1444–1454, Aug. 2002, doi: 10.1109/TED.2002.801257.`,
  galal: `S. Galal and B. Razavi, "Broadband ESD protection circuits in CMOS technology," IEEE J. Solid-State Circuits, vol. 38, no. 12, pp. 2334–2340, Dec. 2003, doi: 10.1109/JSSC.2003.818568.`,
  linten: `D. Linten, S. Thijs, J. Borremans, M. Dehan, D. Tremouilles, M. Scholz, M. I. Natarajan, P. Wambacq, and G. Groeseneken, "T-diodes – a novel plug-and-play wideband RF circuit ESD protection methodology," in Proc. 29th EOS/ESD Symp., Anaheim, CA, USA, Sep. 2007, pp. 242–249, doi: 10.1109/EOSESD.2007.4401759.`,
  tsmc: `Y.-F. Chang, H.-J. Yang, T.-H. Chang, J.-W. Lee, and K.-J. Chen, "Low-capacitance, high-CDM ESD protection design with FEOL and BEOL co-optimization in 4nm bulk FinFET technology," in Proc. 44th EOS/ESD Symp., Sep. 2022, pp. 1–5, doi: 10.23919/EOS/ESD54763.2022.9928456.`,
  drall: `M. Drallmeier and E. Rosenbaum, "Distributed protection for high-speed wireline receivers," in Proc. 45th EOS/ESD Symp., Oct. 2023, pp. 1–9, doi: 10.23919/EOS/ESD58195.2023.10287739.`,
  kano: `H. Kano and T. Suzuki, "Consideration based on ESD applied waveform in high-speed IF using T-coil," in Proc. 45th EOS/ESD Symp., Oct. 2023, pp. 1–8, doi: 10.23919/EOS/ESD58195.2023.10287743.`,
  huang: `S. Huang and E. Rosenbaum, "Optimized CDM-ESD protection for 100+ Gbps wireline IO in 16-nm CMOS," in Proc. IEEE Int. Reliability Physics Symp. (IRPS), 2025, pp. 1–9, doi: 10.1109/IRPS48204.2025.10982711.`,
  linRev: `C.-Y. Lin, "Review of low-C ESD protection designs for high-speed and high-frequency applications," IEEE Trans. Electron Devices, vol. 72, no. 12, pp. 6411–6422, Dec. 2025, doi: 10.1109/TED.2025.3625953.`,
  nagata: `M. Nagata, S. Takaya, H. Ikeda, D. Linten, M. Scholz, S.-H. Chen, K. Hasegawa, T. Shintani, and M. Sawada, "CDM protection of a 3D TSV memory IC with a 100 GB/s wide I/O data bus," in Proc. 36th EOS/ESD Symp., Tucson, AZ, USA, Sep. 2014, pp. 1–7.`,
  chen12: `S.-H. Chen, S. Thijs, D. Linten, M. Scholz, G. Hellings, and G. Groeseneken, "ESD protection devices placed inside keep-out zone (KOZ) of through silicon via (TSV) in 3D stacked integrated circuits," in Proc. 34th EOS/ESD Symp., Tucson, AZ, USA, Sep. 2012.`,
  kim14: `D. Kim and S. Mukhopadhyay, "On the design of reliable 3D-ICs considering charged device model ESD events during die stacking," in Proc. 51st ACM/EDAC/IEEE Design Automation Conf. (DAC), San Francisco, CA, USA, Jun. 2014, pp. 1–6, doi: 10.1145/2593069.2593168.`,
  lee14: `D. U. Lee et al., "25.2 A 1.2V 8Gb 8-channel 128GB/s high-bandwidth memory (HBM) stacked DRAM with effective microbump I/O test methods using 29nm process and TSV," in IEEE ISSCC Dig. Tech. Papers, Feb. 2014, pp. 432–433, doi: 10.1109/ISSCC.2014.6757501.`,
  hbm4: `JEDEC, High Bandwidth Memory (HBM4) DRAM, JESD270-4, Arlington, VA, USA, Apr. 2025.`,
  js002: `ESDA/JEDEC Joint Standard for Electrostatic Discharge Sensitivity Testing – Charged Device Model (CDM) – Device Level, ANSI/ESDA/JEDEC JS-002-2025, Jul. 2025.`,
  simLI: `M. Simicic et al., "FI-CDM and LICCDM testing on wafer, single die and package levels," in Proc. 46th EOS/ESD Symp., 2024, pp. 1–7, doi: 10.23919/EOS/ESD61719.2024.10702171.`,
  tamm: `P. Tamminen and T. Viheriäkoski, "Die-to-die ESD discharge current analysis," in Proc. 45th EOS/ESD Symp., Oct. 2023, pp. 1–11, doi: 10.23919/EOS/ESD58195.2023.10287764.`,
  johns: `D. Johnsson, P. Tamminen, T. Viheriäkoski, and H. Gossner, "Discharge waveforms of emulated die-to-die ESD discharges," in Proc. 45th EOS/ESD Symp., Oct. 2023, pp. 1–9, doi: 10.23919/EOS/ESD58195.2023.10287762.`,
  esda3d: `EOS/ESD Association, Inc., "What exactly is ESD for 3D ICs?," May 1, 2021. [Online]. Available: https://www.esda.org/news/what-exactly-is-esd-for-3d-ics/`,
};
const order = [];
const c = (...keys) => "[" + keys.map(k => { if (!REFS[k]) throw new Error("ref " + k); if (!order.includes(k)) order.push(k); return order.indexOf(k) + 1; }).join(", ") + "]";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.title = "고속 D2D 인터페이스의 ESD 보호 기술 추세";
pres.author = "ESD Analysis";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ── 레이아웃 ──
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 2.2, w: 11.9, h: 1.6, fontSize: 36, bold: true, color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 4.0, w: 11.9, h: 1.4, fontSize: 18, color: C.accent6, valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.75, fontSize: 26, bold: true, color: C.text1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "src", type: "body", x: 0.6, y: 6.92, w: 10.6, h: 0.35, fontSize: 10, color: C.accent5, valign: "middle", margin: 0 }, text: "" } },
    { text: { text: "고속 D2D ESD 보호 추세 · 2026.12", options: { x: 0.6, y: 7.18, w: 6, h: 0.25, fontSize: 9, color: C.accent5, margin: 0 } } },
  ],
  slideNumber: { x: 12.3, y: 7.1, w: 0.5, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
});

// ── 공통 도우미 ──
let n = 0;
const tb = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, fontSize: 14, color: C.text1, valign: "top", objectName: "t" + (++n) }, o));
const card = (s, x, y, w, h, fill) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { type: "none" }, objectName: "card" + (++n) });
const badge = (s, x, y, label, fill) => { s.addShape(pres.shapes.OVAL, { x, y, w: 0.5, h: 0.5, fill: { color: fill || C.accent1 }, line: { type: "none" }, objectName: "badge" + (++n) }); tb(s, label, { x, y, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle" }); };
const bullets = (items, o) => items.map((t, i) => ({ text: t, options: Object.assign({ bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 6 }, o) }));
const chartBase = {
  catAxisLabelColor: HEX.dk2, valAxisLabelColor: HEX.dk2, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, dataLabelFontFace: "+mn-lt", dataLabelFontSize: 10, dataLabelColor: HEX.dk1,
  titleFontFace: "+mn-lt", titleFontSize: 12, titleColor: HEX.dk1, legendFontFace: "+mn-lt", legendFontSize: 10, legendColor: HEX.dk2,
  valGridLine: { color: "D9DEE4", size: 0.5 }, catGridLine: { style: "none" }, valAxisTitleFontFace: "+mn-lt", valAxisTitleFontSize: 10, valAxisTitleColor: HEX.dk2,
};
const content = (sec, title) => { const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec }); s.addText(title, { placeholder: "title" }); return s; };
const src = (s, t) => s.addText(t, { placeholder: "src" });

// ═════ 1. 표지 ═════
pres.addSection({ title: "표지" });
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "표지" });
  s.addText("고속 D2D 인터페이스의 ESD 보호 기술 추세", { placeholder: "title" });
  s.addText("SerDes · 칩렛(UCIe) · HBM(TSV 적층) — 공개 문헌 기준 정리\n2026년 12월", { placeholder: "body" });
  s.addNotes("공개된 표준·백서·학회 논문만을 근거로 정리. 메모리 3사(Samsung, SK hynix, Micron)가 HBM TSV ESD를 직접 다룬 논문은 검색 범위에서 확인되지 않음.");
}

// ═════ 2. 요약 ═════
pres.addSection({ title: "요약" });
{
  const s = content("요약", "핵심: 보호 소자는 줄이고, 공정 관리와 회로 내성이 대신한다");
  const items = [
    ["1", "목표 전압 하향", `외부 핀 CDM 250 V 유지, 224G PAM4급은 최소 125 V ${c("icwp2")}. D2D는 30 V → 5 V(2024~) → 3 V(2028 이후) ${c("icwp2p2")}, 웨이퍼 간 하이브리드 본딩은 0 V 지향 ${c("esdaroad", "natel")}`, C.accent1],
    ["2", "책임 이동: 소자 → 공정", `μbump 미세화로 ESD 소자를 둘 면적이 없음. 5 V·3 V는 이오나이저만으로 보장되지 않아 공정 평가(ANSI/ESD SP17.1)가 전제 ${c("icwp2p2", "simSem")}`, C.accent4],
    ["3", "SerDes: 용량 예산 안의 공동 설계", `T-coil·분산 보호, 저용량 SCR, 드라이버 기생 다이오드를 2차 보호로 활용 ${c("galal", "ito", "dejong", "huang")}`, C.accent2],
    ["4", "HBM·TSV: 전용 보호 최소화", `TSV에 전용 ESD 없이 완성품 CDM 1.5 kV 이상 보고 ${c("nagata")}. 메모리 3사의 TSV ESD 논문은 공개 문헌에서 확인 안 됨`, C.accent3],
  ];
  items.forEach(([k, h, b, col], i) => {
    const x = 0.6 + (i % 2) * 6.15, y = 1.45 + Math.floor(i / 2) * 2.65;
    card(s, x, y, 5.95, 2.45);
    badge(s, x + 0.3, y + 0.3, k, col);
    tb(s, h, { x: x + 1.0, y: y + 0.3, w: 4.7, h: 0.5, fontSize: 19, bold: true, valign: "middle" });
    tb(s, b, { x: x + 0.3, y: y + 1.0, w: 5.4, h: 1.35, fontSize: 14, color: C.text2 });
  });
  src(s, "번호는 마지막 참고문헌 목록(IEEE 양식)을 따름");
}

// ═════ 3. D2D CDM 로드맵 ═════
pres.addSection({ title: "목표 로드맵" });
{
  const s = content("목표 로드맵", "D2D CDM 목표: 30 V에서 5 V, 3 V로 — 10 V 중간 단계는 철회됨");
  const steps = [
    ["30 V", "CoW 공정·전기 테스트 노출 D2D", "이오나이저 전압 균형 능력과 부합", C.accent2],
    ["10 V", "2021–2024 중간 목표 (JEP157A)", "2024년 이후 로드맵에서 삭제", C.accent5],
    ["5 V", "2024년 양산부터, 본딩 피치 10 µm 이하", "2024–2028 전환기", C.accent1],
    ["3 V", "2028년 이후", "피크 45–70 mA", C.accent4],
    ["0 V", "웨이퍼 간(W2W) 본딩", "SP17.1 공정 평가로 위험 없음 확인 시 보호 불필요", C.text2],
  ];
  steps.forEach(([v, a, b, col], i) => {
    const y = 1.35 + i * 1.08;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y, w: 1.25, h: 0.85, rectRadius: 0.08, fill: { color: col }, line: { type: "none" }, objectName: "step" + i });
    tb(s, v, { x: 0.6, y, w: 1.25, h: 0.85, fontSize: 22, bold: true, color: C.background1, align: "center", valign: "middle" });
    tb(s, a, { x: 2.05, y: y + 0.02, w: 4.6, h: 0.45, fontSize: 14, bold: true, strike: i === 1 ? "sngStrike" : undefined });
    tb(s, b, { x: 2.05, y: y + 0.45, w: 4.6, h: 0.4, fontSize: 12, color: C.text2 });
  });
  s.addChart(pres.charts.BAR, [
    { name: "작은 다이 (7.2 pF)", labels: ["125 V", "30 V", "5 V", "3 V"], values: [1900, 455, 76, 46] },
    { name: "큰 다이 (55 pF)", labels: ["125 V", "30 V", "5 V", "3 V"], values: [3000, 720, 120, 72] },
  ], Object.assign({}, chartBase, {
    x: 7.0, y: 1.3, w: 5.75, h: 5.3, barDir: "col", barGapWidthPct: 60,
    chartColors: [HEX.accent2, HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    valAxisLogScaleBase: 10, valAxisMinVal: 10, valAxisMaxVal: 10000, valAxisTitle: "CDM 피크 전류 (mA, 로그)", showValAxisTitle: true,
    showTitle: true, title: "CDM 목표 전압별 피크 전류 (JS-002 환산)", showLegend: true, legendPos: "b", objectName: "chart_ipk",
  }));
  src(s, `출처: 로드맵·조건 ${c("icwp2p2")} Sec. 4.3, Executive Summary; 피크 전류 ${c("icwp2p2")} Table 1. 보고서 본문 요약에는 5 V 기준 75–116 mA로 표기되어 Table 1과 약간 다름`);
}

// ═════ 4. 왜 낮춰야 하나: 면적·용량 ═════
{
  const s = content("목표 로드맵", "왜 낮춰야 하나: ESD 소자의 용량이 μbump 패드보다 크다");
  const stats = [["0.1 fF/mA", "ESD 소자 용량 계수"], ["0.05–0.1 µm²/mA", "ESD 소자 면적 계수"], ["15–30 nF", "D2D 100만 개, 35 V 목표 시 총 용량"]];
  stats.forEach(([v, l], i) => {
    const y = 1.35 + i * 1.55;
    card(s, 0.6, y, 4.6, 1.35);
    tb(s, v, { x: 0.85, y: y + 0.15, w: 4.2, h: 0.7, fontSize: 30, bold: true, color: C.accent1 });
    tb(s, l, { x: 0.85, y: y + 0.85, w: 4.2, h: 0.4, fontSize: 13, color: C.text2 });
  });
  tb(s, `UCIe-3D 기준 5 V ESD만으로 D2D 전력의 15–24 % ${c("natel")}`, { x: 0.6, y: 6.05, w: 4.6, h: 0.7, fontSize: 13, bold: true, color: C.accent4 });
  s.addChart(pres.charts.BAR, [
    { name: "I/O당 용량 (fF)", labels: ["ESD @125 V", "ESD @30 V", "ESD @5 V", "ESD @3 V", "μbump 패드 (Gen0)", "하이브리드 패드 (Gen5)"], values: [190, 45.5, 7.6, 4.6, 5.9, 0.84] },
  ], Object.assign({}, chartBase, {
    x: 5.6, y: 1.3, w: 7.15, h: 5.3, barDir: "col", barGapWidthPct: 50,
    chartColors: [HEX.accent1, HEX.accent1, HEX.accent1, HEX.accent1, HEX.accent5, HEX.accent5],
    showValue: true, dataLabelPosition: "outEnd", valAxisLogScaleBase: 10, valAxisMinVal: 0.01, valAxisMaxVal: 1000,
    dataLabelFormatCode: "General", valAxisTitle: "용량 (fF, 로그)", showValAxisTitle: true, showLegend: false,
    showTitle: true, title: "I/O당 ESD 용량(계산) vs 패드 자체 용량", objectName: "chart_cap",
  }));
  src(s, `계수·총량 ${c("icwp2p2")} Sec. 1.3; ESD 용량 = 0.1 fF/mA × 7.2 pF 다이의 피크 전류(앞 슬라이드)로 계산; 패드 용량 ${c("haque")}`);
  s.addNotes("ESD 용량은 계수 × 피크 전류로 단순 계산한 값(본 자료 계산). 예: 5 V → 76 mA × 0.1 fF/mA = 7.6 fF. μbump 패드 5.9 fF와 같은 크기라 5 V 이상 보호는 패드 용량을 두 배 이상으로 만든다.");
}

// ═════ 5. 외부 SerDes: 전압 예산 ═════
pres.addSection({ title: "SerDes" });
{
  const s = content("SerDes", "외부 SerDes: 250 V 유지, 초고속만 125 V — FinFET 전압 예산 부족");
  s.addChart([
    { type: pres.charts.BAR, data: [{ name: "드라이버에 걸리는 전압 (6 A)", labels: ["1차 보호만", "2차 보호 추가"], values: [7.5, 3] }], options: { chartColors: [HEX.accent1], barGapWidthPct: 80, showValue: true, dataLabelFormatCode: "0.0" } },
    { type: pres.charts.LINE, data: [{ name: "FinFET 파괴 전압 ≤ 4 V", labels: ["1차 보호만", "2차 보호 추가"], values: [4, 4] }], options: { chartColors: [HEX.accent4], lineSize: 2, lineDataSymbol: "none", showValue: false } },
  ], Object.assign({}, chartBase, {
    x: 0.6, y: 1.3, w: 5.6, h: 5.3, valAxisMinVal: 0, valAxisMaxVal: 8, valAxisTitle: "전압 (V)", showValAxisTitle: true, showLegend: true, legendPos: "b", showTitle: true, title: "CDM 250 V(설계 목표 6 A)에서의 전압 예산", objectName: "chart_budget",
  }));
  const rows = [
    ["목표", `표준 I/O 250 V. 224 Gb/s PAM4는 ESD 부하가 75 fF로 제한되어 최소 125 V, 피크 2.5 A ${c("icwp2")}`],
    ["1차 보호만", `다이오드 약 6 V + 클램프 약 1.5 V + 배선 수백 mV ≈ 7.5 V > 파괴 전압 4 V ${c("dejong")}`],
    ["직렬 저항의 한계", `6 A 목표에서 10 Ω 직렬 저항만으로도 속도가 약 15 Gb/s로 제한 ${c("dejong")}`],
    ["대응", `드라이버를 병렬 분기로 나눠 분기마다 큰 저항, 드라이버 드레인-웰 기생 다이오드를 2차 보호로 사용 → 추가 용량 없이 약 3 V ${c("dejong")}`],
  ];
  rows.forEach(([h, b], i) => {
    const y = 1.35 + i * 1.32;
    tb(s, h, { x: 6.6, y, w: 6.1, h: 0.4, fontSize: 16, bold: true, color: i === 3 ? C.accent3 : C.text1 });
    tb(s, b, { x: 6.6, y: y + 0.42, w: 6.1, h: 0.85, fontSize: 13, color: C.text2 });
  });
  src(s, `출처: ${c("icwp2")} Sec. 2 및 Fig. 2; ${c("dejong")} (Synopsys 112G/224G 백서 기반). 전압 분배값은 원문 추정치`);
}

// ═════ 6. SerDes 기법 계보 ═════
{
  const s = content("SerDes", "SerDes 보호 기법: 용량을 '숨기고', 회로 안으로 넣는다");
  const t = [
    ["2002", "분산 ESD", `보호 소자를 전송선 구간에 나눠 배치 ${c("ito")}`],
    ["2003", "T-coil 광대역 보호", `0.18 µm, 10 Gb/s, 10 GHz 반사손실 −20 dB, HBM 1 kV(입력) ${c("galal")}`],
    ["2007", "T-diode", `인덕터·변압기로 다이오드 용량 상쇄, plug-and-play ${c("linten")}`],
    ["2022", "4 nm FinFET 저용량 SCR", `CDM 9 A 이상, 120 fF 미만, 동적 저항 0.5 Ω 미만 ${c("tsmc")}`],
    ["2023", "분산 'tri-coil' 수신단", `T-coil 대비 TLP·S-파라미터로 비교 ${c("drall")}`],
    ["2025", "정합망 안의 SCR (16 nm)", `5 A, 1 ns VF-TLP에서 2 V, T-coil과 함께 40 GHz 이상 ${c("huang")}`],
  ];
  const x0 = 0.6, w = 1.95, gap = 0.04;
  s.addShape(pres.shapes.LINE, { x: 0.8, y: 2.05, w: 11.7, h: 0, line: { color: HEX.accent5, width: 1.5 }, objectName: "timeline" });
  t.forEach(([yr, h, b], i) => {
    const x = x0 + i * (w + gap + 0.04);
    s.addShape(pres.shapes.OVAL, { x: x + 0.15, y: 1.9, w: 0.3, h: 0.3, fill: { color: i >= 3 ? HEX.accent1 : HEX.accent2 }, line: { color: "FFFFFF", width: 1.5 }, objectName: "tdot" + i });
    tb(s, yr, { x, y: 1.4, w, h: 0.4, fontSize: 16, bold: true, color: i >= 3 ? C.accent1 : C.accent2 });
    card(s, x, 2.45, w, 2.75);
    tb(s, h, { x: x + 0.15, y: 2.6, w: w - 0.3, h: 0.75, fontSize: 14, bold: true });
    tb(s, b, { x: x + 0.15, y: 3.4, w: w - 0.3, h: 1.75, fontSize: 12, color: C.text2 });
  });
  card(s, 0.6, 5.45, 12.15, 1.3, "FBEAEC");
  tb(s, "주의", { x: 0.85, y: 5.6, w: 1.0, h: 0.4, fontSize: 15, bold: true, color: C.accent4 });
  tb(s, `T-coil의 상호유도 전압이 ESD 내성을 떨어뜨릴 수 있고, CDM 실패 전류는 VF-TLP 결과와 일치하지 않음 ${c("kano")}. 저용량 기법 전반의 정리는 ${c("linRev")}`, { x: 1.9, y: 5.6, w: 10.6, h: 1.0, fontSize: 13, color: C.text1 });
  src(s, "파란색 = 고전적 기법, 주황색 = FinFET 이후 최근 동향");
}

// ═════ 7. 칩렛·UCIe ═════
pres.addSection({ title: "칩렛·UCIe" });
{
  const s = content("칩렛·UCIe", "칩렛 D2D: 피치가 줄수록 보호는 '회로 자체 내성'으로 수렴");
  const head = { bold: true, color: HEX.lt1, fill: { color: HEX.dk1 }, fontSize: 13, valign: "middle" };
  const cell = { fontSize: 12, color: HEX.dk1, valign: "middle" };
  const rows = [
    [{ text: "인터페이스", options: head }, { text: "본딩 피치", options: head }, { text: "CDM 목표", options: head }, { text: "보호 방식", options: head }],
    [{ text: "UCIe-S / UCIe-A", options: cell }, { text: "μbump", options: cell }, { text: "30 V", options: cell }, { text: "다이오드 + T-coil로 패드 용량 상쇄(약 20×20 µm ×2)", options: cell }],
    [{ text: "UCIe-3D", options: cell }, { text: "10 µm 미만 최적", options: cell }, { text: "5 V → 3 V 미만", options: cell }, { text: "적정 크기 인버터 드라이버의 기생 다이오드로 최대 5 V", options: cell }],
    [{ text: "W2W 하이브리드", options: cell }, { text: "3 µm 이하", options: cell }, { text: "0 V 지향", options: cell }, { text: "보호 소자 불가. 공정 관리로 대체", options: cell }],
  ];
  s.addTable(rows, { x: 0.6, y: 1.35, w: 7.4, colW: [1.75, 1.45, 1.35, 2.85], rowH: [0.45, 0.75, 0.75, 0.75], border: { type: "solid", pt: 0.5, color: "D9DEE4" }, fill: { color: HEX.lt1 }, objectName: "tbl_ucie" });
  tb(s, `표 출처: ${c("ucieHC")} slide 58, 69; ${c("ucieSNIA")}; ${c("natel")}`, { x: 0.6, y: 4.2, w: 7.4, h: 0.35, fontSize: 11, color: C.accent5 });
  const pts = [
    [`5 V ESD가 D2D 전력의 15–24 %, 30 V면 더 큼`, c("natel")],
    [`D2W는 결합 용량 65 % 증가, 전압 91 % 감소 → W2W가 전압 억제에 더 유리`, c("lin24", "simSem")],
    [`5 V 미만 보호용 I/O 회로 실증`, c("krilcic")],
    [`2 nm 트랜지스터 파괴 전압 약 3 V, 10 µm 이하 피치는 'ESD hardening' 설계 관행 필요`, c("esdaroad")],
  ];
  pts.forEach(([t, r], i) => {
    const y = 1.35 + i * 1.3;
    card(s, 8.35, y, 4.4, 1.15);
    tb(s, t + " " + r, { x: 8.55, y: y + 0.12, w: 4.0, h: 0.95, fontSize: 13, color: C.text1, valign: "middle" });
  });
  card(s, 0.6, 4.7, 7.4, 2.05);
  tb(s, "요점", { x: 0.85, y: 4.85, w: 2, h: 0.4, fontSize: 16, bold: true, color: C.accent1 });
  tb(s, bullets([
    "보호 소자 면적이 범프 면적을 넘으면 PHY가 범프 밑에 들어가지 못함",
    "5 V 이하는 별도 다이오드보다 드라이버·수신기의 기생 접합으로 해결",
    `하이브리드 본딩 실험: 피치 1 µm, 10 V 사건에서 보호 소자 없이도 3.8 V 미만 ${c("haque")}`,
  ], { fontSize: 13, color: C.text2 }), { x: 0.85, y: 5.3, w: 7.0, h: 1.4 });
  src(s, "UCIe-3D 수치는 UCIe 2.0 발표 자료 기준. 정식 규격서(uciexpress.org) 원문은 미확인");
}

// ═════ 8. HBM·TSV ═════
pres.addSection({ title: "HBM·TSV" });
{
  const s = content("HBM·TSV", "HBM 적층: 인터페이스별 노출 사건이 다르므로 보호 등급도 나뉜다");
  // 적층 단면 (단순화)
  const layers = [
    ["코어 다이 k+1", C.background2, HEX.dk1], ["코어 다이 k", C.background2, HEX.dk1], ["코어 다이 …", C.background2, HEX.dk1],
    ["베이스 다이 (로직·PHY)", "DCE3EC", HEX.dk1], ["실리콘 인터포저", "C9D3DE", HEX.dk1],
  ];
  layers.forEach(([t, f], i) => {
    const y = 1.45 + i * 0.82;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y, w: 4.2, h: 0.62, fill: { color: f }, line: { color: "B7C1CC", width: 0.75 }, objectName: "layer" + i });
    tb(s, t, { x: 0.75, y, w: 3.0, h: 0.62, fontSize: 13, valign: "middle" });
    if (i < 4) s.addShape(pres.shapes.RECTANGLE, { x: 3.95, y: y - 0.1, w: 0.12, h: 0.82, fill: { color: HEX.accent1 }, line: { type: "none" }, objectName: "tsv" + i });
  });
  tb(s, "TSV", { x: 4.12, y: 1.15, w: 0.6, h: 0.3, fontSize: 11, bold: true, color: C.accent1 });
  const tiers = [
    ["A", "코어 ↔ 코어·베이스 (TSV μbump)", `적층 중 다이 간 방전만 노출 → D2D 등급. TSV 전용 ESD 없이 완성품 CDM 1.5 kV 이상 보고 ${c("nagata")}`, C.accent1],
    ["B", "베이스 PHY ↔ 호스트 (인터포저 μbump)", `CoW 공정 노출 → 최소 30 V 권고 ${c("icwp2p2")}`, C.accent2],
    ["C", "테스트에 노출되는 범프 (DA·프로브)", `전기 테스트 노출 D2D는 최소 30 V ${c("icwp2p2")}`, C.accent4],
  ];
  tiers.forEach(([k, h, b, col], i) => {
    const y = 1.35 + i * 1.32;
    badge(s, 5.2, y + 0.05, k, col);
    tb(s, h, { x: 5.85, y, w: 6.9, h: 0.45, fontSize: 15, bold: true });
    tb(s, b, { x: 5.85, y: y + 0.45, w: 6.9, h: 0.8, fontSize: 13, color: C.text2 });
  });
  card(s, 5.2, 5.4, 7.55, 1.35, "EAF5F3");
  tb(s, bullets([
    `적층 중 CDM을 고려한 설계 ${c("kim14")}, TSV keep-out zone 안에 ESD 소자 배치 ${c("chen12")}`,
    `로직 베이스 다이가 코어 다이 I/O 용량을 줄이는 구조 ${c("lee14")}; HBM4는 2048비트·8 Gb/s로 TSV 수 증가 ${c("hbm4")}`,
  ], { fontSize: 12, color: C.text1 }), { x: 5.4, y: 5.5, w: 7.2, h: 1.2 });
  tb(s, "A 등급이 가장 약함 → 적층 공정의 대전 관리가 사실상 보호 수단", { x: 0.6, y: 5.6, w: 4.2, h: 1.1, fontSize: 14, bold: true, color: C.accent4 });
  src(s, "Samsung·SK hynix·Micron이 HBM TSV/μbump ESD를 직접 다룬 논문은 공개 문헌(ISSCC·VLSI·JSSC·EOS/ESD·IRPS 2016–2026)에서 확인되지 않음");
}

// ═════ 9. HBM: TSV 열 부하 계산 ═════
{
  const s = content("HBM·TSV", "TSV 열은 모든 다이가 공유한다: ESD 용량이 적층 수만큼 더해진다");
  s.addChart(pres.charts.BAR, [
    { name: "TSV 열 용량 증가율 (%)", labels: ["3 V", "5 V", "30 V"], values: [5.4, 9.0, 53.8] },
  ], Object.assign({}, chartBase, {
    x: 0.6, y: 1.3, w: 6.0, h: 5.3, barDir: "col", barGapWidthPct: 60, chartColors: [HEX.accent3, HEX.accent1, HEX.accent4],
    showValue: true, dataLabelPosition: "outEnd", valAxisMinVal: 0, valAxisMaxVal: 60, dataLabelFormatCode: "0.0", valAxisTitle: "기준 1.1 pF 대비 증가 (%)", showValAxisTitle: true,
    showLegend: false, showTitle: true, title: "12단, 다이 13개(코어 12 + 베이스)에 같은 목표 적용 시", objectName: "chart_tsv",
  }));
  card(s, 7.0, 1.35, 5.75, 3.4);
  tb(s, "계산 과정", { x: 7.25, y: 1.5, w: 5.3, h: 0.4, fontSize: 16, bold: true, color: C.accent1 });
  tb(s, bullets([
    `I/O당 ESD 용량 = 0.1 fF/mA × 피크 전류 ${c("icwp2p2")}`,
    "5 V: 76 mA → 7.6 fF/다이 → ×13 = 0.099 pF",
    "30 V: 455 mA → 45.5 fF/다이 → ×13 = 0.59 pF",
    "기준 열 용량 1.1 pF = 다이당 (TSV 60 + μbump 15 + 회로 10) fF × 13",
    "증가율 = 0.099 / 1.1 = 9 %, 0.59 / 1.1 = 54 %",
  ], { fontSize: 13, color: C.text1 }), { x: 7.25, y: 1.95, w: 5.3, h: 2.75 });
  card(s, 7.0, 4.95, 5.75, 1.8, "FBEAEC");
  tb(s, "의미", { x: 7.25, y: 5.08, w: 2, h: 0.4, fontSize: 16, bold: true, color: C.accent4 });
  tb(s, "30 V급 보호를 모든 다이에 넣으면 TSV 구동 RC와 CV²f 전력이 약 1.5배. 5 V급이면 10 % 이내 → 코어 TSV I/O는 D2D 최저 등급이 합리적", { x: 7.25, y: 5.48, w: 5.3, h: 1.2, fontSize: 13, color: C.text1 });
  src(s, "본 자료의 추정 계산. 피크 전류는 7.2 pF 다이 기준(하한)이며, 기준 열 용량 85 fF/다이는 가정값(TSV 지름 5 µm·깊이 50 µm·라이너 0.5 µm)");
}

// ═════ 10. 검증법 ═════
pres.addSection({ title: "검증·공정" });
{
  const s = content("검증·공정", "검증법의 이동: 패키지 CDM 시험에서 웨이퍼 레벨 저전압 시험으로");
  const cols = [
    ["기존", "JS-002 패키지 CDM (FICDM)", [`최신판 JS-002-2025 ${c("js002")}`, `100 V 미만에서는 결과가 무의미 ${c("icwp2p2")}`], C.accent5],
    ["현재 권고", "VF-TLP · cc-TLP · LICCDM", [`대표 D2D I/O만 저전압 스트레스로 확인 ${c("icwp2p2")}`, `웨이퍼·단일 다이·패키지 레벨 FICDM/LICCDM 비교 ${c("simLI")}`], C.accent1],
    ["실측·모델", "다이 간 방전 파형", [`D2D 방전 전류 분석 ${c("tamm")}`, `모사 D2D 방전 파형 측정 ${c("johns")}`, `저전압 시험 기술보고서 2026년 말 발간 예정 ${c("esdaroad")}`], C.accent2],
  ];
  cols.forEach(([tag, h, items, col], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.4, 3.9, 4.0);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.25, y: 1.6, w: 1.5, h: 0.42, rectRadius: 0.08, fill: { color: col }, line: { type: "none" }, objectName: "tag" + i });
    tb(s, tag, { x: x + 0.25, y: 1.6, w: 1.5, h: 0.42, fontSize: 13, bold: true, color: C.background1, align: "center", valign: "middle" });
    tb(s, h, { x: x + 0.25, y: 2.2, w: 3.4, h: 0.75, fontSize: 17, bold: true });
    tb(s, bullets(items, { fontSize: 13, color: C.text2 }), { x: x + 0.25, y: 3.0, w: 3.4, h: 2.3 });
  });
  card(s, 0.6, 5.6, 12.15, 1.15, "EAF5F3");
  tb(s, `업계 설문(60건 이상): 현재 적용 중인 D2D 목표가 3 V부터 70 V 초과까지(10 mA–300 mA 초과) 제각각 ${c("icwp2p2")}`, { x: 0.85, y: 5.7, w: 11.7, h: 0.95, fontSize: 14, color: C.text1, valign: "middle" });
  src(s, "FICDM = field-induced CDM, LICCDM = low-impedance contact CDM, cc-TLP = capacitively coupled TLP");
}

// ═════ 11. 공정 관리 ═════
{
  const s = content("검증·공정", "보호의 나머지 몫은 공정이 진다: 다이 전위를 수 V 안으로");
  const steps = [["다이 분리", "싱귤레이션"], ["픽업", "테이프 박리·콜렛"], ["다이 부착", "본딩 첫 접촉"], ["전기 테스트", "프로브 접촉"]];
  steps.forEach(([h, b], i) => {
    const x = 0.6 + i * 3.1;
    s.addShape(pres.shapes.CHEVRON, { x, y: 1.4, w: 2.95, h: 1.1, fill: { color: i === 2 ? HEX.accent1 : HEX.dk2 }, line: { type: "none" }, objectName: "chev" + i });
    tb(s, h, { x: x + 0.4, y: 1.5, w: 2.2, h: 0.45, fontSize: 16, bold: true, color: C.background1, align: "center" });
    tb(s, b, { x: x + 0.4, y: 1.95, w: 2.2, h: 0.4, fontSize: 12, color: C.background1, align: "center" });
  });
  tb(s, `위험 공정 단계 ${c("esda3d")}`, { x: 0.6, y: 2.6, w: 6, h: 0.3, fontSize: 11, color: C.accent5 });
  const facts = [
    ["30 V", `올바르게 설치된 이오나이저의 전압 균형 능력에 해당 ${c("icwp2p2")}`],
    ["5 V · 3 V", `이오나이저 설치만으로는 보장 불가 ${c("simSem")}`],
    ["0 V", `ANSI/ESD SP17.1 공정 평가로 위험이 없음을 확인해야 보호 생략 가능 ${c("icwp2p2")}`],
  ];
  facts.forEach(([v, t], i) => {
    const y = 3.15 + i * 1.2;
    tb(s, v, { x: 0.6, y, w: 2.2, h: 1.0, fontSize: 26, bold: true, color: i === 0 ? C.accent2 : i === 1 ? C.accent1 : C.accent4, valign: "middle" });
    tb(s, t, { x: 2.9, y, w: 4.5, h: 1.0, fontSize: 14, color: C.text1, valign: "middle" });
  });
  card(s, 7.8, 3.1, 4.95, 3.65, "FBEAEC");
  tb(s, "HBM 적층 공정 적용 (제언)", { x: 8.05, y: 3.25, w: 4.5, h: 0.45, fontSize: 16, bold: true, color: C.accent4 });
  tb(s, bullets([
    "본딩 직전 다이 전위를 공정 단계별로 실측",
    "첫 접촉 범프를 VSS·더미 범프로 배치 검토",
    "적층 순서별 불량 분포로 D2D 방전 여부 판별",
    "대표 TSV I/O를 vf-TLP·LICCDM으로 다이 단위 검증",
  ], { fontSize: 13, color: C.text1 }), { x: 8.05, y: 3.75, w: 4.5, h: 2.9 });
  src(s, "제언 항목은 본 자료의 판단이며, 앞선 Top core 불량 분석과 연결됨");
}

// ═════ 12. 결론 ═════
pres.addSection({ title: "결론" });
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "결론" });
  s.addText("결론: 초고속 D2D의 ESD는 '얼마나 막을까'보다 '얼마나 안 만들까'", { placeholder: "title" });
  s.addText([
    { text: "외부 핀은 250 V(초고속 125 V)를 유지하며 T-coil·분산·저용량 SCR로 용량을 숨긴다", options: { bullet: true, breakLine: true } },
    { text: "D2D·TSV는 5 V → 3 V → 0 V로 내려가며, 회로 자체 내성 + 공정 대전 관리가 보호를 대신한다", options: { bullet: true, breakLine: true } },
    { text: "HBM은 코어 TSV I/O가 가장 약한 고리: 적층 공정 전위 관리와 웨이퍼 레벨 검증이 핵심", options: { bullet: true } },
  ], { placeholder: "body", color: C.background1, fontSize: 17, paraSpaceAfter: 8 });
}

// ═════ 13–14. 참고문헌 ═════
pres.addSection({ title: "참고문헌" });
{
  const keys = order.slice();
  const per = 10, parts = [];
  for (let i = 0; i < keys.length; i += per) parts.push(keys.slice(i, i + per));
  parts.forEach((part, pi) => {
    const s = content("참고문헌", `참고문헌 (${pi + 1}/${parts.length})`);
    const start = pi * per;
    tb(s, part.map((k, i) => ({ text: `[${start + i + 1}] ${REFS[k]}`, options: { breakLine: i < part.length - 1, paraSpaceAfter: 4 } })), { x: 0.6, y: 1.25, w: 12.15, h: 5.6, fontSize: 11, color: C.text1 });
    src(s, "IEEE 양식. DOI가 없는 EOS/ESD 2012·2014 논문은 쪽·DOI 미기재");
  });
}

(async () => {
  await pres.writeFile({ fileName: "ESD_D2D_Trends.pptx" });
  await applyTheme("ESD_D2D_Trends.pptx", THEME);
  console.log("refs:", order.length);
})();
