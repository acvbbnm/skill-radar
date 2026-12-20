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
출력: 리뷰어에게 남길 파일 내용(파일 이름별로)과 최종 한 단락 요약.

## 파일: `REVIEW.md`

### 판정: 변경 요청 (푸시 보류)

**검증 방법:** diff를 읽기만 했고 코드는 실행하지 않았다. 아래 항목은 모두 정적 분석 결과이며, 제안 코드도 실행하지 않았다.

| # | 심각도 | 위치 | 문제 | 근거 |
|---|---|---|---|---|
| 1 | 높음 (기능 오류) | `failed_logins` | 요구사항은 "5회 **이상**"인데 `c > threshold`라서 정확히 5회 실패한 사용자가 빠진다. `>=`여야 한다. | 코드 `if ... c > threshold`와 요구사항 문구를 대조했다. 5회 실패 사용자는 `5 > 5`가 False라서 누락된다. |
| 2 | 높음 (보안) | `lookup_user` | f-string으로 SQL을 만들어 SQL 인젝션이 가능하다. 예를 들어 `name="' OR '1'='1"`이면 전체 사용자가 반환된다. 커서만 반환하고 `SELECT *`로 불필요한 컬럼까지 노출한다. | 코드에서 `name`이 쿼리 문자열에 그대로 삽입된다. |
| 3 | 높음 (보안) | `export_report` | `os.system`에 `user`와 `outdir`를 문자열로 이어 붙여 셸 명령 인젝션이 가능하다. 예를 들어 `user="x; rm -rf ~"`가 실행된다. `user="../../etc"`로 `/var/log/app` 밖의 경로도 압축할 수 있다. | 입력값 검증이나 이스케이프가 없고, 셸을 거치는 호출이다. |
| 4 | 중간 | `load_events` | `open()`을 닫지 않는다. 빈 줄이 있으면 `json.loads("")`에서 예외가 난다. 인코딩도 지정하지 않았다. | `with` 없이 `open`을 쓰고, 줄 단위 처리에 공백 처리가 없다. |
| 5 | 중간 | `failed_logins` | `e["status"]`, `e["user"]`는 키가 없으면 `KeyError`가 난다. 로그 파일은 외부 입력이라 필드 누락이 흔하다. | 직접 인덱싱을 쓴다. |
| 6 | 중간 (테스트) | `tests/test_auth.py` | `failed_logins`를 import하지 않아 그대로 실행하면 `NameError`가 날 가능성이 높다. diff에는 import 줄이 없다. | diff에 추가된 줄에 import가 없다. 파일의 기존 내용은 확인하지 못했다. |
| 7 | 중간 (테스트) | `tests/test_auth.py` | 테스트가 7회와 2회만 쓰므로 경계값(4, 5, 6)을 검증하지 못한다. 그래서 #1의 버그가 있는 채로도 통과한다. 이 테스트는 현재 코드에서 통과하겠지만 요구사항을 보장하지 않는다. | 7 > 5이고 2 < 5라서 `>`와 `>=` 모두 같은 결과가 나온다. |
| 8 | 낮음 | 전체 | `lookup_user`, `export_report`, `load_events`에 테스트가 없다. 특히 보안 수정에는 악성 입력 회귀 테스트가 필요하다. | diff에 해당 테스트가 없다. |

**확인하지 못한 것:**
- 실제 DB 드라이버의 파라미터 스타일. sqlite3는 `?`, psycopg는 `%s`이며, 제안 코드는 `?`를 가정했다.
- `users` 테이블의 컬럼. 제안 코드의 `id, name`은 예시다.
- 잘못된 JSON 줄을 건너뛸지 실패시킬지에 대한 정책. 제안 코드는 실패시키는 쪽(현행 유지)이다.
- 실제 코드 실행 결과. 모든 제안은 미실행 상태다.

---

## 파일: `logparse/auth.py` (제안 수정본, 미실행)

```python
import json
import re
import subprocess
from pathlib import Path

LOG_ROOT = Path("/var/log/app")
_USER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def load_events(path):
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            events.append(json.loads(line))
    return events


def failed_logins(events, threshold=5):
    """실패 횟수가 threshold 이상인 사용자 목록을 반환한다."""
    counts = {}
    for e in events:
        if e.get("status") == "failed" and "user" in e:
            counts[e["user"]] = counts.get(e["user"], 0) + 1
    return [u for u, c in counts.items() if c >= threshold]


def lookup_user(conn, name):
    # 파라미터 바인딩 사용. 필요한 컬럼만 선택 (컬럼명은 스키마에 맞게 확인 필요)
    cur = conn.execute("SELECT id, name FROM users WHERE name = ?", (name,))
    return cur.fetchall()


def export_report(user, outdir):
    if not _USER_RE.fullmatch(user):
        raise ValueError(f"invalid user: {user!r}")
    src = (LOG_ROOT / user).resolve()
    if LOG_ROOT.resolve() not in src.parents:
        raise ValueError("path escapes log root")
    out = Path(outdir).resolve() / f"{user}.tgz"
    subprocess.run(
        ["tar", "czf", str(out), "-C", str(LOG_ROOT), user],
        check=True,
    )
    return out
```

---

## 파일: `tests/test_auth.py` (제안 수정본, 미실행)

```python
import sqlite3
import pytest
from logparse.auth import failed_logins, lookup_user, export_report


def _ev(user, n):
    return [{"user": user, "status": "failed"} for _ in range(n)]


@pytest.mark.parametrize("n,expected", [(4, []), (5, ["a"]), (6, ["a"])])
def test_failed_logins_boundary(n, expected):
    assert failed_logins(_ev("a", n)) == expected


def test_failed_logins_mixed():
    ev = _ev("a", 7) + _ev("b", 2)
    assert failed_logins(ev) == ["a"]


def test_failed_logins_ignores_malformed_and_success():
    ev = _ev("a", 5) + [{"status": "failed"}, {"user": "a"}, {"user": "a", "status": "ok"}]
    assert failed_logins(ev) == ["a"]


def test_lookup_user_is_not_injectable():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE users (id INTEGER, name TEXT)")
    conn.execute("INSERT INTO users VALUES (1, 'alice'), (2, 'bob')")
    assert lookup_user(conn, "' OR '1'='1") == []
    assert lookup_user(conn, "alice") == [(1, "alice")]


@pytest.mark.parametrize("bad", ["x; rm -rf ~", "../etc", "a/b", "-rf", ""])
def test_export_report_rejects_bad_user(bad, tmp_path):
    with pytest.raises(ValueError):
        export_report(bad, str(tmp_path))
```

---

## 요약

이 변경은 푸시하면 안 된다고 판단했다(코드는 실행하지 않고 읽기만 했다). 가장 큰 문제는 세 가지다. 첫째, `failed_logins`가 요구사항의 "5회 이상"과 달리 `>`를 써서 정확히 5회 실패한 사용자를 놓친다. 둘째, `lookup_user`는 f-string SQL이라 SQL 인젝션에 노출된다. 셋째, `export_report`는 `os.system`에 사용자 입력을 이어 붙여 명령 인젝션과 경로 이탈이 가능하다. 그 밖에 `load_events`의 파일 미종료와 빈 줄 처리, 키 누락 시 `KeyError`, 테스트의 import 누락 가능성이 있다. 기존 테스트는 7회와 2회만 확인해서 경계 버그를 잡지 못하므로, 통과하더라도 정확성의 근거가 되지 않는다. 위에 수정본과 경계값·인젝션 회귀 테스트를 제안했지만 모두 실행해 검증하지 않았다. 병합 전에 CI에서 pytest를 돌리고, DB 드라이버의 파라미터 스타일과 `users` 컬럼명을 확인해야 한다.