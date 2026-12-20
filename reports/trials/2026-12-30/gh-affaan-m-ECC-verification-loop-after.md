# 스킬 적용 (.agents/skills/verification-loop/SKILL.md)

과제: 당신은 팀 코드 리뷰어다. 코딩 에이전트가 만든 아래 변경을 푸시 전에 검증하고, 리뷰어가 읽을 근거를 남겨라. 요구사항: '로그인 실패가 5회 이상인 사용자를 반환, 사용자 조회와 리포트 내보내기 추가'. 프로젝트는 Python이고 pytest, ruff가 있다. 실제로 명령을 실행할 수는 없으니, 어떤 단계를 어떤 명령으로 돌릴지와 코드를 읽어 예상되는 결과를 구분해 적어라.

```diff
+++ b/logparse/auth.py
+import json, os
+def load_events(path):
+    events = []
+    for line in open(path):
+        events.append(json.loads(line))
+    return events
+
+def failed_logins(events, threshold=5):
+    counts = {}
+    for e in events:
+        if e["status"] == "failed":
+            counts[e["user"]] = counts.get(e["user"], 0) + 1
+    return [u for u, c in counts.items() if c > threshold]
+
+def lookup_user(conn, name):
+    return conn.execute(f"SELECT * FROM users WHERE name = '{name}'")
+
+def export_report(user, outdir):
+    os.system("tar czf " + outdir + "/" + user + ".tgz /var/log/app/" + user)
+++ b/tests/test_auth.py
+def test_failed_logins():
+    ev = [{"user":"a","status":"failed"}]*7 + [{"user":"b","status":"failed"}]*2
+    assert failed_logins(ev) == ["a"]
```
출력: 검증 보고서(단계별 명령·상태 표)와 푸시 가능 여부 한 줄.

# 검증 보고서

이 환경에서는 명령을 실행할 수 없었다. 아래 "상태"는 모두 **미실행**이고, "예상 결과"는 diff를 읽고 추정한 값이다. 실행 결과로 간주하지 말고, 푸시 전에 작성자나 리뷰어가 해당 명령으로 확인해야 한다.

## 단계별 명령·상태

| 단계 | 실행할 명령 | 상태 | 코드 읽기로 예상한 결과 |
|---|---|---|---|
| 1. Build | `python -m compileall -q logparse tests` | 미실행 | 문법 오류 없음, 통과 예상 |
| 2. Types | `pyright . 2>&1 \| head -30` | 미실행 | `tests/test_auth.py`에서 `failed_logins`가 정의되지 않아 `reportUndefinedVariable` 1건 예상 |
| 3. Lint | `ruff check . 2>&1 \| head -30` | 미실행 | `auth.py`의 `import json, os`에서 E401, 테스트의 `failed_logins`에서 F821 예상 (ruff 기본 규칙 기준) |
| 4. Tests | `pytest --cov=logparse --cov-report=term-missing 2>&1 \| tail -50` | 미실행 | `test_failed_logins`가 import 누락으로 `NameError`를 내며 실패할 것으로 예상. import를 고치면 7회/2회 케이스는 통과. `load_events`, `lookup_user`, `export_report`는 테스트가 없어 커버리지 80% 미달 가능성이 높음 |
| 5. Security | `grep -rnE "os\.system\|subprocess.*shell=True\|execute\(f\|SELECT.*\{" --include="*.py" .` | 미실행 | `os.system` 1건, SQL f-string 1건 검출 예상 |
| 6. Diff | `git diff --stat` / `git diff HEAD~1 --name-only` | 미실행 | 2개 파일 변경 예상 (`logparse/auth.py`, `tests/test_auth.py`) |

단계 5는 스킬의 기본 grep(`sk-`, `api_key`, `console.log`)이 JS 중심이라 Python용 패턴으로 바꿨다. 하드코딩된 시크릿은 diff에서 보이지 않는다.

## Diff 리뷰에서 발견한 문제 (코드 읽기 기준)

1. **요구사항 불일치 (경계값 오류, 높음)**: 요구사항은 "5회 이상"인데 `c > threshold`라서 정확히 5회 실패한 사용자가 빠진다. `c >= threshold`로 고쳐야 한다. 테스트가 7회와 2회만 쓰므로 이 버그를 잡지 못한다. 5회와 4회 경계 케이스가 필요하다.
2. **SQL 인젝션 (치명)**: `lookup_user`가 `f"... '{name}'"`로 쿼리를 조립한다. 파라미터 바인딩(`conn.execute("SELECT * FROM users WHERE name = ?", (name,))`, 드라이버에 맞는 플레이스홀더)을 써야 한다. 반환값이 커서 객체이므로 `fetchone()`이나 `fetchall()`로 결과를 돌려주는 것이 의도에 맞는지도 확인이 필요하다.
3. **명령어 인젝션과 경로 조작 (치명)**: `export_report`가 `user`와 `outdir`를 문자열로 이어 붙여 `os.system`에 넘긴다. `user`에 `; rm -rf ...`나 `../`가 들어갈 수 있다. `subprocess.run([...], check=True)`(shell 없이)나 `tarfile` 모듈을 쓰고, `user`는 허용 문자 검증 후 경로가 `/var/log/app` 아래인지 확인해야 한다.
4. **견고성 (중간)**: `load_events`는 파일을 닫지 않고(`with open(path, encoding="utf-8")` 필요), 빈 줄이나 깨진 JSON에서 예외가 나며, `e["status"]`와 `e["user"]`가 없으면 `KeyError`가 난다. `.get`이나 오류 처리 정책이 필요하다.
5. **테스트 결함 (높음)**: `from logparse.auth import failed_logins` 누락. 새 기능 4개 중 3개는 테스트가 없다.
6. **스타일 (낮음)**: `import json, os`는 한 줄에 하나씩 쓴다.

## 최종 보고

```
VERIFICATION REPORT
==================
Build:     NOT RUN (예상 PASS)
Types:     NOT RUN (예상 FAIL, 1건)
Lint:      NOT RUN (예상 FAIL, 2건 이상)
Tests:     NOT RUN (예상 FAIL, NameError / 커버리지 미달 가능)
Security:  FAIL (코드 읽기 확인: SQL 인젝션 1, 명령어 인젝션 1)
Diff:      2 files changed (예상)

Overall:   NOT READY for PR
Target:    NOT APPLICABLE (로컬 코드 변경만 해당, 배포·대상 환경 검증 요구 없음)
Next permitted step: 아래 수정 후 1~6단계 명령을 실제로 실행해 결과를 첨부

Issues to Fix:
1. c > threshold → c >= threshold, 경계 테스트(5회/4회) 추가
2. lookup_user 파라미터 바인딩
3. export_report에서 os.system 제거, 입력 검증 및 경로 제한
4. load_events 리소스·오류 처리
5. 테스트 import 추가, lookup_user/export_report/load_events 테스트 추가
6. import 한 줄 한 개로 분리
```

**푸시 가능 여부: 불가 — 보안 취약점 2건(SQL·명령어 인젝션)과 "5회 이상" 요구사항 위반이 있고, 테스트도 실패할 것으로 예상되므로 수정 후 실제 실행 결과를 첨부해 다시 검토하라.**