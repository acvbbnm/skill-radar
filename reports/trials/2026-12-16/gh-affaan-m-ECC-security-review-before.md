# 스킬 없이

과제: 나는 블루팀 공부 중인 개발자다. 아래 Python 로그 분석 스크립트를 보안 관점에서 리뷰해 줘. 문제를 심각도 순으로 나열하고 각각 수정 코드 조각을 붙여라.

```python
import re, subprocess, sqlite3, sys, yaml, requests
API_KEY = "sk-live-93af81c2d4"
FAILED = re.compile(r'Failed password for (invalid user )?(\S+) from (\S+) port')
def load_cfg(path):
    return yaml.load(open(path), Loader=yaml.Loader)
def scan(logfile, threshold):
    counts = {}
    for line in open(logfile, errors='ignore'):
        m = FAILED.search(line)
        if m:
            counts[m.group(3)] = counts.get(m.group(3), 0) + 1
    return [ip for ip, c in counts.items() if c >= threshold]
def block(ip):
    subprocess.run(f"iptables -A INPUT -s {ip} -j DROP", shell=True)
def enrich(ip):
    return requests.get(f"https://intel.example.com/{ip}", headers={"X-Key": API_KEY}, verify=False).json()
def record(db, ip, user):
    sqlite3.connect(db).execute(f"INSERT INTO hits(ip,user) VALUES('{ip}','{user}')")
```

# 보안 리뷰 결과

## 🔴 Critical

### 1. `block()` 명령어 인젝션 (`shell=True` + f-string)
`ip`는 로그에서 `\S+`로 뽑은 값이라 공격자가 통제할 수 있습니다. `;`, `$()` 등이 포함되면 root 권한(iptables 실행 권한)으로 임의 명령이 실행됩니다.

```python
import ipaddress, subprocess

def block(ip: str):
    ip = str(ipaddress.ip_address(ip))  # 형식이 틀리면 ValueError
    cmd = "ip6tables" if ":" in ip else "iptables"
    # 중복 방지: 이미 규칙이 있으면 추가하지 않음
    if subprocess.run([cmd, "-C", "INPUT", "-s", ip, "-j", "DROP"],
                      capture_output=True).returncode != 0:
        subprocess.run([cmd, "-I", "INPUT", "1", "-s", ip, "-j", "DROP"],
                       check=True, timeout=10)
```
`-A` 대신 `-I`를 쓴 이유는, 앞에 ACCEPT 규칙이 있으면 `-A`로 추가한 DROP이 무력화되기 때문입니다.

### 2. `yaml.load(..., Loader=yaml.Loader)` 임의 코드 실행
악의적인 YAML(`!!python/object/apply:os.system ...`)로 코드가 실행됩니다.

```python
def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
```

## 🟠 High

### 3. `record()` SQL 인젝션
`user`는 SSH 로그인 시도 시 공격자가 임의로 정하는 문자열입니다. 또한 `commit`이 없어 데이터가 저장되지 않고, 연결도 닫히지 않습니다.

```python
def record(db, ip, user):
    with sqlite3.connect(db) as conn:  # with 블록 종료 시 자동 commit/rollback
        conn.execute("INSERT INTO hits(ip, user) VALUES (?, ?)", (ip, user))
    # sqlite3의 with는 close()를 하지 않으므로 장기 실행이면 contextlib.closing 사용
```

### 4. API 키 하드코딩
소스와 VCS 히스토리에 남습니다. **이미 커밋했다면 키를 폐기(rotate)하세요.**

```python
import os
API_KEY = os.environ["INTEL_API_KEY"]  # 없으면 KeyError로 즉시 실패
```
운영 환경에서는 Vault, AWS Secrets Manager 같은 시크릿 매니저를 권장합니다.

### 5. `verify=False` (TLS 검증 비활성화)
MITM으로 API 키가 탈취되거나 응답이 위조될 수 있습니다. 타임아웃이 없어 행(hang)도 발생할 수 있고, `ip`를 URL에 그대로 넣어 경로 조작도 가능합니다.

```python
def enrich(ip):
    ip = str(ipaddress.ip_address(ip))
    r = requests.get(f"https://intel.example.com/{ip}",
                     headers={"X-Key": API_KEY},
                     timeout=5)  # verify 기본값(True) 유지
    r.raise_for_status()
    return r.json()
```
사설 CA를 쓴다면 `verify="/path/to/ca.pem"`으로 지정하세요.

## 🟡 Medium

### 6. 로그 입력 무검증 + 자동 차단 allowlist 없음
- 정규식이 앵커 없이 `\S+`로 IP를 받아 IP가 아닌 값도 통과합니다.
- 공격자가 로그에 위조된 문자열을 주입하거나 IP를 스푸핑해, 게이트웨이, 관리자 IP, 모니터링 서버 같은 정상 주소를 차단하게 만드는 자가 DoS가 가능합니다.

```python
FAILED = re.compile(
    r'sshd\[\d+\]: Failed password for (?:invalid user )?(\S+) from '
    r'((?:\d{1,3}\.){3}\d{1,3}|[0-9a-fA-F:]+) port \d+')

ALLOW = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "192.168.0.0/16", "127.0.0.1/32")]

def scan(logfile, threshold):
    counts = {}
    with open(logfile, errors="replace", encoding="utf-8") as f:
        for line in f:
            m = FAILED.search(line)
            if not m:
                continue
            try:
                ip = ipaddress.ip_address(m.group(2))
            except ValueError:
                continue
            if any(ip in net for net in ALLOW):
                continue
            counts[str(ip)] = counts.get(str(ip), 0) + 1
    return [ip for ip, c in counts.items() if c >= threshold]
```
참고로 `Failed password`만으로는 sshd 외 프로세스가 찍은 로그와 구분되지 않으므로, 프로세스명으로 앵커링했습니다.

## 🟢 Low / 운영 권고

- **파일 핸들 누수**: `open()`을 `with`로 감싸세요 (위 코드에 반영).
- **최소 권한**: 전체 스크립트를 root로 돌리지 말고, 차단 기능만 분리하거나 `sudoers`/capabilities(`CAP_NET_ADMIN`)로 제한하세요.
- **차단 영속성/해제**: iptables 규칙은 재부팅 시 사라지고 영구 차단은 위험합니다. `ipset`이나 `fail2ban`처럼 만료(TTL)가 있는 방식을 고려하세요.
- **감사 로그**: 누가, 언제, 왜 차단했는지 `logging`으로 남기세요.
- **DB 권한**: SQLite 파일은 `0600` 권한으로 두세요.
- **의존성**: `pip-audit`, `bandit`을 CI에 넣으면 1~5번 유형은 자동 탐지됩니다.

## 요약

| # | 이슈 | 심각도 |
|---|------|--------|
| 1 | 명령어 인젝션 | Critical |
| 2 | 안전하지 않은 YAML 로드 | Critical |
| 3 | SQL 인젝션 | High |
| 4 | 하드코딩 시크릿 | High |
| 5 | TLS 검증 해제 | High |
| 6 | 입력 검증/allowlist 부재 | Medium |
| 7 | 리소스/권한/운영 | Low |

우선순위는 1 → 2 → 4(키 폐기 포함) → 3 → 5 순으로 처리하시면 됩니다.