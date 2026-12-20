# 스킬 적용 (skills/orchestration/SKILL.md)

과제: 보안 로그 탐지 도구를 만든다: (a) auth.log 파서, (b) sliding window 탐지 규칙, (c) 허용 IP 목록 처리, (d) JSON 결과 출력, (e) pytest 테스트. 한 에이전트가 코디네이터가 되어 워커 에이전트들에게 나눠 맡기려 한다. 어떻게 쪼개고, 무엇을 병렬로 하고 무엇을 순서대로 하며, 각 워커에 무엇을 넘기고 결과를 어떻게 모을지 구체적으로 계획하라.

# 보안 로그 탐지 도구: 코디네이터/워커 분할 계획

핵심 원칙은 **계약(타입·인터페이스)을 먼저 고정하고, 파일 소유권이 겹치지 않게 나눈 뒤 병렬로 돌리는 것**입니다. 실제 Orca 명령과 플래그는 실행 직전에 `ORCA skills get orchestration`으로 확인하고, 아래는 역할과 순서 중심으로 적었습니다.

## 1. 모듈 구조와 파일 소유권

```
secdetect/
  models.py      # LoginEvent, Alert (코디네이터 소유, 이후 동결)
  parser.py      # (a) W1
  detector.py    # (b) W2
  allowlist.py   # (c) W3
  report.py      # (d) W4
  pipeline.py    # 통합 (Phase 2, 코디네이터)
  cli.py         # 통합 (Phase 2, 코디네이터)
tests/
  test_parser.py / test_detector.py / test_allowlist.py / test_report.py   # 각 모듈 워커
  test_e2e.py, fixtures/*.log, golden/*.json                               # W5
```

각 워커는 자기 파일만 수정합니다. `models.py`를 바꿔야 하면 직접 고치지 않고 코디네이터에게 `ask`합니다.

## 2. Phase 0: 코디네이터 단독 (순차, 선행 필수)

워커를 띄우기 전에 아래를 만들어 커밋합니다. 이게 병렬 작업의 기반입니다.

1. `pyproject.toml`과 패키지 뼈대, pytest 설정.
2. `models.py`의 계약:
   ```python
   @dataclass(frozen=True)
   class LoginEvent:
       ts: datetime          # tz-aware (UTC 기준)
       host: str
       service: str          # "sshd" 등
       outcome: Literal["failure", "success", "invalid_user"]
       user: str | None
       ip: str | None
       raw: str

   @dataclass(frozen=True)
   class Alert:
       rule: str             # "brute_force", "password_spray"
       ip: str
       first_seen: datetime
       last_seen: datetime
       count: int
       users: list[str]
       severity: str
   ```
3. 함수 시그니처 (본문은 `NotImplementedError`):
   - `parse_lines(lines: Iterable[str], year: int, tz=UTC) -> Iterator[LoginEvent]`
   - `detect(events: Iterable[LoginEvent], rules: list[Rule]) -> list[Alert]`
   - `Allowlist.from_file(path)` 및 `Allowlist.is_allowed(ip: str) -> bool` (CIDR 지원)
   - `render(alerts, meta) -> str` (JSON)
4. 정책 결정을 문서(`CONTRACT.md`)에 못 박습니다.
   - auth.log에는 연도가 없으므로 `--year` 인자를 받고 기본값은 현재 연도로 합니다.
   - 허용 IP 필터는 **탐지 전에 이벤트 단계에서** 적용합니다 (pipeline 책임).
   - 파싱 불가 라인은 예외 없이 건너뛰고 건수만 센 뒤 meta에 기록합니다.
   - 윈도우 경계는 `[t - W, t]` 포함으로 하고, 한 버스트당 알림 1건(쿨다운)으로 중복을 제거합니다.
   - JSON 스키마는 `{"meta": {...}, "alerts": [...]}`이고 필드는 위 Alert와 동일하며 시간은 ISO8601입니다.
5. 대표 샘플 `tests/fixtures/sample_auth.log`를 소량 만듭니다. Failed/Accepted/Invalid user/IPv6/사용자명에 공백이 있는 케이스를 넣습니다.

## 3. Phase 1: 병렬 5개 워커 (서로 의존 없음)

각 워커는 별도 worktree와 브랜치에서 작업합니다.

| 워커 | 담당 | 핵심 요구 |
|---|---|---|
| W1 parser | `parser.py` + `test_parser.py` | sshd의 Failed password, Invalid user, Accepted(password/publickey), 연도·타임존 처리, 깨진 라인 스킵 |
| W2 detector | `detector.py` + `test_detector.py` | `deque` 기반 sliding window로 IP별 N회 실패/W초 탐지, 다중 사용자 시도(spray) 규칙, 쿨다운, 정렬 안 된 입력 처리, 경계값 테스트 |
| W3 allowlist | `allowlist.py` + `test_allowlist.py` | 파일 형식(한 줄당 IP/CIDR, `#` 주석, 빈 줄), IPv4/IPv6, 잘못된 항목 오류 메시지 (`ipaddress` 모듈 사용) |
| W4 report | `report.py` + `test_report.py` | 스키마대로 직렬화, 결정적 정렬, datetime ISO 변환, JSON Schema 검증 테스트 |
| W5 e2e tests | `fixtures/`, `golden/`, `test_e2e.py` | 계약만 보고 가상 시나리오 로그와 **손으로 계산한 기대 JSON** 작성. 통합 전까지는 `xfail` 처리 |

W2는 `LoginEvent` 객체를 직접 만들어 테스트하므로 W1을 기다리지 않습니다. W5는 구현이 아니라 명세에서 기대값을 도출하기 때문에 독립적으로 진행됩니다.

### 워커에게 넘기는 프롬프트 구성

1. **목표**: 한 문장.
2. **수정 가능 파일**: 소유 파일 목록. 그 외 수정은 금지합니다.
3. **계약**: `models.py`와 `CONTRACT.md` 경로, 그리고 해당 모듈의 시그니처.
4. **수락 기준**: 예) `pytest tests/test_detector.py -q`가 통과하고 `ruff check`에 오류가 없어야 함.
5. **금지 사항**: 계약 변경, 다른 모듈 구현, 새 의존성 추가 (필요하면 `ask`).
6. **완료 보고 형식**: 브랜치/커밋 해시, 변경 파일, 테스트 실행 결과 요약, 계약 해석상 가정과 편차.
7. **막혔을 때**: 계약이 모호하면 추측하지 말고 `ask`로 질문합니다.

## 4. Phase 2: 순차 통합 (코디네이터)

1. 완료된 브랜치를 의존 없는 순서로 머지합니다: `allowlist → report → parser → detector → e2e`.
2. 머지 후 매번 `pytest`를 직접 돌립니다. 워커의 "통과했다"는 보고를 그대로 믿지 않습니다.
3. `pipeline.py`를 작성합니다: `parse → allowlist 필터 → detect → render`.
4. `cli.py`를 작성합니다: `--log`, `--allowlist`, `--year`, `--threshold`, `--window`, `--output`.
5. W5의 `xfail`을 해제하고 e2e를 실행합니다.

## 5. Phase 3: 검증과 수정

- e2e 실패는 원인 모듈의 워커에게 재작업 태스크로 되돌립니다 (실패 로그와 기대값을 첨부). 작은 수정이면 코디네이터가 직접 합니다.
- 선택 사항으로, 다른 종류의 에이전트(예: Codex)를 리뷰 워커로 붙입니다. 범위는 탐지 누락(윈도우 경계, 시간 역순 로그), IPv6, 허용 IP 우회 가능성이며, 읽기 전용으로 두고 findings만 보고하게 합니다.

## 6. 의존 관계 (DAG)

```
P0(계약) ─┬─ W1 parser ───┐
          ├─ W2 detector ─┤
          ├─ W3 allowlist ┼─► P2(머지+pipeline/cli) ─► e2e ─► P3(리뷰/수정)
          ├─ W4 report ───┤
          └─ W5 e2e tests ┘
```

## 7. 결과 수집과 조정

- 워커 결과는 `worker_done` 보고로 받고, 코디네이터가 항목별 체크리스트(브랜치, 테스트, 편차)로 정리합니다.
- 워커의 `ask`는 계약 관련이면 코디네이터가 결정하고, 같은 결정을 `CONTRACT.md`에 반영한 뒤 영향받는 다른 워커에게도 알립니다.
- 워커가 시간 내에 끝나지 않거나 응답이 없으면 상태를 확인하고, 필요하면 같은 범위를 새 워커에 재배정합니다.
- 최종 산출물은 통합 브랜치의 전체 `pytest` 통과, 샘플 로그에 대한 CLI 실행 결과 JSON, 미해결 가정 목록입니다.

## 8. 주의할 위험

- **계약 드리프트**: `models.py` 동결과 `ask` 경로로 막습니다.
- **머지 충돌**: 파일 소유권 분리와 worktree 분리로 막습니다. 공유 파일은 코디네이터만 수정합니다.
- **테스트가 구현을 따라가는 문제**: W5의 기대값은 구현 코드가 아니라 명세에서 손으로 도출합니다.
- **시간 처리 버그**: 연도 경계(12월→1월)와 타임존은 W1이 반드시 테스트해야 하며, 리뷰에서 한 번 더 확인합니다.