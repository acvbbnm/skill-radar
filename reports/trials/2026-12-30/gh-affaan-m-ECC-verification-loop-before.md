# 스킬 없이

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

이 환경에서는 명령을 실행할 수 없어서 모든 단계가 **미실행**이다. "예상 결과"는 코드를 읽고 추정한 값이며 실행 결과가 아니다. 푸시 전에 아래 명령을 실제로 돌려 확인해야 한다.

## 단계별 명령·상태

| # | 단계 | 명령 | 상태 | 예상 결과 (코드 리딩 기반) |
|---|------|------|------|------|
| 1 | 린트 | `ruff check logparse tests` | 미실행 | **실패 예상**: `E401` (auth.py, `import json, os`), `F821` (test_auth.py, `failed_logins` 미정의) |
| 2 | 포맷 확인 | `ruff format --check logparse tests` | 미실행 | 판단 보류 (설정 파일 미확인) |
| 3 | 테스트 | `pytest -q tests/test_auth.py` | 미실행 | **실패 예상**: `NameError: name 'failed_logins' is not defined` (import 누락) |
| 4 | 테스트 (import 수정 가정) | 위와 동일 | 미실행 | 통과 예상. 단 7회/2회만 검사하므로 아래 경계값 버그를 잡지 못함 |
| 5 | 보안 점검 (선택) | `ruff check --select S logparse` | 미실행 | `S608` (SQL 문자열 조합), `S605` (os.system) 검출 예상 |

## 발견 사항 (코드 리딩)

**요구사항 불일치 (차단)**
- `failed_logins`는 `c > threshold`라서 정확히 5회 실패한 사용자가 빠진다. 요구사항은 "5회 이상"이므로 `c >= threshold`여야 한다.
- 현재 테스트(7회, 2회)는 이 버그를 통과시킨다. 5회와 4회 경계 케이스가 필요하다.

**보안 (차단)**
- `lookup_user`: f-string으로 SQL을 만들어 SQL 인젝션이 가능하다. `name`에 `' OR '1'='1`을 넣으면 전체 조회가 된다. 파라미터 바인딩(`conn.execute("... WHERE name = ?", (name,))`)을 써야 한다. 플레이스홀더 형식은 DB 드라이버에 따라 다르다.
- `export_report`: `os.system`에 `user`와 `outdir`를 그대로 이어붙여 셸 명령 인젝션이 가능하다. `user="x; rm -rf ~"` 같은 값이 실행된다. `../`를 이용한 경로 탈출도 가능하다. `subprocess.run([...], check=True)`(리스트 인자, `shell=False`)로 바꾸고 `user`를 화이트리스트 정규식으로 검증해야 한다.

**견고성 (수정 권장)**
- `load_events`: `open()`을 닫지 않는다(`with` 및 `encoding` 지정 필요). 빈 줄이면 `JSONDecodeError`가 나고, 이벤트에 `status`/`user` 키가 없으면 `KeyError`가 난다. `e.get(...)` 사용과 빈 줄 건너뛰기를 권장한다.
- `lookup_user`는 커서를 반환할 뿐 결과를 가져오지 않는다. 의도한 동작인지 확인이 필요하다.

**테스트 (차단)**
- `from logparse.auth import failed_logins` 누락으로 테스트가 실행 전에 깨진다.
- `load_events`, `lookup_user`, `export_report`에 대한 테스트가 없다. 최소한 인젝션 입력 거부와 경계값(5회 / 4회) 테스트가 필요하다.
- `logparse/__init__.py` 존재 여부는 diff만으로 확인할 수 없다.

## 푸시 전 재검증 순서
1. 위 항목 수정 후 `ruff check logparse tests` → `pytest -q`를 실제로 실행하고 출력을 PR에 첨부한다.
2. 경계값·인젝션 테스트가 통과하는지 확인한다.

**판정: 푸시 불가. 경계값 버그(`>` → `>=`), SQL·셸 인젝션, 테스트 import 누락이 해결되고 ruff/pytest 실제 실행 결과가 확인될 때까지 보류한다.**