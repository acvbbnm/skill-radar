"""제출용 핵심 실행 기록 7건을 한 번에 만듭니다. 상태(seen·trials·prefs·goal)를 처음으로 되돌리고 순서대로 실행합니다.
입력은 2026-12-16 실제 GitHub 주간 트렌딩 수집 스냅샷(events/replay_2026-12-16.json) 하나입니다.

  1. 행동    : 스냅샷 → 코드가 Top 10 선정 → 항목별 요약·상세 기능·측정 플랜, SKILL.md 있는 항목 전·후 실험, 요약 전송 승인(y)
  2. 중복    : 같은 스냅샷 다시 도착 → 이미 본 것뿐이라 LLM 호출 없이 침묵
  3. 침묵    : 후보 0건인 주 → 아무것도 하지 않음
  4. 보류    : AI 스킬·에이전트와 무관한 저장소만 올라온 주 → 추천 0개(보류 사유 기록)
  5. 승인거절: 같은 스냅샷 → 화면은 만들지만 외부 전송은 사용자가 거절(n)
  6. 개인화  : 5번과 같은 후보, 사용자가 화면에서 핀 1개·관심 없음 1개를 누름 → 관심도가 올라 Top 10 순서가 바뀜
  7. 목표변경: 6번과 같은 후보·상태에서 목표 메모리(state/goal.md)만 바꿈 → Top 10 순서가 바뀜
"""
import json, os, pathlib, shutil
import agent
import prefs
import rank

ROOT = pathlib.Path(__file__).resolve().parent
os.chdir(ROOT)
SNAP = ROOT / "events" / "replay_2026-12-16.json"
PIN, HIDE = "OthmanAdi/planning-with-files", "coreyhaines31/marketingskills"  # 6번에서 사용자가 누르는 항목(예제 입력)

(ROOT / "state" / "seen.json").write_text('{"seen": {}}', encoding="utf-8")
shutil.copyfile(ROOT / "state" / "trials.base.md", ROOT / "state" / "trials.md")
shutil.copyfile(ROOT / "state" / "prefs.base.json", ROOT / "state" / "prefs.json")
shutil.copyfile(ROOT / "state" / "goal.base.md", ROOT / "state" / "goal.md")


def variant(name: str, fired_at: str, note: str, ignore_seen: bool = True) -> str:
    """같은 후보로 날짜·메모만 다른 재생 이벤트를 만든다(보고서가 서로 덮어쓰지 않게)."""
    ev = json.loads(SNAP.read_text(encoding="utf-8"))
    ev.pop("ignore_seen", None)
    ev.update(name=name, fired_at=fired_at, note=note)
    if ignore_seen:
        ev["ignore_seen"] = True
    path = ROOT / "events" / f"{name}.json"
    path.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(path.relative_to(ROOT))


def personalize():
    """사용자가 5번 화면에서 누른 것: 핀(주제 관심도 +1), 관심 없음(다음부터 제외)."""
    cands = {prefs.short(c["id"]): c for c in json.loads(SNAP.read_text(encoding="utf-8"))["replay_candidates"]}
    print(prefs.act("pin", PIN, keywords=rank.topic_words(cands[PIN])))
    print(prefs.act("hide", HIDE))


def change_goal():
    shutil.copyfile(ROOT / "events" / "goal_change.md", ROOT / "state" / "goal.md")


if __name__ == "__main__":
    import sys
    only = sys.argv[1] if len(sys.argv) > 1 else None  # 예: python scenarios.py 7 → 6번까지의 사용자 상태를 만든 뒤 7번만 실행
    # 이 시나리오가 쓰는 날짜의 이전 보고서·실험 결과를 지워 섞이지 않게 한다
    for d in (("2026-12-30",) if only == "7" else ("2026-12-16", "2026-12-17", "2026-12-23", "2026-12-30")):
        shutil.rmtree(ROOT / "reports" / "trials" / d, ignore_errors=True)
        for f in (ROOT / "reports").glob(f"{d}.*"):
            f.unlink()
    act = variant("act_week", "2026-12-16T09:00:00+09:00", "2026-12-16 실제 GitHub 주간 트렌딩 수집 스냅샷", ignore_seen=False)
    reject = variant("reject_week", "2026-12-17T09:00:00+09:00", "같은 스냅샷, 요약 전송은 사용자가 거절")
    personal = variant("personal_week", "2026-12-23T09:00:00+09:00", f"5번과 같은 후보. 바뀐 것: {PIN} 핀, {HIDE} 관심 없음")
    goal = variant("goal_week", "2026-12-30T09:00:00+09:00", "6번과 같은 후보·상태. 바뀐 것: 목표 메모리")
    for label, ev, auto, before in [
        ("1 행동", act, "y", None),
        ("2 중복", act, "y", None),
        ("3 침묵", "events/quiet_week.json", "y", None),
        ("4 보류", "events/irrelevant_week.json", "y", None),
        ("5 승인거절", reject, "n", None),
        ("6 개인화", personal, "y", personalize),
        ("7 목표변경", goal, "y", change_goal),
    ]:
        if only and label.split()[0] != only:
            if only == "7" and label.startswith("6"):
                personalize()  # 7번은 6번 뒤의 사용자 상태(핀·관심 없음) 위에서 돈다
            continue
        print(f"\n===== 시나리오 {label}: {ev} =====")
        if before:
            before()
        agent.RUN_ID = f"{agent.RUN_ID.split('_')[0]}_{label.split()[0]}"
        agent.LOG = ROOT / "runs" / f"{agent.RUN_ID}.jsonl"
        agent.run(ev, auto)
