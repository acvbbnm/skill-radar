# 스킬 없이

과제: SSH 무차별 대입 탐지 결과(상위 3개 IP: 203.0.113.5 실패 142회, 198.51.100.7 실패 88회, 192.0.2.44 실패 31회)를 보여 주는 10초 길이 1920x1080 MP4 영상을 만들려 한다. 제목 장면(0~3초)과 막대 차트 장면(3~10초)으로 구성한다. 렌더 가능한 HTML 컴포지션 파일 내용과 렌더 명령을 제시하라.

아래는 HyperFrames 형식(`data-composition-id`, `data-start`, `data-duration`, GSAP 타임라인 등록)을 가정하고 작성한 `index.html`입니다. 직접 렌더해 검증하지는 못했습니다.

## `index.html`

```html
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: 1920px; height: 1080px; background: #0b1220; overflow: hidden; }
  body { font-family: "Noto Sans KR", "Pretendard", sans-serif; color: #e6edf7; }

  #root { position: relative; width: 1920px; height: 1080px; background: #0b1220; }
  .scene { position: absolute; inset: 0; }

  /* 장면 1: 제목 */
  #title-scene { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 28px; }
  #title-scene h1 { font-size: 104px; font-weight: 800; letter-spacing: -2px; }
  #title-scene p  { font-size: 44px; color: #7f93b2; }
  .accent { color: #ff5d5d; }

  /* 장면 2: 차트 */
  #chart-scene { padding: 110px 140px; }
  #chart-scene h2 { font-size: 64px; font-weight: 700; margin-bottom: 14px; }
  #chart-scene .sub { font-size: 30px; color: #7f93b2; margin-bottom: 90px; }

  .row { display: flex; align-items: center; margin-bottom: 70px; }
  .label { width: 380px; font-size: 42px; font-family: "JetBrains Mono", monospace; }
  .track { position: relative; width: 1100px; height: 90px; background: #141d30; border-radius: 12px; }
  .bar { height: 100%; width: 0; border-radius: 12px; }
  .bar.b1 { background: linear-gradient(90deg, #ff5d5d, #ff8a5d); }
  .bar.b2 { background: linear-gradient(90deg, #ffb020, #ffd25d); }
  .bar.b3 { background: linear-gradient(90deg, #3ba7ff, #6fc8ff); }
  .value { margin-left: 30px; font-size: 46px; font-weight: 700; min-width: 200px; }
</style>
</head>
<body>
<div id="root"
     data-composition-id="main"
     data-start="0" data-duration="10"
     data-width="1920" data-height="1080">

  <!-- 0~3초: 제목 -->
  <div id="title-scene" class="scene clip"
       data-start="0" data-duration="3" data-track-index="0">
    <h1>SSH <span class="accent">무차별 대입</span> 탐지 결과</h1>
    <p>로그인 실패 횟수 상위 3개 IP</p>
  </div>

  <!-- 3~10초: 막대 차트 -->
  <div id="chart-scene" class="scene clip"
       data-start="3" data-duration="7" data-track-index="1">
    <h2>상위 3개 공격 IP</h2>
    <div class="sub">SSH 로그인 실패 횟수</div>

    <div class="row">
      <div class="label">203.0.113.5</div>
      <div class="track"><div class="bar b1" data-v="142"></div></div>
      <div class="value" data-v="142">0회</div>
    </div>
    <div class="row">
      <div class="label">198.51.100.7</div>
      <div class="track"><div class="bar b2" data-v="88"></div></div>
      <div class="value" data-v="88">0회</div>
    </div>
    <div class="row">
      <div class="label">192.0.2.44</div>
      <div class="track"><div class="bar b3" data-v="31"></div></div>
      <div class="value" data-v="31">0회</div>
    </div>
  </div>
</div>

<script>
  window.__timelines = window.__timelines || {};
  const tl = gsap.timeline({ paused: true });
  const MAX = 142;

  // 장면 1: 제목 (0~3초)
  tl.from("#title-scene h1", { opacity: 0, y: 40, duration: 0.8, ease: "power3.out" }, 0.1)
    .from("#title-scene p",  { opacity: 0, y: 30, duration: 0.8, ease: "power3.out" }, 0.5)
    .to("#title-scene",      { opacity: 0, duration: 0.4, ease: "power1.in" }, 2.6);

  // 장면 2: 차트 (3~10초)
  tl.from("#chart-scene h2, #chart-scene .sub", { opacity: 0, y: 30, duration: 0.7, stagger: 0.15 }, 3.1);

  document.querySelectorAll("#chart-scene .row").forEach((row, i) => {
    const bar = row.querySelector(".bar");
    const val = row.querySelector(".value");
    const v = +bar.dataset.v;
    const start = 3.8 + i * 0.5;
    const counter = { n: 0 };

    tl.from(row, { opacity: 0, x: -40, duration: 0.5, ease: "power2.out" }, start - 0.2);
    tl.to(bar, { width: (v / MAX * 100) + "%", duration: 1.6, ease: "power3.out" }, start);
    tl.to(counter, {
      n: v, duration: 1.6, ease: "power3.out",
      onUpdate: () => { val.textContent = Math.round(counter.n) + "회"; }
    }, start);
  });

  window.__timelines["main"] = tl;
</script>
</body>
</html>
```

## 렌더 명령

```bash
npx hyperframes render --output ssh-bruteforce.mp4
```

- 결과물은 1920×1080, 10초 길이의 MP4입니다.
- 옵션 이름이 버전에 따라 다를 수 있으니, 오류가 나면 `npx hyperframes render --help`로 확인하세요.
- 한글 폰트(Noto Sans KR 등)가 시스템에 설치되어 있어야 글자가 깨지지 않습니다.