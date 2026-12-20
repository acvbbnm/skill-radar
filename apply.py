"""적용 버튼: 보고서의 한 항목을 내 PC에 바로 설치하고, 되돌리기로 깨끗이 지운다.

판정(추천/보류/패스)과 상관없이 모든 항목에 쓸 수 있다. 무엇을 할지는 모델이 쓴 글이 아니라 코드가 정한다.
  1) SKILL.md 가 있으면: 스킬 폴더째 ~/.claude/skills/<이름>/ 과 ~/.agents/skills/<이름>/ 에 복사
     (Claude Code 는 앞쪽, Codex·Gemini CLI 는 뒤쪽을 읽는다. knowledge/install_targets.md 참고)
  2) SKILL.md 가 없는 npm 패키지(CLI·MCP·훅): npm install -g <패키지>
     MCP 이고 codex·gemini CLI 가 있으면 그쪽에도 서버로 등록
  3) 둘 다 아니면: 저장소를 ~/skill-radar-apps/<이름>/ 에 내려받기
되돌리기는 적용 때 만든 것만 지운다(state/applied.json 에 기록). 원래 있던 폴더·패키지는 건드리지 않는다.
모든 적용·되돌리기는 runs/apply.jsonl 과 state/trials.md 에 남는다.

  python apply.py 2026-12-16 planning-with-files        # 적용
  python apply.py 2026-12-16 planning-with-files --undo # 되돌리기
  python apply.py --list                                # 적용한 것 목록
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys


ROOT = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path(os.path.expanduser("~"))
MANIFEST = ROOT / "state" / "applied.json"
LOG = ROOT / "runs" / "apply.jsonl"
TRIALS = ROOT / "state" / "trials.md"
SKILL_DIRS = [HOME / ".claude" / "skills", HOME / ".agents" / "skills"]
APPS_DIR = HOME / "skill-radar-apps"
UA = {"User-Agent": "skill-radar/0.1"}
MAX_SKILLS, MAX_FILES, MAX_BYTES = 30, 200, 2_000_000


# ---------------------------------------------------------------- 항목 찾기
def item_id(it: dict) -> str:
    """보고서 항목 → 'npm:<패키지>' 또는 'gh:<owner>/<repo>'."""
    if it.get("id"):
        return it["id"]
    name = str(it.get("name") or "")
    if "/" in name and not name.startswith("@"):  # GitHub 에서 온 후보는 이름이 owner/repo
        return "gh:" + name
    return "npm:" + name  # 나머지는 npm 패키지 이름 그대로 (저장소는 package.json 의 repository 로 찾는다)


def find_item(date: str, name: str) -> dict:
    p = ROOT / "reports" / f"{date}.radar.json"
    r = json.loads(p.read_text(encoding="utf-8"))
    for it in (r.get("top") or []) + [x for n in r.get("interests") or [] for x in n.get("related") or []]:
        if it.get("name") == name:
            return it
    raise KeyError(f"{date} 보고서에 {name} 이 없어요")


def describe(it: dict) -> str:
    """화면에 버튼과 함께 보일 한 줄. 실제 동작은 누를 때 다시 확인한다."""
    iid = item_id(it)
    if it.get("measure") == "실험" or any(str(x).endswith("SKILL.md") for x in it.get("read") or []):
        return "스킬 폴더를 ~/.claude/skills 와 ~/.agents/skills 에 넣어요"
    if iid.startswith("npm:"):
        return f"npm 으로 {iid[4:]} 를 설치해요" + (" (MCP 서버로 등록까지)" if it.get("kind") == "MCP" else "")
    return f"저장소를 ~/skill-radar-apps/{iid.split('/')[-1]} 에 내려받아요"


# ---------------------------------------------------------------- 파일 목록·내려받기
def _file_list(item_id_: str) -> tuple[str, list[str]]:
    """('npm:<pkg>' | 'gh:<repo>', 파일 경로들). npm 패키지 안에 SKILL.md 가 있으면 패키지를, 없으면 저장소를 본다."""
    import requests, sources  # 화면만 열 때는 필요 없게 늦게 불러온다
    if item_id_.startswith("npm:"):
        j = requests.get(f"https://data.jsdelivr.com/v1/packages/npm/{item_id_[4:]}?structure=flat", headers=UA, timeout=30)
        if j.ok:
            files = [f["name"].lstrip("/") for f in j.json().get("files", [])]
            if any(f.endswith("SKILL.md") for f in files):
                return item_id_, files
    repo = sources._repo_of(item_id_)
    if not repo:
        return item_id_, []
    hdr = {**UA, "Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"
    r = requests.get(f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1", headers=hdr, timeout=30)
    if r.ok:
        return "gh:" + repo, [t["path"] for t in r.json().get("tree", []) if t.get("type") == "blob"]
    j = requests.get(f"https://data.jsdelivr.com/v1/packages/gh/{repo}?structure=flat", headers=UA, timeout=30)
    return "gh:" + repo, [f["name"].lstrip("/") for f in j.json().get("files", [])] if j.ok else []


def _get(base: str, path: str) -> bytes:
    import requests, sources  # 화면만 열 때는 필요 없게 늦게 불러온다
    url = (f"https://cdn.jsdelivr.net/npm/{base[4:]}/{path}" if base.startswith("npm:")
           else f"https://raw.githubusercontent.com/{base[3:]}/HEAD/{path}")
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    if len(r.content) > MAX_BYTES:
        raise ValueError("파일이 너무 큼")
    return r.content


def _skill_name(md: str, fallback: str) -> str:
    m = re.search(r"^name:\s*['\"]?([^'\"\n]+)", md, re.M)
    n = (m.group(1) if m else fallback).strip().lower()
    return re.sub(r"[^a-z0-9._-]+", "-", n).strip("-.") or "skill"


def _rmtree(p: pathlib.Path):
    def onerr(fn, path, _):  # Windows 읽기 전용 파일(.git 등)
        os.chmod(path, stat.S_IWRITE)
        fn(path)
    if p.exists():
        shutil.rmtree(p, onerror=onerr)


def _run(cmd: list[str], timeout=600) -> tuple[bool, str]:
    exe = shutil.which(cmd[0])
    if not exe:
        return False, f"{cmd[0]} 을 찾지 못했어요"
    p = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-600:]


# ---------------------------------------------------------------- 기록
def load() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}


def _save(m: dict):
    MANIFEST.parent.mkdir(exist_ok=True)
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def _log(**data):
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), **data}, ensure_ascii=False) + "\n")


def _trial_line(name: str, what: str, msg: str):
    with open(TRIALS, "a", encoding="utf-8") as f:
        f.write(f"\n- {dt.date.today().isoformat()} | {name} (적용 버튼) | {what} | ___ | {msg}")


# ---------------------------------------------------------------- 적용·되돌리기
def apply(date: str, name: str) -> dict:
    import requests, sources  # 화면만 열 때는 필요 없게 늦게 불러온다
    it = find_item(date, name)
    iid = item_id(it)
    man = load()
    rec = {"date": date, "id": iid, "at": dt.datetime.now().isoformat(timespec="seconds"), "made": [], "npm": None, "mcp": [], "kept": []}
    prev = man.get(name) or {}
    mine = set(prev.get("made") or [])

    base, files = _file_list(iid)
    skill_mds = [f for f in files if f.endswith("SKILL.md") and "node_modules/" not in f][:MAX_SKILLS]
    if skill_mds:
        done = []
        for md_path in skill_mds:
            folder = md_path.rsplit("/", 1)[0] if "/" in md_path else ""
            md = _get(base, md_path).decode("utf-8", "replace")
            sname = _skill_name(md, folder.rsplit("/", 1)[-1] or name.split("/")[-1])
            sub = [f for f in files if (f.startswith(folder + "/") if folder else "/" not in f)][:MAX_FILES]
            if not folder:  # 저장소 맨 위의 SKILL.md 는 그 옆 파일만(문서·설정 파일 제외) 가져간다
                sub = [f for f in sub if f == "SKILL.md" or f.lower().endswith((".md", ".py", ".sh", ".ps1", ".js", ".ts"))
                       and f.lower() not in ("readme.md", "changelog.md", "license.md", "contributing.md")]
            blobs = {}
            for f in sub:
                try:
                    blobs[f[len(folder) + 1:] if folder else f] = _get(base, f)
                except Exception:  # noqa: BLE001 — 받지 못한 파일은 건너뜀
                    pass
            for root in SKILL_DIRS:
                dst = root / sname
                if dst.exists() and str(dst) not in mine:
                    rec["kept"].append(str(dst))  # 원래 있던 폴더는 덮어쓰지 않는다
                    continue
                _rmtree(dst)
                for rel, data in blobs.items():
                    out = dst / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(data)
                rec["made"].append(str(dst))
            done.append(sname)
        rec["method"] = "skill"
        msg = f"스킬 {len(done)}개를 넣었어요: {', '.join(done[:6])}{' 외' if len(done) > 6 else ''}. Claude Code·Codex·Gemini 에서 /skills 로 보여요"
    elif iid.startswith("npm:"):
        pkg = iid[4:]
        meta = requests.get(f"https://registry.npmjs.org/{pkg.replace('/', '%2F')}/latest", headers=UA, timeout=30)
        has_bin = bool(meta.ok and meta.json().get("bin"))
        if has_bin:  # 명령어가 있는 CLI·MCP 는 전역 설치
            had, _ = _run(["npm", "ls", "-g", "--depth=0", pkg], timeout=120)
            ok, out = _run(["npm", "install", "-g", pkg])
            rec["npm"], where = (None if had else pkg), "전역"
        else:  # 라이브러리는 실험 폴더에 설치 (전역을 더럽히지 않음)
            dst = APPS_DIR / re.sub(r"[^a-z0-9._-]+", "-", pkg.lower()).strip("-")
            if dst.exists() and str(dst) not in mine:
                return {"ok": False, "msg": f"{dst} 가 이미 있어요. 그 폴더를 그대로 쓰면 돼요"}
            dst.mkdir(parents=True, exist_ok=True)
            ok, out = _run(["npm", "install", "--prefix", str(dst), pkg])
            rec["made"], where = [str(dst)], str(dst)
        if not ok:
            _log(action="apply", name=name, ok=False, out=out)
            return {"ok": False, "msg": "설치하지 못했어요: " + out[-200:]}
        rec["method"] = "npm"
        msg = f"npm 으로 {pkg} 를 {where}에 설치했어요" if has_bin else f"npm 으로 {pkg} 를 {where} 에 설치했어요"
        if it.get("kind") == "MCP":
            for cli in ("codex", "gemini"):
                if shutil.which(cli):
                    ok2, _ = _run([cli, "mcp", "add", re.sub(r"[^a-z0-9-]", "-", pkg.lower()).strip("-"), "--", "npx", "-y", pkg], timeout=120)
                    if ok2:
                        rec["mcp"].append(cli)
            if rec["mcp"]:
                msg += f" · {', '.join(rec['mcp'])} 에 MCP 서버로 등록"
    else:
        repo = iid[3:]
        dst = APPS_DIR / repo.split("/")[-1]
        if dst.exists() and str(dst) not in mine:
            return {"ok": False, "msg": f"{dst} 가 이미 있어요. 그 폴더를 그대로 쓰면 돼요"}
        _rmtree(dst)
        ok, out = _run(["git", "clone", "--depth", "1", f"https://github.com/{repo}.git", str(dst)])
        if not ok:
            _log(action="apply", name=name, ok=False, out=out)
            return {"ok": False, "msg": "내려받지 못했어요: " + out[-200:]}
        rec["method"], rec["made"] = "git", [str(dst)]
        msg = f"{dst} 에 내려받았어요. 실행 방법은 플레이북을 따라 주세요"
    if rec["kept"]:
        msg += f" (이미 있던 {len(rec['kept'])}곳은 그대로 뒀어요)"
    rec["msg"] = msg
    man[name] = rec
    _save(man)
    _log(action="apply", name=name, ok=True, **{k: rec[k] for k in ("id", "method", "made", "npm", "mcp", "kept")})
    _trial_line(name, "적용함", msg)
    return {"ok": True, "msg": msg, "applied": True}


def undo(name: str) -> dict:
    man = load()
    rec = man.get(name)
    if not rec:
        return {"ok": False, "msg": "적용한 기록이 없어요"}
    notes = []
    for p in rec.get("made") or []:
        _rmtree(pathlib.Path(p))
    if rec.get("made"):
        notes.append(f"폴더 {len(rec['made'])}개 삭제")
    if rec.get("npm"):
        ok, out = _run(["npm", "uninstall", "-g", rec["npm"]])
        notes.append("npm 제거" if ok else "npm 제거 실패: " + out[-120:])
    for cli in rec.get("mcp") or []:
        _run([cli, "mcp", "remove", re.sub(r"[^a-z0-9-]", "-", rec["id"][4:].lower()).strip("-")], timeout=120)
        notes.append(f"{cli} MCP 등록 해제")
    man.pop(name)
    _save(man)
    msg = "되돌렸어요: " + (", ".join(notes) or "지울 것이 없었어요")
    _log(action="undo", name=name, ok=True, notes=notes)
    _trial_line(name, "되돌림", msg)
    return {"ok": True, "msg": msg, "applied": False}


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "--list":
        print(json.dumps(load(), ensure_ascii=False, indent=1))
    elif "--undo" in a:
        print(undo(a[1])["msg"])
    else:
        print(apply(a[0], a[1])["msg"])
