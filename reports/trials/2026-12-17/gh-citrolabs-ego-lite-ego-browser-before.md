# 스킬 없이

과제: 매일 아침 로그인이 필요한 사내 보안 포털(https://portal.example.internal/alerts)에서 '신규 경보' 표를 열어 경보 ID·심각도·시각 3개 열을 복사해 alerts_YYYYMMDD.csv 로 저장하는 일을 손으로 하고 있다. 이를 AI 에이전트의 브라우저 자동화로 바꾸려 한다. 실행 절차(명령 또는 단계), 로그인 상태를 어떻게 다루는지, 실패 시 점검할 것을 구체적으로 제시하라.

# 신규 경보 CSV 자동 저장 설계

## 0. 구조 권고
- AI 에이전트는 **최초 1회 셀렉터 탐색과 스크립트 작성**에만 쓰세요.
- 매일 아침 실행은 **고정된 Playwright 스크립트**가 맡게 하세요. 결과가 결정적이고, 비용이 들지 않으며, 경보 데이터가 외부 LLM으로 나가지 않습니다.
- 포털에 CSV 내보내기나 API가 있으면 브라우저 자동화보다 그쪽이 더 안정적입니다. 먼저 확인해 보세요.
- 보안 포털이므로 자동화 허용 여부와 전용 계정(읽기 전용) 발급을 보안팀에 확인하세요.

## 1. 준비 (1회)
```bash
python -m venv /opt/alert-job/venv
/opt/alert-job/venv/bin/pip install playwright
/opt/alert-job/venv/bin/playwright install chromium
mkdir -p /data/alerts && chmod 700 /opt/alert-job
```

## 2. 로그인 상태 처리
비밀번호를 스크립트에 넣지 않고, **로그인된 세션(storageState)을 파일로 저장해 재사용**합니다.

`login_once.py` (사람이 한 번만 실행, SSO/MFA도 직접 통과):
```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(headless=False)
    ctx = b.new_context()
    page = ctx.new_page()
    page.goto("https://portal.example.internal/alerts")
    input("로그인 완료 후 경보 화면이 보이면 Enter: ")
    ctx.storage_state(path="/opt/alert-job/state.json")
    b.close()
```
```bash
chmod 600 /opt/alert-job/state.json   # 세션 = 자격증명이므로 git·공유폴더 금지
```
- 세션이 만료되면 스크립트는 **자동 재로그인을 시도하지 않고 종료 코드 2로 실패하며 알림**을 보냅니다. 그러면 사람이 `login_once.py`를 다시 실행합니다.
- 만료 주기가 짧아 매일 깨진다면, 보안팀과 협의해 서비스 계정(TOTP 또는 인증서 기반)을 쓰는 방식으로 전환하세요.

## 3. 실행 스크립트 `fetch.py`
아래 셀렉터와 열 이름은 가정입니다. 실제 DOM에 맞게 고치세요.
```python
import csv, sys, os, datetime, pathlib
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

URL   = "https://portal.example.internal/alerts"
STATE = "/opt/alert-job/state.json"
OUTDIR = pathlib.Path("/data/alerts")
WANT  = ["경보 ID", "심각도", "시각"]

def main():
    out = OUTDIR / f"alerts_{datetime.date.today():%Y%m%d}.csv"
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context(storage_state=STATE)
        page = ctx.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60000)

        # 세션 만료 감지
        if "login" in page.url.lower() or page.locator("input[type=password]").count():
            print("SESSION_EXPIRED"); sys.exit(2)

        # '신규 경보' 표 찾기 (섹션 제목 기준)
        section = page.locator("section:has(h2:has-text('신규 경보'))")
        try:
            section.locator("table").wait_for(timeout=30000)
        except PWTimeout:
            print("TABLE_NOT_FOUND"); sys.exit(3)

        table = section.locator("table")
        headers = [h.strip() for h in table.locator("thead th").all_inner_texts()]
        try:
            idx = [headers.index(w) for w in WANT]
        except ValueError:
            print(f"HEADER_MISMATCH {headers}"); sys.exit(4)

        rows = []
        while True:
            for tr in table.locator("tbody tr").all():
                cells = [c.strip() for c in tr.locator("td").all_inner_texts()]
                if len(cells) > max(idx):
                    rows.append([cells[i] for i in idx])
            nxt = section.locator("button:has-text('다음'):not([disabled])")  # 페이지네이션
            if nxt.count() == 0: break
            nxt.click(); page.wait_for_load_state("networkidle")

        # 빈 표가 정상인지 확인
        if not rows and section.locator("text=경보가 없습니다").count() == 0:
            print("EMPTY_UNEXPECTED"); sys.exit(5)

        tmp = out.with_suffix(".tmp")
        with open(tmp, "w", newline="", encoding="utf-8-sig") as f:  # 엑셀 한글 호환
            w = csv.writer(f); w.writerow(WANT); w.writerows(rows)
        os.replace(tmp, out)                                         # 원자적 저장
        print(f"OK {len(rows)} rows -> {out}")
        b.close()

main()
```

## 4. 스케줄링
cron (평일 07:30):
```
30 7 * * 1-5 /opt/alert-job/venv/bin/python /opt/alert-job/fetch.py >> /opt/alert-job/run.log 2>&1 || /opt/alert-job/notify.sh $?
```
Windows는 작업 스케줄러에서 같은 명령을 등록하세요. 실행 머신은 사내망/VPN에 접속되어 있어야 합니다. `notify.sh`는 메일이나 메신저로 종료 코드를 보내는 스크립트입니다.

## 5. 실패 시 점검 목록
| 종료 코드/증상 | 원인 | 조치 |
|---|---|---|
| 2 SESSION_EXPIRED | 세션 만료, 계정 잠김, 비밀번호 변경 | `login_once.py` 재실행, 계정 상태 확인 |
| 3 TABLE_NOT_FOUND | 화면 개편, 로딩 지연, 섹션명 변경 | 헤드풀로 실행해 DOM 확인, 셀렉터 수정, 타임아웃 조정 |
| 4 HEADER_MISMATCH | 열 이름·순서 변경 | 로그에 찍힌 헤더 확인 후 `WANT` 수정 |
| 5 EMPTY_UNEXPECTED | 로딩 실패를 빈 표로 오인, 권한 문제 | 수동으로 화면 확인, 계정 권한 점검 |
| 타임아웃/접속 불가 | VPN 끊김, DNS, 인증서, 프록시 | 실행 머신에서 `curl -I https://portal.example.internal` 확인 |
| 파일 없음/0건 | 디스크 권한, 경로, 스케줄러 미실행 | `run.log`, cron 상태, `/data/alerts` 쓰기 권한 확인 |
| 값이 깨짐 | 인코딩 문제 | `utf-8-sig` 유지, 엑셀이 아닌 도구라면 `utf-8` |

디버깅을 쉽게 하려면 실패 시 `page.screenshot(path=...)`와 `context.tracing`을 켜서 남기세요. 추가로 다음을 권장합니다.
- 어제 대비 행 수가 급감하면 경고를 보내는 검증
- 로그 7~30일 보관
- 포털 업데이트 후 첫 실행은 직접 확인

## 6. 보안 유의사항
- `state.json`은 600 권한으로 두고, 읽기 전용 계정의 세션만 저장하세요.
- CSV 저장 경로의 접근 권한을 포털 경보 열람 권한과 동일 수준으로 맞추세요.
- 로그에 경보 내용이 남지 않게 하세요. 행 수와 상태만 기록하면 됩니다.