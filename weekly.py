"""매주 알아서 돌고, 볼 게 있을 때만 알림을 띄운다.

처음 한 번만 사람이 한다:
  python -m pip install -r requirements.txt
  python weekly.py install      # Windows 작업 스케줄러에 등록 (매주 월 09:00 실행 + 로그인 때 화면 서버 켜기)

그다음은 자동:
  예약 시각 → 수집 → (새 후보 없으면 조용히 끝) → 판단·실험·화면 → 추천이 있으면 Windows 알림
  알림을 누르면 http://127.0.0.1:8765/<날짜>.html 이 열린다. 요약 전송은 그 화면의 '보내기' 버튼으로 승인한다.

  python weekly.py              # 지금 한 번 돌리기 (예약 작업이 부르는 것과 같음)
  python weekly.py uninstall    # 예약 해제
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import pathlib
import socket
import subprocess
import sys
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent
PORT = 8765
TASK_RUN, TASK_SERVE = "SkillRadar-Weekly", "SkillRadar-Server"


def _pyw() -> str:
    """콘솔 창 없이 도는 pythonw.exe 가 있으면 그것을 쓴다."""
    exe = pathlib.Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def server_up() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def ensure_server():
    if server_up():
        return
    flags = 0x00000008 | 0x08000000 if os.name == "nt" else 0  # DETACHED_PROCESS | CREATE_NO_WINDOW
    subprocess.Popen([_pyw(), str(ROOT / "prefs.py"), "serve"], cwd=ROOT, creationflags=flags,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(title: str, body: str, url: str):
    """Windows 알림. 누르면 url 이 열린다. 알림을 못 띄우면 브라우저로 바로 연다."""
    if os.name != "nt":
        webbrowser.open(url)
        return
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    xml = (f'<toast activationType="protocol" launch="{esc(url)}" duration="long"><visual><binding template="ToastGeneric">'
           f"<text>{esc(title)}</text><text>{esc(body)}</text></binding></visual>"
           f'<actions><action content="열기" activationType="protocol" arguments="{esc(url)}"/></actions></toast>')
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml(@'\n" + xml + "\n'@);"
        "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    enc = base64.b64encode(ps.encode("utf-16-le")).decode()
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc], capture_output=True, timeout=60)
    if r.returncode != 0:
        webbrowser.open(url)


def run_once() -> dict | None:
    os.chdir(ROOT)
    import agent  # 무거운 import 는 실제로 돌 때만

    now = dt.datetime.now().astimezone()
    ev = {"type": "schedule", "name": "weekly_radar", "fired_at": now.isoformat(timespec="seconds"), "lookback_days": 14}
    path = ROOT / "events" / f"weekly_{now:%Y-%m-%d}.json"
    path.write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    res = agent.run(str(path), auto_approve="defer")
    date = ev["fired_at"][:10]
    if res is None:  # 키·네트워크 문제 등으로 실패: 조용히 넘기지 않고 알린다
        ensure_server()
        notify("스킬 레이더", "이번 주 실행이 실패했어요. python doctor.py 로 원인을 확인해 주세요.", f"http://127.0.0.1:{PORT}/")
        return res
    if res.get("action") != "recommend":
        return res  # 새 후보 없음·추천 0개: 알림 없이 조용히 끝 (화면과 기록은 남음)
    ensure_server()
    r = json.loads((ROOT / "reports" / f"{date}.radar.json").read_text(encoding="utf-8"))
    top = [t["name"].split("/")[-1] for t in r.get("top") or []]
    notify("스킬 레이더", f"이번 주 Top {len(top)}: {', '.join(top[:3])}{' 외' if len(top) > 3 else ''}", f"http://127.0.0.1:{PORT}/{date}.html")
    return res


def install():
    missing = []
    for m in ("requests", "deepagents", "langchain_anthropic", "langsmith"):
        try:
            __import__(m)
        except ImportError:
            missing.append(m)
    if missing:
        print(f"이 python 에 {', '.join(missing)} 이(가) 없어요. 먼저: \"{sys.executable}\" -m pip install -r requirements.txt")
        return
    me = f'"{_pyw()}" "{ROOT / "weekly.py"}"'
    serve = f'"{_pyw()}" "{ROOT / "prefs.py"}" serve'
    cmds = [["schtasks", "/Create", "/F", "/TN", TASK_RUN, "/SC", "WEEKLY", "/D", "MON", "/ST", "09:00", "/TR", me],
            ["schtasks", "/Create", "/F", "/TN", TASK_SERVE, "/SC", "ONLOGON", "/TR", serve]]
    for c in cmds:
        r = subprocess.run(c, capture_output=True, text=True)
        print((r.stdout or r.stderr).strip())
    ensure_server()
    print(f"등록했어요. 매주 월요일 09:00 에 실행되고, 추천이 있으면 알림이 떠요. 지금 화면: http://127.0.0.1:{PORT}/")


def uninstall():
    for t in (TASK_RUN, TASK_SERVE):
        r = subprocess.run(["schtasks", "/Delete", "/F", "/TN", t], capture_output=True, text=True)
        print((r.stdout or r.stderr).strip())


if __name__ == "__main__":
    a = sys.argv[1:]
    {"install": install, "uninstall": uninstall}.get(a[0] if a else "", run_once)()
