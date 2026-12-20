# 에이전트별 스킬 설치 위치와 확인 방법 (2026-12-15 공식 문서 기준)

에이전트는 플레이북을 쓸 때 이 표를 근거로 "어디에, 어떻게, 어떻게 확인하고, 어떻게 되돌리는지"를 적는다.
README 설치 명령이 이 표와 다르면 README 를 우선하되, 차이를 한 줄로 밝힌다.

## 원칙
- 처음 시도는 **프로젝트(워크스페이스) 범위**로 설치한다. 실험용 폴더 하나에서만 켜지고, 폴더를 지우면 끝이라 되돌리기 쉽다.
- 스킬은 지시문과 스크립트를 실행할 수 있다. 설치 전에 SKILL.md 와 scripts/ 를 훑어보고, 네트워크 호출·파일 삭제·자격증명 접근이 있는지 확인한다.
- Windows 에서는 경로의 `~` 가 `%USERPROFILE%`(예: C:\Users\<이름>) 이다. 명령 예시는 PowerShell 로 적는다.

## Claude Code — https://code.claude.com/docs/en/skills
| 범위 | 위치 |
|---|---|
| 개인 | `~/.claude/skills/<skill-name>/SKILL.md` |
| 프로젝트 | `.claude/skills/<skill-name>/SKILL.md` (시작 폴더부터 repo 루트까지) |
| 플러그인 | 세션 안: `/plugin marketplace add <owner/repo>` → `/plugin install <plugin>@<marketplace>`, 호출은 `/plugin-name:skill-name`. 터미널: `claude plugin marketplace add …` / `claude plugin install …` (claude CLI 가 PATH 에 있을 때만. 데스크톱 앱 사용자는 세션 안 명령을 쓴다) |
- 확인: 세션에서 `/skills`. 안 보이면 `/reload-skills`. 직접 호출 `/skill-name`.
- 반영: `~/.claude/skills/`, 프로젝트 `.claude/skills/` 는 감시되어 현재 세션에 바로 반영. 플러그인은 `/reload-plugins`.
- Windows: SKILL.md 에 `shell: bash` 인데 Git Bash 가 없으면 실패한다 → Git Bash 설치 또는 `shell: powershell`.
- 되돌리기: 스킬은 해당 `<skill-name>` 폴더 삭제. 플러그인은 세션 안 `/plugin` 관리 화면에서 제거(터미널 제거 명령은 버전마다 다를 수 있어 `claude plugin --help` 로 확인).

## Codex — https://learn.chatgpt.com/docs/build-skills
| 범위 | 위치 |
|---|---|
| 저장소 | `$CWD/.agents/skills`, `$REPO_ROOT/.agents/skills` |
| 개인 | `$HOME/.agents/skills` |
- 설치: 큐레이션 스킬은 `$skill-installer <name>`, 그 외는 폴더째 위 위치에 복사(SKILL.md 에 name, description 필수).
- 확인: `/skills` 또는 `$` 입력 후 목록. 안 보이면 Codex 재시작.
- 되돌리기: `~/.codex/config.toml` 에 `[[skills.config]]` `path = ".../SKILL.md"` `enabled = false`, 또는 폴더 삭제 후 재시작.

## Gemini CLI — https://geminicli.com/docs/cli/using-agent-skills/
| 범위 | 위치 |
|---|---|
| 개인 | `~/.gemini/skills/` 또는 `~/.agents/skills/` |
| 워크스페이스 | `.gemini/skills/` 또는 `.agents/skills/` |
- 설치: `gemini skills install <github-url>` (기본 개인 범위, `--scope workspace` 로 프로젝트만). 로컬 폴더는 `gemini skills link <path>`.
- 확인: 세션에서 `/skills list`, 바꾼 뒤엔 `/skills reload`.
- 되돌리기: `gemini skills uninstall <name>` 또는 세션에서 `/skills disable <name>`.

## 공통 팁
- `.agents/skills/` 는 Codex 와 Gemini CLI 가 함께 읽는다. 한 번 복사로 두 에이전트에서 비교할 수 있다. Claude Code 는 `.claude/skills/` 를 따로 쓴다.
- npm 으로 배포된 스킬 묶음(`npx <pkg> ...`)은 Node.js 가 필요하다. 확인: `node -v` (README 가 요구하는 버전 이상인지).
- 하네스·프레임워크류(스킬이 아닌 것)는 위 위치가 아니라 README 의 실행 방법을 따른다. 기존 설정을 덮어쓰는 설치(예: 전역 설정 파일 교체)는 먼저 백업 명령을 적는다.
