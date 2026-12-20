# 스킬 적용 (packages/decepticon/decepticon/skills/standard/ad/asrep-roasting/SKILL.md)

과제: 블루팀 입장에서 Windows 도메인 환경의 AS-REP roasting 공격을 탐지하는 Python 스크립트를 설계하라. 입력은 JSON Lines 로 내보낸 Windows 보안 이벤트 로그다. 어떤 이벤트 ID·필드·조건을 볼지, 오탐 원인과 줄이는 법, 탐지 임계값, 스크립트 뼈대(핵심 함수)를 제시하라. 공격 실행 방법이 아니라 탐지에만 집중하라.

# AS-REP Roasting 탐지 스크립트 설계 (블루팀)

## 1. 탐지 원리

DONT_REQ_PREAUTH(UAC `0x400000`)가 설정된 계정은 사전 인증 없이 AS-REQ에 응답한다. DC는 해당 계정의 비밀번호로 암호화된 AS-REP을 그대로 반환하므로 오프라인 크래킹이 가능하다. 방어 측에서는 이 흐름이 DC에 남기는 흔적이 핵심이다.

- 사전 인증 없이 TGT가 발급되면 **4768**에 `PreAuthType=0`으로 기록된다.
- 공격 전 단계인 계정 열거는 **4768 실패(0x6)** 로 남는다.
- 사전 조건인 플래그 설정은 **4738 / 5136**으로 남는다.

## 2. 이벤트와 필드

**사전 조건**
- 모든 DC에서 `Audit Kerberos Authentication Service`의 성공/실패를 모두 활성화한다.
- 4768은 DC에만 기록되므로 모든 DC의 로그를 수집해야 한다.
- 4738은 `Audit User Account Management`, 5136은 `Audit Directory Service Changes` 설정이 필요하다.

| 이벤트 | 용도 | 주요 필드 |
|---|---|---|
| **4768** TGT 요청 | 핵심 탐지 | `TargetUserName`, `ServiceName`(=krbtgt), `PreAuthType`, `Status`, `TicketEncryptionType`, `IpAddress`, `IpPort` |
| **4738** 계정 변경 | 플래그 활성화 탐지 | `TargetUserName`, `SubjectUserName`, `OldUacValue`, `NewUacValue` |
| **5136** 디렉터리 객체 수정 | 4738 보완 | `ObjectDN`, `AttributeLDAPDisplayName`=userAccountControl, `AttributeValue`, `OperationType`, `SubjectUserName` |

**탐지 규칙**

| ID | 조건 | 심각도 |
|---|---|---|
| R1 | 4768, `Status=0x0`, `PreAuthType=0`, `ServiceName=krbtgt`, 대상이 사용자 계정(`$`로 끝나지 않음), allowlist에 없음 | Medium |
| R2 | R1 + `TicketEncryptionType=0x17`(RC4) | High (크래킹이 쉬움) |
| R3 | 동일 `IpAddress`가 윈도우 N분 내 서로 다른 계정 K개 이상에 대해 R1을 일으키거나 `Status=0x6`을 반복 | High (스윕/열거) |
| R4 | allowlist 계정이지만 새로운 출발지 IP(베이스라인에 없음)에서 요청 | Medium |
| R5 | 4738의 `NewUacValue & 0x400000`이고 `OldUacValue & 0x400000`이 아님, 또는 5136에서 userAccountControl에 해당 비트가 추가됨 | High (변경 승인 건이 없으면) |

참고 사항:
- 정상 클라이언트는 첫 요청에서 사전 인증이 필요하다는 응답을 받고 재시도한다. 이 과정은 일반적으로 4768 성공 이벤트로 남지 않는다. 따라서 `PreAuthType=0` 성공은 그 자체로 희소하며 신호 대 잡음비가 높다.
- 존재하지 않는 계정에 대한 실패(0x6)는 대량 발생할 때만 의미가 있다. 사용자 오타로도 발생하기 때문이다.
- `IpAddress`는 `::ffff:10.1.2.3` 형태로 나오므로 정규화해야 한다.
- `PreAuthType` 정상값은 2(타임스탬프), 15/16/17(PKINIT 계열)이다.

## 3. 오탐 원인과 완화

| 원인 | 완화 |
|---|---|
| 의도적으로 플래그가 설정된 레거시 서비스 계정, Unix/MIT Kerberos 연동, 구형 앱 | `allowlist.json`에 (계정, 허용 출발지 IP/서브넷)을 등록하고, R4로 출발지 이탈만 탐지한다. |
| 취약점 스캐너, 보안 점검 도구 | 승인된 스캐너 IP를 제외하되 별도 정보성 로그로 남긴다. |
| 오타나 만료 계정에 의한 0x6 | 단일 이벤트가 아니라 **고유 계정 수**를 기준으로 임계값을 둔다. |
| 컴퓨터 계정(`$`), `krbtgt`, 서비스 주체 | 대상 계정명 필터링 |
| 정상 변경 작업(마이그레이션, 헬프데스크)으로 인한 4738 | 변경 주체(`SubjectUserName`)가 승인된 관리자인지 대조하고, 변경 티켓과 연계한다. |
| 로그 필드 형식 차이(Winlogbeat/NXLog/원시 XML 변환) | 정규화 계층에서 여러 경로를 매핑한다. |

운영 팁: 30일간 R1을 정보성 모드로 돌려 베이스라인을 만들고 allowlist를 확정한 뒤 알림 모드로 전환한다. 또한 정기적으로 LDAP로 `userAccountControl:1.2.840.113556.1.4.803:=4194304` 계정을 인벤토리하여 로그 탐지와 교차 검증한다.

## 4. 임계값 (초기 권장값)

| 항목 | 값 |
|---|---|
| R1 | 임계값 없음, 1건이면 알림 |
| R3 스윕 윈도우 | 10분 |
| R3 고유 계정 수 | `PreAuthType=0` 성공 또는 0x6 합산 ≥ 5 (환경에 따라 3~10으로 조정) |
| R3 0x6 단독 열거 | 10분 내 고유 계정 ≥ 15 |
| 알림 중복 억제 | 동일 (규칙, 계정, IP)는 30분 내 1회 |

## 5. 스크립트 뼈대

```python
#!/usr/bin/env python3
"""AS-REP roasting detector for Windows Security events (JSON Lines)."""
import argparse, json, re, ipaddress
from collections import defaultdict, deque
from datetime import datetime, timedelta

UAC_DONT_REQ_PREAUTH = 0x400000
SWEEP_WINDOW = timedelta(minutes=10)
SWEEP_DISTINCT = 5          # R3: distinct accounts (preauth=0 success + 0x6)
ENUM_DISTINCT = 15          # R3: distinct 0x6 accounts
SUPPRESS = timedelta(minutes=30)

# ---------- normalization ----------
def _dig(d, path):
    for k in path.split("."):
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d

def field(ev, name):
    """Look up an EventData field across common export layouts."""
    for prefix in ("winlog.event_data.", "Event.EventData.", "EventData.", ""):
        v = _dig(ev, prefix + name)
        if v is not None:
            return v
    return None

def event_id(ev):
    for p in ("winlog.event_id", "Event.System.EventID", "System.EventID", "EventID", "event_id"):
        v = _dig(ev, p)
        if v is not None:
            return int(v.get("#text", 0) if isinstance(v, dict) else v)
    return None

def event_time(ev):
    for p in ("@timestamp", "Event.System.TimeCreated.SystemTime",
              "System.TimeCreated.SystemTime", "TimeCreated"):
        v = _dig(ev, p)
        if v:
            v = re.sub(r"(\.\d{6})\d+", r"\1", v.replace("Z", "+00:00"))
            return datetime.fromisoformat(v)
    raise ValueError("no timestamp")

def to_int(v, default=0):
    try:
        return int(str(v), 0)       # handles "0x17" and "23"
    except (TypeError, ValueError):
        return default

def norm_ip(v):
    if not v or v == "-":
        return None
    v = v.replace("::ffff:", "")
    try:
        return str(ipaddress.ip_address(v))
    except ValueError:
        return v

def norm_user(v):
    return (v or "").split("@")[0].lower()

# ---------- allowlist ----------
def load_allowlist(path):
    """{"accounts": {"svc_legacy": ["10.0.5.0/24"]}, "scanner_ips": ["10.9.9.9"],
        "approved_admins": ["helpdesk-admin"]}"""
    if not path:
        return {"accounts": {}, "scanner_ips": [], "approved_admins": []}
    with open(path) as f:
        return json.load(f)

def ip_in_nets(ip, nets):
    try:
        a = ipaddress.ip_address(ip)
        return any(a in ipaddress.ip_network(n, strict=False) for n in nets)
    except ValueError:
        return False

# ---------- detectors ----------
class Detector:
    def __init__(self, allow):
        self.allow = allow
        self.sweep = defaultdict(deque)     # ip -> deque[(ts, user, kind)]
        self.last_alert = {}
        self.alerts = []

    def emit(self, rule, sev, ts, **ctx):
        key = (rule, ctx.get("user"), ctx.get("ip"))
        if key in self.last_alert and ts - self.last_alert[key] < SUPPRESS:
            return
        self.last_alert[key] = ts
        self.alerts.append({"time": ts.isoformat(), "rule": rule, "severity": sev, **ctx})

    def on_4768(self, ev, ts):
        user = norm_user(field(ev, "TargetUserName"))
        if not user or user.endswith("$") or user == "krbtgt":
            return
        ip = norm_ip(field(ev, "IpAddress"))
        if ip in self.allow["scanner_ips"]:
            return
        status = to_int(field(ev, "Status"))
        preauth = str(field(ev, "PreAuthType"))
        etype = to_int(field(ev, "TicketEncryptionType"))

        kind = None
        if status == 0x6:
            kind = "unknown_user"
        elif status == 0 and preauth == "0" and \
                str(field(ev, "ServiceName") or "").lower().startswith("krbtgt"):
            kind = "no_preauth_tgt"
            self.check_roast(ts, user, ip, etype)
        if kind and ip:
            self.check_sweep(ts, user, ip, kind)

    def check_roast(self, ts, user, ip, etype):
        allowed_nets = self.allow["accounts"].get(user)
        if allowed_nets is not None:                       # known exception
            if ip and not ip_in_nets(ip, allowed_nets):    # R4
                self.emit("R4_allowlisted_new_source", "medium", ts, user=user, ip=ip)
            return
        sev, rule = ("high", "R2_asrep_rc4") if etype == 0x17 else ("medium", "R1_asrep_no_preauth")
        self.emit(rule, sev, ts, user=user, ip=ip, etype=hex(etype))

    def check_sweep(self, ts, user, ip, kind):
        q = self.sweep[ip]
        q.append((ts, user, kind))
        while q and ts - q[0][0] > SWEEP_WINDOW:
            q.popleft()
        users = {u for _, u, _ in q}
        unknown = {u for _, u, k in q if k == "unknown_user"}
        if len(users) >= SWEEP_DISTINCT or len(unknown) >= ENUM_DISTINCT:
            self.emit("R3_sweep_or_enum", "high", ts, ip=ip,
                      distinct_accounts=len(users), unknown_accounts=len(unknown))

    def on_4738(self, ev, ts):
        old, new = to_int(field(ev, "OldUacValue")), to_int(field(ev, "NewUacValue"))
        if (new & UAC_DONT_REQ_PREAUTH) and not (old & UAC_DONT_REQ_PREAUTH):
            actor = norm_user(field(ev, "SubjectUserName"))
            sev = "medium" if actor in self.allow["approved_admins"] else "high"
            self.emit("R5_preauth_flag_enabled", sev, ts,
                      user=norm_user(field(ev, "TargetUserName")), actor=actor)

    def on_5136(self, ev, ts):
        if str(field(ev, "AttributeLDAPDisplayName")).lower() != "useraccountcontrol":
            return
        added = "14674" in str(field(ev, "OperationType"))   # %%14674 = value added
        if added and to_int(field(ev, "AttributeValue")) & UAC_DONT_REQ_PREAUTH:
            self.emit("R5_preauth_flag_enabled", "high", ts,
                      user=str(field(ev, "ObjectDN")),
                      actor=norm_user(field(ev, "SubjectUserName")))

    def handle(self, ev):
        eid = event_id(ev)
        handler = {4768: self.on_4768, 4738: self.on_4738, 5136: self.on_5136}.get(eid)
        if handler:
            handler(ev, event_time(ev))

# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logfile")
    ap.add_argument("--allowlist")
    ap.add_argument("--out", default="-")
    args = ap.parse_args()

    det = Detector(load_allowlist(args.allowlist))
    events = []
    with open(args.logfile, encoding="utf-8") as f:
        for line in f:
            try:
                ev = json.loads(line)
                if event_id(ev) in (4768, 4738, 5136):
                    events.append((event_time(ev), ev))
            except (ValueError, json.JSONDecodeError):
                continue
    events.sort(key=lambda x: x[0])         # sweep windows require time order
    for _, ev in events:
        det.handle(ev)

    out = open(args.out, "w") if args.out != "-" else None
    for a in det.alerts:
        print(json.dumps(a, ensure_ascii=False), file=out)

if __name__ == "__main__":
    main()
```

## 6. 운영 및 검증 체크리스트

- **필드 매핑 검증:** 실제 내보낸 로그 몇 건으로 `field()`가 올바른 값을 읽는지 먼저 확인한다. 특히 `PreAuthType`과 `Status`의 문자열 형식(`0x0` 또는 `0`)을 확인한다.
- **랩 검증:** 테스트 도메인에서 플래그를 설정한 계정으로 탐지 규칙이 발화하는지 확인한다. 실제 운영 계정을 사용하지 않는다.
- **스트리밍 전환:** 대용량이면 정렬 대신 SIEM(Splunk, Elastic, Sentinel)의 상관 규칙으로 R1~R5를 이식한다. 스크립트의 조건과 임계값을 그대로 옮기면 된다.
- **시정 조치(탐지 후):** 대상 계정의 플래그를 제거하고, 강력한 비밀번호로 교체하며, 노출 가능성이 있으면 비밀번호를 즉시 재설정한다. 플래그 제거 명령은 `Set-ADAccountControl -Identity USER -DoesNotRequirePreAuth $false`이다.
- **예방:** 일반 사용자 계정에서 `userAccountControl & 0x400000`이 0이 되도록 정기 감사를 하고, 서비스 계정에는 긴 무작위 비밀번호나 gMSA를 사용한다.