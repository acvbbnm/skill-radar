# 스킬 레이더 (Skill Radar)

> 매주 GitHub에서 별이 가장 빨리 늘어난 AI 스킬·에이전트 저장소 중 **내 관심사에 가까운 10개**를 골라,
> 요약 → 상세 기능 → **적용 버튼 한 번** → **같은 과제를 스킬 없이 / 스킬을 넣고 돌려 본 전·후 비교**까지 건네주는 LangChain Deep Agent.

> 해커톤 제출물(설명서 PDF, 시연 영상, 실행 기록 7건)은 [`submissions/langchain-personal-agent-2026/`](submissions/langchain-personal-agent-2026/)에 있습니다.

AI 도구는 매일 쏟아지는데, 대부분은 "좋다던데" 하고 지나칩니다. 몰라서 못 쓰는 게 아니라
**내 환경에서 뭐가 달라지는지 확인할 시간이 없어서** 안 씁니다. 스킬 레이더는 고르고, 깔고, 재 보는 일을 대신 하고,
볼 게 없는 주에는 아무 말도 하지 않습니다.

## 대회 최소 구현 범위 대응

| 항목 | 구현 |
|---|---|
| 사용자 | `profile.yaml`: Claude Code·Codex·Gemini CLI를 쓰는 보안(블루팀) 공부 개발자. 관심사, OS, 도구. 목표는 `state/goal.md` |
| 입력 | 예약 이벤트: `weekly.py` 가 Windows 작업 스케줄러로 매주 월 09:00 실행 → GitHub 주간 트렌딩(전체 + python·typescript·javascript·shell·go·rust)을 실시간 수집. 제출용 기록은 2026-12-16 실제 수집 스냅샷(`events/replay_2026-12-16.json`, AI 관련 57건) 재생 |
| 추천 | `rank.py`(코드, LLM 없음): 이번 주 늘어난 별(log) + 관심사·목표 단어 일치 + 핀으로 쌓인 주제 관심도 → Top 10. 순서가 곧 추천이고, 이유는 첫 화면에 쓰지 않음 |
| 판단 | `create_deep_agent` 가 Top 10의 README·SKILL.md를 직접 읽고, 항목마다 한 줄 요약·상세 기능·측정 플랜을 쓰고, SKILL.md가 있으면 전·후 실험(`trial_skill`)을 돌린 뒤 보고서를 씀 |
| 결과 | `reports/<날짜>.html`: Top 10 카드(이름·한 줄·별·이번 주 증가·핀) → 누르면 요약 → 상세 기능 → **적용** → 전·후 비교(막대, 체크 항목별 근거). 실험할 수 없는 항목은 정적 점검 결과 |
| 적용 | 모든 항목에 적용 버튼. 누르면 확인창 없이 설치(스킬 폴더 복사 / npm 설치 / 저장소 받기를 코드가 결정), 되돌리기는 적용 때 만든 것만 지움 |
| 개인화 | 핀 = 구독: 그 항목의 주제어마다 관심도 +0.5, 다음 주 순위에 반영. 관심 없음 = 다음부터 제외. 목표 메모리(`state/goal.md`) = 순위와 실험 과제가 바뀜 |
| 통제 | ① 이미 본 후보뿐이면 LLM 호출 없이 침묵 ② AI와 무관한 후보만 오면 보류 ③ 순서는 코드가 정하고 에이전트는 못 바꿈 ④ 쓰기는 `/reports/**` 만 ⑤ 외부 전송 `send_digest` 는 사람 승인(예약 실행에서는 화면의 보내기 버튼) ⑥ 적용은 로컬 화면에서 온 요청만 |
| 기록 | `runs/<실행>.jsonl`: 이벤트 → 수집 수·오류 → 순위와 점수 → 도구 호출·결과 → 승인 여부 → 최종 행동/보류 사유. LangSmith trace 도 함께 |

## 매주 자동으로 받기 (처음 한 번만 설정)

```bash
python -m pip install -r requirements.txt
python weekly.py install     # Windows 작업 스케줄러에 등록: 매주 월 09:00 실행, 로그인할 때 화면 서버 켜기
```

그다음은 사람이 할 일이 없습니다. 예약 시각에 수집 → 새 후보가 없으면 조용히 끝 → 있으면 순위·판단·실험·화면 생성 →
Windows 알림("이번 주 Top 10: …")이 뜹니다. 알림을 누르면 그 주 화면(`http://127.0.0.1:8765/<날짜>.html`)이 열리고,
요약을 밖으로 보낼지는 화면 맨 위의 **보내기 / 보내지 않기** 버튼으로 정합니다. 해제: `python weekly.py uninstall`.

## 실행

```bash
python -m venv .venv
. .venv/bin/activate                 # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python scenarios.py                  # 제출용 기록 7건(행동·중복·침묵·보류·승인거절·개인화·목표변경)
python prefs.py serve                # http://127.0.0.1:8765 에서 화면 열기. 적용·되돌리기·핀 버튼이 바로 동작
```

처음 실행하면 Anthropic API 키를 한 번 묻고(입력은 화면에 안 보임) `.env` 에 저장합니다.
미리 넣어 두려면 `.env.example` 을 `.env` 로 복사해 `ANTHROPIC_API_KEY=` 만 채우면 됩니다.

```bash
python doctor.py                                         # 키·인증·크레딧·네트워크 점검 (키 값은 출력 안 함)
python agent.py --event events/weekly_tick.json          # 실시간 수집 1회. 전송 승인은 y/n 으로 물어봄
python agent.py --event events/act_week.json             # 네트워크 없이 같은 후보로 재생
```

선택 설정(`.env`): `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY` (trace), `GITHUB_TOKEN` (README·SKILL.md 조회 한도 60 → 5,000/시간),
`DIGEST_WEBHOOK_URL` (승인된 요약을 Discord/Slack 으로), `RADAR_MODEL=openai:<모델명>` (다른 모델; `pip install langchain-openai`).

### 문제가 생기면

`python doctor.py` 가 원인을 한 줄로 알려 줍니다. 자주 나오는 경우:

| 증상 | 원인 | 해결 |
|---|---|---|
| `예시 문구가 들어 있습니다` / 401 | 키 자리에 `sk-...` 같은 예시가 들어감, 앞뒤 공백·따옴표 | 발급 화면에서 키 전체를 다시 복사해 `.env` 에 붙여 넣기 |
| `크레딧 부족` | API 계정에 크레딧이 없거나 아직 반영 안 됨 | Console → Billing 에서 확인. 반영까지 몇 분 걸릴 수 있음 |
| `모델 이름을 찾지 못했습니다` | 계정에서 쓸 수 없는 모델 | `.env` 에 `RADAR_MODEL=anthropic:<쓸 수 있는 모델>` |
| Windows 에서 키를 넣었는데 `없음` | 시스템 환경변수는 새 터미널에서만 보임 | `.env` 를 쓰면 무관. doctor 는 사용자 환경변수도 레지스트리에서 직접 읽음 |
| LangSmith `없음` | 키 위치를 못 찾음 | smith.langchain.com → Settings(톱니) → API Keys → Create API Key, `lsv2_` 로 시작 |
| 한글이 깨짐 (Windows) | 콘솔 인코딩 | `$env:PYTHONUTF8=1` 후 실행 |
| GitHub 접속 실패 | 회사망·프록시 | `events/replay_2026-12-16.json` 스냅샷 재생으로 실행 |

## 구조

```
agent.py        Deep Agent 정의, 통제 게이트, 승인 루프, jsonl 기록
sources.py      수집(GitHub 주간 트렌딩 + AI 관련성 규칙), README·SKILL.md 읽기
rank.py         추천 순위(코드): 주간 별 + 관심사·목표 + 핀 관심도
trial.py        전·후 실험: SKILL.md 지시문을 넣고/빼고 같은 모델로 같은 과제 실행, 블라인드 채점
ui.py           Top 10 카드 + 상세(요약·상세 기능·적용·전·후 비교) HTML, 외부 스크립트 없음
render.py       보고서 마크다운 → HTML(위험 태그 제거)
prefs.py        핀·관심 없음 저장, 로컬 화면 서버(127.0.0.1, 이 화면에서 온 요청만 받음)
apply.py        적용·되돌리기: SKILL.md → ~/.claude/skills·~/.agents/skills, CLI → npm -g, 라이브러리 → ~/skill-radar-apps, 그 외 → git clone
weekly.py       예약 실행: 작업 스케줄러 등록/해제, 실행 후 알림, 화면 서버 켜기
doctor.py       실행 전 점검, 첫 실행 키 입력
scenarios.py    제출용 시나리오 7건 일괄 실행
profile.yaml    사용자 정의
state/          seen.json(이미 본 후보), prefs.json(핀·숨김·관심도), goal.md(목표), trials.md(써본 것), applied.json ← 에이전트는 읽기만
events/         예약 이벤트와 재생 시나리오
reports/        화면 HTML, 보고서 md, radar.json, 실험 원문 trials/<날짜>/
runs/           실행 기록
outbox/         웹훅 미설정 시 승인된 요약이 저장되는 곳
```

## Deep Agent가 하는 일 / 코드가 하는 일

- **코드**: 수집, AI 관련성 필터, 이미 본 것 제외(침묵 게이트), 관심 없음 제외, 순위(`rank.py`), 승인 UI, 상태 저장, 적용·되돌리기. 규칙으로 충분한 일은 LLM에 맡기지 않습니다. 설치 방법도 모델이 쓴 글을 실행하지 않고 코드가 정합니다.
- **Deep Agent**: 프로필·목표·지난 시도 읽기 → Top 10 README 원문 확인 → SKILL.md 찾기(`list_skills`) → 항목마다 한 줄 요약·상세 기능·측정 플랜(가설·과제·지표·통과 기준·fallback) → 전·후 실험(`trial_skill`, 병렬) → 보고서·화면 데이터 작성 → 요약 전송 요청. 계획(`write_todos`)과 파일 도구는 Deep Agents 내장 기능입니다.

## 알려진 한계

- 수집은 GitHub 주간 트렌딩 페이지(HTML) 기준입니다. 페이지 구조가 바뀌면 파서를 고쳐야 하고, 트렌딩에 오르지 못한 좋은 스킬은 놓칩니다.
- AI 관련성은 이름·설명 단어 규칙이라, 설명이 빈약한 저장소는 빠지거나 무관한 것이 섞일 수 있습니다.
- 목표 메모리는 한국어로 쓰므로 자주 쓰는 주제어만 영어 단어로 옮겨 순위에 반영합니다(`rank.py` 의 `KO`).
- 전·후 실험은 SKILL.md 지시문만 넣었다 빼는 방식입니다. 훅·샌드박스·MCP가 핵심인 플러그인은 '실측 불가'로 두고 정적 점검만 합니다. 1회 실행이라 결과는 참고용입니다.
- 적용 버튼은 확인창 없이 바로 설치합니다(사용자 요구). 플러그인 마켓플레이스 설치(`/plugin`)처럼 에이전트 세션 안에서만 되는 단계는 버튼으로 대신하지 못합니다.
