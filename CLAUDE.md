# CLAUDE.md

이 저장소에서 작업하는 Claude 세션용 지침.

## 사용자

- 반도체 패키징(HBM·첨단 패키징 불량분석) 박사급 엔지니어. 답변은 전문적이고 간결하게, 한국어로.
- 수식·이론은 구체적 수치를 대입해 계산 과정을 보인다. 그림은 3D로 전체를 조망하는 쪽을 선호한다.
- 정확성 최우선. 불확실한 사실은 단정하지 않는다.

## 저장소 구성

| 경로 | 내용 |
| --- | --- |
| `hbm_quiz/` | HBM 이해도 평가 문항집 (14개 분야, 약 2,390문항). 주 작업 대상 |
| `.claude/skills/hbm-quiz/SKILL.md` | 문항집 작업 규칙·완료 게이트·EA/DA 역할. **hbm_quiz 작업 전에 반드시 읽는다** |
| `scripts/verify_report_html.py` | 메일 HTML 발송 전 검증기. 예약 작업(모닝 리서치 브리프)이 master 의 raw URL 로 받아 쓴다 — **경로를 옮기거나 지우지 않는다** |
| `.claude/settings.json` | 예약 작업용 권한 (Gmail 발송) |
| `kospi/` | **보관 전용.** 중단된 KOSPI 리포트 작업(키움 수집기·규격 문서·리포트 산출물). 요청이 없으면 수정하지 않는다 |

KOSPI 리포트 작업은 2026-12 에 중단돼 `kospi/` 로 옮겨 보관했다. 그 안의 경로 표기는 `kospi/` 기준이다.

## hbm_quiz 빠른 참조

```
cd hbm_quiz
python3 tools/validate.py --gate --out /tmp/val.md   # 차단 E 0, W 0
python3 tools/build.py                               # data/*.json → dist/HBM_quiz.html
node tools/smoke.js dist/HBM_quiz.html               # 그림 렌더·JS 오류
node tools/layout_check.js --out /tmp/layout         # 화면 결함 0
node tools/e2e.js dist/HBM_quiz.html                 # 응시·채점 흐름
```

- 문항 데이터 `data/NN_CODE.json` 은 분야별 정본, `template.html` 은 앱 코드, `original_v8.html` 은 수정 금지 비교 기준.
- 기준 문서: `docs/agents/STANDARDS.md`(용어·난이도·사실 기준), `CONVENTIONS_W3.md`(공통 가정값), `LAYOUT_RULES.md`(화면 규칙).
- 계산 문항은 정답·오답 값을 스크립트로 재계산한다 (`tools/num/`).
- 배포본은 `dist/HBM_이해도평가_v<N>.html` 로 복사해 전달한다.
- 사용자는 주간 사용량을 아끼길 원한다 — 서브에이전트는 꼭 필요할 때만, 한 번에 하나씩.

## 공통 규칙

- 자격증명·키 값은 파일·커밋·출력에 쓰지 않는다. TLS 검증을 끄거나 `HTTPS_PROXY` 를 해제하지 않는다.
- 커밋·산출물에 모델 식별자를 적지 않는다.
- Python 은 표준 라이브러리 위주(numpy 없음 가정), Node 22 사용 가능. 한글을 `\uXXXX` 이스케이프로 쓰지 않는다.
- 임시 파일은 저장소 루트가 아니라 세션 scratchpad 나 `/tmp` 에 둔다.
