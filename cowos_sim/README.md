# CoWoS-L MIP 공정 — Blender 동역학·간섭 시뮬레이션

HBM/GPU 실장 → Compression Mold → Back-grind → Carrier debond·Saw → SiP(기판) 실장을 Blender 5.x에서 3D 애니메이션으로 재현하고, 각 공정의 기구 간섭(collision)을 정량적으로 판정한다.

| 파일 | 내용 |
|---|---|
| `cowos_core.py` | 형상·동역학·간섭 계산 (numpy만 사용, bpy 없이 단독 실행 가능) |
| `cowos_blender.py` | 해석을 실행하고 Blender 씬·키프레임·카메라를 만든 뒤 `.blend` 저장, 렌더링 |
| `out/results.json` | 전체 수치 결과 (가정 파라미터 포함) |
| `out/cowos_mip_process.blend` | Blender에서 열어 타임라인 재생 (1–647 frame) |
| `out/0*_*.jpg` | 공정 단계별 3D 렌더 (Cycles) |
| `out/cowos_mip_process.mp4` | 전체 공정 애니메이션 |
| `out/cowos_clearance_plots.png` | 동역학 시간이력, MC 분포, collet 높이 window, grind 분포 |

```bash
blender -b -P cowos_blender.py -- --out out --stills --anim
```

```bash
pip install bpy scipy matplotlib && python cowos_blender.py --out out --stills
```

## 1. 모델

**형상**: HBMSimulator v1.2.56의 `SIP_PRESETS.b300` + `SIP_STACK_DEF` + MIP 웨이퍼 설정(scr 0.8, edge 3) + Micron HBM3E-12H(PKG 720 µm)를 그대로 썼다.

| 항목 | 값 |
|---|---|
| MIP (CoWoS-L) | 50 × 58 mm, RDL_BK 10 + EMC_LSI 60 + RDL_FR 20 = 90 µm, glass carrier 775 µm |
| GPU ×2 | 26 × 28 × 750 µm, y = ±14.5 mm, gap 1.0 mm |
| HBM ×8 | 11 × 11 × 720 µm, x = ±19.5 mm, y = ±8.25 / ±20.75 mm |
| µbump | 40 µm, 모든 칩 공통 |
| HBM–GPU / HBM–HBM 간격 | 1.0 / 1.5 mm |
| Overmold | 최고 칩 위 100 µm (z_moldTop = 0.98 mm) |
| Grind 목표 | min(HBM, GPU) = 720 µm 높이에서 평탄화, 추가로 5 µm 더 연삭(overgrind) |
| 웨이퍼 | 300 mm, pitch 50.8 × 58.8 mm, 웨이퍼당 12 site |
| SiP 기판 | 77.5 × 77.5 × 2.5 mm, C4 80 µm |

**동역학**: 본딩 헤드는 두 자유도로 모델링했다.

- **XY 갠트리 서보**: 2차계, ωn = 2π·25 Hz, ζ = 0.7, 속도·가속도 feed-forward. min-jerk 궤적으로 120 mm를 0.2 s에 이동(최대 1.76 g).
- **툴팁 구조모드**: ωs = 2π·60 Hz, ζs = 0.02. 갠트리 가속도로 가진된다.
- **수직 운동식**: q̈ + 2ζsωs·q̇ + ωs²·q = −a_gantry
- **Z 하강**: XY 정지 후 t_wait = 20 ms를 기다린 뒤 min-jerk 하강(60 ms), 이어서 2 mm/s 서치로 접촉한다.
- **적분**: dt = 0.2 ms, semi-implicit Euler.

**간섭 판정**

- **SAT 간격 계산**: 움직이는 조립체(die + collet + head body)와 이미 실장된 칩을 OBB로 두고 분리축정리(15축)로 부호 있는 간격을 구한다. 양수는 간격, 음수는 관통 깊이다.
- **BVH 교차검증**: Blender `mathutils.BVHTree.overlap`로 메시 수준 교차를 따로 확인한다.
- **음성대조**: collet 높이를 10 µm로 줄이면 GPU→HBM 순서에서 8건 모두 SAT와 BVH가 함께 충돌을 잡는다. HBM→GPU 순서에서는 0건이다. 두 방법의 판정은 모든 경우 일치했다.

**Monte-Carlo (N = 20,000, 1σ)**: XY 2 µm, θ 0.005°, 툴 tilt 0.01°, HBM 두께 3.3 µm, GPU 두께 1.7 µm, bump 1 µm. 여기에 동역학 잔류진동 오프셋을 더했다.

> 장비·산포 값(본딩 헤드 치수, 서보 대역폭, σ, 블레이드 폭, 캡 keep-out 등)은 **가정값(ASSUMED)**이다. `cowos_core.P`에서 바꿔 다시 실행할 수 있다.

## 2. 결과 요약

| 공정 | 판정 항목 | 최소 간격 (worst) | 충돌확률 |
|---|---|---|---|
| GPU 실장 | head body ↔ 기실장 GPU (수직) | 481 µm | 0 |
| HBM 실장 | head body ↔ GPU (오버행 2 mm > gap 1 mm, 수직) | **451 µm** | 0 |
| HBM 실장 | die ↔ GPU (수평) | 986 µm | 0 |
| HBM 실장 | head body ↔ 인접 HBM | 478 µm | 0 |
| Mold | release film ↔ 칩 상면 (bow 40 µm) | 54 µm (GPU) | 0 |
| Back-grind | HBM 상면 미노출 (EMC 잔류) | −13 µm | **9.2 %** |
| Saw | kerf ↔ HBM 외곽 (chipping 20 µm 포함) | 212 µm | 0 |
| Saw | flange ↔ MIP (blade exposure 1.2 mm, 절삭깊이 0.875 mm) | 325 µm | 0 |
| SiP 실장 | MIP ↔ DSC 캡 (수평) / head body ↔ 캡 (수직) | 1.22 mm / 1.38 mm | 0 |

### 해석

**1) 실장 시 기구 간섭은 없다.** 가장 좁은 곳은 HBM 본딩 시 head body가 GPU 위로 넘어가는 부분이다(head body는 다이보다 각 변 2 mm 크고, HBM–GPU 간격은 1 mm). 이때 수직 간격은 다음과 같다.

c = (t_HBM + h_collet) − t_GPU = (720 + 500) − 750 = 470 µm

3σ 두께 산포(10 + 5 µm)와 tilt(0.03° × 16 mm = 8 µm)를 빼면 약 451 µm가 남는다. 충돌 임계 collet 높이는 아래와 같다(그림 c).

| 실장 순서 | HBM3E 720 µm | HBM4 775 µm |
|---|---|---|
| GPU→HBM | **50 µm** | 25 µm |
| HBM→GPU | 25 µm | 50 µm |

- **결론**: 더 낮은 칩을 먼저 실장해야 여유가 커진다. HBM3E(720 µm)에서는 HBM을 먼저 실장하는 쪽이 유리하다.
- **설계 여유**: collet 높이 500 µm는 임계값의 10배로 충분하다.
- **수평 간격**: 수평 die–die 임계 gap은 20 µm(3σ)에 불과해 1 mm 설계에서는 문제가 되지 않는다.

**2) 동역학 결과는 충돌이 아니라 정밀도 문제다.** 이동 중 툴팁의 진동 진폭은 134 µm지만, 접촉 시점의 잔류 진동은 4.9 µm로, 가정한 배치 산포(σ 2 µm)보다 크다. ζs = 0.02, 60 Hz 모드의 감쇠 시정수는 다음과 같다.

τ = 1/(ζs·ωs) = 1/(0.02 × 377) = 133 ms

| t_wait | 접촉 시 잔류 진동 | cycle |
|---|---|---|
| 0 ms | 3.2 µm | 310 ms |
| 20 ms | 4.9 µm | 330 ms |
| 50 ms | 2.2 µm | 360 ms |
| 100 ms | 1.6 µm | 410 ms |

잔류 진동은 t_wait에 단조롭게 줄지 않는다. 접촉 시점의 진동 위상에 따라 달라지기 때문이다. 대책은 input shaping이나 구조 감쇠 강화다.

**3) Back-grind는 실제로 위험한 항목이다.** 목표 높이가 공칭 HBM 상면보다 5 µm 아래라서, HBM 두께 산포(3σ = 10 µm)를 고려하면 9.2 %의 HBM 위에 EMC가 남는다. 이는 방열 경로가 막히는 불량이다. 미노출 확률을 1e-4 이하로 낮추는 데 필요한 overgrind는 다음과 같다.

overgrind ≥ z(1e-4)·σ_tot = 3.72 × √(3.3² + 1.0² + 1.5²) = 3.72 × 3.76 = **14 µm**

이 경우 HBM Top-Die Si는 최대 약 30 µm 깎인다. GPU는 계획대로 35 ± 4 µm 연삭된다.

**4) Saw: 레이아웃상 HBM 외곽이 MIP 경계와 일치한다.** hbmX + w/2 = 19.5 + 5.5 = 25.0 mm = MIP 반폭이므로 keep-out이 0이다.
- **현재 가정에서는 통과**: scribe 0.8 mm, blade 0.3 mm일 때 kerf까지 230 µm가 남아 통과한다.
- **판정 반전 조건**: MIP 50 mm를 *절단 후 외형*으로 해석하거나 blade가 0.76 mm 이상이면 kerf가 HBM을 침범한다.
- **권고**: hbmX ≤ 19.3 mm, 즉 keep-out 0.2 mm 이상을 확보한다.

## 3. 한계

- Bullet(Blender Rigid Body)은 collision margin(기본 40 µm)이 µbump 높이와 같은 크기여서 µm 단위 간격을 판정하는 데 의미가 없다. 그래서 강체 접촉은 SAT/BVH로 직접 계산했다.
- EMC 유동에 의한 die shift, reflow 시 self-alignment, 웨이퍼·MIP warpage의 열-기계 연성은 이번 범위에서 다루지 않았다. Warpage는 HBMSimulator FEM 결과를 bow로 넣어 연동할 수 있다.
