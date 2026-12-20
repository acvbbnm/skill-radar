"""보고서(md)와 실험 결과(json)를 한 장짜리 HTML 로 만듭니다: python render.py 2026-12-15

맨 위 요약 표(좋아짐 → 차이 없음 → 나빠짐 → 채점 실패 순), 같은 순서로 실험 카드
(체크리스트 비교·막대·전후 결과 나란히), 아래에 보고서 본문.
외부 CDN 없이 파일 하나로 열립니다. 마크다운은 `markdown` 패키지로 렌더하고 script 등 실행 요소는 지웁니다.
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys

try:
    import markdown as _md
except ImportError:  # 패키지가 없으면 원문을 그대로 보여 준다
    _md = None

ROOT = pathlib.Path(__file__).resolve().parent

CSS = """
body{font:15px/1.6 -apple-system,'Segoe UI','Malgun Gothic',sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#1f2328}
h1{font-size:24px;margin:0 0 4px} h2{font-size:19px;margin:32px 0 8px;border-bottom:1px solid #d0d7de;padding-bottom:4px}
.muted{color:#656d76;font-size:13px}
.trial{border:1px solid #d0d7de;border-radius:10px;padding:16px 18px;margin:18px 0}
.verdict{display:inline-block;padding:2px 10px;border-radius:999px;font-weight:600;font-size:13px;white-space:nowrap}
.good{background:#dafbe1;color:#116329}.same{background:#eaeef2;color:#424a53}.bad{background:#ffebe9;color:#a40e26}.fail{background:#fff8c5;color:#7d4e00}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}
.col{background:#f6f8fa;border-radius:8px;padding:10px 12px;font-size:13px;max-height:480px;overflow:auto}
.col h4{margin:0 0 6px;font-size:13px}
.col pre,.md pre{white-space:pre-wrap;background:#eef1f4;padding:8px;border-radius:6px;font-size:12px}
.col table,.md table{font-size:12px}
table{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0} td,th{border:1px solid #d0d7de;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f6f8fa;white-space:nowrap} .ok,.no{white-space:nowrap} .ok{color:#116329;font-weight:600}.no{color:#a40e26;font-weight:600}
.bar{height:12px;border-radius:6px;display:inline-block;vertical-align:middle}
.b0{background:#8c959f}.b1{background:#2f81f7}
details{margin:8px 0} summary{cursor:pointer;color:#0969da}
details .task{white-space:pre-wrap;background:#f6f8fa;border-radius:8px;padding:10px 12px;font-size:13px}
pre.raw{white-space:pre-wrap;font:14px/1.6 inherit}
.col h2,.col h3,.col h4,.col h5{font-size:14px;margin:10px 0 4px;border:0}

.card{border:2px solid #2f81f7;border-radius:14px;padding:20px 24px;margin:20px 0;background:#f8fbff}
.card .kicker{font-size:13px;color:#0969da;font-weight:600;letter-spacing:.02em}
.card h2{border:0;margin:4px 0 2px;font-size:24px}
.card .why{font-size:15px;color:#424a53;margin:2px 0 12px}
.effect{font-size:17px;font-weight:600;margin:10px 0}
.steps{counter-reset:s;list-style:none;padding:0;margin:12px 0}
.steps li{counter-increment:s;margin:6px 0;padding-left:34px;position:relative}
.steps li:before{content:counter(s);position:absolute;left:0;top:0;width:24px;height:24px;border-radius:50%;background:#2f81f7;color:#fff;text-align:center;font-size:13px;line-height:24px}
.cmd{font:13px Consolas,monospace;background:#eef1f4;border-radius:6px;padding:6px 10px;display:block;margin:4px 0;white-space:pre-wrap}
.kv{display:grid;grid-template-columns:90px 1fr;gap:4px 10px;font-size:14px;margin-top:10px}
.kv b{color:#656d76;font-weight:500}
.fb{border:1px dashed #8c959f;border-radius:10px;padding:10px 14px;margin:16px 0;font-size:14px}
.last{border-left:4px solid #8250df;padding:6px 14px;margin:10px 0;background:#fbf8ff}
.hold{border:2px solid #8c959f;border-radius:14px;padding:18px 22px;margin:20px 0;background:#f6f8fa}
.small td{font-size:13px}
"""

ORDER = {"good": 0, "same": 1, "bad": 2, "fail": 3}

_DANGER = re.compile(r"<\s*(script|style|iframe|object|embed)\b.*?(<\s*/\s*\1\s*>|$)", re.I | re.S)
_DANGER_OPEN = re.compile(r"<\s*/?\s*(script|style|iframe|object|embed)\b[^>]*>", re.I)
_ON_ATTR = re.compile(r"\s+on\w+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
_JS_URL = re.compile(r"(href|src)\s*=\s*([\"']?)\s*javascript:", re.I)


def _inline(s: str) -> str:
    """이미 이스케이프된 한 줄에 인라인 코드·굵게·링크(http/https 만)를 적용."""
    codes: list[str] = []
    s = re.sub(r"`([^`]+)`", lambda m: codes.append(m.group(1)) or f"\x00{len(codes)-1}\x00", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"<a href='\2'>\1</a>", s)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{codes[int(m.group(1))]}</code>", s)


def _cells(line: str) -> list[str]:
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]  # \| 는 칸 안의 글자


def mini_markdown(text: str) -> str:
    """markdown 패키지가 없을 때 쓰는 의존성 없는 변환기. 먼저 HTML 을 이스케이프한다.
    제목(#~####), 코드 블록(```), 파이프 표, 한 단계 목록, 굵게, 인라인 코드, 링크, 문단."""
    lines = html.escape(text, quote=False).splitlines()
    out: list[str] = []
    para: list[str] = []
    i = 0

    def flush():
        if para:
            out.append("<p>" + "<br>".join(_inline(p) for p in para) + "</p>")
            para.clear()

    while i < len(lines):
        ln = lines[i]
        st = ln.strip()
        if st.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append("<pre><code>" + "\n".join(lines[i + 1:j]) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"(#{1,4})\s+(.*)", st)
        if m:
            flush()
            n = len(m.group(1)) + 1  # 페이지 h1 아래로 한 단계 내림
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
            i += 1
            continue
        if st.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            flush()
            head = "".join(f"<th>{_inline(c)}</th>" for c in _cells(st))
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in _cells(lines[j])) + "</tr>")
                j += 1
            out.append(f"<table><tr>{head}</tr>{''.join(rows)}</table>")
            i = j
            continue
        lm = re.match(r"\s*([-*]|\d+[.)])\s+(.*)", ln)
        if lm:
            flush()
            tag = "ol" if lm.group(1)[0].isdigit() else "ul"
            items, j = [], i
            while j < len(lines):
                mm = re.match(r"\s*([-*]|\d+[.)])\s+(.*)", lines[j])
                if not mm or (("ol" if mm.group(1)[0].isdigit() else "ul") != tag and not lines[j].startswith((" ", "\t"))):
                    break
                items.append(f"<li>{_inline(mm.group(2))}</li>")
                j += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            i = j
            continue
        if not st:
            flush()
        else:
            para.append(st)
        i += 1
    flush()
    return "\n".join(out)


def md_html(text: str) -> str:
    """마크다운을 HTML 로. 모델 출력이 섞이므로 실행 요소(script·이벤트 속성·javascript: 링크)는 지운다."""
    if _md is None:
        out = mini_markdown(text)
    else:
        out = _md.markdown(text, extensions=["tables", "fenced_code"])
    out = _DANGER.sub("", out)
    out = _DANGER_OPEN.sub("", out)
    out = _ON_ATTR.sub("", out)
    return _JS_URL.sub(r"\1=\2#", out)


def verdict(t: dict) -> tuple[str, str]:
    p = t["checklist_passed"]
    if not t.get("items"):
        return "fail", "채점 실패 (비교 불가)"
    if p["after"] > p["before"]:
        return "good", f"좋아짐 ({p['before']}→{p['after']}/{p['of']})"
    if p["after"] < p["before"]:
        return "bad", f"나빠짐 ({p['before']}→{p['after']}/{p['of']})"
    return "same", f"차이 없음 ({p['after']}/{p['of']})"


def bar(label: str, b: int, a: int, unit: str) -> str:
    m = max(b, a, 1)
    return (f"<div><span class='muted' style='display:inline-block;width:110px'>{label}</span>"
            f"<span class='bar b0' style='width:{int(260*b/m)}px'></span> {b}{unit} 전<br>"
            f"<span style='display:inline-block;width:110px'></span>"
            f"<span class='bar b1' style='width:{int(260*a/m)}px'></span> {a}{unit} 후</div>")


def _name(t: dict) -> str:
    return t["item"].split(":", 1)[-1]


def _first_sentence(s: str, n: int = 140) -> str:
    s = re.sub(r"\s+", " ", str(s)).strip()
    m = re.match(r"(.+?[.다요])(\s|$)", s)
    s = m.group(1) if m and len(m.group(1)) <= n else s
    return s if len(s) <= n else s[:n - 1] + "…"


def summary_table(trials: list[dict]) -> str:
    rows = ""
    for i, t in enumerate(trials):
        cls, text = verdict(t)
        p = t["checklist_passed"]
        score = f"{p['before']} → {p['after']} / {p['of']}" if cls != "fail" else "-"
        rows += (f"<tr><td><a href='#t{i}'>{html.escape(_name(t))}</a></td><td><span class='verdict {cls}'>{text.split(' (')[0]}</span></td>"
                 f"<td>{score}</td><td>{html.escape(_first_sentence(t.get('difference', '')))}</td></tr>")
    return f"<table><tr><th>항목</th><th>판정</th><th>체크 통과 전 → 후</th><th>무엇이 달라졌나</th></tr>{rows}</table>"


def trial_html(t: dict, i: int) -> str:
    cls, text = verdict(t)
    rows = "".join(
        f"<tr><td>{html.escape(str(it.get('check','')))}</td>"
        f"<td class='{'ok' if it.get('X') else 'no'}'>{'통과' if it.get('X') else '실패'}</td>"
        f"<td class='{'ok' if it.get('Y') else 'no'}'>{'통과' if it.get('Y') else '실패'}</td>"
        f"<td class='muted'>{html.escape(str(it.get('evidence',''))[:200])}</td></tr>" for it in t.get("items", []))
    p, tok = t["checklist_passed"], t["output_tokens"]
    return f"""<div class='trial' id='t{i}'>
<b>{html.escape(_name(t))}</b> <span class='muted'>{html.escape(t['skill'])}</span>
<span class='verdict {cls}'>{text}</span>
<details><summary>과제 보기</summary><div class='task'>{html.escape(t['task'])}</div></details>
<p><b>무엇이 달라졌나</b> {html.escape(str(t.get('difference','')))}</p>
<table><tr><th>체크 항목</th><th>스킬 없이</th><th>스킬 적용</th><th>근거</th></tr>{rows}</table>
{bar('체크 통과', p['before'], p['after'], '개')}{bar('출력 토큰', tok['before'], tok['after'], '')}
<div class='cols'><div class='col'><h4>스킬 없이</h4>{md_html(t.get('before_full', t.get('before_excerpt','')))}</div>
<div class='col'><h4>스킬 적용</h4>{md_html(t.get('after_full', t.get('after_excerpt','')))}</div></div></div>"""


def _e(v) -> str:
    return html.escape(str(v or ""))


def card_html(c: dict, trials: list[dict]) -> str:
    """사람이 맨 먼저 보는 화면: 이번 주 제안 1개(또는 보류 한 줄) + 지난주 후속 + 다른 후보 짧게."""
    parts = []
    for lw in c.get("last_week") or []:
        parts.append(f"<div class='last'><div class='kicker' style='color:#8250df'>지난주 써본 것 · {_e(lw.get('name'))}</div>"
                     f"<div>내가 남긴 말: “{_e(lw.get('said'))}”</div><div><b>이번 주:</b> {_e(lw.get('next'))}</div></div>")
    p = c.get("pick")
    if p:
        steps = "".join(f"<li>{_e(x)}</li>" for x in p.get("steps") or [])
        obs = "".join(f"<li>{_e(x)}</li>" for x in p.get("observe") or [])
        link = next((i for i, t in enumerate(trials) if p.get("name", "~") in t["item"]), None)
        proof = f" <a href='#t{link}'>실험 보기</a>" if link is not None else ""
        parts.insert(0, f"""<div class='card'><div class='kicker'>이번 주 제안 · {_e(p.get('measure'))} · 15분</div>
<h2>{_e(p.get('name'))}</h2><div class='why'>{_e(p.get('why_me'))}</div>
<div class='effect'>{_e(p.get('effect'))}{proof}</div>
<ol class='steps'>{steps}</ol>
<span class='cmd'>{_e(p.get('install'))}</span>
<div class='kv'><b>확인</b><span>{_e(p.get('check'))}</span><b>되돌리기</b><span>{_e(p.get('undo'))}</span><b>주의</b><span>{_e(p.get('caution'))}</span>
<b>근거</b><span><a href='{_e(p.get('source')) if str(p.get('source','')).startswith('http') else '#'}'>{_e(p.get('source'))}</a></span></div>
{f"<div style='margin-top:10px'><b>써보면서 볼 것</b><ul>{obs}</ul></div>" if obs else ""}
</div>""")
    else:
        parts.insert(0, f"<div class='hold'><div class='kicker' style='color:#656d76'>이번 주 제안 없음</div>"
                        f"<div style='font-size:17px;margin-top:6px'>{_e(c.get('hold_reason') or '내 환경에 맞는 새 소식이 없어 이번 주는 쉬어요.')}</div></div>")
    if c.get("feedback_line"):
        parts.append(f"<div class='fb'><b>써본 뒤</b> 아래 한 줄을 <code>state/trials.md</code>에 붙이면 다음 주 판단에 반영돼요."
                     f"<span class='cmd'>{_e(c['feedback_line'])}</span></div>")
    rows = "".join(f"<tr><td>{_e(o.get('name'))}</td><td>{_e(o.get('measure'))}</td><td>{_e(o.get('verdict'))}</td><td>{_e(o.get('why'))}</td></tr>"
                   for o in c.get("others") or [])
    more = f"<div class='muted'>그 밖에 {c['others_more']}개는 설명만 보고 넘겼어요.</div>" if c.get("others_more") else ""
    if rows:
        parts.append(f"<details><summary>이번에 함께 본 후보 {len(c.get('others') or [])}개</summary>"
                     f"<table class='small'><tr><th>이름</th><th>측정 방식</th><th>판정</th><th>이유</th></tr>{rows}</table>{more}</details>")
    return "".join(parts)


def render(date: str) -> pathlib.Path:
    md = ROOT / "reports" / f"{date}.md"
    trials = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "reports" / "trials" / date).glob("*.json"))]
    trials.sort(key=lambda t: ORDER[verdict(t)[0]])  # 좋아짐 → 차이 없음 → 나빠짐 → 채점 실패
    body = md_html(md.read_text(encoding="utf-8")) if md.exists() else "<p>(보고서 없음)</p>"
    title = f"스킬 레이더 {date}"
    out = ROOT / "reports" / f"{date}.html"
    top = summary_table(trials) if trials else "<p class='muted'>이번 주는 실험할 추천이 없습니다.</p>"
    card_p = ROOT / "reports" / f"{date}.card.json"
    card = None
    if card_p.exists():
        try:
            card = json.loads(card_p.read_text(encoding="utf-8"))
        except ValueError:
            card = None
    head = f"<!doctype html><html lang='ko'><meta charset='utf-8'><title>{title}</title><style>{CSS}</style><h1>{title}</h1>"
    trials_html = ''.join(trial_html(t, i) for i, t in enumerate(trials))
    if card is not None:
        page = (head + "<div class='muted'>주 1회, 내 환경에 맞는 것 하나만 골라 15분 해보기로 정리했어요.</div>" + card_html(card, trials)
                + (f"<details><summary>근거: 전·후 실험 {len(trials)}건 (같은 과제·같은 모델, 채점은 어느 쪽이 스킬인지 모르게)</summary>{top}{trials_html}</details>" if trials else "")
                + f"<details><summary>에이전트가 쓴 보고서 원문</summary><div class='md'>{body}</div></details></html>")
    else:
        page = (head + "<div class='muted'>같은 과제를 스킬 없이 / 스킬 지시문을 넣고 같은 모델로 한 번씩 돌린 결과입니다. 채점은 어느 쪽이 스킬인지 모르게 했습니다.</div>"
                + f"<h2>한눈에</h2>{top}<h2>전·후 실험 {len(trials)}건</h2>{trials_html}<h2>보고서 본문</h2><div class='md'>{body}</div></html>")
    out.write_text(page, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(render(sys.argv[1]).relative_to(ROOT))
