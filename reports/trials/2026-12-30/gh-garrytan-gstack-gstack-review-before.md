# 스킬 없이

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

코드를 실행하지 않고 diff를 읽어서만 검증했다. 아래 내용은 정적 분석 결과이며, 수정 제안 코드도 실행해 보지 않았다.

## 발견 목록

| # | 위치 | 심각도 | 요약 |
|---|------|--------|------|
| 1 | `auth.py` `export_report` | **Critical** | OS 명령 주입, 경로 조작 |
| 2 | `auth.py` `lookup_user` | **Critical** | SQL 인젝션 |
| 3 | `auth.py` `failed_logins` | **High** | 요구사항과 경계 조건 불일치 (`>` vs `>=`) |
| 4 | `tests/test_auth.py` `test_failed_logins` | **High** | import 누락 가능성, 경계값 미검증 |
| 5 | `auth.py` `load_events` | Medium | 파일 미닫힘, 잘못된 줄과 누락 키에 취약 |
| 6 | 전체 | Medium | `lookup_user`, `export_report`, `load_events` 테스트 없음 |

### 1. `export_report`: 명령 주입 (Critical)
- **근거**: `user`를 문자열로 이어 붙여 `os.system`(셸 실행)에 넘긴다. `user`가 `a; rm -rf ~` 또는 `$(...)`이면 임의 명령이 실행된다. `../../etc` 같은 값은 `/var/log/app/` 밖의 경로를 압축하게 만든다. `outdir`도 같은 문제를 가진다.
- **수정 제안**:
  - 셸을 쓰지 않고 `subprocess.run(["tar","czf",out,"-C","/var/log/app",user], check=True)`로 인자를 리스트로 전달한다.
  - `user`는 `^[A-Za-z0-9._-]+$`로 검증하고, `os.path.realpath`로 결과 경로가 `/var/log/app` 하위인지 확인한다.
  - `tarfile` 모듈을 쓰면 외부 프로세스 없이 처리할 수 있다.
  - `outdir`도 허용된 디렉터리로 제한한다.

### 2. `lookup_user`: SQL 인젝션 (Critical)
- **근거**: f-string으로 `name`을 쿼리에 직접 삽입한다. `' OR '1'='1` 입력으로 전체 사용자 조회가 가능하고, 드라이버에 따라 추가 구문 실행도 가능하다. `SELECT *`는 비밀번호 해시 같은 불필요한 컬럼까지 노출할 수 있다.
- **수정 제안**: `conn.execute("SELECT id, name FROM users WHERE name = ?", (name,))`처럼 파라미터 바인딩을 쓴다. 플레이스홀더는 드라이버에 따라 `?` 또는 `%s`다. 필요한 컬럼만 명시하고, 결과를 `fetchone()`/`fetchall()`로 반환할지 정한다.

### 3. `failed_logins`: 경계 조건 오류 (High)
- **근거**: 요구사항은 "5회 이상"인데 `c > threshold`는 6회 이상만 반환한다. 정확히 5회 실패한 사용자가 누락된다.
- **수정 제안**: `c >= threshold`로 바꾼다. `counts`는 `collections.Counter`로 단순화할 수 있다.

### 4. `test_failed_logins`: 요구사항 검증 부족 (High)
- **근거**:
  - 데이터가 7회와 2회라서 `>`든 `>=`든 통과한다. 즉 #3의 버그를 잡지 못한다.
  - diff에는 `failed_logins` import가 없다. 파일 상단이 잘려 있지 않다면 `NameError`로 실패한다.
- **수정 제안**: `from logparse.auth import failed_logins`를 추가한다. 4회(제외), 5회(포함), 6회(포함) 경계 케이스, 성공 이벤트 혼합, 빈 입력을 추가한다. 이 중 5회 케이스는 현재 구현에서 반드시 실패해야 한다.

### 5. `load_events`: 견고성 (Medium)
- **근거**:
  - `open(path)`를 닫지 않아 파일 핸들이 누수된다. 인코딩도 지정하지 않았다.
  - 빈 줄이나 깨진 JSON 한 줄에서 `JSONDecodeError`로 전체가 중단된다.
  - `failed_logins`는 `e["status"]`, `e["user"]` 키가 없으면 `KeyError`를 낸다.
- **수정 제안**: `with open(path, encoding="utf-8") as f:`를 쓴다. 빈 줄은 건너뛴다. 파싱 실패는 로깅 후 건너뛸지 예외로 올릴지 정책을 정한다. `e.get("status")`로 누락 키를 방어한다.

### 6. 테스트 범위 (Medium)
- 보안 관련 함수 두 개를 포함해 `lookup_user`, `export_report`, `load_events`에 테스트가 없다.
- 인젝션 문자열(`"x'; DROP TABLE users;--"`, `"a; touch /tmp/pwned"`, `"../x"`)이 안전하게 처리되거나 거부되는 테스트를 추가한다.

## 판단
**푸시 불가.** Critical 2건(명령 주입, SQL 인젝션)과 핵심 요구사항 불일치(`>` vs `>=`)를 수정하고, 경계값 테스트를 추가한 뒤 다시 리뷰해야 한다.