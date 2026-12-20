# 스킬 적용 (skills/ctx-stats/SKILL.md)

과제: 보안 로그 분석 세션이 길어졌다. 지금까지 한 일: (1) auth.log 약 40,000줄을 cat 으로 읽음 (약 3.2MB), (2) nginx access.log 20,000줄을 grep 결과로 3번 출력함 (각 약 800KB), (3) 탐지 스크립트 detect_bruteforce.py 를 5번 수정·실행하며 매번 전체 stdout(약 120KB) 출력. 이 세션의 컨텍스트 사용 현황을 점검하고, 다음 세션에서도 끊기지 않게 하려면 무엇을 어떻게 바꿔야 하는지 구체적으로 제시하라. 실제 도구 출력이 없으면 위 수치로 계산해서 답하라.

## 컨텍스트 사용량 (입력 수치 기반 추정)

실제 도구 출력은 없어서 말씀하신 수치로 계산했습니다. `/ctx-stats`는 사용자가 직접 호출하는 스킬이라 제가 실행하지 않았습니다. 실측값이 필요하면 직접 실행해 주세요.

| 항목 | 계산 | 크기 | 비중 |
|---|---|---|---|
| auth.log `cat` | 1회 × 3.2MB | 3,200KB | 51.6% |
| nginx grep 출력 | 3회 × 800KB | 2,400KB | 38.7% |
| detect_bruteforce.py stdout | 5회 × 120KB | 600KB | 9.7% |
| **합계** | | **약 6.2MB** | 100% |

- 로그 텍스트는 대략 3~4바이트당 1토큰이라, 합계는 약 **150만~200만 토큰**입니다.
- 이는 200K 컨텍스트의 약 8~10배입니다. 실제로는 출력이 잘리거나 자동 압축이 여러 번 일어났을 가능성이 큽니다. 그렇다면 초반에 읽은 내용은 이미 손실됐을 수 있습니다.
- 가장 큰 낭비는 `cat auth.log`(단일 항목 최대)와 같은 grep 결과를 3번 반복 출력한 것입니다.

## 다음 세션에서 바꿀 것

**1. 원본 로그를 `cat`하지 않는다. 집계한 결과만 본다.**
```bash
wc -l auth.log
grep "Failed password" auth.log \
  | awk '{for(i=1;i<=NF;i++) if($i=="from") print $(i+1)}' \
  | sort | uniq -c | sort -rn | head -20
```
nginx도 마찬가지로 상위 N개만 봅니다.
```bash
awk '{print $1}' access.log | sort | uniq -c | sort -rn | head -20
awk '{print $9}' access.log | sort | uniq -c | sort -rn
```

**2. 같은 grep을 반복 출력하지 않고 파일로 저장한 뒤 필요한 부분만 본다.**
```bash
grep "<패턴>" access.log > /tmp/hits.txt
wc -l /tmp/hits.txt
head -n 20 /tmp/hits.txt
```
이후 재조회는 `/tmp/hits.txt`에서 `grep -c`, `awk`, `head`로 합니다.

**3. 스크립트 출력을 줄인다.**
- 실행은 `python detect_bruteforce.py > out.txt 2> err.txt; tail -n 20 out.txt`처럼 합니다.
- 스크립트에 `--summary`와 `--top N` 옵션을 추가해 기본 출력을 요약(IP, 시도 횟수, 시간대)만 하게 합니다.
- 상세 결과는 파일(CSV/JSON)로만 저장합니다.

**4. 디버깅은 작은 샘플로 한다.**
- `head -n 2000 auth.log > sample.log`로 수정·재실행을 반복하고, 확정된 뒤에만 전체 파일에 돌립니다.

**5. 진행 상황을 파일에 기록한다.**
- `findings.md`에 확인된 공격 IP, 시간대, 임계값, 다음 할 일을 적어 둡니다. 세션이 끊겨도 이 파일만 읽으면 이어서 작업할 수 있습니다.

## 개선 효과 (예상)

- auth 집계 약 5KB, nginx 집계 3회 × 약 3KB, 스크립트 요약 5회 × 약 2KB로 합계 약 **24KB(약 7K 토큰)**입니다.
- 현재 6,200KB 대비 약 **99.6% 감소**이며, 200K 컨텍스트의 몇 %만 사용하게 됩니다.

> 가장 큰 절감 항목은 auth.log 전체 `cat`(3.2MB)을 집계 명령 몇 줄로 대체하는 것입니다.