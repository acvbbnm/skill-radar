"""개인화 상태: 핀(관심 고정) · 숨기기(관심 없음) · 써본 결과.

state/prefs.json  {"pinned": {이름: 핀한 날짜}, "hidden": {이름: 숨긴 날짜}}
state/trials.md   써본 결과 한 줄씩 (에이전트가 읽음)

  python prefs.py pin planning-with-files       # 핀: 새 버전이 나오면 Top 10 밖이어도 맨 위에 올림
  python prefs.py hide @cachly-dev/mcp-server   # 숨기기: 다음 실행부터 후보에서 뺌(LLM 에 보내지 않음)
  python prefs.py unpin|unhide <이름>
  python prefs.py tried <이름> 좋음|별로 "한 줄 메모"   # trials.md 에 한 줄 추가
  python prefs.py serve                          # http://127.0.0.1:8765 에서 보고서를 열면 화면의 버튼이 위 명령과 같은 일을 함
                                                 # (적용·되돌리기 버튼은 apply.py 를 부름)
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import apply as applier

ROOT = pathlib.Path(__file__).resolve().parent
PREFS = ROOT / "state" / "prefs.json"
TRIALS = ROOT / "state" / "trials.md"


def load() -> dict:
    p = json.loads(PREFS.read_text(encoding="utf-8")) if PREFS.exists() else {}
    return {"pinned": p.get("pinned", {}), "hidden": p.get("hidden", {}), "interest": p.get("interest", {})}


def save(p: dict) -> None:
    PREFS.parent.mkdir(exist_ok=True)
    PREFS.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")


def short(cid: str) -> str:
    return cid.split(":", 1)[-1]


def apply(cands: list[dict], p: dict | None = None) -> tuple[list[dict], list[str], list[str]]:
    """코드 규칙: 숨긴 후보는 빼고, 핀한 후보는 표시해 맨 앞에 둔다. (남은 후보, 뺀 이름, 핀 이름)"""
    p = p or load()
    hidden = [short(c["id"]) for c in cands if short(c["id"]) in p["hidden"]]
    keep = [dict(c, pinned=True) if short(c["id"]) in p["pinned"] else c for c in cands if short(c["id"]) not in p["hidden"]]
    keep.sort(key=lambda c: not c.get("pinned"))
    return keep, hidden, [short(c["id"]) for c in keep if c.get("pinned")]


def act(cmd: str, name: str, verdict: str = "", note: str = "", keywords: list[str] | None = None) -> str:
    """핀은 구독처럼 동작한다: 그 항목의 주제어마다 관심도(interest)가 1씩 올라 다음 주 순위(rank.py)에 반영된다."""
    p, today = load(), dt.date.today().isoformat()
    kws = [str(k)[:40] for k in (keywords or [])][:12]
    if cmd == "pin":
        p["pinned"][name] = {"at": today, "keywords": kws}
        for k in kws:
            p["interest"][k] = p["interest"].get(k, 0) + 1
    elif cmd == "unpin":
        old = p["pinned"].pop(name, None)
        for k in (old or {}).get("keywords", []) if isinstance(old, dict) else []:
            p["interest"][k] = max(0, p["interest"].get(k, 0) - 1)
            if not p["interest"][k]:
                p["interest"].pop(k)
    elif cmd == "hide":
        p["hidden"][name] = today
        p["pinned"].pop(name, None)
    elif cmd == "unhide":
        p["hidden"].pop(name, None)
    elif cmd == "tried":
        with open(TRIALS, "a", encoding="utf-8") as f:
            f.write(f"\n- {today} | {name} (레이더 추천) | 해봄 | {verdict} | {note}")
        return f"trials.md 에 기록: {name} {verdict}"
    else:
        raise ValueError(cmd)
    save(p)
    return f"{cmd} {name}"


PENDING = ROOT / "state" / "pending_digest.json"


def decide_digest(date: str, send: bool) -> dict:
    """예약 실행이 보류해 둔 요약 전송을 화면의 버튼으로 승인·거절한다. 결정은 그 실행의 기록에 붙인다."""
    if not PENDING.exists():
        return {"ok": False, "msg": "보낼 요약이 없어요"}
    p = json.loads(PENDING.read_text(encoding="utf-8"))
    if p.get("date") != date:
        return {"ok": False, "msg": "이 주의 요약이 아니에요"}
    msg = "보내지 않았어요"
    if send:
        import agent  # 전송 코드는 에이전트 도구와 같은 것을 쓴다
        msg = agent.deliver(p["summary"], p["run_id"])
    with open(ROOT / "runs" / f"{p['run_id']}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), "kind": "approval", "tool": "send_digest",
                            "approved": send, "via": "화면 버튼", "result": msg}, ensure_ascii=False) + "\n")
    PENDING.unlink()
    import ui
    ui.render(date)
    return {"ok": True, "msg": msg}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT / "reports"), **k)

    def _local(self) -> bool:
        """내 PC 의 이 화면에서 온 요청만 받는다. 다른 웹사이트가 몰래 보내는 요청(CSRF·DNS 리바인딩)은 막는다."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin", "")
        return (self.client_address[0] == "127.0.0.1" and host in ("127.0.0.1:8765", "localhost:8765")
                and origin in ("", "http://127.0.0.1:8765", "http://localhost:8765")
                and (self.command == "GET" or self.headers.get("Content-Type", "").startswith("application/json")))

    def _json(self, code: int, obj: dict):
        out = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        if self.path == "/api/pinned":
            if not self._local():
                return self.send_error(404)
            return self._json(200, sorted(load()["pinned"]))
        if self.path == "/api/applied":
            if not self._local():
                return self.send_error(404)
            return self._json(200, {k: v.get("msg", "") for k, v in applier.load().items()})
        super().do_GET()

    def do_POST(self):
        if self.path not in ("/api/pref", "/api/apply", "/api/undo", "/api/digest") or not self._local():
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        name = str(body.get("name", ""))[:200]
        if self.path == "/api/apply":  # 보고서에 있는 항목만, 코드가 정한 방법으로만 설치한다
            try:
                return self._json(200, applier.apply(str(body.get("date", ""))[:10], name))
            except Exception as ex:  # noqa: BLE001 — 화면에 이유를 보여 준다
                return self._json(200, {"ok": False, "msg": f"적용하지 못했어요: {ex}"[:300]})
        if self.path == "/api/undo":
            return self._json(200, applier.undo(name))
        if self.path == "/api/digest":
            return self._json(200, decide_digest(str(body.get("date", ""))[:10], bool(body.get("send"))))
        try:
            msg = act(body.get("cmd", ""), name, str(body.get("verdict", ""))[:20], str(body.get("note", ""))[:300],
                      [k for k in body.get("keywords") or [] if isinstance(k, str)])
            code = 200
        except ValueError:
            msg, code = "알 수 없는 명령", 400
        self._json(code, {"ok": code == 200, "msg": msg})

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "serve":
        print("http://127.0.0.1:8765 (Ctrl+C 로 종료)")
        ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
    elif a[0] == "show":
        print(json.dumps(load(), ensure_ascii=False, indent=1))
    else:
        print(act(a[0], a[1], *(a[2:4])))
