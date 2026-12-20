# 스킬 적용 (qm/sandbox/skills/gstack-review/SKILL.md)

과제: 당신은 팀 코드 리뷰어다. 코딩 에이전트가 만든 아래 변경을 푸시 전에 검증하고, 리뷰어가 읽을 근거를 남겨라. 요구사항: '로그인 실패가 5회 이상인 사용자를 반환, 사용자 조회와 리포트 내보내기 추가'. 실제로 코드를 실행할 수는 없고 읽기만 가능하다고 가정한다.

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
출력: PR 리뷰 결과(발견 목록: 파일·함수 위치, 심각도, 근거, 수정 제안)와 푸시해도 되는지 판단 한 줄.

# PR 리뷰 결과

제공된 diff를 읽기만 해서 검토했고 코드는 실행하지 않았다. 행 번호는 `logparse/auth.py` 신규 파일 기준이다(hunk 헤더가 없어 계산한 값).

## 발견 목록 (머지 차단 수준, 심각도 순)

### 1. [치명] 셸 명령 인젝션 + 경로 탈출 — `logparse/auth.py:19` `export_report`
- **근거**: `os.system("tar czf " + outdir + "/" + user + ".tgz /var/log/app/" + user)`는 인자를 이스케이프 없이 셸 문자열로 이어 붙인다.
  - `user = "a; rm -rf ~"`이면 `rm -rf ~`가 그대로 실행된다.
  - `user = "../../etc"`이면 `/var/log/app/../../etc`를 압축해서 로그 디렉터리 밖의 파일이 유출된다.
  - `user`는 로그 이벤트의 `e["user"]`에서 오는 값이라 외부 입력이다.
- **수정**: `os.system` 대신 인자 배열로 호출한다.
  ```python
  subprocess.run(["tar", "czf", f"{outdir}/{user}.tgz", "-C", "/var/log/app", "--", user], check=True)
  ```
  추가로 `user`는 `re.fullmatch(r"[A-Za-z0-9_.@-]+", user)`로 검증하고 `.`, `..`은 거부한다. 또는 `os.path.realpath`로 결과 경로가 `/var/log/app` 하위인지 확인한다.

### 2. [치명] SQL 인젝션 — `logparse/auth.py:16` `lookup_user`
- **근거**: `f"SELECT * FROM users WHERE name = '{name}'"`는 입력을 SQL에 직접 보간한다.
  - `name = "x' OR '1'='1"`이면 전체 사용자 행이 반환된다.
  - `name`에 `'; DROP TABLE users; --`를 넣는 식의 변조도 가능하다.
- **수정**: 파라미터 바인딩을 쓴다. 플레이스홀더는 드라이버에 따라 다르다(sqlite3는 `?`, psycopg는 `%s`).
  ```python
  conn.execute("SELECT * FROM users WHERE name = ?", (name,))
  ```

### 3. [높음] 요구사항과 불일치하는 경계 오류 — `logparse/auth.py:13` `failed_logins`
- **근거**: 요구사항은 "로그인 실패 **5회 이상**"인데 코드는 `c > threshold`(기본값 5)라서 정확히 5회 실패한 사용자가 누락된다. 예를 들어 `user="c"`가 5번 실패해도 반환되지 않는다.
- **테스트가 놓친 이유**: `tests/test_auth.py`는 7회와 2회만 검증하고 5회 경계를 검증하지 않아, 버그가 있어도 통과한다.
- **수정**: `c >= threshold`로 바꾼다. 테스트에는 정확히 5회(포함)와 4회(제외) 케이스를 추가한다.

## 판단
**푸시 불가**: 셸·SQL 인젝션 2건과 "5회 이상" 요구사항 위반 1건을 수정하고, 5회 경계 테스트를 추가한 뒤 다시 리뷰받아야 한다.