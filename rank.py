"""추천 알고리즘(코드, LLM 안 씀).

점수 = 이번 주 늘어난 별(로그) + 관심도 일치.
  관심도 = profile.yaml 의 interests·목표(state/goal.md) 단어 + 핀으로 쌓인 주제 가중치(state/prefs.json 의 interest).
핀은 유튜브 구독처럼 '이 주제를 더 보고 싶다'는 신호다. 핀한 항목의 주제어마다 가중치가 1씩 오르고, 다음 주 순위에 바로 반영된다.
이유는 화면에 쓰지 않는다. 순서가 곧 추천이다.
"""
from __future__ import annotations

import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
STOP = {"the", "and", "for", "with", "your", "you", "that", "this", "from", "into", "are", "all", "any", "can", "use", "using",
        "based", "open", "source", "tool", "tools", "app", "apps", "code", "new", "more", "via", "its", "our", "out", "who",
        "build", "built", "make", "made", "fast", "simple", "best", "most", "one", "set", "way", "like", "just", "not", "has",
        "ai", "agent", "agents", "llm", "llms", "model", "models", "framework", "library", "github", "repo", "project",
        # 거의 모든 후보에 붙는 생태계 이름·일반어: 주제를 가르지 못하므로 관심도 계산에서 뺀다
        "claude", "codex", "cursor", "copilot", "opencode", "gemini", "coding", "coder", "skill", "skills", "plugin", "plugins",
        "cli", "after", "keep", "work", "works", "run", "runs", "every", "across", "local", "write", "writes", "them", "what",
        "when", "than", "without", "also", "each", "own", "turn", "turns", "get", "let", "lets", "free", "first", "now", "any"}

# 목표 메모리는 한국어로 쓰므로, 자주 쓰는 주제어만 영어 단어로 옮겨 후보 설명과 맞춘다.
KO = {"보안": "security", "로그": "log logs", "탐지": "detection", "자동화": "automation", "메모리": "memory", "기억": "memory",
      "컨텍스트": "context", "리뷰": "review", "검토": "review", "검증": "verify verified verification", "푸시": "ship push", "세션": "session sessions", "계획": "planning plan",
      "테스트": "test testing", "브라우저": "browser", "침투": "pentest pentesting", "취약점": "vulnerability",
      "문서": "docs documentation", "증거": "evidence", "근거": "evidence", "정찰": "recon reconnaissance", "레드팀": "red-team red team",
      "모의해킹": "pentest pentesting penetration",
      "침해사고": "incident incidents forensics", "타임라인": "timeline", "보고서": "report reports", "분석": "analysis analyze", "영상": "video", "디자인": "design", "데이터": "data", "검색": "search"}


def words(text: str) -> set[str]:
    found = (w.strip(".-") for w in re.findall(r"[a-z][a-z0-9+#.-]{2,}", (text or "").lower().replace("_", "-")))
    return {w for w in found if len(w) > 2 and w not in STOP}


def topic_words(c: dict) -> list[str]:
    """핀할 때 관심도를 올릴 주제어: 저장소 이름 조각 + 설명 단어."""
    name = c.get("name", "").split("/")[-1]
    return sorted(words(name.replace("-", " ")) | words(c.get("description", "")))[:12]


def profile_words() -> set[str]:
    out = set()
    prof = (ROOT / "profile.yaml").read_text(encoding="utf-8") if (ROOT / "profile.yaml").exists() else ""
    m = re.search(r"interests:\s*\[([^\]]*)\]", prof)
    if m:
        for t in m.group(1).split(","):
            out |= words(t.replace("-", " ")) | {t.strip().lower()}
    goal = ROOT / "state" / "goal.md"
    if goal.exists():
        text = "\n".join(l for l in goal.read_text(encoding="utf-8").splitlines() if not l.startswith("#"))  # 머리글 제외
        out |= words(text) | words(" ".join(en for ko, en in KO.items() if ko in text))
    return out


def interest() -> dict:
    p = ROOT / "state" / "prefs.json"
    return (json.loads(p.read_text(encoding="utf-8")).get("interest") or {}) if p.exists() else {}


def score(c: dict, prof: set[str], weights: dict) -> float:
    w = words(c.get("name", "").replace("/", " ").replace("-", " ") + " " + c.get("description", ""))
    pop = math.log10(1 + (c.get("stars_week") or 0))
    match = len(w & prof) + 0.5 * sum(weights.get(k, 0) for k in w)  # 핀 한 번 = 주제어마다 +0.5
    return round(pop + 1.5 * match, 3)


def select(cands: list[dict], n: int = 10) -> list[dict]:
    prof, weights = profile_words(), interest()
    scored = [dict(c, score=score(c, prof, weights)) for c in cands]
    scored.sort(key=lambda c: (-c["score"], -(c.get("stars_week") or 0)))
    return scored[:n]
