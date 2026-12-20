# 스킬 없이

과제: Claude Code 세션에서 detect_bruteforce.py 탐지 스크립트를 작업하다가 Codex 로 넘겨야 한다. 지금까지: 목표=같은 IP 5분 내 실패 5회 이상 탐지. 결정=300초 정확 경계는 포함 안 함, 화이트리스트 10.0.0.5 제외. 수정한 파일=detect_bruteforce.py, tests/test_window.py. 통과한 검사=pytest tests/test_parse.py (2 passed). 실패한 검사=tests/test_window.py::test_boundary_300s. 폐기한 접근=정규식 한 줄 파서(타임존 줄에서 깨져서 버림). 남은 일=윈도 로직 수정, 화이트리스트 처리, CSV 출력. 다음 에이전트(Codex)에게 전달할 인수인계 문서를 작성하라. 그리고 Codex 입장에서 이 문서만 보고 바로 할 첫 행동을 말하라.

# 인수인계: detect_bruteforce.py (Claude Code → Codex)

## 목표
같은 IP에서 5분(300초) 이내에 로그인 실패가 5회 이상이면 브루트포스로 탐지한다.

## 확정된 결정
- **윈도 경계:** 300초 정확 경계는 포함하지 않는다. 두 이벤트의 시간차가 정확히 300초이면 같은 윈도로 보지 않는다. 즉 `차이 < 300`일 때만 같은 윈도다.
- **화이트리스트:** `10.0.0.5`는 탐지에서 제외한다.

## 수정한 파일
- `detect_bruteforce.py`
- `tests/test_window.py`

## 검사 상태
| 검사 | 결과 |
|---|---|
| `pytest tests/test_parse.py` | 통과 (2 passed) |
| `tests/test_window.py::test_boundary_300s` | **실패** (원인은 아직 확인 안 됨) |

## 폐기한 접근
- **정규식 한 줄 파서:** 타임존이 들어간 로그 줄에서 깨져서 버렸다. 같은 방식으로 되돌아가지 말 것.

## 남은 일 (순서대로)
1. 윈도 로직 수정: 위 경계 결정에 맞춰 `test_boundary_300s`를 통과시킨다.
2. 화이트리스트 처리: `10.0.0.5` 제외 구현 (결정만 됐고 구현은 아직 안 됨).
3. CSV 출력 구현.

## 주의
- 실패 원인이 코드 버그인지 테스트 기대값 오류인지는 아직 모른다. 위 경계 결정을 기준으로 판단하고, 테스트를 고칠 때는 결정과 일치하는지 확인할 것.
- `test_parse.py`는 통과 상태이므로 파서 변경 시 회귀를 확인할 것.

---

## Codex의 첫 행동
`pytest tests/test_window.py::test_boundary_300s -x`를 실행해 실패 메시지(기대값과 실제값)를 확인한다. 그다음 `detect_bruteforce.py`의 윈도 비교 부분(`<`와 `<=`, 경계 처리)을 열어 "정확히 300초는 제외" 결정과 맞는지 대조한다.