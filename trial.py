"""스킬 전·후 실험: 같은 과제를 '스킬 없이'와 '스킬 지시문을 넣고' 두 번 돌려 결과를 나란히 비교합니다.

스킬(SKILL.md)은 결국 에이전트에게 주는 지시문입니다. 그 지시문만 넣었다 뺐다 하며 같은 모델·같은 과제로
돌리므로 사용자 환경에는 아무것도 설치하지 않습니다. 훅·스크립트가 핵심인 플러그인은 이 방식으로 재현되지 않습니다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re

from langchain.chat_models import init_chat_model

import sources

ROOT = pathlib.Path(__file__).resolve().parent
BASE = "너는 사용자의 코딩 에이전트다. 사용자의 요청을 수행하고 결과만 답한다."


def _model(max_tokens: int):
    return init_chat_model(os.getenv("RADAR_MODEL", "anthropic:claude-sonnet-5-5"), max_tokens=max_tokens)


def _run(system: str, task: str) -> tuple[str, int]:
    # 상한 2000 이면 답이 중간에 잘려 '나빠짐'으로 오판됨
    msg = _model(8000).invoke([{"role": "system", "content": system}, {"role": "user", "content": task}])
    text = msg.content if isinstance(msg.content, str) else "".join(
        b.get("text", "") for b in msg.content if isinstance(b, dict))
    used = (getattr(msg, "usage_metadata", None) or {}).get("output_tokens", 0)
    return text, used


def _judge(task: str, checklist: list[str], a: str, b: str) -> dict:
    """체크 항목별로 두 결과를 채점. 순서 편향을 줄이려고 X/Y 이름만 보여 주고 어느 쪽이 스킬인지 알리지 않는다."""
    prompt = (
        "같은 과제에 대한 두 답(X, Y)을 체크 항목별로 채점하라. 각 항목은 true/false, 근거는 답에서 짧게 인용.\n"
        f"과제: {task}\n체크 항목: {json.dumps(checklist, ensure_ascii=False)}\n\n"
        f"[X]\n{a[:6000]}\n\n[Y]\n{b[:6000]}\n\n"
        'JSON 만 출력: {"items":[{"check":"...","X":true,"Y":false,"evidence":"..."}],"difference":"두 답의 가장 큰 차이 한두 문장"}'
    )
    last = {}
    for _ in range(2):  # 채점 JSON 이 잘리거나 깨지면 한 번 더
        out = _model(6000).invoke(prompt).content
        out = out if isinstance(out, str) else "".join(b.get("text", "") for b in out if isinstance(b, dict))
        m = re.search(r"\{.*\}", out, re.S)
        try:
            last = json.loads(m.group(0)) if m else {"raw": out[:1500]}
        except json.JSONDecodeError:
            last = {"raw": out[:1500]}
        if last.get("items"):
            return last
    return last


def run_trial(item_id: str, skill_path: str, task: str, checklist: list[str], date: str, hypothesis: str = "") -> dict:
    skill = sources.fetch_skill_md(item_id, skill_path)
    before, tok_b = _run(BASE, task)
    after, tok_a = _run(BASE + "\n\n아래 스킬이 설치되어 있다. 해당될 때 따른다.\n\n<skill>\n" + skill + "\n</skill>", task)
    j = _judge(task, checklist, before, after)  # X = 스킬 없이, Y = 스킬 적용
    items = j.get("items", [])
    score_b = sum(1 for i in items if i.get("X") is True)
    score_a = sum(1 for i in items if i.get("Y") is True)

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", f"{item_id}-{pathlib.Path(skill_path).parent.name}").strip("-")[:60]
    d = ROOT / "reports" / "trials" / date
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{slug}-before.md").write_text(f"# 스킬 없이\n\n과제: {task}\n\n{before}", encoding="utf-8")
    (d / f"{slug}-after.md").write_text(f"# 스킬 적용 ({skill_path})\n\n과제: {task}\n\n{after}", encoding="utf-8")
    result = {
        "item": item_id,
        "skill": skill_path,
        "task": task,
        "plan": {"hypothesis": hypothesis, "task": task, "metrics": checklist,
                 "pass_rule": "체크 통과가 늘면 좋아짐, 같으면 차이 없음, 줄면 나빠짐. 출력 길이는 비용 참고값"},
        "checklist_passed": {"before": score_b, "after": score_a, "of": len(checklist)},
        "output_tokens": {"before": tok_b, "after": tok_a},
        "items": items,
        "difference": j.get("difference", j.get("raw", "")),
        "before_excerpt": before[:1200],
        "after_excerpt": after[:1200],
        "full_outputs": [f"/reports/trials/{date}/{slug}-before.md", f"/reports/trials/{date}/{slug}-after.md"],
    }
    full = {**result, "before_full": before, "after_full": after}
    (d / f"{slug}.json").write_text(json.dumps(full, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
