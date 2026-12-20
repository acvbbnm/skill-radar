# 스킬 적용 (skills/deja-handoff/SKILL.md)

과제: Claude Code 세션에서 detect_bruteforce.py 탐지 스크립트를 작업하다가 Codex 로 넘겨야 한다. 지금까지: 목표=같은 IP 5분 내 실패 5회 이상 탐지. 결정=300초 정확 경계는 포함 안 함, 화이트리스트 10.0.0.5 제외. 수정한 파일=detect_bruteforce.py, tests/test_window.py. 통과한 검사=pytest tests/test_parse.py (2 passed). 실패한 검사=tests/test_window.py::test_boundary_300s. 폐기한 접근=정규식 한 줄 파서(타임존 줄에서 깨져서 버림). 남은 일=윈도 로직 수정, 화이트리스트 처리, CSV 출력. 다음 에이전트(Codex)에게 전달할 인수인계 문서를 작성하라. 그리고 Codex 입장에서 이 문서만 보고 바로 할 첫 행동을 말하라.

# 인수인계: detect_bruteforce.py (Claude Code → Codex)

## 목표
같은 IP에서 5분(300초) 이내에 로그인 실패가 5회 이상이면 브루트포스로 탐지한다.

## 확정된 결정
- **윈도 경계**: 두 이벤트의 간격이 정확히 300초이면 같은 윈도에 포함하지 않는다. 즉 상한은 배타적(exclusive)이다.
- **화이트리스트**: `10.0.0.5`는 탐지 대상에서 제외한다.

## 수정한 파일
- `detect_bruteforce.py`
- `tests/test_window.py`

## 검사 상태
| 검사 | 결과 |
|---|---|
| `pytest tests/test_parse.py` | 통과 (2 passed) |
| `tests/test_window.py::test_boundary_300s` | **실패** |

## 폐기한 접근
정규식 한 줄 파서. 타임존이 포함된 줄에서 깨져서 버렸다. 같은 방식으로 되돌아가지 않는다.

## 남은 일
1. **윈도 로직 수정**: `test_boundary_300s`를 통과시킨다. 정확히 300초 간격은 윈도 밖이어야 한다.
2. **화이트리스트 처리**: `10.0.0.5`를 제외한다.
3. **CSV 출력**: 탐지 결과를 CSV로 출력한다.

## 중단 지점과 주의사항
- 윈도 경계 로직이 아직 결정(배타적 경계)과 맞지 않는 상태로 보인다. 이는 실패 테스트로 추정한 것이므로 코드에서 직접 확인해야 한다.
- 이 문서는 사용자가 제공한 요약이다. 세션 원문 기록에서 추출한 것이 아니므로, 코드나 테스트와 어긋나는 부분은 실제 파일을 기준으로 한다.
- `test_parse.py`가 통과 중이므로 파서는 건드리지 않는다. 수정 후에도 재실행해 회귀가 없는지 확인한다.
- 푸시, 삭제 같은 외부 변경 작업은 사용자 확인 없이 하지 않는다.

---

## Codex의 첫 행동
실패를 먼저 재현한다.

```
pytest tests/test_window.py::test_boundary_300s -x
```

실패 메시지로 기대값과 실제값을 확인한 뒤, `detect_bruteforce.py`의 윈도 비교 부분(`<=` 300 대 `< 300` 같은 경계 조건)을 찾아 결정에 맞게 고친다. 그다음 `tests/test_window.py` 전체와 `tests/test_parse.py`를 돌려 확인하고, 화이트리스트와 CSV 출력으로 넘어간다.