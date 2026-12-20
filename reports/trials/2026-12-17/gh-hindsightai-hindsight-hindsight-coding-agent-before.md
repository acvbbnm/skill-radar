# 스킬 없이

과제: 보안 로그 탐지 스크립트 작업을 여러 세션에 걸쳐 한다. 세션마다 새로 시작해 같은 설명을 반복하고 있다. 기억해야 할 것: 규칙은 자체 YAML, 파서는 JSON Lines, 테스트는 pytest, 허용 IP 는 allowlist.txt, 지난번 실수는 IPv6 파싱 누락. 코딩 에이전트에 메모리를 붙여 세션 시작 때 이 내용이 자동으로 회상되게 하려면 무엇을 설치하고, 무엇을 저장하고, 어떻게 회상하는지 구체적으로 제시하라.

# 코딩 에이전트 메모리 구성안

저장할 내용이 5가지뿐이라 벡터 DB나 별도 메모리 서비스는 과합니다. **저장소에 커밋된 지침 파일을 세션 시작 때 자동 로드**하는 방식이 가장 확실하고, 필요하면 MCP 메모리 서버를 덧붙이면 됩니다. 어떤 에이전트를 쓰시는지 몰라서 Claude Code 기준으로 쓰고, 나머지는 대응 파일명만 적었습니다. 직접 실행해 검증한 것은 아닙니다.

## 1. 설치할 것

기본 구성은 설치할 것이 없습니다.

| 에이전트 | 세션 시작 시 자동 로드되는 파일 |
|---|---|
| Claude Code | `CLAUDE.md` |
| Codex CLI 등 | `AGENTS.md` |
| Cursor | `.cursor/rules/*.mdc` |

파일을 하나로 관리하려면 `AGENTS.md`를 원본으로 두고 `CLAUDE.md`에는 `@AGENTS.md` 한 줄만 넣습니다.

## 2. 저장할 것

**`AGENTS.md`** (항상 로드되므로 짧게 유지)

```markdown
# 보안 로그 탐지 스크립트 — 프로젝트 메모리

## 고정 규칙
- 탐지 규칙: 자체 YAML 스키마 (`rules/*.yaml`). Sigma 등 외부 포맷 아님.
- 파서 입력: JSON Lines (한 줄 = JSON 이벤트 1개). 줄 단위로 파싱, 깨진 줄은 건너뛰고 카운트.
- 테스트: pytest. 코드 변경 후 `pytest -q` 실행하고 결과 보고.
- 허용 IP: 저장소 루트 `allowlist.txt`. 코드에 하드코딩 금지.

## 과거 실수 (반드시 확인)
- IPv6 파싱 누락. IP 처리는 정규식 대신 `ipaddress` 모듈을 쓰고,
  IPv4/IPv6/CIDR 케이스를 테스트에 포함할 것. allowlist 매칭도 IPv6 확인.

@docs/lessons.md

## 세션 종료 전
- 새로 겪은 실수나 결정이 있으면 `docs/lessons.md`에 항목 추가.
```

**`docs/lessons.md`** (append-only 교훈 로그)

```markdown
# Lessons
## 2025-XX-XX IPv6 파싱 누락
- 증상: IPv6 소스 주소 이벤트가 탐지/허용 판정에서 빠짐
- 원인: IPv4 전용 정규식
- 규칙: `ipaddress.ip_address()` 사용
- 회귀 방지: tests/test_ipv6.py
```

**`tests/test_ipv6.py`**: 가장 강한 메모리는 실패하는 테스트입니다. 지침을 무시해도 pytest가 잡아줍니다. IPv6 이벤트 파싱, IPv6 allowlist 매칭, 압축 표기(`::1`), IPv4-mapped(`::ffff:1.2.3.4`) 케이스를 넣으세요.

## 3. 회상 방식

**기본 (신뢰도 높음):** 세션 시작 시 `CLAUDE.md`/`AGENTS.md`가 컨텍스트에 자동 주입됩니다. 모델의 판단에 의존하지 않습니다.

**보강 (선택): SessionStart 훅**으로 교훈 로그를 강제 주입합니다. `.claude/settings.json`:

```json
{
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "cat docs/lessons.md" } ] }
    ]
  }
}
```

**확장 (선택): MCP 메모리 서버.** 교훈이 수십 개를 넘어 파일이 비대해지면 사용합니다.

```bash
claude mcp add memory -e MEMORY_FILE_PATH=$PWD/.agent-memory.json \
  -- npx -y @modelcontextprotocol/server-memory
```

`AGENTS.md`에 "세션 시작 시 memory 서버의 `search_nodes`로 'detection-script'를 조회하라"를 추가합니다. 다만 이 방식은 모델이 지시를 따라야 호출되므로 파일 로드보다 덜 확실합니다. 그래서 고정 규칙은 파일에, 누적 이력만 MCP에 두는 편이 좋습니다.

## 4. 검증

새 세션에서 아래처럼 물어보고, 설명 없이 정확히 답하는지 확인하세요.

> 이 프로젝트의 규칙 포맷, 파서 입력 형식, 테스트 도구, 허용 IP 위치, 지난번 실수는?

## 운영 팁

- `AGENTS.md`는 50줄 이하로 유지하고, 세부 내용은 `docs/`로 분리해 `@` 임포트합니다.
- 메모리 파일은 git에 커밋하면 버전 관리와 리뷰가 됩니다.
- 허용 IP 같은 민감한 실제 값은 메모리 파일에 복사하지 말고 경로만 적으세요.