# 스킬 없이

과제: 보안 로그 탐지 도구를 만든다: (a) auth.log 파서, (b) sliding window 탐지 규칙, (c) 허용 IP 목록 처리, (d) JSON 결과 출력, (e) pytest 테스트. 한 에이전트가 코디네이터가 되어 워커 에이전트들에게 나눠 맡기려 한다. 어떻게 쪼개고, 무엇을 병렬로 하고 무엇을 순서대로 하며, 각 워커에 무엇을 넘기고 결과를 어떻게 모을지 구체적으로 계획하라.

# 코디네이터 계획

## 원칙
- **계약을 먼저 고정한 뒤 병렬로 진행한다.** 병렬 작업이 깨지는 주된 원인은 인터페이스 불일치다.
- **워커마다 소유 파일을 분리한다.** 서로의 파일은 수정하지 못하고, 계약 변경은 코디네이터에게만 요청한다.
- 테스트는 구현 워커와 **다른 워커**가 계약만 보고 작성한다. 그래야 구현자의 오해가 테스트에 그대로 복제되지 않는다.
- 워커의 "완료" 보고는 믿지 않고 코디네이터가 직접 pytest를 돌려 확인한다.

## 단계별 흐름

```
Phase 0 (직렬, 코디네이터)  계약 + 픽스처 확정
        │
Phase 1 (병렬)  ┌ W-A 파서
                ├ W-B 탐지기
                ├ W-C 허용목록 + JSON 출력
                └ W-D 테스트
        │
Phase 2 (직렬)  통합: cli.py 배선, 전체 pytest
        │
Phase 3 (직렬)  실패 건을 소유 워커에게 반송 → 재검증 → 완료
```

## Phase 0: 코디네이터가 직접 수행 (워커 투입 전)

생성물:
1. 레이아웃: `src/secdetect/{models,parser,detector,allowlist,report,cli}.py`, `tests/`, `tests/fixtures/`
2. `models.py` (계약의 핵심):
   ```python
   @dataclass(frozen=True)
   class AuthEvent:
       ts: datetime            # tz-aware
       host: str
       process: str
       kind: str               # "failed_login" | "invalid_user" | "accepted_login" | "other"
       user: str | None
       src_ip: str | None
       lineno: int
       raw: str

   @dataclass(frozen=True)
   class Rule:
       name: str
       kinds: frozenset[str]
       window_seconds: int
       threshold: int          # count >= threshold이면 발동

   @dataclass(frozen=True)
   class Finding:
       rule: str
       src_ip: str
       window_start: datetime
       window_end: datetime
       count: int
       users: tuple[str, ...]
       linenos: tuple[int, ...]
   ```
3. 함수 시그니처 (본문은 `raise NotImplementedError`):
   - `parse_lines(lines: Iterable[str], year: int, tz: tzinfo) -> Iterator[AuthEvent]`
   - `detect(events: Iterable[AuthEvent], rule: Rule) -> list[Finding]`
   - `Allowlist.from_file(path) -> Allowlist`, `Allowlist.is_allowed(ip: str) -> bool`
   - `build_report(findings, meta: dict) -> dict`, `write_report(report, path|None)`
4. **미리 내려둘 결정** (워커가 각자 다르게 해석하지 않도록):
   - syslog 시각에는 연도가 없으므로 `year`를 인자로 받고, 연말/연초 롤오버는 이전 줄보다 월이 작아지면 연도 +1로 처리
   - 윈도우 경계: `[t - window, t]` 닫힌 구간, 임계값은 `>=`
   - 한 연속 burst당 Finding 1건. 윈도우 내 카운트가 임계값 아래로 내려갔다가 다시 넘으면 새 Finding
   - 탐지기는 입력을 ts 기준으로 정렬한 뒤 처리하고, 키는 `src_ip`
   - 허용 IP는 탐지 **전에** 이벤트에서 제외하고, 제외 건수는 `meta.skipped_allowlisted`에 기록
   - 허용 목록 형식: 한 줄에 IP 또는 CIDR, `#` 주석, 빈 줄 무시, IPv4/IPv6 모두 지원, 잘못된 줄은 줄 번호가 포함된 `ValueError`
   - 파싱 불가 줄은 예외 없이 `kind="other"`로 보존하거나 건너뛰고, 건너뛴 수는 `meta.unparsed_lines`에 기록
5. JSON 출력 스키마(`docs/schema.md`): `{"meta": {...}, "findings": [{"rule","src_ip","window_start","window_end","count","users","linenos"}]}`. 시각은 ISO 8601.
6. 공용 픽스처: `tests/fixtures/auth_sample.log` (실패 로그인 burst, 정상 로그인, 알 수 없는 줄, 연말 롤오버 포함)와 `allowlist.txt`

## Phase 1: 병렬 (각 워커는 독립 브랜치/worktree)

| 워커 | 소유 파일 | 입력 | 완료 기준 |
|---|---|---|---|
| **W-A 파서** | `parser.py` | models.py, 샘플 로그, 위 결정 사항 | `Failed password`, `Invalid user`, `Accepted ...`, IPv6, `last message repeated`, 연도 롤오버 처리. 임의 입력에도 예외 없음 |
| **W-B 탐지기** | `detector.py` | models.py, 경계/burst 규칙 | deque 기반 O(n) 슬라이딩 윈도우, 입력 정렬, burst 중복 억제, 빈 입력 처리 |
| **W-C 허용목록+출력** | `allowlist.py`, `report.py` | models.py, `docs/schema.md` | `ipaddress` 모듈로 CIDR 매칭, 오류 줄 번호 보고, 스키마대로 직렬화(datetime→ISO, tuple→list) |
| **W-D 테스트** | `tests/test_*.py` | **models.py와 시그니처, 결정 사항만** (구현 코드는 보지 않음) | 모듈별 단위 테스트 + 경계값 테스트(정확히 임계값, 윈도우 경계, 정렬 안 된 입력, 허용 CIDR 경계, 스키마 검증) |

참고:
- W-C는 두 모듈 모두 작아서 한 워커로 묶는다. 에이전트를 더 쪼개면 조율 비용이 이득보다 커진다.
- W-D는 구현이 끝나기 전에는 테스트가 NotImplementedError로 실패하는 것이 정상이다.

### 각 워커에 넘기는 프롬프트 구성
1. 목표 한 문장과 소유 파일 목록 (이 외 수정 금지)
2. `models.py`, 해당 함수 시그니처, Phase 0의 결정 사항 (전문 첨부)
3. 완료 기준과 실행할 명령 (`pytest tests/test_<모듈>.py` 등)
4. 계약이 모호하거나 틀려 보이면 임의로 해석하지 말고 **질문 목록으로 반환**할 것
5. 반환 형식 고정:
   ```
   - 변경 파일:
   - 구현 요약 (5줄 이내):
   - 실행한 명령과 결과:
   - 계약 해석상의 가정/의문:
   - 알려진 한계:
   ```

## Phase 2: 통합 (직렬)
1. 병합 순서: W-C → W-A → W-B → W-D. 파일이 겹치지 않아 충돌은 없어야 하며, 충돌이 나면 소유권 위반이므로 원인을 추적한다.
2. 코디네이터가 `cli.py`를 작성한다. 파이프라인은 `parse → allowlist 필터 → detect → build_report → write_report`이고, 옵션은 `--log`, `--allowlist`, `--window`, `--threshold`, `--year`, `--out`이다.
3. 코디네이터 또는 W-D가 e2e 테스트를 추가한다. `auth_sample.log`를 CLI로 돌려 출력 JSON을 스키마와 기대값에 대해 검증한다.
4. 전체 `pytest`를 직접 실행한다.

## Phase 3: 실패 처리
- 실패를 원인별로 분류해 소유 워커에게 **실패 로그와 재현 명령**을 담아 반송한다.
  - 구현 버그 → 해당 구현 워커
  - 테스트 오류 → W-D
  - 계약 모호 → 코디네이터가 결정을 문서에 추가하고 관련 워커 전원에게 통보
- 수정 라운드는 최대 2회로 제한한다. 그래도 안 풀리면 코디네이터가 직접 수정한다.

## 결과 취합 체크리스트
- [ ] `pytest` 전체 통과 (코디네이터가 직접 실행)
- [ ] 워커별 가정/한계 보고를 모아 `README`의 "알려진 한계"에 반영
- [ ] 임계값 정확히 일치, 허용 IP 제외, 파싱 불가 줄 포함 입력의 e2e JSON이 스키마와 일치
- [ ] 소유권 위반(타 워커 파일 수정) 없음, `git diff --stat`으로 확인