# 2026 LangChain Personal Agent Hackathon 제출물 (2026.12)

작품명: **스킬 레이더 (Skill Radar)**

| 제출 항목 | 위치 |
|---|---|
| 설명서 | [description.pdf](description.pdf) |
| 시연 영상 (3분 이내) | [demo.mp4](demo.mp4) |
| 소스·README·예제 데이터·실행 방법 | 저장소 루트 [README](../../README.md), `events/`, `profile.yaml`, `state/` |
| 핵심 실행 기록 7건 | 아래 표, 원본은 [`runs/`](../../runs) |
| Deep Agents 단계, 기존/신규 범위, 알려진 한계 | 설명서 4·7장, 루트 README |

## 실행 기록 7건

`python scenarios.py` 한 번으로 7건을 차례로 만든다. 입력은 2026-12-16 실제 GitHub 주간 트렌딩 수집 스냅샷(`events/replay_2026-12-16.json`)이다.

| # | 유형 | 이벤트 | 결과 | 기록 | LangSmith |
|---|---|---|---|---|---|
| 1 | 행동 | `act_week.json` | Top 10 요약, 실험 3건, 요약 전송 승인 | [runs](../../runs/20261217-180353_1.jsonl) | [trace](https://smith.langchain.com/public/5731c7f5-df75-4d7c-be05-277c28007bdb/r) |
| 2 | 중복 | `act_week.json` 재실행 | "이미 본 후보뿐" 판단, LLM 호출 0, 침묵 | [runs](../../runs/20261217-180353_2.jsonl) | [trace](https://smith.langchain.com/public/acb86bc8-9c60-4900-968a-e0e0c3a0d848/r) |
| 3 | 침묵 | `quiet_week.json` | 새 후보 0개, LLM 호출 0, 침묵 | [runs](../../runs/20261217-180353_3.jsonl) | [trace](https://smith.langchain.com/public/e50727d9-ae33-416d-bd4f-7cc17ffcc7f0/r) |
| 4 | 보류 | `irrelevant_week.json` | AI와 무관한 후보만 와서 보류 | [runs](../../runs/20261217-180353_4.jsonl) | [trace](https://smith.langchain.com/public/eedd4cf2-1ea8-42e1-b6bc-592d41452353/r) |
| 5 | 승인 거절 | `reject_week.json` | 사용자 거절(n), 전송 안 함 | [runs](../../runs/20261217-180353_5.jsonl) | [trace](https://smith.langchain.com/public/a4133706-9c86-45e0-86d1-178ee6eb2e66/r) |
| 6 | 개인화 | `personal_week.json` | 핀·관심 없음 반영, Top 10 중 3개 바뀜 | [runs](../../runs/20261217-180353_6.jsonl) | [trace](https://smith.langchain.com/public/ecf9d04a-ae93-4c9b-83c3-59f1d4b96e7f/r) |
| 7 | 목표 변경 | `goal_week.json` | 목표 메모리 변경, 순위와 실험 과제가 바뀜 | [runs](../../runs/20261217-182010_7.jsonl) | [trace](https://smith.langchain.com/public/52ac2abd-cff8-44d4-80ee-abe4e1f215dd/r) |

## 재현

```bash
pip install -r requirements.txt
cp .env.example .env        # ANTHROPIC_API_KEY 만 채우면 됨
python scenarios.py         # 기록 7건
python prefs.py serve       # http://127.0.0.1:8765 에서 결과 화면
```
