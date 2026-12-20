# 스킬 적용 (skills/planning-with-files/SKILL.md)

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

# 리뷰 결과: 변경 요청 (푸시 보류)

코드를 실행하지 못하고 diff만 읽고 판단했다. 아래 내용은 모두 정적 분석 결과이며, 테스트 통과 여부는 확인하지 않았다. 작은 읽기 전용 리뷰라서 planning 파일은 만들지 않고 리뷰어용 파일만 남긴다.

---

## 파일: `review/REVIEW.md`

### 판정
**Request changes.** 보안 결함 2건(Blocker)과 요구사항 불일치 1건(Blocker)이 있다.

### 요구사항 대비

| 요구사항 | 상태 | 비고 |
|---|---|---|
| 로그인 실패 5회 이상 사용자 반환 | ❌ 불일치 | `c > threshold`라서 정확히 5회인 사용자가 빠진다. `>=`여야 한다. |
| 사용자 조회 | ⚠️ 결함 | SQL 인젝션. 커서를 반환해 결과 행을 반환하지 않는다. |
| 리포트 내보내기 | ❌ 결함 | 명령어 인젝션과 경로 탐색. 실패해도 에러를 감지하지 못한다. |

### 발견 사항

**[B1 · Blocker] 임계값 off-by-one (`failed_logins`)**
- 위치: `return [u for u, c in counts.items() if c > threshold]`
- 요구사항은 "5회 **이상**"인데 코드는 "5회 **초과**"다. 정확히 5회 실패한 사용자는 누락된다.
- 기존 테스트(7회와 2회)는 경계값을 건드리지 않아 이 버그를 잡지 못한다.
- 수정: `c >= threshold`. 경계 테스트(정확히 5회는 포함, 4회는 제외)를 추가한다.

**[B2 · Blocker] SQL 인젝션 (`lookup_user`)**
- 위치: `f"SELECT * FROM users WHERE name = '{name}'"`
- `name = "x' OR '1'='1"`이면 전체 사용자가 조회된다. 다른 구문을 붙이는 공격도 드라이버 설정에 따라 가능하다.
- 수정: 파라미터 바인딩을 사용한다(sqlite3는 `?`, psycopg는 `%s`). 사용하는 드라이버에 맞는 placeholder인지 확인이 필요하다.
- 부수 문제: `conn.execute(...)`는 커서를 반환한다. 호출자가 사용자 데이터를 기대한다면 `fetchall()` 또는 `fetchone()`이 필요하다.

**[B3 · Blocker] 명령어 인젝션과 경로 탐색 (`export_report`)**
- 위치: `os.system("tar czf " + outdir + "/" + user + ".tgz /var/log/app/" + user)`
- `user`와 `outdir`가 셸 문자열에 그대로 들어간다. `user = "a; rm -rf ~"`이면 임의 명령이 실행된다.
- `user = "../../etc"`이면 `/var/log/app` 밖의 디렉터리를 아카이브한다.
- `os.system`은 종료 코드를 무시하므로 tar가 실패해도 호출자는 성공으로 오인한다.
- 수정: 사용자명을 허용 목록 정규식으로 검증하고, 경로를 resolve한 뒤 `/var/log/app` 하위인지 확인한다. 셸 없이 `subprocess.run([...], check=True)`로 호출한다.

**[M1 · Major] 입력 파싱 견고성 (`load_events`)**
- `open(path)`를 닫지 않는다(`with` 미사용). 인코딩도 지정하지 않았다.
- 빈 줄 하나나 깨진 JSON 한 줄이면 `json.loads`가 예외를 던지는데, 몇 번째 줄인지 알 수 없다.
- `e["status"]`, `e["user"]`는 키가 없으면 `KeyError`가 난다. 로그에는 불완전한 레코드가 흔하다.
- 수정: `with` 사용, 빈 줄 건너뛰기, 줄 번호가 담긴 오류 메시지, `e.get(...)`. 잘못된 줄을 건너뛸지 중단할지는 정책으로 정해야 하므로 작성자에게 확인한다. 제안 코드는 중단 방식이다.

**[M2 · Major] 테스트 부족 및 테스트 자체 결함**
- `tests/test_auth.py`에 `failed_logins` import가 없다. diff 기준으로는 `NameError`가 난다. 다른 파일에서 가져오는 구조가 아니라면 테스트는 실행조차 안 될 가능성이 크다.
- `lookup_user`, `export_report`, `load_events`는 테스트가 전혀 없다.
- 경계값, 빈 입력, `success` 이벤트 혼합, 키 누락 같은 케이스가 없다.

**[m1 · Minor]** 공개 함수에 docstring이 없고, `export_report`의 반환값이 없다. 생성된 파일 경로를 반환하면 호출자가 쓰기 편하다.

### 푸시 전 체크리스트
- [ ] B1~B3 수정
- [ ] `failed_logins` 경계 테스트 통과
- [ ] 인젝션 문자열 입력 테스트(조회, 내보내기) 통과
- [ ] 테스트 파일에 import 추가 후 `pytest` 전체 통과 (**미실행**)
- [ ] `load_events` 오류 정책(중단 또는 건너뛰기) 작성자 확인

---

## 파일: `review/suggested_auth.py` (제안 수정안, 미실행)

```python
import json
import re
import subprocess
from pathlib import Path

LOG_ROOT = Path("/var/log/app")
_USER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def load_events(path):
    events = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON") from exc
    return events


def failed_logins(events, threshold=5):
    """로그인 실패가 threshold회 이상인 사용자 목록을 반환한다."""
    counts = {}
    for e in events:
        if e.get("status") == "failed" and "user" in e:
            counts[e["user"]] = counts.get(e["user"], 0) + 1
    return [u for u, c in counts.items() if c >= threshold]


def lookup_user(conn, name):
    # placeholder 문법은 DB 드라이버에 맞출 것 (sqlite3: ?, psycopg: %s)
    return conn.execute("SELECT * FROM users WHERE name = ?", (name,)).fetchall()


def export_report(user, outdir, log_root=LOG_ROOT):
    if not _USER_RE.fullmatch(user):
        raise ValueError(f"invalid user name: {user!r}")
    root = Path(log_root).resolve()
    src = (root / user).resolve()
    if src.parent != root:
        raise ValueError("path escapes log root")
    out = Path(outdir).resolve() / f"{user}.tgz"
    subprocess.run(
        ["tar", "czf", str(out), "-C", str(root), user],
        check=True,
    )
    return out
```

---

## 파일: `review/suggested_test_auth.py` (제안 테스트, 미실행)

```python
import sqlite3
import pytest
from logparse.auth import failed_logins, load_events, lookup_user, export_report


def _fails(user, n):
    return [{"user": user, "status": "failed"}] * n


def test_failed_logins():
    ev = _fails("a", 7) + _fails("b", 2)
    assert failed_logins(ev) == ["a"]


def test_threshold_boundary_inclusive():
    ev = _fails("five", 5) + _fails("four", 4)
    assert failed_logins(ev) == ["five"]


def test_ignores_success_and_malformed_events():
    ev = _fails("a", 4) + [{"user": "a", "status": "ok"}, {"status": "failed"}]
    assert failed_logins(ev) == []


def test_load_events_skips_blank_lines(tmp_path):
    p = tmp_path / "e.jsonl"
    p.write_text('{"user":"a","status":"failed"}\n\n')
    assert len(load_events(p)) == 1


def test_load_events_reports_line_number(tmp_path):
    p = tmp_path / "e.jsonl"
    p.write_text('{"user":"a"}\nnot json\n')
    with pytest.raises(ValueError, match=":2:"):
        load_events(p)


def test_lookup_user_is_not_injectable():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE users (name TEXT)")
    conn.executemany("INSERT INTO users VALUES (?)", [("alice",), ("bob",)])
    assert lookup_user(conn, "alice") == [("alice",)]
    assert lookup_user(conn, "x' OR '1'='1") == []


@pytest.mark.parametrize("bad", ["a; rm -rf ~", "../etc", "a b", "", ".."])
def test_export_report_rejects_bad_user(bad, tmp_path):
    with pytest.raises(ValueError):
        export_report(bad, tmp_path, log_root=tmp_path)
```

---

## 파일: `review/NOT_VERIFIED.md`

- 어떤 코드도 실행하지 않았다. 위 테스트와 제안 수정안은 모두 실행 검증 전이다.
- 사용하는 DB 드라이버, Python 버전, `tar` 구현(GNU 또는 BSD)은 확인하지 못했다. 이에 따라 placeholder 문법과 `-C` 옵션 동작을 확인해야 한다.
- 원본 diff에는 `tests/test_auth.py`의 import가 보이지 않는다. 파일 일부가 잘렸을 수 있으니 전체 파일을 확인해야 한다.
- `/var/log/app` 접근 권한과 `load_events`의 오류 정책은 작성자나 담당자 결정이 필요하다.

---

## 최종 요약

이 변경은 푸시하면 안 된다. 요구사항인 "5회 이상"을 `> threshold`로 구현해 정확히 5회 실패한 사용자가 누락되고, 기존 테스트는 경계값을 다루지 않아 이를 잡지 못한다. 또한 `lookup_user`는 f-string으로 SQL을 조립해 SQL 인젝션에 노출되고, `export_report`는 사용자 입력을 `os.system` 셸 문자열에 그대로 넣어 명령어 인젝션과 경로 탐색이 가능하며 tar 실패도 감지하지 못한다. `load_events`는 파일을 닫지 않고 빈 줄이나 키 누락에 취약하며, 테스트는 import가 빠진 것으로 보이고 나머지 함수는 테스트가 없다. 파라미터 바인딩, 사용자명 검증과 `subprocess.run(..., check=True)`, `>=` 비교와 경계 테스트를 담은 수정안을 `review/`에 첨부했다. 실행 검증은 하지 못했으므로 머지 전에 작성자가 `pytest`를 돌려 확인해야 한다.