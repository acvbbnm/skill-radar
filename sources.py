"""수집원(읽기 전용). npm 레지스트리는 키 없이 되고, GitHub 검색은 GITHUB_TOKEN이 있으면 함께 씁니다."""
from __future__ import annotations

import datetime as dt
import os
import re

import requests

UA = {"User-Agent": "skill-radar/0.1"}

# 스킬 / 플러그인 / 하네스 쪽 신호가 강한 npm 키워드
NPM_KEYWORDS = ["agent-skills", "claude-skills", "claude-code-plugin", "agent-harness", "codex-plugin"]

# GitHub 검색 쿼리. {since} 자리에 날짜가 들어갑니다.
GITHUB_QUERIES = [
    "SKILL.md in:readme created:>{since} stars:>10",
    "\"agent skills\" created:>{since} stars:>10",
    "\"agent harness\" created:>{since} stars:>10",
    "topic:claude-code created:>{since} stars:>20",
]


def _since(days: int) -> dt.date:
    return dt.date.today() - dt.timedelta(days=days)


def search_npm(keyword: str, lookback_days: int = 14, size: int = 25) -> list[dict]:
    r = requests.get(
        "https://registry.npmjs.org/-/v1/search",
        params={"text": f"keywords:{keyword}", "size": size},
        headers=UA,
        timeout=20,
    )
    r.raise_for_status()
    since = _since(lookback_days).isoformat()
    out = []
    for o in r.json().get("objects", []):
        p = o["package"]
        if p.get("date", "")[:10] < since:
            continue
        out.append(
            {
                "id": f"npm:{p['name']}",
                "name": p["name"],
                "source": "npm",
                "updated": p.get("date", "")[:10],
                "description": (p.get("description") or "")[:300],
                "url": p.get("links", {}).get("repository") or p.get("links", {}).get("npm"),
                "keyword": keyword,
            }
        )
    return out


def search_github(query: str, lookback_days: int = 14) -> list[dict]:
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        return []
    q = query.format(since=_since(lookback_days).isoformat())
    r = requests.get(
        "https://api.github.com/search/repositories",
        params={"q": q, "sort": "stars", "per_page": 15},
        headers={**UA, "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        timeout=20,
    )
    r.raise_for_status()
    return [
        {
            "id": f"gh:{i['full_name']}",
            "name": i["full_name"],
            "source": "github",
            "updated": i["created_at"][:10],
            "stars": i["stargazers_count"],
            "description": (i.get("description") or "")[:300],
            "url": i["html_url"],
        }
        for i in r.json().get("items", [])
    ]


def collect(lookback_days: int) -> tuple[list[dict], list[str]]:
    """모든 수집원을 돌려 후보와 오류 목록을 돌려줍니다. 같은 id는 한 번만."""
    seen, out, errors = set(), [], []
    jobs = [(search_npm, k) for k in NPM_KEYWORDS] + [(search_github, q) for q in GITHUB_QUERIES]
    for fn, arg in jobs:
        try:
            for c in fn(arg, lookback_days):
                if c["id"] not in seen:
                    seen.add(c["id"])
                    out.append(c)
        except Exception as e:  # 수집원 하나가 죽어도 나머지는 계속
            errors.append(f"{fn.__name__}({arg}): {e}")
    return out, errors


# ---------------------------------------------------------------- GitHub 주간 트렌딩 (기본 수집원)
# 검증된 인기 지표(이번 주 늘어난 별)로 먼저 거르고, 그중 AI 스킬·플러그인·MCP·에이전트 관련만 남긴다.
TRENDING_LANGS = ["", "python", "typescript", "javascript", "shell", "go", "rust"]
AI_WORDS = re.compile(r"\b(skills?|agents?|agentic|claude|codex|gemini|copilot|cursor|opencode|mcp|llms?|plugins?|harness|prompts?|subagents?|ai|gpt|rag)\b", re.I)


def _strip(h: str) -> str:
    import html as _h
    return _h.unescape(re.sub(r"<[^>]+>", "", h)).strip()


def trending(lang: str = "", since: str = "weekly") -> list[dict]:
    url = f"https://github.com/trending/{lang}?since={since}" if lang else f"https://github.com/trending?since={since}"
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (skill-radar)"}, timeout=30)
    r.raise_for_status()
    out = []
    for art in r.text.split('<article class="Box-row')[1:]:
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="/([^"/]+/[^"/]+)"', art)
        if not m:
            continue
        repo = m.group(1)
        desc = re.search(r'<p class="col-9[^"]*">(.*?)</p>', art, re.S)
        total = re.search(rf'href="/{re.escape(repo)}/stargazers"[^>]*>(.*?)</a>', art, re.S)
        week = re.search(r"([\d,]+)\s+stars? this (?:week|month|day)", art)
        langm = re.search(r'itemprop="programmingLanguage">([^<]+)<', art)
        num = lambda x: int(re.sub(r"[^\d]", "", _strip(x)) or 0)
        out.append({
            "id": f"gh:{repo}", "name": repo, "source": "github-trending", "updated": "trending",
            "description": _strip(desc.group(1))[:300] if desc else "",
            "stars": num(total.group(1)) if total else None,
            "stars_week": num(week.group(1)) if week else 0,
            "language": langm.group(1).strip() if langm else "",
            "url": f"https://github.com/{repo}",
        })
    return out


def is_ai(c: dict) -> bool:
    """AI 스킬·에이전트·LLM 관련 저장소인가(이름+설명 단어 규칙)."""
    return bool(AI_WORDS.search(c.get("name", "").replace("-", " ").replace("_", " ") + " " + (c.get("description") or "")))


def collect_trending() -> tuple[list[dict], list[str]]:
    """주간 트렌딩(전체 + 주요 언어)을 모아 AI 스킬·에이전트 관련만 남긴다. 같은 저장소는 한 번만."""
    seen, out, errors = set(), [], []
    for lang in TRENDING_LANGS:
        try:
            for c in trending(lang):
                if c["id"] in seen:
                    continue
                seen.add(c["id"])
                if is_ai(c):
                    out.append(c)
        except Exception as e:  # 언어 하나가 실패해도 나머지는 계속
            errors.append(f"trending({lang or 'all'}): {e}")
    out.sort(key=lambda c: -c["stars_week"])
    return out, errors


COMPAT = re.compile(r"windows|wsl|powershell|macos|linux|node(\.js)?\s*(>=|≥|\d)|engines|requires?|prerequisite|uninstall|remove|disable|install|npx |plugin (marketplace|install)|/plugin", re.I)


def _with_compat(text: str, max_chars: int, extra: str = "") -> str:
    """README 앞부분만 주면 뒤쪽의 'Windows 미지원' 같은 줄을 놓친다.
    앞부분 + 문서 전체에서 호환·요구사항·제거 관련 줄을 따로 뽑아 붙인다."""
    head = text[:max_chars]
    hits = [l.strip() for l in text[max_chars:].splitlines() if COMPAT.search(l)][:40]
    out = head
    if len(text) > max_chars:
        out += f"\n\n[README 앞 {max_chars}자 이후 생략. 아래는 생략된 부분에서 호환·요구사항·제거 관련 줄만 추린 것]\n" + "\n".join(hits)
    return out + extra


def fetch_readme(item_id: str, max_chars: int = 6000) -> str:
    """npm:<pkg> 또는 gh:<owner>/<repo> 의 README 원문을 읽습니다."""
    if item_id.startswith("npm:"):
        r = requests.get(f"https://registry.npmjs.org/{item_id[4:]}", headers=UA, timeout=20)
        r.raise_for_status()
        d = r.json()
        latest = d.get("dist-tags", {}).get("latest")
        v = d.get("versions", {}).get(latest, {})
        text = d.get("readme") or v.get("readme", "") or d.get("description", "")
        meta = f"\n\n[package.json] version={latest} engines={v.get('engines')} os={v.get('os')} bin={list((v.get('bin') or {}).keys()) if isinstance(v.get('bin'), dict) else v.get('bin')}"
        return _with_compat(text, max_chars, meta) if text else "(README 없음)" + meta
    if item_id.startswith("gh:"):
        repo = item_id[3:]
        for branch in ("main", "master"):
            r = requests.get(f"https://raw.githubusercontent.com/{repo}/{branch}/README.md", headers=UA, timeout=20)
            if r.ok:
                return _with_compat(r.text, max_chars)
        return "(README를 찾지 못함)"
    return "(알 수 없는 id 형식)"


# ---------------------------------------------------------------- 스킬 원문 찾기 (전·후 실험용)
def _repo_of(item_id: str) -> str | None:
    if item_id.startswith("gh:"):
        return item_id[3:]
    if item_id.startswith("npm:"):
        r = requests.get(f"https://registry.npmjs.org/{item_id[4:]}", headers=UA, timeout=20)
        if r.ok:
            url = (r.json().get("repository") or {})
            url = url.get("url", "") if isinstance(url, dict) else str(url)
            m = re.search(r"github\.com[/:]([^/]+/[^/#.]+)", url)
            if m:
                return m.group(1)
    return None


def list_skill_files(item_id: str) -> tuple[str | None, list[str]]:
    """후보 저장소 안의 SKILL.md 경로 목록. (repo, paths)"""
    repo = _repo_of(item_id)
    paths: list[str] = []
    if repo:
        hdr = {**UA, "Accept": "application/vnd.github+json"}
        if os.getenv("GITHUB_TOKEN"):
            hdr["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"
        r = requests.get(f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1", headers=hdr, timeout=20)
        if r.ok:
            paths = [t["path"] for t in r.json().get("tree", []) if t["path"].endswith("SKILL.md")]
        else:  # API 한도 등으로 실패하면 jsDelivr 파일 목록으로
            j = requests.get(f"https://data.jsdelivr.com/v1/packages/gh/{repo}?structure=flat", headers=UA, timeout=20)
            if j.ok:
                paths = [f["name"].lstrip("/") for f in j.json().get("files", []) if f["name"].endswith("SKILL.md")]
            else:  # 둘 다 실패: 'SKILL.md 없음'과 구분해 오류로 알린다
                left = r.headers.get("x-ratelimit-remaining")
                raise RuntimeError(f"GitHub 파일 목록 조회 실패(HTTP {r.status_code}"
                                   + (", API 한도 초과 — GITHUB_TOKEN 을 설정하세요" if left == "0" else "") + ")")
    if not paths and item_id.startswith("npm:"):
        j = requests.get(f"https://data.jsdelivr.com/v1/packages/npm/{item_id[4:]}?structure=flat", headers=UA, timeout=20)
        if j.ok:
            paths = ["npm::" + f["name"].lstrip("/") for f in j.json().get("files", []) if f["name"].endswith("SKILL.md")]
    return repo, paths[:60]


def fetch_skill_md(item_id: str, path: str, max_chars: int = 12000) -> str:
    if path.startswith("npm::"):
        url = f"https://cdn.jsdelivr.net/npm/{item_id[4:]}/{path[5:]}"
    else:
        repo = _repo_of(item_id)
        url = f"https://raw.githubusercontent.com/{repo}/HEAD/{path}"
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    return r.text[:max_chars]


GENERIC = {"ai", "agent", "agents", "llm", "claude", "claude-code", "codex", "cli", "mcp", "skills", "skill", "plugin",
           "agent-skills", "claude-skills", "claude-code-plugin", "codex-plugin", "ai-agent", "gemini", "cursor", "openai", "anthropic"}


def search_related(name: str, lookback_days: int = 90, limit: int = 15) -> tuple[list[str], list[dict]]:
    """핀한 패키지와 주제가 비슷한 것을 찾는다: 그 패키지의 npm keywords 중 일반어를 뺀 것으로 다시 검색.
    (사용한 키워드, 후보 목록) 을 돌려준다. 원본 패키지는 뺀다."""
    r = requests.get(f"https://registry.npmjs.org/{name.replace('/', '%2F')}/latest", headers=UA, timeout=20)
    r.raise_for_status()
    meta = r.json()
    kws = [k.lower() for k in meta.get("keywords") or [] if k.lower() not in GENERIC][:4]
    if not kws:  # 키워드가 없으면 설명의 앞 단어 몇 개로 검색
        kws = [w for w in re.findall(r"[a-z][a-z-]{3,}", (meta.get("description") or "").lower()) if w not in GENERIC][:3]
    seen, out = {f"npm:{name}"}, []
    for k in kws:
        try:
            for c in search_npm(k, lookback_days, size=10):
                if c["id"] not in seen:
                    seen.add(c["id"])
                    out.append(dict(c, related_to=name))
        except requests.RequestException:
            continue
    return kws, out[:limit]
