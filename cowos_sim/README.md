# CoWoS-L MIP 공정 (MI455X) — Blender 동역학·간섭 + HBMSimulator FEM warpage 연동

공정 흐름은 아래와 같다. Blender 5.x로 3D 애니메이션을 만들고, 각 단계의 기구 간섭을 정량 판정한다.

1. HBM·GPU·IOD·dummy를 한 개씩 실장한다.
2. Mass reflow
3. Compression mold
4. Back-grind
5. Carrier debond와 Saw
6. SiP 기판 실장

휨(warpage)은 **HBMSimulator v1.2.56의 FEM 해석 결과**(von Kármán 비선형 후처리 포함)를 그대로 가져와 쓴다.

| 파일 | 내용 |
|---|---|
| `fem/fem_run.js` | HBMSimulator HTML을 headless Chromium(Playwright)에서 실행해 FEM 7개 case의 휨 필드를 추출한다. |
| `fem/fem_mi455x.json` | 추출된 FEM 휨 필드(µm, 하면, 중앙 기준). |
| `cowos_core.py` | 형상, 동역학, 간섭, 휨 연동 계산. numpy/scipy만 쓰며 bpy 없이 단독 실행된다. |
| `cowos_blender.py` | 해석을 수행하고 Blender 씬 2개를 구성한 뒤 `.blend` 저장, 스틸·애니메이션을 렌더링한다. |
| `out/results.json`, `out/timeline.json` | 전체 수치(가정값 포함)와 프레임별 공정 구간·캡션. |
| `out/cowos_mip_process.blend` | `Wafer_process`(1–480 f), `Site_process`(1–2344 f) |
| `out/0*_*.jpg` | 단계별 Cycles 렌더 |
| `out/cowos_mip_process.mp4` | 전체 공정 애니메이션. 12 fps, 약 2분(v1 대비 약 3.6배 길다). |
| `out/warp_maps.png` | FEM 휨 맵 6장 |
| `out/cowos_clearance_plots.png` | 동역학, η별 간격 분포, 지표 대 (1−η), grind 분포 |

```bash
node fem/fem_run.js HBMSimulator_v1.2.56.html fem/fem_mi455x.json        # FEM 재추출 (선택)
```

```bash
pip install bpy scipy matplotlib pillow
```

```bash
python cowos_blender.py --out out --stills --anim
```

## 1. 형상: HBMSimulator `SIP_PRESETS.mi455x`

| 항목 | 값 |
|---|---|
| MIP (CoWoS-L) | 54 × 88 mm. 인터포저 90 µm, glass carrier 775 µm. 절단 후 54.5 × 88.5 mm |
| GPU ×2 | 21 × 33 × 750 µm, y = ±17.3 mm |
| IOD ×2 | 20 × 5 × 750 µm, y = ±37 mm |
| HBM ×12 | 11 × 9 × 770 µm (12H), x = ±17 mm, y = ±5, ±15, ±25 mm |
| Dummy ×4 | 11 × 9 × 750 µm, (±17, ±35) mm |
| µbump / overmold / grind 목표 | 40 µm / 130 µm / mipT = 750 µm |
| 웨이퍼 | 300 mm, 8 site. 160 die를 실장한다. |
| SiP 기판 | 105 mm |

실장 순서는 GPU → IOD → dummy → HBM이다. 낮은 칩을 먼저 놓고, 같은 종류 안에서는 중앙에서 바깥으로 진행한다. 헤드는 site마다 20회 이동한다.

## 2. FEM warpage 연동

| 공정 | FEM case | T | 휨 (NL, µm) | 비고 |
|---|---|---|---|---|
| 실장 (carrier + 인터포저) | W1_attach | 25 °C | **3093** (선형 7007) | 원통형 분기: y-edge 5.4 mm, x-edge 0.2 mm |
| Mold (칩 실장, EMC 전) | W2_chips | 175 °C | −91 | |
| Grind (몰드 후) | W3_mold | 25 °C | 2050 | |
| Debond → Saw | W5_debond | 25 °C | **−4305** (cry) | |
| MIP pick | M1_mip | 25 °C | −1050 (선형) | |
| C4 reflow | M1_mip | 250 °C | +254 | |
| SiP 접합 후 | S1_sip | 25 / 250 °C | −786 / +46 | 실측 −351 / +120 |

**척 평탄화 모델**: 자유 휨 w(x,y)가 척(진공·porous chuck·tape)에 눌려 비율 η만큼 펴지고, 남는 휨은 아래와 같다고 둔다.

w_res = (1 − η)·w

η는 장비에 따라 다르므로, 판정 기준별로 **필요한 η\***를 역산했다.

| 판정 | 자유 상태 (η = 0) | 기준 | η\* |
|---|---|---|---|
| 실장: footprint 내 비평탄도 | 1900 µm (W1, die footprint 내 최대) | ≤ 10 µm (µbump coplanarity) | **0.9947** = 1 − 10/1900 |
| 실장: head body ↔ 인접 칩 | 373 µm (평탄 477 µm) | ≥ 0 | 0 (휨이 있어도 충돌 없음) |
| Mold: release film ↔ 칩 상면 | −26 µm (175 °C, span 146 µm) | ≥ 0 | **0.18** = 26/146 |
| Saw: kerf 위치 들림 | 5842 µm (W5) | < tape 절입 30 µm | **0.9949** = 1 − 30/5842 |
| Grind: 미노출 확률 (overgrind 8 µm) | 50 % | < 1e-3 | **0.9927** |

- **실장**: 휨은 *충돌*이 아니라 *접합 품질*을 좌우한다.
  - W1 자유 휨에서 다이가 놓이는 면의 기울기는 3.8°이고, 비평탄도는 1.9 mm에 이른다.
  - 진공척이 99.5 % 이상 평탄화하지 못하면 µbump 비접합(non-wet)이 생긴다.
- **Saw**: 가장 엄격한 조건이다(η\* = 0.9949).
  - debond 후 웨이퍼는 −4.3 mm로 cry 형태가 된다.
  - 링 프레임 tape의 장력과 진공으로 99.5 %를 눌러야 blade가 tape까지 균일하게 절입한다.

## 3. 기구 간섭 (평탄, MC N = 20,000)

| 공정 | 판정 | 최소 간격 | P(충돌) |
|---|---|---|---|
| GPU 실장 | head body ↔ GPU | 480 µm | 0 |
| IOD 실장 | die ↔ GPU (gap 0.7 mm) | 685 µm | 0 |
| HBM 실장 | head body ↔ GPU (오버행) | 500 µm | 0 |
| HBM 실장 | head body ↔ 인접 HBM | **477 µm** | 0 |
| Saw | kerf ↔ HBM/IOD 외곽 | 4.71 mm | 0 |
| Saw | flange ↔ MIP | 295 µm | 0 |
| SiP 실장 | MIP ↔ DSC 캡 (수평) / head body ↔ 캡 | 1.21 / 1.41 mm | 0 |

**HBM 실장 시 head body 수직 간격**: head body는 다이보다 각 변이 2 mm 크고, HBM–GPU 간격은 1 mm이므로 body가 GPU 위로 넘어간다. collet 높이 h_tip = 500 µm로 계산하면 다음과 같다.

c = (t_HBM + h_tip) − t_GPU = (770 + 500) − 750 = 520 µm

여기서 두께 3σ 합 (3×3.3 + 3×1.7 = 15 µm)과 tilt (3×0.01° × 11 mm ≈ 6 µm)를 빼면 약 500 µm가 남는다.

**HBM ↔ HBM**: 같은 높이의 칩끼리라 아래와 같이 가장 좁다.

c = 500 − 3σ(10 + 10) − tilt ≈ 477 µm

**충돌 임계 collet 높이**(sweep)

| 실장 순서 | HBM 720 | HBM 770 (MI455X) |
|---|---|---|
| 얇은 칩 먼저 | 50 µm | 25 µm |
| HBM 먼저 | 25 µm | 45 µm |

**BVH 교차검증**(`mathutils.BVHTree.overlap`)

- **공칭**: 0건.
- **음성대조** (collet 10 µm, HBM 먼저 실장): 20건. GPU, dummy를 놓을 때 head body가 HBM에 걸린다. SAT 판정과 일치한다.

**동역학**: 갠트리는 25 Hz, ζ = 0.7, 툴팁 모드는 60 Hz, ζ = 0.02로 모델링했다. 결과는 최대 1.91 g, 이동 중 툴팁 진동 145 µm, 접촉 시 잔류 진동 5.3 µm다. 잔류 진동은 충돌 원인이 아니라 배치 정밀도 문제다(σ_xy 2 µm보다 크다).

## 4. Back-grind: overgrind 산출

GPU·IOD·dummy는 750 µm로 grind 목표 높이(mipT)와 같다. HBM은 770 µm이므로 20 µm 이상 연삭되어 항상 노출된다. 문제는 750 µm 칩이다. 칩 상면의 산포를 다음 세 요인으로 합성했다.

- 두께 1.7 µm
- bump 1.0 µm
- grind 1.5 µm

σ_tot = √(1.7² + 1.0² + 1.5²) = 2.48 µm

- overgrind 5 µm일 때: z = 5/2.48 = 2.02, P(미노출) = Φ(−2.02) ≈ **2.2 %** (MC 2.17 %)
- P < 1e-3이 되려면: og ≥ 3.09 × 2.48 = 7.7 → **8 µm** (MC 0.08 %)

이때 HBM top-die Si는 공칭 28 µm(산포 포함 10–47 µm) 연삭된다. 척 평탄도가 부족하면(η = 0.99) GPU 미노출이 11 %까지 올라간다. 그래서 grind에서도 η ≥ 0.993이 필요하다.

## 5. SiP 실장

**Pick (25 °C)**: MIP 단품의 휨은 −1050 µm(cry)이다. 평탄한 collet에는 중앙만 닿는다.
- 가장자리가 1.05 mm 처지지만, 캡 상면까지 여유가 1.41 mm라 통과한다.

**C4 reflow (250 °C)**: MIP 휨은 +254 µm(smile)로 바뀐다.
- 평탄한 기판을 가정하면 C4 gap은 최대 254 µm다.
- 허용 25 µm를 넘는 위치가 82 %에 달한다.
- 실제로는 기판의 동시 휨과 C4 붕괴가 이를 상당 부분 상쇄한다. 이 모델은 기판 휨을 포함하지 않는다.

**접합 후 FEM과 실측 비교**

| 온도 | FEM | 실측 |
|---|---|---|
| 25 °C | −786 µm | −351 µm |
| 250 °C | +46 µm | +120 µm |

부호와 경향은 맞지만 크기는 2.2배 차이가 난다. 25 °C에서 과대평가하는 원인으로 underfill, 기판 CTE, 소성(크리프) 이완이 빠진 점을 추정한다.

## 6. 가정 (ASSUMED, `cowos_core.P`)

| 분류 | 가정값 |
|---|---|
| 툴 형상 | collet 높이 500 µm, head body 오버행 2 mm |
| 산포 (1σ) | σ_xy 2 µm, θ 0.005°, tilt 0.01°, HBM 두께 3.3 µm, Si 두께 1.7 µm, grind 1.5 µm |
| Saw | blade 300 µm, exposure 1.2 mm, tape 절입 30 µm |
| 공차 | µbump coplanarity 10 µm, C4 허용 gap 25 µm |
| 기타 | DSC keep-out 1.5 mm |

- 휨 그림은 FEM 값을 확대해 표시했다(웨이퍼 ×3, MIP ×5).
- 판정은 모두 실제 크기로 계산했다.

## 7. 한계

- **척 평탄화 모델**: 강성 기반 접촉 해석이 아니라 (1−η) 선형 축소로 근사했다.
- **기판 휨**: SiP reflow에서 기판 휨은 S1(접합 후) 결과만 표시하고, pick·reflow 판정에서는 기판을 평탄하다고 가정했다.
- **다루지 않은 현상**: EMC 유동에 의한 die shift, reflow 시 self-alignment.
- **Blender 물리**: Bullet 강체 물리는 collision margin(약 40 µm)이 판정할 간격과 같은 크기라 쓰지 않았다. 대신 SAT와 BVH로 직접 계산했다.
