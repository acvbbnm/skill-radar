# 스킬 없이

과제: 보안 로그 분석 세션이 길어졌다. 지금까지 한 일: (1) auth.log 약 40,000줄을 cat 으로 읽음 (약 3.2MB), (2) nginx access.log 20,000줄을 grep 결과로 3번 출력함 (각 약 800KB), (3) 탐지 스크립트 detect_bruteforce.py 를 5번 수정·실행하며 매번 전체 stdout(약 120KB) 출력. 이 세션의 컨텍스트 사용 현황을 점검하고, 다음 세션에서도 끊기지 않게 하려면 무엇을 어떻게 바꿔야 하는지 구체적으로 제시하라. 실제 도구 출력이 없으면 위 수치로 계산해서 답하라.

# 컨텍스트 사용 현황 (수치 기반 추정)

실제 토큰 카운터 출력은 없어서 말씀하신 바이트 수로 계산했습니다. 로그 텍스트는 IP, 타임스탬프, 숫자가 많아 토큰 효율이 낮으므로 3~4바이트/토큰으로 잡았습니다.

| 항목 | 크기 | 추정 토큰 (4B / 3B 기준) |
|---|---|---|
| auth.log 전체 `cat` (40,000줄) | 3.2MB | 약 80만 ~ 107만 |
| nginx grep 출력 3회 (3 × 800KB) | 2.4MB | 약 60만 ~ 80만 |
| detect_bruteforce.py 출력 5회 (5 × 120KB) | 0.6MB | 약 15만 ~ 20만 |
| **합계** | **약 6.2MB** | **약 155만 ~ 207만 토큰** |

- 200K 컨텍스트 창이라면 7~10배, 1M 창이라도 1.5~2배를 넘습니다.
- 따라서 실제로는 하네스가 출력을 잘랐거나, 자동 요약(compaction)이 일어났거나, 앞부분이 이미 밀려났을 가능성이 큽니다. 이 세션의 초기 분석 내용은 신뢰하지 않는 편이 안전합니다.
- 낭비 요인은 세 가지입니다.
  - 같은 nginx grep 결과를 3번 출력해 약 2/3가 순수 중복입니다.
  - 스크립트 출력 5회는 대부분 동일하고 변경분만 의미가 있습니다.
  - auth.log 전체 출력은 사람이든 모델이든 읽을 수 없는 양이라 정보 가치가 거의 없습니다.

# 다음 세션을 위한 변경 사항

## 1. 원칙: 로그는 컨텍스트에 넣지 않고 셸에서 집계한다
- 먼저 크기를 확인합니다: `wc -lc auth.log`, `ls -lh`
- `cat`은 쓰지 않습니다. 모든 명령 끝에 `| head -n 30`이나 `| head -c 4000`을 붙입니다.
- 출력 상한은 기본 2KB(약 600토큰), 최대 10KB로 둡니다.

## 2. 집계 명령 예시 (auth.log)
```bash
# 실패 로그인 상위 IP
grep 'Failed password' auth.log \
 | awk '{for(i=1;i<=NF;i++) if($i=="from") print $(i+1)}' \
 | sort | uniq -c | sort -rn | head -20

# 분 단위 시간대별 실패 건수 상위
grep 'Failed password' auth.log | awk '{print $1,$2,substr($3,1,5)}' \
 | sort | uniq -c | sort -rn | head -10

# 대상 계정 분포
grep 'Failed password' auth.log | grep -oP 'for (invalid user )?\K\S+' \
 | sort | uniq -c | sort -rn | head -10
```

## 3. nginx 
```bash
awk '{print $9}' access.log | sort | uniq -c | sort -rn      # 상태코드 분포
awk '$9==401||$9==403{print $1}' access.log | sort | uniq -c | sort -rn | head -20
grep -c 'POST /login' access.log                              # 건수만
```
같은 grep을 반복하지 말고, 한 번 걸러낸 결과를 파일로 저장해 재사용합니다.
```bash
mkdir -p work
grep 'POST /login' access.log > work/login.log
wc -l work/login.log
```

## 4. 스크립트 출력 규율 (detect_bruteforce.py)
- 스크립트에 `--summary`, `--top N`, `--json out.json` 옵션을 추가하고 기본 출력을 20줄 이내로 제한합니다.
- 실행은 항상 파일로 리다이렉트하고 요약만 봅니다.
  ```bash
  python detect_bruteforce.py > work/run3.txt 2>&1; wc -l work/run3.txt; tail -n 20 work/run3.txt
  ```
- 수정 후 재실행에서는 전체 출력 대신 변경분만 봅니다: `diff <(head -50 work/run2.txt) <(head -50 work/run3.txt)`
- 디버그 print는 `logging`(기본 WARNING)으로 바꾸고, 상세 로그는 파일로만 남깁니다.

## 5. 샘플링과 전처리
- 형식 확인은 `head -n 5`, `shuf -n 20`이면 충분합니다.
- 의심 구간만 `sed -n '1200,1230p'`로 봅니다.
- 관련 줄만 미리 추출해 작은 파일로 만들고(`grep sshd auth.log > work/sshd.log`), 분석은 스크립트가 파일을 직접 읽어 수행하게 합니다.

## 6. 세션 운영
- 컨텍스트가 약 50% 찼을 때 `work/NOTES.md`에 다음을 기록합니다: 발견한 공격 IP, 시간대, 임계값, 스크립트 현재 상태, 남은 작업.
- 새 세션은 NOTES.md와 요약 JSON만 읽고 시작합니다.
- 이번 세션은 이미 한도를 넘은 것으로 보이므로 이어서 쓰지 말고 새 세션으로 넘어가는 것을 권장합니다.

# 개선 효과 추정
- auth.log 집계 3종: 약 3KB
- nginx 집계 3종: 약 3KB
- 스크립트 5회 요약 (각 약 2KB): 약 10KB
- 합계는 약 16~20KB, 즉 약 5~6K 토큰입니다.
- 기존 약 6.2MB 대비 **약 99.7% 감소**이며, 200K 창의 3% 안팎이라 같은 분석을 수십 배 반복해도 끊기지 않습니다.