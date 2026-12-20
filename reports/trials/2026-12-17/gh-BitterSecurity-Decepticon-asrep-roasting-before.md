# 스킬 없이

과제: 블루팀 입장에서 Windows 도메인 환경의 AS-REP roasting 공격을 탐지하는 Python 스크립트를 설계하라. 입력은 JSON Lines 로 내보낸 Windows 보안 이벤트 로그다. 어떤 이벤트 ID·필드·조건을 볼지, 오탐 원인과 줄이는 법, 탐지 임계값, 스크립트 뼈대(핵심 함수)를 제시하라. 공격 실행 방법이 아니라 탐지에만 집중하라.

# AS-REP Roasting 탐지 스크립트 설계 (블루팀)

## 1. 탐지 원리

`DONT_REQ_PREAUTH`(UAC `0x400000`) 속성이 켜진 계정은 Kerberos 사전 인증 없이 AS-REQ에 응답하고, 이때 KDC가 사용자 키로 암호화된 AS-REP를 돌려준다. 공격자는 이를 오프라인으로 크래킹한다. 따라서 도메인 컨트롤러(DC)에서 다음 세 가지를 본다.

1. 사전 인증 없는 TGT 발급 성공 (4768)
2. 한 출발지가 여러 계정을 훑는 패턴 (4768)
3. 계정에 해당 플래그가 설정되는 변경 (4738, 5136)

## 2. 사전 조건

- 모든 DC에서 `Audit Kerberos Authentication Service`의 성공/실패 감사를 켠다. 이 설정이 없으면 4768이 남지 않는다.
- `Audit User Account Management`(4738)와 `Audit Directory Service Changes`(5136)를 켠다.
- 모든 DC의 로그를 수집하고 중복을 제거한다.
- 사전 인증 비활성 계정 목록을 AD에서 주기적으로 뽑아 allowlist 기준으로 쓴다.
  - 조회 필터: `userAccountControl:1.2.840.113556.1.4.803:=4194304`

## 3. 이벤트·필드·조건

| ID | 용도 | 핵심 필드 | 조건 |
|---|---|---|---|
| **4768** | TGT 요청 | `TargetUserName`, `TargetSid`, `IpAddress`, `PreAuthType`, `TicketEncryptionType`, `Status` | `PreAuthType == 0` (핵심) |
| **4738** | 계정 변경 | `TargetUserName`, `SubjectUserName`, `UserAccountControl` | UAC 변경값에 `%%2096`("Don't Require Preauth" 활성화) 포함 |
| **5136** | 디렉터리 객체 변경 | `ObjectDN`, `AttributeLDAPDisplayName`, `AttributeValue`, `OperationType`, `SubjectUserName` | `userAccountControl` 값에 `0x400000` 비트가 켜지고 `OperationType`이 값 추가(`%%14674`) |

보조 필드는 다음과 같다.

- `TicketEncryptionType`: `0x17`(RC4)이면 크래킹이 쉬워 심각도를 올린다. `0x12`(AES256)여도 탐지는 유지한다.
- `Status`: `0x0`은 성공(실제 해시 유출 가능), `0x6`은 존재하지 않는 계정(사용자 열거 징후)이다.
- `IpAddress`: `::ffff:` 접두어를 제거해 정규화한다.

`Status`가 `0x6`인 이벤트에서 `PreAuthType`이 어떻게 기록되는지는 환경과 OS 버전마다 다를 수 있다. 운영 로그로 먼저 확인하고 룰을 확정한다.

## 4. 룰과 임계값

| 룰 | 조건 | 심각도 |
|---|---|---|
| R1 단건 | 4768, `PreAuthType=0`, `Status=0x0`, 컴퓨터 계정(`$`) 제외, allowlist 밖 계정 | High (RC4면 High, AES면 Medium) |
| R1-b | allowlist 계정이지만 출발지 IP가 허용 목록 밖 | Medium |
| R2 스프레이 | 동일 `IpAddress`가 5분 내 서로 다른 계정 ≥3개 (4768, `PreAuthType=0`) | Medium |
| R2 확대 | 동일 조건에서 10분 내 ≥10개 | High |
| R3 열거 | 동일 IP가 10분 내 `Status=0x6` 서로 다른 계정 ≥10개 | Low~Medium (보조 신호) |
| R4 설정 변경 | 4738/5136에서 플래그 활성화 | High (변경자가 IT 관리 계정 목록 밖이면 Critical) |
| R5 상관 | 같은 계정에서 플래그 활성화 후 1시간 내 4768 `PreAuthType=0` 발생 | Critical (공격자가 플래그 설정, 로스팅, 원복하는 패턴) |

임계값은 시작값이다. 2~4주 관찰 후 환경의 기준선(baseline)에 맞춰 조정한다.

## 5. 오탐 원인과 감소 방법

| 오탐 원인 | 대응 |
|---|---|
| 레거시 앱, 비 Windows Kerberos 클라이언트(일부 Unix/Java/MIT 설정)가 의도적으로 플래그 사용 | AD 조회 결과로 계정 allowlist 생성, 정기 갱신 |
| 위 계정이라도 정상 출발지는 고정적 | `(계정, 출발지 IP)` 쌍으로 allowlist, 새 IP만 알림 |
| 컴퓨터 계정, 특수 계정 | `$` 종료 계정 제외, 필요 시 계정 유형 필터 |
| DC 자기 자신, 로컬호스트 IP(`::1`, `127.0.0.1`) | 정규화 후 제외 |
| 승인된 모의해킹, 취약점 스캐너 | 시간 창과 출발지를 함께 등록한 예외, 만료일 필수 |
| 다중 DC 로그 중복 | `(timestamp, user, ip, DC)` 기준 중복 제거 |
| 로그 필드 포맷 차이 | 정규화 계층에서 `PreAuthType`을 문자열/16진 모두 수용 |

플래그가 설정된 계정 자체가 위험이므로, 탐지와 별개로 불필요한 계정은 플래그를 제거하고 해당 계정에는 길고 무작위인 비밀번호를 쓴다.

## 6. 스크립트 뼈대

```python
#!/usr/bin/env python3
"""AS-REP roasting 탐지: Windows Security 이벤트(JSONL) 분석"""
import json, sys, argparse
from collections import defaultdict, deque
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta

UAC_DONT_REQ_PREAUTH = 0x400000
RC4_TYPES = {"0x17", "0x18", "0x3", "0x1"}   # RC4/DES 계열

CFG = {
    "spray_window_min": 5, "spray_med": 3,
    "spray_high_window_min": 10, "spray_high": 10,
    "enum_window_min": 10, "enum_thresh": 10,
    "correlate_window_min": 60,
    "allow_accounts": set(),            # 정상적으로 플래그가 켜진 계정(소문자)
    "allow_pairs": set(),               # {(계정, IP)}
    "trusted_changers": set(),          # 속성 변경 권한이 있는 정상 관리 계정
    "ignore_ips": {"::1", "127.0.0.1"},
}

@dataclass
class Alert:
    rule: str
    severity: str
    time: str
    user: str = ""
    src_ip: str = ""
    detail: dict = field(default_factory=dict)

# ---------- 정규화 ----------
def _data(ev: dict) -> dict:
    """Winlogbeat / NXLog / 평면 구조 모두 수용"""
    for path in (("winlog", "event_data"), ("EventData",)):
        d = ev
        for k in path:
            d = d.get(k) if isinstance(d, dict) else None
        if isinstance(d, dict):
            return d
    return ev

def _eid(ev: dict):
    v = ev.get("event_id") or ev.get("EventID") or (ev.get("winlog") or {}).get("event_id")
    if isinstance(v, dict):
        v = v.get("#text")
    try:
        return int(v)
    except (TypeError, ValueError):
        return None

def _ts(ev: dict) -> datetime:
    raw = ev.get("@timestamp") or ev.get("TimeCreated") or ev.get("timestamp")
    return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))

def norm_ip(ip: str) -> str:
    ip = (ip or "").strip()
    return ip[7:] if ip.lower().startswith("::ffff:") else ip

def norm_event(ev: dict):
    eid = _eid(ev)
    if eid not in (4768, 4738, 5136):
        return None
    d = _data(ev)
    return {
        "id": eid, "ts": _ts(ev), "dc": ev.get("computer_name") or ev.get("Computer", ""),
        "user": str(d.get("TargetUserName", "")).lower(),
        "ip": norm_ip(d.get("IpAddress", "")),
        "preauth": str(d.get("PreAuthType", "")).strip(),
        "enc": str(d.get("TicketEncryptionType", "")).lower(),
        "status": str(d.get("Status", "")).lower(),
        "uac": str(d.get("UserAccountControl", "")),
        "subject": str(d.get("SubjectUserName", "")).lower(),
        "attr": d.get("AttributeLDAPDisplayName", ""),
        "attr_val": str(d.get("AttributeValue", "")),
        "op": str(d.get("OperationType", "")),
        "object_dn": d.get("ObjectDN", ""),
    }

def load_events(path):
    seen = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                e = norm_event(json.loads(line))
            except (json.JSONDecodeError, ValueError):
                continue
            if not e:
                continue
            key = (e["id"], e["ts"].isoformat(), e["user"], e["ip"], e["dc"])
            if key in seen:           # 다중 DC/중복 수집 제거
                continue
            seen.add(key)
            yield e

# ---------- 판별 헬퍼 ----------
def is_noauth_tgt(e) -> bool:
    return e["id"] == 4768 and e["preauth"] in ("0", "0x0")

def is_flag_enable(e) -> bool:
    if e["id"] == 4738:
        return "%%2096" in e["uac"]
    if e["id"] == 5136 and e["attr"].lower() == "useraccountcontrol":
        try:
            return bool(int(e["attr_val"]) & UAC_DONT_REQ_PREAUTH) and e["op"] == "%%14674"
        except ValueError:
            return False
    return False

def user_from_dn(dn: str) -> str:      # 5136은 ObjectDN에서 CN 추출
    return dn.split(",")[0].replace("CN=", "").lower() if dn else ""

# ---------- 룰 ----------
def rule_single(e):
    """R1/R1-b: 사전 인증 없는 TGT 성공 발급"""
    if not is_noauth_tgt(e) or e["status"] != "0x0":
        return None
    if e["user"].endswith("$") or e["ip"] in CFG["ignore_ips"]:
        return None
    in_allow = e["user"] in CFG["allow_accounts"]
    if in_allow and (e["user"], e["ip"]) in CFG["allow_pairs"]:
        return None
    if in_allow:
        sev, rule = "Medium", "R1b-ALLOWED_ACCOUNT_NEW_SOURCE"
    else:
        sev, rule = ("High" if e["enc"] in RC4_TYPES else "Medium"), "R1-NOPREAUTH_TGT"
    return Alert(rule, sev, e["ts"].isoformat(), e["user"], e["ip"],
                 {"enc": e["enc"], "dc": e["dc"]})

class SlidingDistinct:
    """출발지별 시간 창 내 고유 계정 수 계산"""
    def __init__(self, window: timedelta):
        self.w, self.q = window, defaultdict(deque)
    def add(self, key, ts, user):
        q = self.q[key]
        q.append((ts, user))
        while q and ts - q[0][0] > self.w:
            q.popleft()
        return {u for _, u in q}

def make_spray_detectors():
    return (SlidingDistinct(timedelta(minutes=CFG["spray_window_min"])),
            SlidingDistinct(timedelta(minutes=CFG["spray_high_window_min"])),
            SlidingDistinct(timedelta(minutes=CFG["enum_window_min"])))

def rule_spray(e, det_med, det_high, det_enum, fired):
    """R2/R3: 출발지 기준 다계정 접근"""
    out = []
    if not e["ip"] or e["ip"] in CFG["ignore_ips"]:
        return out
    if is_noauth_tgt(e):
        m = det_med.add(e["ip"], e["ts"], e["user"])
        h = det_high.add(e["ip"], e["ts"], e["user"])
        if len(h) >= CFG["spray_high"] and ("R2H", e["ip"]) not in fired:
            fired.add(("R2H", e["ip"]))
            out.append(Alert("R2-SPRAY_HIGH", "High", e["ts"].isoformat(), "", e["ip"],
                             {"distinct_users": len(h)}))
        elif len(m) >= CFG["spray_med"] and ("R2M", e["ip"]) not in fired:
            fired.add(("R2M", e["ip"]))
            out.append(Alert("R2-SPRAY", "Medium", e["ts"].isoformat(), "", e["ip"],
                             {"distinct_users": len(m)}))
    if e["id"] == 4768 and e["status"] == "0x6":
        n = det_enum.add(e["ip"], e["ts"], e["user"])
        if len(n) >= CFG["enum_thresh"] and ("R3", e["ip"]) not in fired:
            fired.add(("R3", e["ip"]))
            out.append(Alert("R3-USER_ENUM", "Low", e["ts"].isoformat(), "", e["ip"],
                             {"distinct_nonexistent": len(n)}))
    return out

def rule_flag_change(e, flag_log):
    """R4: 플래그 활성화, R5 상관을 위해 기록"""
    if not is_flag_enable(e):
        return None
    target = e["user"] or user_from_dn(e["object_dn"])
    flag_log[target] = e["ts"]
    sev = "High" if e["subject"] in CFG["trusted_changers"] else "Critical"
    return Alert("R4-PREAUTH_FLAG_ENABLED", sev, e["ts"].isoformat(), target, "",
                 {"changed_by": e["subject"], "event": e["id"]})

def rule_correlate(e, flag_log):
    """R5: 플래그 활성화 직후 사전 인증 없는 TGT 발급"""
    if not (is_noauth_tgt(e) and e["status"] == "0x0"):
        return None
    t0 = flag_log.get(e["user"])
    if t0 and timedelta(0) <= e["ts"] - t0 <= timedelta(minutes=CFG["correlate_window_min"]):
        return Alert("R5-FLAG_THEN_ROAST", "Critical", e["ts"].isoformat(),
                     e["user"], e["ip"], {"flag_set_at": t0.isoformat()})
    return None

# ---------- 메인 ----------
def analyze(path):
    events = sorted(load_events(path), key=lambda x: x["ts"])
    flag_log, fired = {}, set()
    dets = make_spray_detectors()
    for e in events:
        for a in (rule_flag_change(e, flag_log), rule_correlate(e, flag_log), rule_single(e)):
            if a:
                yield a
        yield from rule_spray(e, *dets, fired)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("logfile")
    ap.add_argument("--allow", help="allowlist JS