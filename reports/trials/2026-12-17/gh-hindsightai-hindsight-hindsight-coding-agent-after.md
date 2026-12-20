# 스킬 적용 (hindsight-integrations/coding-agents/skill/hindsight-coding-agent/SKILL.md)

과제: 보안 로그 탐지 스크립트 작업을 여러 세션에 걸쳐 한다. 세션마다 새로 시작해 같은 설명을 반복하고 있다. 기억해야 할 것: 규칙은 자체 YAML, 파서는 JSON Lines, 테스트는 pytest, 허용 IP 는 allowlist.txt, 지난번 실수는 IPv6 파싱 누락. 코딩 에이전트에 메모리를 붙여 세션 시작 때 이 내용이 자동으로 회상되게 하려면 무엇을 설치하고, 무엇을 저장하고, 어떻게 회상하는지 구체적으로 제시하라.

# 보안 로그 탐지 스크립트용 Hindsight 메모리 설정

## 1. 설치
이 머신에는 `hindsight-coding-agents` 플러그인이 이미 붙어 있습니다. 세션 시작 시 🧠 배너와 `↳ memory bank "coding-agent::<repo>"` 줄이 보이면 추가 설치는 필요 없습니다. 배너가 안 보이면 플러그인 설치·설정 문제이므로 `hindsight-coding-agent-setup` 스킬로 진단해야 합니다.

- 메모리는 **레포 단위 뱅크**에 쌓입니다. 워크트리는 메인 레포의 뱅크를 공유합니다. 이 작업은 항상 같은 레포에서 하세요.
- 첫 오픈 때 최근 커밋 메시지와 코드베이스 조사로 뱅크가 자동 시드되고, 세션 시작마다 백그라운드에서 보강됩니다. 별도 ingest 명령은 없습니다.

## 2. 저장할 것
대화 자체는 세션 종료 시 자동 저장됩니다. 하지만 매번 반복하던 **확정 규칙**은 문서로 명시 저장하는 편이 회상 정확도가 높습니다. 에이전트에게 다음과 같이 요청하면 됩니다: "이걸 hindsight에 저장해줘".

에이전트는 `hindsight_ingest_document`를 이렇게 호출합니다.

- **title**: `보안 로그 탐지 스크립트 – 프로젝트 규약`
- **content**:
  ```
  - 탐지 규칙: 자체 YAML 포맷으로 정의한다.
  - 파서: JSON Lines(한 줄 = 한 JSON 이벤트) 입력을 처리한다.
  - 테스트: pytest를 사용한다.
  - 허용 IP: allowlist.txt 에서 관리한다.
  - 과거 실수: IPv6 주소 파싱 누락. IP를 다루는 코드(파서, allowlist 비교,
    규칙 매칭)는 IPv4와 IPv6 케이스를 모두 처리하고 테스트해야 한다.
  ```

보강할 점은 다음과 같습니다.

- 새 기능이나 작업 단위를 시작할 때는 계획 합의 직후, 코드 작성 전에 `hindsight_capture_initiative(title, summary)`를 호출합니다. 계획이 크게 바뀌면 같은 `page_id`로 다시 호출해 같은 페이지를 갱신합니다.
- `hindsight_ingest_document`와 `hindsight_capture_initiative`가 도구 목록에 없으면 `writeTools: false` 상태입니다. 이 경우 대화 자동 저장만 동작하므로 설정을 바꿔야 합니다.

## 3. 회상
회상은 자동이며, 방식은 `autoInject` 설정에 따라 달라집니다.

| 설정 | 동작 |
|---|---|
| 기본(synthesis) | 세션 첫 프롬프트에서 메모리 전체를 종합(`reflect`)해 컨텍스트에 주입 |
| `thoughts` (Claude Code, Codex) | 처음엔 주입 없음. 요청이나 작업이 기록된 결정과 관련될 때만 짧은 노트 전달 |
| `pages` | 페이지 검색 결과 주입 |
| `recall` | 회상된 observation 주입 |
| `none` | 주입 없음. 에이전트가 `hindsight_search_pages`로 먼저 찾고, 부족하면 `hindsight_reflect` 사용 |

- **첫 프롬프트에 작업 내용을 구체적으로 적으세요.** 예: "탐지 규칙 YAML에 IP 매칭 조건 추가". 기본 모드에서는 이 프롬프트가 회상의 기준이 됩니다.
- Prime Agent 0.10+는 훅이 없어서 자동 주입이 없습니다. 세션 첫 동작으로 `hindsight_reflect`를 직접 호출해야 하고, 그 호출이 세션 저장 서버도 시작시킵니다.
- 메모리가 답에 반영되면 에이전트가 `🧠 From Hindsight memory (<page>): …` 형태로 출처를 표시합니다.

## 4. 검증과 유지
1. 새 세션에서 "이 프로젝트의 테스트 도구와 허용 IP 관리 방식은?"이라고 물어, pytest와 allowlist.txt가 나오는지 확인합니다.
2. 같은 방식으로 "과거에 놓친 파싱 문제는?"이라고 물어 IPv6 누락이 나오는지 확인합니다.
3. 메모리가 틀렸거나 오래됐다면(예: allowlist 파일명 변경) 에이전트에게 정정을 요청합니다. 에이전트는 `Correction: <주제>` 제목의 문서로 (기존 기억 → 현재 사실 → 확인 근거)를 저장하고, 최신 사실이 이전 기록보다 우선 회상됩니다.

원하시면 위 규약 문서를 지금 바로 저장하겠다고 말씀해 주세요.