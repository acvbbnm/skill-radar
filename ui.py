"""주간 화면: 이번 주 Top 10 목록 → 항목을 누르면 상세(설명 / 적용 플레이북 / 실행 후 보고서).

에이전트가 쓴 reports/<날짜>.radar.json 과 실험 결과 reports/trials/<날짜>/*.json 으로
reports/<날짜>.html 한 파일을 만든다. 외부 CDN·스크립트 없이 CSS(:target, 라디오 탭)만 쓴다.
"""
from __future__ import annotations

import html
import json
import os
import pathlib
import re
import urllib.parse

import requests

import apply as applier
from render import md_html  # 모델 출력은 실행 요소를 지운 뒤 보여 준다

ROOT = pathlib.Path(__file__).resolve().parent

CSS = """
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css');
:root{--bg:#F7F6F2;--card:#FFFFFF;--ink:#1C1C1A;--sub:#5F5E57;--mute:#6E6C65;--line:#E5E3DC;--soft:#EFEDE7;
--acc:#1F6B5A;--acc-soft:#E3EFEB;--warn:#A1452E;--warn-soft:#F6E6E1}
*{box-sizing:border-box}
body{font:15px/1.65 Pretendard,'Pretendard Variable',-apple-system,'Segoe UI','Malgun Gothic',sans-serif;margin:0;color:var(--ink);background:var(--bg);word-break:keep-all;-webkit-font-smoothing:antialiased}
a{color:var(--acc)} code{font:12.5px Consolas,monospace;background:var(--soft);padding:1px 5px;border-radius:4px}
.wrap{max-width:1040px;margin:0 auto;padding:40px 24px 72px}
.eyebrow{font-size:12.5px;letter-spacing:.04em;color:var(--mute);font-weight:600}
h1{font-size:26px;line-height:1.3;margin:0;letter-spacing:-.02em;font-weight:700}
.hd{display:flex;align-items:baseline;gap:14px;padding-bottom:18px;border-bottom:1px solid var(--line);margin-bottom:8px}
.period{font-size:15px;color:var(--mute);font-variant-numeric:tabular-nums}
.sub{color:var(--sub);font-size:15px;max-width:720px;margin:0 0 20px}
.strip{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 28px}
.chip{display:inline-flex;gap:8px;align-items:baseline;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px;font-size:13.5px;color:var(--sub);max-width:100%}
.chip b{color:var(--ink);font-weight:600;white-space:nowrap}
.sec{display:flex;align-items:baseline;justify-content:space-between;margin:28px 0 12px}
.sec h2{font-size:17px;margin:0;font-weight:700;letter-spacing:-.01em} .sec span{font-size:13px;color:var(--mute)}
.last{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--acc);border-radius:10px;padding:12px 16px;margin:0 0 10px;font-size:14px}
.last b{color:var(--ink)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.v-rec{--tone:#FFFFFF;--tone-soft:#1E7A4F}.v-hold{--tone:#7A5A00;--tone-soft:#FBE7A6}.v-pass{--tone:#9B3B2E;--tone-soft:#F6DEDA}
.item{display:flex;gap:14px;align-items:flex-start;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;color:inherit;text-decoration:none}
.item{transition:transform .25s cubic-bezier(.16,1,.3,1),border-color .25s cubic-bezier(.16,1,.3,1)}
.item:hover{border-color:#C9C6BD;transform:translateY(-2px)}
.item:active{transform:translateY(0)}
.item:focus-visible,.acts button:focus-visible,.back:focus-visible,.tabs input:focus-visible+label,a:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.acts button:active{transform:scale(.98)} .acts button:disabled{opacity:.45;cursor:not-allowed}
.acts button[aria-busy='true']{opacity:.7;cursor:progress}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1D1D1B;--ink:#ECEBE6;--sub:#B9B7AF;--mute:#9A988F;--line:#2E2D2A;--soft:#262623;--acc:#5FB592;--acc-soft:#1F3A30;--warn:#E08B78;--warn-soft:#3A2420}.v-rec{--tone:#0F2A1D;--tone-soft:#6CC49B}.v-hold{--tone:#F3D27A;--tone-soft:#3B3118}.v-pass{--tone:#EBA597;--tone-soft:#3A2420}.detail:target{background:rgba(0,0,0,.55)}}
.thumb{flex:0 0 44px;height:44px;border-radius:9px;background:var(--tone-soft);color:var(--tone);display:flex;align-items:center;justify-content:center;position:relative}
.thumb svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.thumb .no{position:absolute;left:-6px;top:-6px;min-width:18px;height:18px;border-radius:9px;background:var(--card);border:1px solid var(--line);font-size:11px;font-weight:700;color:var(--sub);display:flex;align-items:center;justify-content:center;padding:0 4px}
.body{min-width:0;flex:1}
.top{display:flex;justify-content:space-between;gap:10px;align-items:baseline}
.name{font-weight:700;font-size:15.5px;letter-spacing:-.01em;overflow-wrap:anywhere}
.vd{font-size:12.5px;font-weight:700;color:var(--tone);background:var(--tone-soft);border-radius:6px;padding:3px 11px;white-space:nowrap}
.rk{color:var(--mute);font-weight:600;margin-right:8px;font-variant-numeric:tabular-nums}
.one{font-size:13.5px;color:var(--sub);margin:3px 0 8px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.met{display:flex;gap:14px;font-size:13px;color:var(--sub);margin:0 0 8px;align-items:center}
.met span{display:inline-flex;align-items:center;gap:4px} .met b{color:var(--ink);font-weight:700;font-variant-numeric:tabular-nums}
.met svg{width:14px;height:14px;fill:none;stroke:var(--mute);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.badges{display:flex;flex-wrap:wrap;gap:6px}
.badges span{display:inline-block;font-size:12px;border-radius:6px;padding:1px 8px;white-space:nowrap;border:1px solid var(--line);color:var(--sub);background:var(--card)}
.badges .b-rec{background:#1F6B5A;border-color:#1F6B5A;color:#fff;font-weight:600}
.badges .b-good{background:#E2EEEA;border-color:transparent;color:#1F6B5A;font-weight:600}
.badges .b-bad{background:var(--warn-soft);border-color:transparent;color:var(--warn);font-weight:600}
.badges .b-pin{background:var(--ink);border-color:var(--ink);color:#fff;font-weight:600}
.badges .vd{background:var(--tone-soft);border-color:transparent;color:var(--tone)}
.legend{display:inline-flex;gap:6px;align-items:center} .legend i{display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--tone);margin-left:6px}
h1 .date{font-weight:500;color:var(--mute);font-size:20px;margin-left:6px}
.kind{font-size:12px;color:var(--mute);font-weight:600}
.intr{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:0 0 12px}
.intr h3{margin:0 0 2px;font-size:15.5px;display:flex;gap:8px;align-items:center}
.intr .muted{margin-bottom:10px}
.rel{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.rel div{background:var(--bg);border-radius:10px;padding:10px 12px;font-size:13.5px;color:var(--sub)} .rel b{color:var(--ink)}
.detail{display:none}
.detail:target{display:block;position:fixed;inset:0;z-index:10;overflow:auto;background:rgba(28,28,26,.42);padding:40px 16px}
.sheet{max-width:880px;margin:0 auto;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:26px 28px 30px}
.back{font-size:13px;color:var(--sub);text-decoration:none} .back:hover{color:var(--acc)}
.dh{display:flex;gap:18px;align-items:center;margin:14px 0 6px} .dh h2{margin:0 0 4px;font-size:23px;letter-spacing:-.02em;overflow-wrap:anywhere}
.dh .thumb{flex-basis:64px;height:64px} .dh .thumb svg{width:30px;height:30px} .dh .met{margin:8px 0 0}
.lead{font-size:15.5px;color:var(--sub);margin:8px 0 14px}
.glance{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:0 0 16px}
.glance div{background:var(--bg);border-radius:10px;padding:10px 12px;font-size:13.5px} .glance b{display:block;font-size:12px;color:var(--mute);font-weight:600}
.tabs{margin-top:8px} .tabs input{display:none}
.tabs label{display:inline-block;padding:9px 14px;border-bottom:2px solid transparent;cursor:pointer;color:var(--mute);font-weight:600;font-size:14px}
.tabs .panel{display:none;border-top:1px solid var(--line);padding-top:16px}
.tabs input:nth-of-type(1):checked~.p1,.tabs input:nth-of-type(2):checked~.p2,.tabs input:nth-of-type(3):checked~.p3,.tabs input:nth-of-type(4):checked~.p4{display:block}
.tabs input:nth-of-type(1):checked~label[for$='-1'],.tabs input:nth-of-type(2):checked~label[for$='-2'],.tabs input:nth-of-type(3):checked~label[for$='-3'],.tabs input:nth-of-type(4):checked~label[for$='-4']{color:var(--ink);border-color:var(--acc)}
.kv{display:grid;grid-template-columns:112px 1fr;gap:8px 14px;font-size:14px;margin:0 0 14px} .kv b{color:var(--mute);font-weight:500}
ol.steps{padding-left:20px} ol.steps li{margin:6px 0}
.cmd{font:13px Consolas,monospace;background:var(--soft);border-radius:8px;padding:8px 12px;display:block;margin:6px 0 12px;white-space:pre-wrap;word-break:break-all}
table{border-collapse:collapse;width:100%;font-size:13.5px;margin:10px 0} td,th{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top} th{color:var(--mute);font-weight:600;white-space:nowrap} td.ok,td.no{white-space:nowrap}
.ok{color:var(--acc);font-weight:600}.no{color:var(--warn);font-weight:600}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:10px}
.col{background:var(--bg);border-radius:10px;padding:10px 12px;font-size:12.5px;max-height:420px;overflow:auto} .col pre{white-space:pre-wrap;background:var(--soft);padding:8px;border-radius:6px} .col h2,.col h3{font-size:14px;margin:8px 0 4px}
.col h4{margin:0 0 6px;font-size:13px}
.big{font-size:17px;font-weight:600;margin:6px 0 12px;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.fb{border:1px dashed var(--mute);border-radius:12px;padding:12px 16px;margin:28px 0 0;font-size:14px;background:var(--card)}
.muted{color:var(--mute);font-size:13px}
.acts{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:4px 0 4px}
.acts button{font:600 13px Pretendard,'Malgun Gothic',sans-serif;border:1px solid var(--line);background:var(--card);color:var(--sub);border-radius:999px;padding:6px 14px;cursor:pointer}
.acts button:hover{border-color:var(--acc);color:var(--acc)}
.acts .msg{font-size:12.5px;color:var(--acc)}
.apply{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center;margin:20px 0 6px}
.apply button{font:700 14.5px Pretendard,'Malgun Gothic',sans-serif;border:0;background:var(--acc);color:#fff;border-radius:10px;padding:10px 22px;cursor:pointer;transition:transform .2s cubic-bezier(.16,1,.3,1)}
.apply button:hover{filter:brightness(1.08)} .apply button:active{transform:scale(.98)} .apply button:disabled{opacity:.6;cursor:progress}
.apply button.done,.apply button.done:disabled{background:var(--card);color:var(--acc);border:1px solid var(--acc);opacity:1;cursor:default}
.apply button.undo{background:transparent;color:var(--sub);border:1px solid var(--line);font-weight:600;font-size:13px;padding:8px 14px}
.apply .how{font-size:13px;color:var(--sub);flex:1;min-width:200px} .apply .how.ok{color:var(--acc)} .apply .how.err{color:var(--warn)}
.ask{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:18px 0 0}
.ask b{font-size:15px} .ask details{flex-basis:100%;font-size:13.5px;color:var(--sub);white-space:pre-wrap}
.ask button{font:700 14px Pretendard,'Malgun Gothic',sans-serif;border:0;border-radius:10px;padding:8px 18px;cursor:pointer;background:var(--acc);color:#fff}
.ask button.no{background:transparent;color:var(--sub);border:1px solid var(--line);font-weight:600}
.ask .r{font-size:13px;color:var(--sub)}
.item{position:relative;display:block;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;transition:border-color .25s cubic-bezier(.16,1,.3,1),transform .25s cubic-bezier(.16,1,.3,1)}
.item:hover{border-color:#C9C6BD;transform:translateY(-2px)}
.item .cover{position:absolute;inset:0;border-radius:12px;z-index:1}
.item .pin{position:relative;z-index:2}
.own{font-weight:500;color:var(--mute);font-size:12.5px;margin-left:8px}
.met .wk{color:var(--acc);font-weight:600}
.pin{flex:0 0 auto;width:34px;height:34px;border-radius:9px;border:1px solid var(--line);background:var(--card);color:var(--mute);display:inline-flex;align-items:center;justify-content:center;cursor:pointer;transition:all .2s cubic-bezier(.16,1,.3,1)}
.pin svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.pin:hover{border-color:var(--acc);color:var(--acc)} .pin.on{background:var(--acc);border-color:var(--acc);color:#fff} .pin.on svg{fill:currentColor}
.dh{justify-content:space-between;align-items:flex-start}
.item .top{align-items:center}
.sh{font-size:15px;margin:22px 0 8px;font-weight:700}
.src{font-size:12.5px;color:var(--mute);margin-top:18px;overflow-wrap:anywhere}
.plan{background:var(--bg);border-radius:12px;padding:12px 16px;margin-bottom:16px} .plan>b{font-size:14px}
ul.feat{margin:4px 0 16px;padding-left:20px} ul.feat li{margin:4px 0}
details summary{cursor:pointer;color:var(--sub);font-size:13.5px}
.rh{display:grid;grid-template-columns:auto 1fr;gap:6px 18px;align-items:center;background:var(--bg);border-radius:12px;padding:18px 20px;margin:0 0 14px}
.rh .vbig{grid-row:span 2;display:flex;flex-direction:column;align-items:center;justify-content:center;min-width:112px;padding:10px 14px;border-radius:10px;background:var(--card);border:1px solid var(--line)}
.rh .vbig b{font-size:30px;line-height:1.1;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.rh .vbig span{font-size:12.5px;font-weight:700;margin-top:4px}
.rh .vbig.up b,.rh .vbig.up span{color:var(--acc)} .rh .vbig.down b,.rh .vbig.down span{color:var(--warn)} .rh .vbig.same b,.rh .vbig.same span{color:var(--sub)}
.rh .hl{font-size:15.5px;font-weight:600;line-height:1.5}
.bars{display:grid;grid-template-columns:72px 1fr 48px;gap:6px 10px;align-items:center;font-size:13px;color:var(--sub)}
.bars .tr{height:10px;border-radius:5px;background:var(--line);overflow:hidden} .bars .tr i{display:block;height:100%;border-radius:5px;background:#A9A69C}
.bars .tr i.af{background:var(--acc)} .bars b{color:var(--ink);font-variant-numeric:tabular-nums;text-align:right}
.ck{list-style:none;margin:0 0 14px;padding:0;border-top:1px solid var(--line)}
.ck li{display:grid;grid-template-columns:1fr 40px 40px 92px;gap:10px;align-items:center;padding:10px 2px;border-bottom:1px solid var(--line);font-size:14px}
.ck .ckh{font-size:12px;color:var(--mute);font-weight:600;padding:6px 2px}
.ck .ckh span+span{text-align:center}
.dot{justify-self:center;width:20px;height:20px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700}
.dot.y{background:var(--acc);color:#fff} .dot.n{border:1.5px solid #C9C6BD;color:#B4B1A8}
.chg{font-size:12px;font-weight:700;text-align:center;border-radius:6px;padding:2px 6px}
.chg.up{background:var(--acc-soft);color:var(--acc)} .chg.down{background:var(--warn-soft);color:var(--warn)} .chg.eq{color:var(--mute);font-weight:500}
.ck details{grid-column:1/-1;margin-top:-2px} .ck details p{margin:6px 0 0;font-size:12.5px;color:var(--sub)}
.cost{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:0 0 14px}
.cost div{background:var(--bg);border-radius:10px;padding:10px 12px;font-size:13.5px} .cost b{display:block;font-size:12px;color:var(--mute);font-weight:600;margin-bottom:2px}
@media (max-width:720px){.grid,.rel,.glance,.cols{grid-template-columns:1fr}}
"""


JS = """<script>
document.querySelectorAll('.ask button').forEach(b => b.addEventListener('click', async () => {
  const box = b.closest('.ask'), r = box.querySelector('.r');
  if (!location.protocol.startsWith('http')) { r.textContent = 'python prefs.py serve 로 열어야 보낼 수 있어요'; return; }
  box.querySelectorAll('button').forEach(x => x.disabled = true); r.textContent = '처리 중…';
  const res = await (await fetch('/api/digest', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({date: document.body.dataset.date, send: b.dataset.send === '1'})})).json();
  box.innerHTML = '<span class="r">' + res.msg + '</span>';
}));
const DATE = document.body.dataset.date, served = location.protocol.startsWith('http');
function setApplied(box, on, msg) {
  const go = box.querySelector('.go'), un = box.querySelector('.undo'), how = box.querySelector('.how');
  go.textContent = on ? '적용됨' : '적용'; go.classList.toggle('done', on); go.disabled = on; un.hidden = !on;
  if (msg !== undefined) how.textContent = msg;
}
if (served) fetch('/api/applied').then(r => r.json()).then(m => document.querySelectorAll('.apply').forEach(b => {
  if (m[b.dataset.name] !== undefined) setApplied(b, true, m[b.dataset.name]);
}));
document.querySelectorAll('.apply button').forEach(b => b.addEventListener('click', async () => {
  const box = b.parentElement, how = box.querySelector('.how'), name = box.dataset.name, undo = b.classList.contains('undo');
  if (!served) { how.textContent = '터미널에서: python apply.py ' + DATE + ' "' + name + '"' + (undo ? ' --undo' : '') + '  (python prefs.py serve 로 열면 버튼으로 돼요)'; return; }
  box.querySelectorAll('button').forEach(x => x.disabled = true); how.className = 'how'; how.textContent = undo ? '되돌리는 중…' : '설치하는 중…';
  let res;
  try { res = await (await fetch(undo ? '/api/undo' : '/api/apply', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({date: DATE, name})})).json(); }
  catch (_) { res = {ok: false, msg: '서버에 닿지 못했어요. python prefs.py serve 가 켜져 있는지 봐 주세요'}; }
  box.querySelectorAll('button').forEach(x => x.disabled = false);
  how.className = 'how ' + (res.ok ? 'ok' : 'err');
  if (res.ok) setApplied(box, !!res.applied, res.msg); else { how.textContent = res.msg; setApplied(box, box.querySelector('.go').classList.contains('done')); how.textContent = res.msg; }
}));
document.querySelectorAll('.pin').forEach(b => b.addEventListener('click', async ev => {
  ev.preventDefault(); ev.stopPropagation();
  const name = b.dataset.name, on = !b.classList.contains('on');
  const all = document.querySelectorAll('.pin[data-name="' + CSS.escape(name) + '"]');
  all.forEach(x => { x.classList.toggle('on', on); x.setAttribute('aria-pressed', on); });
  if (!served) return;
  const r = await fetch('/api/pref', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({cmd: on ? 'pin' : 'unpin', name, keywords: JSON.parse(b.dataset.kw || '[]')})});
  if (!r.ok) all.forEach(x => { x.classList.toggle('on', !on); x.setAttribute('aria-pressed', !on); });
}));
if (served) fetch('/api/pinned').then(r => r.json()).then(list => document.querySelectorAll('.pin').forEach(x => {
  const on = list.includes(x.dataset.name); x.classList.toggle('on', on); x.setAttribute('aria-pressed', on);
}));
</script>"""

def e(v) -> str:
    return html.escape(str(v if v is not None else ""))


def _cls(map_, v, default):
    return map_.get(v, default)


V_CLS = {"추천": "b-rec", "보류": "b-hold", "패스": "b-pass"}
M_CLS = {"실험": "b-exp", "정적 점검": "b-static", "설명만 확인": "b-desc"}


ICON = {
    "스킬": "<path d='M7 3h7l4 4v14H7z'/><path d='M14 3v4h4'/><path d='M9.5 12h6M9.5 15.5h6'/>",
    "스킬 묶음": "<path d='M8 7h11v14H8z'/><path d='M5 4h11v3'/><path d='M5 4v14h3'/><path d='M10.5 12h6M10.5 15.5h4'/>",
    "플러그인": "<path d='M9 3v3M15 3v3'/><path d='M6 6h12v5a6 6 0 0 1-12 0z'/><path d='M12 17v4'/>",
    "훅": "<path d='M14 3v10a4.5 4.5 0 1 1-9 0v-1'/><path d='M3 14l2-2 2 2'/><circle cx='14' cy='3.5' r='.5'/>",
    "MCP": "<circle cx='5' cy='12' r='2'/><circle cx='19' cy='6' r='2'/><circle cx='19' cy='18' r='2'/><path d='M7 12h5M12 12l5-5M12 12l5 5'/>",
    "하네스": "<rect x='3.5' y='4' width='17' height='16' rx='3'/><path d='M3.5 9h17'/><path d='M8 13h8M8 16h5'/>",
    "CLI": "<rect x='3.5' y='5' width='17' height='14' rx='2.5'/><path d='M7.5 10l3 2.5-3 2.5'/><path d='M13 15.5h4'/>",
}


def thumb(i, kind) -> str:
    k = kind if kind in ICON else "스킬"
    return (f"<div class='thumb k-{e(k).replace(' ', '')}' aria-hidden='true'><span class='no'>{i}</span>"
            f"<svg viewBox='0 0 24 24'>{ICON[k]}</svg></div>")



# ---------------------------------------------------------------- 인기 지표(화면용, LLM 안 씀)
def _repo_of(name: str) -> str | None:
    """npm 패키지의 저장소(owner/repo)를 npm 레지스트리에서 찾는다."""
    r = requests.get(f"https://registry.npmjs.org/{urllib.parse.quote(name, safe='@')}/latest", timeout=8)
    if not r.ok:
        return None
    repo = r.json().get("repository") or {}
    url = repo.get("url", "") if isinstance(repo, dict) else str(repo)
    m = re.search(r"github\.com[/:]([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#].*)?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def fetch_stats(date: str, names: list[str]) -> dict:
    """GitHub 스타·최근 커밋, npm 주간 다운로드. reports/<날짜>.stats.json 에 캐시. 네트워크가 없으면 빈 값."""
    cache = ROOT / "reports" / f"{date}.stats.json"
    out = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    hdr = {"Accept": "application/vnd.github+json", "User-Agent": "skill-radar"}
    if os.getenv("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"
    changed = False
    for n in names:
        if not n or (n in out and (out[n].get("stars") is not None or not out[n].get("repo"))):
            continue  # 스타를 못 받은 항목(API 한도 등)은 다음 렌더에서 다시 시도
        st = {}
        try:
            d = requests.get(f"https://api.npmjs.org/downloads/point/last-week/{n}", timeout=8)
            if d.ok:
                st["downloads"] = d.json().get("downloads")
            repo = _repo_of(n)
            if repo:
                st["repo"] = repo
                g = requests.get(f"https://api.github.com/repos/{repo}", headers=hdr, timeout=8)
                if g.ok:
                    j = g.json()
                    st.update(stars=j.get("stargazers_count"), pushed=(j.get("pushed_at") or "")[:10])
                elif n in out:
                    st = {**out[n], **st}
        except requests.RequestException:
            continue  # 오프라인이면 지표 없이 그린다
        out[n] = st
        changed = True
    if changed:
        cache.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _num(v) -> str:
    if not isinstance(v, (int, float)):
        return "–"
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}M".replace(".0M", "M")
    return f"{v / 1000:.1f}k".replace(".0k", "k") if v >= 1000 else str(v)


def metrics(st: dict | None) -> str:
    if not st:
        return ""
    parts = [f"<span title='GitHub 스타'><svg viewBox='0 0 24 24'><path d='M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z'/></svg><b>{_num(st.get('stars'))}</b></span>",
             f"<span title='npm 주간 다운로드'><svg viewBox='0 0 24 24'><path d='M12 4v11M7 10.5l5 5 5-5M5 20h14'/></svg><b>{_num(st.get('downloads'))}</b>/주</span>"]
    if st.get("pushed"):
        parts.append(f"<span title='GitHub 마지막 커밋'>커밋 {e(st['pushed'][5:].replace('-', '.'))}</span>")
    return "<div class='met'>" + "".join(parts) + "</div>"


def _trial_for(name: str, trials: list[dict]):
    return next((t for t in trials if name and (t["item"].split(":", 1)[-1] == name or name in t["item"])), None)


def _trial_verdict(t):
    p = t["checklist_passed"]
    if not t.get("items"):
        return "b-bad", "채점 실패"
    if p["after"] > p["before"]:
        return "b-good", f"좋아짐 {p['before']}→{p['after']}/{p['of']}"
    if p["after"] < p["before"]:
        return "b-bad", f"나빠짐 {p['before']}→{p['after']}/{p['of']}"
    return "b-same", f"차이 없음 {p['after']}/{p['of']}"


V_TONE = {"추천": "v-rec", "보류": "v-hold", "패스": "v-pass"}


def _stars(it: dict, st: dict | None) -> str:
    total = it.get("stars") if it.get("stars") is not None else (st or {}).get("stars")
    wk = it.get("stars_week")
    star = "<svg viewBox='0 0 24 24'><path d='M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z'/></svg>"
    return (f"<div class='met'><span title='GitHub 스타'>{star}<b>{_num(total)}</b></span>"
            + (f"<span class='wk' title='이번 주 늘어난 스타'>+{_num(wk)} 이번 주</span>" if wk else "") + "</div>")


def pin_btn(it: dict, on: bool) -> str:
    kw = e(json.dumps(it.get("keywords") or [], ensure_ascii=False))
    return (f"<button class='pin{' on' if on else ''}' data-name='{e(it.get('name'))}' data-kw='{kw}' aria-pressed='{str(on).lower()}' "
            f"title='핀: 이 주제를 더 보기'><svg viewBox='0 0 24 24'><path d='M9 3h6l-1 6 3 3v2H7v-2l3-3z'/><path d='M12 14v7'/></svg></button>")


def _title(name: str) -> str:
    owner, _, repo = str(name or "").rpartition("/")
    return f"{e(repo)}" + (f"<span class='own'>{e(owner)}</span>" if owner else "")


def item_card(i: int, it: dict, trials, pinned=(), stats=None) -> str:
    return (f"<div class='item'><a class='cover' href='#d{i}' aria-label='{e(it.get('name'))} 자세히'></a>"
            f"<div class='top'><span class='name'><span class='rk'>{i}</span>{_title(it.get('name'))}</span>{pin_btn(it, it.get('name') in pinned)}</div>"
            f"<div class='one'>{e(it.get('one_line'))}</div>{_stars(it, (stats or {}).get(it.get('name')))}</div>")


_XY = {"X": "스킬 없는 답", "Y": "스킬 적용 답"}
_PART = {"는": "은", "가": "이"}


def _xy(text: str) -> str:
    """채점기는 블라인드로 X(스킬 없이)·Y(스킬 적용)라고 쓴다. 사람이 읽을 땐 이름을 풀어 준다."""
    def sub(m):
        word, part = _XY[m.group(1)], m.group(2) or ""
        if part == ":":
            return ("스킬 없이" if m.group(1) == "X" else "스킬 적용") + ":"
        return word + _PART.get(part, part)
    return re.sub(r"(?<![A-Za-z0-9_`'])([XY])(는|가|의|도|와|를|보다|에|:)?(?![A-Za-z0-9_`'-])", sub, text or "")


def _report_tab(it: dict, t, plan="") -> str:
    rep = it.get("result") or {}
    if t:
        p = t["checklist_passed"]; b, a, n = p["before"], p["after"], max(p["of"], 1)
        tone, word = ("up", "좋아짐") if a > b else ("down", "나빠짐") if a < b else ("same", "차이 없음")
        delta = f"{a - b:+d}" if a != b else "±0"
        hero = (f"<div class='rh'><div class='vbig {tone}'><b>{delta}</b><span>{word}</span></div>"
                f"<div class='hl'>{e(rep.get('headline') or _xy(t.get('difference')))}</div>"
                f"<div class='bars'><span>스킬 없이</span><span class='tr'><i style='width:{b / n * 100:.0f}%'></i></span><b>{b}/{n}</b>"
                f"<span>스킬 적용</span><span class='tr'><i class='af' style='width:{a / n * 100:.0f}%'></i></span><b>{a}/{n}</b></div></div>")
        rows = ""
        for c in t.get("items", []):
            x, y = bool(c.get("X")), bool(c.get("Y"))
            chg = "<span class='chg up'>새로 통과</span>" if y and not x else "<span class='chg down'>놓침</span>" if x and not y else "<span class='chg eq'>같음</span>"
            dot = lambda v: f"<span class='dot {'y' if v else 'n'}'>{'✓' if v else '✕'}</span>"
            ev = _xy(str(c.get("evidence", "")))
            rows += (f"<li><span>{e(c.get('check'))}</span>{dot(x)}{dot(y)}{chg}"
                     + (f"<details><summary>근거</summary><p>{e(ev)}</p></details>" if ev else "") + "</li>")
        ck = f"<ul class='ck'><li class='ckh'><span>체크 항목</span><span>전</span><span>후</span><span>변화</span></li>{rows}</ul>"
        tk = t.get("output_tokens") or {}
        tb, ta = tk.get("before") or 0, tk.get("after") or 0
        cost_txt = f"{tb:,} → {ta:,} 토큰 ({(ta - tb) / tb * 100:+.0f}%)" if tb else "기록 없음"
        cost = (f"<div class='cost'><div><b>계속 쓸까</b>{e(rep.get('keep'))}</div><div><b>출력 길이 (비용 참고)</b>{cost_txt}</div>"
                f"<div><b>한계</b>{e(rep.get('limits'))}</div><div><b>방법</b>같은 모델·같은 과제로 스킬 없이 한 번, 넣고 한 번. 채점기는 어느 쪽이 스킬인지 모름</div></div>")
        return (hero + ck + cost + plan
                + f"<details><summary>실험 과제 원문</summary><p class='muted'>{e(t.get('task'))}</p></details>"
                + f"<details><summary>전·후 답 원문 나란히 보기</summary><div class='cols'><div class='col'><h4>스킬 없이</h4>{md_html(t.get('before_full', t.get('before_excerpt','')))}</div>"
                f"<div class='col'><h4>스킬 적용</h4>{md_html(t.get('after_full', t.get('after_excerpt','')))}</div></div></details>")
    finds = "".join(f"<li>{e(x)}</li>" for x in rep.get("findings") or [])
    return (f"<div class='rh'><div class='vbig same'><b>–</b><span>실측 불가</span></div><div class='hl'>{e(rep.get('headline') or '아직 실행하지 않았어요')}</div>"
            f"<div class='muted'>{e(rep.get('why_not_run') or '이 항목은 지시문만으로 재현이 안 되거나 상위 후보가 아니라 실험하지 않았어요.')}</div></div>"
            + (f"<b>정적 점검 결과</b><ul>{finds}</ul>" if finds else "") + plan)


def plan_box(it: dict, t) -> str:
    pl = dict((t or {}).get("plan") or {}, **{k: v for k, v in (it.get("plan") or {}).items() if _real(v)})
    mets = [m for m in pl.get("metrics") or [] if _real(m)]
    rows = "".join(f"<b>{k}</b><span>{e(_real(pl.get(f)))}</span>" for k, f in (("가설", "hypothesis"), ("과제", "task")) if _real(pl.get(f)))
    if mets:
        rows += "<b>지표</b><span><ul style='margin:0;padding-left:18px'>" + "".join(f"<li>{e(m)}</li>" for m in mets) + "</ul></span>"
    rows += "".join(f"<b>{k}</b><span>{e(_real(pl.get(f)))}</span>" for k, f in (("통과 기준", "pass_rule"), ("측정 안 될 때", "fallback")) if _real(pl.get(f)))
    if not rows:
        return ""
    return (f"<details class='plan'><summary><b>측정 플랜</b></summary><div class='kv' style='margin-top:10px'>{rows}</div></details>")


_EMPTY = ("해당 없음", "추천 아님", "단계를 두지", "README 에 설치 명령 없음")


def _real(v) -> str:
    v = str(v or "").strip()
    return "" if (not v or v in "-–" or any(x in v for x in _EMPTY)) else v


def _playbook_tab(it: dict) -> str:
    pb, d = it.get("playbook") or {}, it.get("detail") or {}
    steps = [x for x in (pb.get("steps") or []) if _real(x)]
    obs = [x for x in (pb.get("observe") or []) if _real(x)]
    rows = "".join(f"<b>{k}</b><span>{e(_real(pb.get(f)))}</span>" for k, f in (("환경", "env"), ("사전 확인", "prereq")) if _real(pb.get(f)))
    tail = "".join(f"<b>{k}</b><span>{e(_real(pb.get(f)))}</span>" for k, f in (("설치 확인", "check"), ("되돌리기", "undo")) if _real(pb.get(f)))
    inst = _real(pb.get("install"))
    return ("<div class='panel p3'>" + (f"<div class='kv'>{rows}</div>" if rows else "")
            + f"<b>설치</b><span class='cmd'>{e(inst or applier.describe(it))}</span>"
            + ("<b>직접 써보는 순서 (15분 안에)</b><ol class='steps'>" + "".join(f"<li>{e(x)}</li>" for x in steps) + "</ol>" if steps else "")
            + (f"<b>써보면서 볼 것</b><ul>{''.join(f'<li>{e(x)}</li>' for x in obs)}</ul>" if obs else "")
            + (f"<div class='kv'>{tail}</div>" if tail else "") + "</div>")


def detail(i: int, it: dict, trials, stats=None, pinned=()) -> str:
    d = it.get("detail") or {}
    t = _trial_for(it.get("name"), trials)
    feats = "".join(f"<li>{e(x)}</li>" for x in d.get("features") or [] if _real(x))
    src = d.get("source") or it.get("url") or ""
    link = f"<a href='{e(src)}'>{e(src)}</a>" if str(src).startswith("http") else ""
    meta = " · ".join(x for x in (e(it.get("kind")), e(it.get("language"))) if x)
    return (f"<section class='detail' id='d{i}' role='dialog' aria-modal='true' aria-labelledby='h{i}'><div class='sheet'><a class='back' href='#top'>← 목록으로</a>"
            f"<div class='dh'><div><div class='kind'>{i}위{(' · ' + meta) if meta else ''}</div>"
            f"<h2 id='h{i}'>{_title(it.get('name'))}</h2>{_stars(it, (stats or {}).get(it.get('name')))}</div>{pin_btn(it, it.get('name') in pinned)}</div>"
            f"<p class='lead'>{e(d.get('what') or it.get('one_line'))}</p>"
            + (f"<h3 class='sh'>상세 기능</h3><ul class='feat'>{feats}</ul>" if feats else "")
            + f"<div class='apply' data-name='{e(it.get('name'))}'><button class='go'>적용</button><button class='undo' hidden>되돌리기</button><span class='how'></span></div>"
            + f"<h3 class='sh'>적용 전·후 비교</h3>{_report_tab(it, t, plan_box(it, t))}"
            + (f"<p class='src'>{link}</p>" if link else "") + "</div></section>")


def _state_for(date: str) -> tuple[set, str]:
    """그 주에 쓰인 목표·핀. 처음 그릴 때(에이전트 실행 직후) reports/<날짜>.state.json 에 고정해
    나중에 다시 그려도 지금 상태가 아니라 그 주 상태로 보이게 한다."""
    snap = ROOT / "reports" / f"{date}.state.json"
    if snap.exists():
        d = json.loads(snap.read_text(encoding="utf-8"))
        return set(d.get("pinned") or []), d.get("goal", "")
    pp = ROOT / "state" / "prefs.json"
    pinned = sorted(json.loads(pp.read_text(encoding="utf-8")).get("pinned", {})) if pp.exists() else []
    gp = ROOT / "state" / "goal.md"
    goal = " ".join(l.strip('- ').strip() for l in gp.read_text(encoding='utf-8').splitlines() if l.strip().startswith('-')) if gp.exists() else ""
    snap.write_text(json.dumps({"pinned": pinned, "goal": goal}, ensure_ascii=False, indent=1), encoding="utf-8")
    return set(pinned), goal


def _period(date: str) -> str:
    import datetime as _dt
    days = 7
    for f in sorted((ROOT / "runs").glob("*.jsonl")):
        try:
            ev = json.loads(f.open(encoding="utf-8").readline())
        except (ValueError, OSError):
            continue
        if ev.get("kind") == "event" and str(ev.get("fired_at", ""))[:10] == date:
            days = int(ev.get("lookback_days") or 7)
    end = _dt.date.fromisoformat(date)
    start = end - _dt.timedelta(days=days)
    fmt = lambda d: f"{d.year}.{d.month:02d}.{d.day:02d}"
    return f"{fmt(start)} – {fmt(end)}"


def render(date: str) -> pathlib.Path | None:
    p = ROOT / "reports" / f"{date}.radar.json"
    if not p.exists():
        return None
    r = json.loads(p.read_text(encoding="utf-8"))
    tdir = ROOT / "reports" / "trials" / date
    trials = [json.loads(x.read_text(encoding="utf-8")) for x in sorted(tdir.glob("*.json"))] if tdir.exists() else []
    top = r.get("top") or []
    pinned, goal = _state_for(date)
    stats = fetch_stats(date, [it.get('name') for it in top if it.get("stars") is None])
    grid = "".join(item_card(i + 1, it, trials, pinned, stats) for i, it in enumerate(top)) or "<p>이번 주는 새로 볼 것이 없어요.</p>"
    details = "".join(detail(i + 1, it, trials, stats, pinned) for i, it in enumerate(top))
    pend = ROOT / "state" / "pending_digest.json"
    ask = ""
    if pend.exists():
        pd = json.loads(pend.read_text(encoding="utf-8"))
        if pd.get("date") == date:
            ask = (f"<div class='ask'><b>이번 주 요약을 보낼까요?</b><button data-send='1'>보내기</button><button class='no' data-send='0'>보내지 않기</button>"
                   f"<span class='r'></span><details><summary>보낼 내용</summary>{e(pd.get('summary'))}</details></div>")
    page = (f"<!doctype html><html lang='ko'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>스킬 레이더 {e(date)}</title><meta name='description' content='이번 주 내 환경에 맞는 AI 스킬·하네스 Top {len(top)}'><style>{CSS}</style><body data-date='{e(date)}'><div class='wrap' id='top'>"
            f"<header class='hd'><h1>스킬 레이더</h1><div class='period'>{_period(date)}</div></header>{ask}"
            f"<div class='sec'><h2>Top {len(top)}</h2></div>"
            f"<div class='grid'>{grid}</div>{details}"
            f"</div>" + JS + "</html>")
    out = ROOT / "reports" / f"{date}.html"
    out.write_text(page, encoding="utf-8")
    return out


if __name__ == "__main__":
    import sys
    print(render(sys.argv[1]))
