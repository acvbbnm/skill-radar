# 스킬 적용 (skills/hyperframes/SKILL.md)

과제: SSH 무차별 대입 탐지 결과(상위 3개 IP: 203.0.113.5 실패 142회, 198.51.100.7 실패 88회, 192.0.2.44 실패 31회)를 보여 주는 10초 길이 1920x1080 MP4 영상을 만들려 한다. 제목 장면(0~3초)과 막대 차트 장면(3~10초)으로 구성한다. 렌더 가능한 HTML 컴포지션 파일 내용과 렌더 명령을 제시하라.

아래 세 파일로 구성한 프로젝트입니다. 이 환경에서는 실제로 실행해 보지 못했으므로, 렌더 전에 `check` 로 검증하세요.

## 프로젝트 구조

```
ssh-report/
├─ index.html
└─ compositions/
   ├─ title.html
   └─ chart.html
```

## `index.html` (루트, 총 10초)

```html
<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
    html, body { margin: 0; background: #0b0f17; }
    #root { position: relative; width: 1920px; height: 1080px; overflow: hidden; }
    .scene { position: absolute; inset: 0; }
  </style>
</head>
<body>
  <div id="root"
       data-composition-id="main"
       data-start="0" data-duration="10"
       data-width="1920" data-height="1080">

    <div id="title" class="clip scene"
         data-composition-id="title"
         data-composition-src="compositions/title.html"
         data-start="0" data-duration="3"
         data-track-index="0" data-track-kind="graphics"></div>

    <div id="chart" class="clip scene"
         data-composition-id="chart"
         data-composition-src="compositions/chart.html"
         data-start="3" data-duration="7"
         data-track-index="0" data-track-kind="graphics"></div>
  </div>

  <script>
    window.__timelines = window.__timelines || {};
    const tl = gsap.timeline({ paused: true });
    window.__timelines["main"] = tl;
  </script>
</body>
</html>
```

## `compositions/title.html` (0~3초)

```html
<template id="title-template">
  <div id="root" data-composition-id="title" data-width="1920" data-height="1080">
    <style>
      #root { position: relative; width: 1920px; height: 1080px; background: #0b0f17;
              color: #fff; font-family: Inter, sans-serif; }
      #root .wrap { position: absolute; left: 192px; right: 192px; top: 108px; bottom: 108px;
                    display: flex; flex-direction: column; justify-content: center; gap: 28px; }
      #root .eyebrow { font-size: 32px; letter-spacing: 6px; color: #ff4d5e; font-weight: 700; }
      #root h1 { margin: 0; font-size: 104px; line-height: 1.15; font-weight: 800; }
      #root .sub { font-size: 40px; color: #9aa4b5; }
      #root .rule { width: 160px; height: 8px; background: #ff4d5e; transform-origin: left center; }
    </style>

    <div class="wrap" id="t-wrap">
      <div class="eyebrow" id="t-eyebrow">SECURITY REPORT</div>
      <div class="rule" id="t-rule"></div>
      <h1 id="t-title">SSH 무차별 대입<br>탐지 결과</h1>
      <div class="sub" id="t-sub">로그인 실패 상위 3개 IP</div>
    </div>

    <script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });
      tl.fromTo("#t-eyebrow", { autoAlpha: 0, y: 24 }, { autoAlpha: 1, y: 0, duration: 0.6, ease: "power3.out" }, 0.2)
        .fromTo("#t-rule", { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power3.out" }, 0.4)
        .fromTo("#t-title", { autoAlpha: 0, y: 40 }, { autoAlpha: 1, y: 0, duration: 0.8, ease: "power3.out" }, 0.6)
        .fromTo("#t-sub", { autoAlpha: 0, y: 24 }, { autoAlpha: 1, y: 0, duration: 0.6, ease: "power3.out" }, 1.2)
        .to("#t-wrap", { autoAlpha: 0, duration: 0.4, ease: "power2.in" }, 2.5);
      window.__timelines["title"] = tl;
    </script>
  </div>
</template>
```

## `compositions/chart.html` (3~10초)

막대 최대 길이를 1000px(=142회)로 두고 비율로 계산했습니다. 88회는 620px, 31회는 218px입니다.

```html
<template id="chart-template">
  <div id="root" data-composition-id="chart" data-width="1920" data-height="1080">
    <style>
      #root { position: relative; width: 1920px; height: 1080px; background: #0b0f17;
              color: #fff; font-family: Inter, sans-serif; }
      #root .wrap { position: absolute; left: 192px; right: 192px; top: 108px; bottom: 108px;
                    display: flex; flex-direction: column; justify-content: center; gap: 72px; }
      #root h2 { margin: 0; font-size: 64px; font-weight: 800; }
      #root h2 span { display: block; margin-top: 12px; font-size: 30px; font-weight: 500; color: #9aa4b5; }
      #root .row { display: flex; align-items: center; height: 88px; }
      #root .ip { width: 340px; font-size: 38px; font-weight: 600; font-variant-numeric: tabular-nums; }
      #root .track { width: 1000px; }
      #root .bar { height: 64px; border-radius: 8px; transform-origin: left center; }
      #root .b1 { width: 1000px; background: #ff4d5e; }
      #root .b2 { width: 620px;  background: #ff8a4d; }
      #root .b3 { width: 218px;  background: #ffc94d; }
      #root .count { width: 196px; padding-left: 24px; box-sizing: border-box;
                     font-size: 44px; font-weight: 800; font-variant-numeric: tabular-nums; }
    </style>

    <div class="wrap">
      <h2 id="c-title">IP별 SSH 로그인 실패 횟수<span>상위 3개 IP</span></h2>

      <div>
        <div class="row" id="r1">
          <div class="ip">203.0.113.5</div>
          <div class="track"><div class="bar b1" id="bar1"></div></div>
          <div class="count" id="n1">0회</div>
        </div>
        <div class="row" id="r2">
          <div class="ip">198.51.100.7</div>
          <div class="track"><div class="bar b2" id="bar2"></div></div>
          <div class="count" id="n2">0회</div>
        </div>
        <div class="row" id="r3">
          <div class="ip">192.0.2.44</div>
          <div class="track"><div class="bar b3" id="bar3"></div></div>
          <div class="count" id="n3">0회</div>
        </div>
      </div>
    </div>

    <script>
      window.__timelines = window.__timelines || {};
      const tl = gsap.timeline({ paused: true });

      tl.fromTo("#c-title", { autoAlpha: 0, y: 30 }, { autoAlpha: 1, y: 0, duration: 0.7, ease: "power3.out" }, 0.2);

      [["1", 142], ["2", 88], ["3", 31]].forEach(([k, v], i) => {
        const t = 1.0 + i * 0.35;
        const o = { v: 0 };
        const el = document.querySelector("#n" + k);
        tl.fromTo("#r" + k + " .ip", { autoAlpha: 0, x: -30 }, { autoAlpha: 1, x: 0, duration: 0.5, ease: "power3.out" }, t)
          .fromTo("#bar" + k, { scaleX: 0 }, { scaleX: 1, duration: 1.3, ease: "power3.out" }, t)
          .to(o, { v: v, duration: 1.3, ease: "power3.out",
                   onUpdate: () => { el.textContent = Math.round(o.v) + "회"; } }, t);
      });

      // 6.0초 이후 마지막 상태 유지 (7초 장면 끝까지)
      window.__timelines["chart"] = tl;
    </script>
  </div>
</template>
```

## 검증 및 렌더 명령

```bash
cd ssh-report
npx hyperframes check --json          # 오류 0개 확인
npx hyperframes render --output out/ssh-bruteforce.mp4
```

- 기본 출력은 1920×1080, 30fps이며 길이는 루트의 `data-duration="10"` 으로 정해집니다.
- 렌더에는 FFmpeg와 FFprobe가 필요합니다. `npx hyperframes doctor --json` 으로 확인할 수 있습니다.
- 프로젝트가 아직 없다면 `npx hyperframes init ssh-report --skip-skills --skill=hyperframes` 로 만든 뒤 위 파일로 덮어쓰면 됩니다.
- 번들 폰트 외의 글꼴을 쓰려면 `assets/fonts/` 에 파일을 두고 `@font-face` 로 지정해야 합니다. 위 코드는 Inter를 가정했으며, 번들 폰트 목록은 `references/format.md` 에서 확인하세요.
- CLI를 플러그인 방식으로 실행한다면 `npx hyperframes` 대신 `node <SKILLS>/hyperframes/scripts/plugin-cli.mjs` 를 사용하세요.