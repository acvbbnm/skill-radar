"""Skill Radar: GitHub 주간 트렌딩 중 AI 스킬·에이전트 관련을 내 관심사 순으로 골라, 무엇인지 정리하고 적용 전·후를 재 보는 Deep Agent.

흐름
  이벤트(매주 예약 / 로컬 재생) → 수집: GitHub 주간 트렌딩(코드) → 이미 본 것 제외(코드 게이트)
  → 새 후보가 없으면 LLM 호출 없이 끝(침묵)
  → 추천 순서: 이번 주 늘어난 별 + 관심사·목표 + 핀 관심도 (rank.py, 코드)
  → Deep Agent 가 Top 10 의 README 를 읽어 요약·상세 기능을 쓰고, SKILL.md 가 있으면 전·후 실험
  → 외부 전송(send_digest)은 사람 승인 뒤에만 실행
  → 모든 단계는 runs/<시각>.jsonl 에 남고, LANGSMITH_TRACING=true 면 LangSmith에도 남음

사용
  python weekly.py                                    # 매주 예약 실행이 부르는 것과 같음
  python agent.py --event events/quiet_week.json      # 새 후보가 없을 때 아무것도 안 하는지 확인
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import threading
import time
import os
import pathlib
import re
import uuid

import requests
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from langsmith import traceable

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from deepagents.middleware.filesystem import FilesystemPermission

import apply as applier
import doctor
import render
import ui
import prefs
import rank
import sources
import trial

doctor.load_dotenv()

ROOT = pathlib.Path(__file__).resolve().parent
RUN_ID = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
LOG = ROOT / "runs" / f"{RUN_ID}.jsonl"


# ---------------------------------------------------------------- 기록
_LOG_LOCK = threading.Lock()  # 실험(trial_skill)이 병렬로 돌 때 줄이 섞이지 않게


def log(kind: str, **data):
    LOG.parent.mkdir(exist_ok=True)
    line = json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), "kind": kind, **data}, ensure_ascii=False) + "\n"
    with _LOG_LOCK, LOG.open("a", encoding="utf-8") as f:
        f.write(line)


class ToolLogger(BaseCallbackHandler):
    """도구 호출과 결과를 로컬 jsonl에도 남겨, LangSmith 없이도 추적이 가능하게 합니다."""

    def on_tool_start(self, serialized, input_str, **kw):
        log("tool_call", tool=(serialized or {}).get("name"), input=str(input_str)[:500])

    def on_tool_end(self, output, **kw):
        log("tool_result", output=str(getattr(output, "content", output))[:500])


# ---------------------------------------------------------------- 도구
@tool
def read_readme(item_id: str) -> str:
    """후보의 README 원문을 읽는다. item_id 는 'npm:<패키지>' 또는 'gh:<owner>/<repo>'.
    추천하기 전에 반드시 이 도구로 원문을 확인하고, 설치 방법과 요구사항을 원문에서 인용한다."""
    return sources.fetch_readme(item_id)


@tool
def list_skills(item_id: str) -> str:
    """후보 저장소 안의 SKILL.md 경로 목록을 돌려준다. 전·후 실험에 쓸 스킬을 고를 때 쓴다."""
    try:
        repo, paths = sources.list_skill_files(item_id)
    except Exception as e:  # 한도 초과 등: 'SKILL.md 없음'으로 오해하지 않게 그대로 알린다
        log("tool_error", tool="list_skills", item=item_id, error=str(e)[:300])
        return f"조회 실패: {e}. SKILL.md 가 없는 것이 아니라 확인하지 못한 것이다. 보고서에 이 사유를 그대로 적는다."
    if not paths:
        return f"SKILL.md 를 찾지 못했다 (repo={repo}). 이 후보는 '실측 불가'로 표시한다."
    return f"repo={repo}\n" + "\n".join(paths)


TRIAL_DATE = {"date": dt.date.today().isoformat()}


@tool
def trial_skill(item_id: str, skill_path: str, hypothesis: str, task: str, checklist: list[str]) -> str:
    """같은 과제를 '스킬 없이'와 'SKILL.md 지시문을 넣고' 같은 모델로 한 번씩 돌리고,
    어느 쪽이 스킬인지 모르는 채점기로 checklist 항목별 통과 여부를 매긴다.
    hypothesis 는 측정 플랜의 가설: 이 스킬의 기능 요약을 보고 '무엇이 어떻게 좋아질 것'인지 한 문장.
    task 는 사용자 profile 의 실제 업무에 가까운 과제(필요한 입력 데이터는 과제 안에 직접 넣는다).
    checklist 는 결과를 보기 전에 정한 3~4개의 확인 가능한 항목.
    사용자 환경에는 아무것도 설치하지 않는다."""
    r = trial.run_trial(item_id, skill_path, task, checklist, TRIAL_DATE["date"], hypothesis)
    return json.dumps(r, ensure_ascii=False)


@tool
def send_digest(summary: str) -> str:
    """보고서 요약을 사용자 채널(Discord/Slack 웹훅)로 보낸다. 외부에 영향을 주므로 사람 승인 후에만 실행된다."""
    return deliver(summary, RUN_ID)


def deliver(summary: str, run_id: str) -> str:
    """승인된 요약을 실제로 내보낸다. 에이전트 도구와 화면의 '보내기' 버튼이 같이 쓴다."""
    url = os.getenv("DIGEST_WEBHOOK_URL")
    if not url:
        out = ROOT / "outbox" / f"{run_id}.md"
        out.parent.mkdir(exist_ok=True)
        out.write_text(summary, encoding="utf-8")
        return f"웹훅이 설정되지 않아 {out.relative_to(ROOT)} 에 저장했다."
    r = requests.post(url, json={"content": summary[:1900], "text": summary}, timeout=20)
    return f"전송 완료 (HTTP {r.status_code})"


# ---------------------------------------------------------------- 프롬프트
SYSTEM = """너는 '스킬 레이더'다. 코드가 GitHub 주간 트렌딩에서 골라 순서까지 정한 Top 10 을 받는다.
너의 일은 두 가지다. 사용자가 한눈에 '이게 무엇인지' 알 수 있게 정리하고, 적용하면 무엇이 달라지는지 직접 재 본다.

반드시 지킬 것
1. 먼저 /profile.yaml, /state/trials.md, /knowledge/install_targets.md 를 read_file 로 읽는다(과제를 사용자 일에 맞게 정하려고).
2. 받은 Top 10 의 순서를 바꾸지 않고, 빼거나 더하지 않는다. 추천 여부·순위 이유·'나와 맞는 점' 같은 설명은 쓰지 않는다.
3. 항목마다 read_readme 로 원문을 읽고 정리한다. 원문에 없는 기능·수치는 쓰지 않는다.
   - one_line: 무엇을 하는 프로그램인지 한 문장
   - what: 어떤 프로그램인지 요약 2~3문장(종류·동작 방식·지원 도구 포함)
   - features: 상세 기능 3~6개, 각각 짧은 한 줄
4. 측정. 먼저 측정 플랜을 세운다: 가설(이 기능이 사용자 일에서 무엇을 바꾸나) → 과제(그 변화가 드러나는 사용자 업무 상황)
   → 지표(전·후로 확인할 체크 3~4개, 결과가 아니라 사용자가 얻고 싶은 것으로) → 통과 기준(체크 통과가 늘면 좋아짐) → 대안(측정이 안 될 때).
   - list_skills 로 SKILL.md 를 찾을 수 있으면 가장 관련 있는 SKILL.md 하나로 trial_skill 을 부른다. 서로 독립이니 여러 개를 한 번에 병렬로 낸다.
   - SKILL.md 가 없으면 실행하지 않고 README 근거로 정적 점검(설치 비용, 권한 범위, 기존 설정 충돌, 되돌리기)을 하고 why_not_run 에 이유를 한 줄로 쓴다.
   결과는 숫자 그대로 쓰고 과장하지 않는다.
5. write_file 로 /reports/{date}.md 에 짧은 보고서(항목별 한 줄 요약과 전·후 결과 표)를 쓰고,
   /reports/{date}.radar.json 에 화면 데이터를 쓴다. JSON 하나, 모든 값은 짧은 한국어:
{"summary": "이번 주 한 줄",
 "top": [ 받은 순서 그대로 {
   "name": 받은 이름 그대로(owner/repo), "kind": "스킬|스킬 묶음|플러그인|훅|MCP|하네스|CLI|앱",
   "one_line": "...", "detail": {"what": "...", "features": ["..."], "source": "근거 URL"},
   "measure": "실험|정적 점검", "read": ["실제로 읽은 자료"],
   "plan": {"hypothesis","task","metrics":[...],"pass_rule","fallback"},
   "result": {"headline": "전·후 결과 한 줄(실험이면 숫자)", "keep": "계속 쓸까 한 줄", "limits": "한계", "why_not_run": "실험 못 했으면 이유", "findings": ["정적 점검에서 확인한 것"]} } ]}
6. 다 쓴 뒤 send_digest 로 이번 주 상위 3개를 5줄 이내로 요약해 보낸다.
7. 모든 글은 한국어로 쓴다.
"""


# ---------------------------------------------------------------- 실행
def load_seen() -> dict:
    p = ROOT / "state" / "seen.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"seen": {}}


def save_seen(seen: dict, new: list[dict]):
    for c in new:
        seen["seen"][c["id"]] = c["updated"]
    (ROOT / "state" / "seen.json").write_text(json.dumps(seen, ensure_ascii=False, indent=1), encoding="utf-8")


def goal_memory() -> str:
    """사용자 목표(state/goal.md)를 장기 메모리로 시스템 프롬프트 끝에 붙인다. 목표가 바뀌면 다음 실행의 순위·추천이 바뀐다."""
    p = ROOT / "state" / "goal.md"
    goal = p.read_text(encoding="utf-8").strip() if p.exists() else "(목표 미설정)"
    return ("\n\n## 사용자 목표 (메모리, /state/goal.md)\n" + goal +
            "\nTop 10 순서는 이 목표에 가까운 것부터 정한다. 목표에 직접 도움이 되는 것을 관심사보다 앞에 둔다."
            " radar.json 의 summary 첫머리에 목표를 반영했다는 것을 한 구절로 밝힌다.")


def build_agent(model=None):
    backend = FilesystemBackend(root_dir=ROOT, virtual_mode=True)
    return create_deep_agent(
        model=model or os.getenv("RADAR_MODEL", "anthropic:claude-sonnet-5-5"),
        tools=[read_readme, list_skills, trial_skill, send_digest],
        system_prompt=SYSTEM + goal_memory(),
        backend=backend,
        # 쓰기는 /reports 아래만. 상태·프로필은 에이전트가 고칠 수 없다.
        permissions=[
            FilesystemPermission(operations=["write"], paths=["/reports/**"], mode="allow"),
            FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
        ],
        interrupt_on={"send_digest": True},  # 외부 전송은 승인 후
        checkpointer=InMemorySaver(),
        name="skill-radar",
    )


def ask_approval(interrupts, auto: str | None) -> dict:
    decisions = []
    for intr in interrupts:
        for req in intr.value.get("action_requests", []):
            print("\n[승인 요청]", req["name"], "\n" + str(req["args"].get("summary", req["args"]))[:1500])
            if auto == "defer":  # 예약 실행: 사람이 없으니 보내지 않고, 화면의 '보내기' 버튼으로 결정을 넘긴다
                pend = ROOT / "state" / "pending_digest.json"
                pend.write_text(json.dumps({"date": TRIAL_DATE["date"], "run_id": RUN_ID, "summary": str(req["args"].get("summary", ""))},
                                           ensure_ascii=False, indent=1), encoding="utf-8")
                log("approval", tool=req["name"], approved=None, deferred=True)
                decisions.append({"type": "reject", "message": "사용자가 자리에 없어 보내지 않았다. 사용자가 화면에서 보낼지 정한다."})
                continue
            ans = auto or input("보낼까요? (y/n) ").strip().lower()
            ok = ans.startswith("y")
            log("approval", tool=req["name"], approved=ok)
            decisions.append({"type": "approve"} if ok else {"type": "reject", "message": "사용자가 전송을 거절함"})
    return {"decisions": decisions}


def annotate(date: str, top: list[dict]) -> None:
    """화면 데이터에 코드가 아는 사실(id·별·이번 주 별·주제어)을 붙이고, 순서를 코드가 고른 순서로 고정한다."""
    p = ROOT / "reports" / f"{date}.radar.json"
    if not p.exists():
        return
    r = json.loads(p.read_text(encoding="utf-8"))
    by = {it.get("name"): it for it in r.get("top") or []}
    out = []
    for c in top:
        it = by.get(c["name"]) or {"name": c["name"], "one_line": c.get("description", ""), "detail": {"what": c.get("description", ""), "features": []}}
        it.update(id=c["id"], stars=c.get("stars"), stars_week=c.get("stars_week"), language=c.get("language"),
                  url=c.get("url"), keywords=rank.topic_words(c))
        it.setdefault("detail", {}).setdefault("source", c.get("url"))
        out.append(it)
    r["top"] = out
    p.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")


@traceable(name="skill-radar-run", run_type="chain")  # 침묵·보류도 LangSmith 에 한 건으로 남긴다
def run(event_path: str, auto_approve: str | None = None, model=None):
    event = json.loads(pathlib.Path(event_path).read_text(encoding="utf-8"))
    date = event.get("fired_at", dt.datetime.now().isoformat())[:10]
    log("event", **event)

    # 1) 수집 (재생 이벤트에 후보가 들어 있으면 그것을 씀)
    if "replay_candidates" in event:
        cands, errors = event["replay_candidates"], []
        off = [c["id"] for c in cands if not sources.is_ai(c)]  # 재생 입력에도 수집 때와 같은 AI 관련성 규칙을 건다
        cands = [c for c in cands if sources.is_ai(c)]
        if off:
            log("filtered", reason="AI 스킬·에이전트와 무관", dropped=off)
    else:
        cands, errors = sources.collect_trending()  # GitHub 주간 트렌딩 중 AI 스킬·에이전트 관련
        snap = ROOT / "events" / f"replay_{date}.json"  # 같은 결과를 다시 볼 수 있게 수집 스냅샷을 남긴다
        snap.write_text(json.dumps({**event, "name": f"replay_{date}", "replay_candidates": cands}, ensure_ascii=False, indent=1), encoding="utf-8")
    log("collected", count=len(cands), errors=errors)

    # 2) 통제 게이트: 이미 본 것 제외. 새로운 게 없으면 LLM 을 부르지 않고 끝낸다.
    seen = load_seen()
    if event.get("ignore_seen"):  # 시나리오 재생용: 이전 상태와 무관하게 판단만 시험
        new = list(cands)
    else:
        new = [c for c in cands if seen["seen"].get(c["id"]) != c["updated"]]
    fresh = list(new)  # 이번에 처음 본 후보 전체(Top 10 밖 포함). 다음 주 중복 판단에 쓴다
    # 추천(코드 규칙, rank.py): 이번 주 늘어난 별 + 관심사·목표 + 핀으로 쌓인 관심도. 숨긴 후보는 뺀다.
    new, hidden, pinned = prefs.apply(new)
    new = rank.select(new, 10)
    log("prefs", hidden=hidden, pinned=pinned, interest=rank.interest())
    log("ranked", top=[{"id": c["id"], "stars_week": c.get("stars_week"), "score": c["score"]} for c in new])
    if not new:
        why = ("이미 본 후보뿐 — 같은 소식을 다시 알리지 않음" if cands else
               "AI 스킬·에이전트와 무관한 후보뿐 — 추천하지 않음" if event.get("replay_candidates") else
               "새 후보 없음 — 개입할 이유가 없어 아무것도 하지 않음")
        log("final", action="hold", reason=why)
        print("새로 볼 것이 없어 이번엔 아무것도 하지 않았습니다. 기록:", LOG.relative_to(ROOT))
        return {"action": "hold", "reason": "새 후보 없음", "collected": len(cands)}

    TRIAL_DATE["date"] = date
    # 3) 판단: Deep Agent. 부르기 전에 키·설치 상태를 점검해 원인을 바로 알려 준다.
    if model is None:
        doctor.ensure_model_key()
        problems = doctor.preflight()
        if problems:
            log("final", action="error", reason="; ".join(problems))
            print("실행 전에 고칠 것이 있습니다:\n- " + "\n- ".join(problems) + "\n자세한 점검: python doctor.py")
            return None
    agent = build_agent(model)
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "callbacks": [ToolLogger()],
           "metadata": {"event": event.get("name"), "run_id": RUN_ID}, "recursion_limit": 250}
    msg = (f"오늘은 {date}. 이벤트: {json.dumps(event, ensure_ascii=False)}\n"
           f"이번 주 Top {len(new)} (코드가 정한 순서, 바꾸지 말 것):\n"
           + "\n".join(f"{i}. {c['id']} | 이번 주 별 +{c.get('stars_week', 0)} | {c.get('description', '')}" for i, c in enumerate(new, 1))
           + f"\n\n보고서 경로: /reports/{date}.md")
    t0 = time.time()  # 이번 실행이 만든 실험만 센다(같은 날짜 폴더의 이전 결과 제외)
    try:
        result = agent.invoke({"messages": [{"role": "user", "content": msg}]}, cfg)
        # 4) 승인 루프
        while result.get("__interrupt__"):
            result = agent.invoke(Command(resume=ask_approval(result["__interrupt__"], auto_approve)), cfg)
    except Exception as e:
        hint = doctor._ping_model(doctor.model_provider()) if model is None else None
        log("final", action="error", reason=hint or str(e)[:500])
        print("실행 중 오류:", hint or e, "\n자세한 점검: python doctor.py")
        return None

    final = result["messages"][-1].content
    report = ROOT / "reports" / f"{date}.md"
    trials_dir = ROOT / "reports" / "trials" / date
    results = [json.loads(p.read_text(encoding="utf-8")) for p in trials_dir.glob("*.json") if p.stat().st_mtime >= t0] if trials_dir.exists() else []
    improved = sum(1 for t in results if t["checklist_passed"]["after"] > t["checklist_passed"]["before"])
    annotate(date, new)  # 순서·별·id 는 코드가 아는 사실로 고정
    radar = ROOT / "reports" / f"{date}.radar.json"
    picks = len(json.loads(radar.read_text(encoding="utf-8")).get("top") or []) if radar.exists() else 0
    if report.exists():
        render.render(date)  # 보고서 원문 HTML
    if radar.exists():
        ui.render(date)  # 사람이 보는 화면: Top 10 → 상세(요약·상세 기능·적용·전·후 보고서)
    action = "recommend" if picks else "hold"
    log("final", action=action, picks=picks, trials=len(results), improved=improved, report=str(report.relative_to(ROOT)) if report.exists() else None,
        answer=str(final)[:1000])
    if not event.get("ignore_seen"):
        save_seen(seen, fresh)
    print(final if isinstance(final, str) else json.dumps(final, ensure_ascii=False)[:2000])
    print("\n보고서:", report.relative_to(ROOT) if report.exists() else "(없음)", "| 기록:", LOG.relative_to(ROOT))
    return {"action": action, "picks": picks, "trials": len(results), "improved": improved, "new_candidates": len(new), "answer": str(final)[:1000]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="events/weekly_tick.json")
    ap.add_argument("--yes", action="store_true", help="외부 전송을 자동 승인 (데모용)")
    ap.add_argument("--no", action="store_true", help="외부 전송을 자동 거절")
    a = ap.parse_args()
    os.chdir(ROOT)
    run(a.event, "y" if a.yes else "n" if a.no else None)
