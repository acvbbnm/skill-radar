"""설명서·영상용 화면 캡처: python shots.py 2026-12-16 [항목번호 ...]

reports/<날짜>.html 에서 목록 화면과, 지정한 항목의 상세 4칸(기능/프로그램/플레이북/전·후 보고서)을
각각 한 장씩 PNG 로 저장한다 → submission/shots/<날짜>-*.png
Chrome 또는 Edge 의 headless 모드를 쓴다(설치 없음).
"""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "submission" / "shots"
TABS = {1: "기능", 2: "프로그램", 3: "플레이북", 4: "전후보고서"}


def browser() -> str:
    for c in ["chrome", "google-chrome", "msedge",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]:
        p = shutil.which(c) or (c if pathlib.Path(c).exists() else None)
        if p:
            return p
    raise SystemExit("Chrome 이나 Edge 를 찾지 못했습니다.")


def snap(html_path: pathlib.Path, png: pathlib.Path, height: int = 1300):
    subprocess.run([browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=8000", "--blink-settings=preferredColorScheme=1", f"--window-size=1100,{height}",
                    f"--screenshot={png}", html_path.resolve().as_uri()], check=False, capture_output=True, timeout=60)


def variant(src: str, d: int, tab: int) -> str:
    s = src.replace(f"id='t{d}-1' checked", f"id='t{d}-1'").replace(f"id='t{d}-{tab}'>", f"id='t{d}-{tab}' checked>", 1)
    s = s.replace(".detail{display:none", ".detail{display:block").replace("<div class='grid'>", "<div class='grid' style='display:none'>")
    s = s.replace("<details><summary>전·후 답 원문", "<details open><summary>전·후 답 원문")
    s = s.replace("</style>", ".wrap>*:not(.detail){display:none}.wrap{padding-top:24px}</style>", 1)  # 상세 캡처엔 시트만
    return re.sub(r"<section class='detail' id='d(\d+)'[^>]*>.*?</section>", lambda m: m.group(0) if m.group(1) == str(d) else "", s, flags=re.S)


def main(date: str, items: list[int]):
    OUT.mkdir(parents=True, exist_ok=True)
    page = ROOT / "reports" / f"{date}.html"
    src = page.read_text(encoding="utf-8")
    snap(page, OUT / f"{date}-1-목록.png", 1500)
    tmp = ROOT / "reports" / "_shot.html"
    for d in items:
        for tab, name in TABS.items():
            tmp.write_text(variant(src, d, tab), encoding="utf-8")
            snap(tmp, OUT / f"{date}-2-항목{d}-{tab}-{name}.png", 1500 if tab == 4 else 1000)
    tmp.unlink(missing_ok=True)
    print("\n".join(str(p.relative_to(ROOT)) for p in sorted(OUT.glob(f"{date}-*.png"))))


if __name__ == "__main__":
    main(sys.argv[1], [int(x) for x in sys.argv[2:]] or [1])
