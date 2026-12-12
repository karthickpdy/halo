(() => {
  const BENCH = {
    pooled: {
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 47,  n: 300, pct: 15.7, lo: 12, hi: 20, inv: "7.82%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 68,  n: 300, pct: 22.7, lo: 18, hi: 28, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 118, n: 300, pct: 39.3, lo: 34, hi: 45, inv: "0.05%" },
        { key: "grpo",  name: "Expert Iteration + GRPO", sub: "114 confirmed RL groups", cups: 137, n: 300, pct: 45.7, lo: 40, hi: 51, inv: "0.02%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+30.0% [+23.7%, +36.3%]", sub: "2.9× trophies · +0.91 matches/cup" },
        { label: "Final vs Rules AI", val: "+23.0% [+16.3%, +29.3%]", sub: "2.0× trophies · +0.75 matches/cup" },
        { label: "Final vs SFT only", val: "+6.3% [+0.0%, +12.7%]", sub: "+19 trophies · +33 matches" },
      ],
    },
    unseen: {
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 24, n: 200, pct: 12.0, lo: 8, hi: 17, inv: "10.01%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 37, n: 200, pct: 18.5, lo: 14, hi: 24, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 68, n: 200, pct: 34.0, lo: 28, hi: 41, inv: "0.07%" },
        { key: "grpo",  name: "Expert Iteration + GRPO", sub: "zero-shot transfer", cups: 79, n: 200, pct: 39.5, lo: 33, hi: 46, inv: "0.04%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+27.5% [+20.0%, +35.0%]", sub: "3.3× trophies · +0.96 matches/cup" },
        { label: "Final vs Rules AI", val: "+21.0% [+13.0%, +28.5%]", sub: "2.1× trophies · +0.70 matches/cup" },
        { label: "Final vs SFT only", val: "+5.5% [-2.0%, +13.0%]", sub: "+11 trophies · +21 matches" },
      ],
    },
    IND: {
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 23, n: 100, pct: 23.0, lo: 16, hi: 32, inv: "3.44%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 31, n: 100, pct: 31.0, lo: 23, hi: 41, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 50, n: 100, pct: 50.0, lo: 40, hi: 60, inv: "0.00%" },
        { key: "grpo",  name: "Expert Iteration + GRPO", sub: "114 confirmed RL groups", cups: 58, n: 100, pct: 58.0, lo: 48, hi: 67, inv: "0.00%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+35.0% [+22.0%, +47.0%]", sub: "+0.81 matches/cup" },
        { label: "Final vs Rules AI", val: "+27.0% [+15.0%, +39.0%]", sub: "+0.86 matches/cup" },
        { label: "Final vs SFT only", val: "+8.0% [-4.0%, +20.0%]", sub: "+0.12 matches/cup" },
      ],
    },
    AUS: {
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 19, n: 100, pct: 19.0, lo: 12, hi: 28, inv: "12.72%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 19, n: 100, pct: 19.0, lo: 12, hi: 28, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 40, n: 100, pct: 40.0, lo: 31, hi: 50, inv: "0.00%" },
        { key: "grpo",  name: "Expert Iteration + GRPO", sub: "stat. sig. RL gain", cups: 53, n: 100, pct: 53.0, lo: 43, hi: 62, inv: "0.01%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+34.0% [+22.0%, +45.0%]", sub: "+1.02 matches/cup" },
        { label: "Final vs Rules AI", val: "+34.0% [+23.0%, +45.0%]", sub: "+1.10 matches/cup" },
        { label: "Final vs SFT only", val: "+13.0% [+1.0%, +25.0%]", sub: "stat. sig. lift on unseen team" },
      ],
    },
    SA: {
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 5,  n: 100, pct: 5.0,  lo: 2,  hi: 11, inv: "7.30%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 18, n: 100, pct: 18.0, lo: 12, hi: 27, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 28, n: 100, pct: 28.0, lo: 20, hi: 38, inv: "0.14%" },
        { key: "grpo",  name: "Expert Iteration + GRPO", sub: "higher match rate, half invalid", cups: 26, n: 100, pct: 26.0, lo: 18, hi: 35, inv: "0.06%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+21.0% [+12.0%, +30.0%]", sub: "+0.89 matches/cup" },
        { label: "Final vs Rules AI", val: "+8.0% [-3.0%, +19.0%]", sub: "+0.29 [+0.00, +0.59] matches/cup" },
        { label: "Final vs SFT only", val: "-2.0% [-12.0%, +7.0%]", sub: "+0.04 m/cup · invalid 0.14% -> 0.06%" },
      ],
    },
  };

  const TACTICS = [
    { team: "India", tag: "Seen in training", defField: [1.0, 9.4, 19.4], shortPlan: [8.3, 30.9, 23.0], attField: [38.8, 40.7, 33.6] },
    { team: "Australia", tag: "100% unseen", defField: [0.3, 12.0, 22.3], shortPlan: [5.2, 28.5, 19.9], attField: [40.2, 44.4, 38.3] },
    { team: "South Africa", tag: "100% unseen", defField: [0.4, 25.6, 37.0], shortPlan: [8.2, 18.3, 9.5], attField: [39.0, 32.6, 23.3] },
  ];

  // Tabs
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".tab-panel");
  const mainWrap = document.querySelector("main.wrap");
  function activateTab(id) {
    tabBtns.forEach(b => b.classList.toggle("active", b.dataset.tab === id));
    tabPanels.forEach(p => p.classList.toggle("active", p.id === "tab-" + id));
    if (mainWrap) mainWrap.classList.toggle("wide-mode", id === "replays" || id === "play");
    if (id === "play") {
      const f = document.getElementById("playFrame");
      if (f && !f.src) f.src = f.dataset.src;
    }
    if (id === "replays") {
      if (REPLAYS.length) {
        setTimeout(() => startAutoPlay(), 60);
      }
    } else {
      stopAutoPlay();
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  tabBtns.forEach(b => b.addEventListener("click", () => activateTab(b.dataset.tab)));
  document.querySelectorAll("[data-jump]").forEach(b => b.addEventListener("click", () => activateTab(b.dataset.jump)));

  // Benchmark bars
  function renderBenchmark(splitKey) {
    const s = BENCH[splitKey];
    const maxScale = 75;
    document.getElementById("benchmarkBars").innerHTML = s.rows.map(r => {
      const w = Math.min(100, (r.pct / maxScale) * 100);
      const loX = Math.min(100, (r.lo / maxScale) * 100);
      const hiX = Math.min(100, (r.hi / maxScale) * 100);
      const isWin = r.key === "grpo";
      return `
        <div class="bar-row ${isWin ? "is-winner" : ""}">
          <div class="bar-label">${r.name}<small>${r.sub}</small></div>
          <div class="bar-track">
            <div class="bar-fill ${r.key}" style="width:${w.toFixed(1)}%"></div>
            <div class="ci-whisker" style="left:${loX.toFixed(1)}%;width:${Math.max(0.5, hiX - loX).toFixed(1)}%" title="95% CI: ${r.lo}%-${r.hi}%"></div>
          </div>
          <div class="bar-num">${r.pct.toFixed(1)}% <small>${r.cups}/${r.n} · inv ${r.inv}</small></div>
        </div>
      `;
    }).join("");
    document.getElementById("pairedStrip").innerHTML = s.paired.map(p => `
      <div class="paired-item">
        <span class="p-lbl">${p.label}</span>
        <strong>${p.val}</strong>
        <span class="note">${p.sub}</span>
      </div>
    `).join("");
  }

  document.querySelectorAll("#splitPills .seg-btn").forEach(p => {
    p.addEventListener("click", () => {
      document.querySelectorAll("#splitPills .seg-btn").forEach(x => x.classList.remove("active"));
      p.classList.add("active");
      renderBenchmark(p.dataset.split);
    });
  });
  renderBenchmark("pooled");

  // Tactical Restraint
  function miniBlock(title, vals, colors, maxV) {
    const labels = ["Base", "SFT", "Final"];
    return `
      <div class="mini-metric">
        <div class="mini-metric-head"><span>${title}</span><span>${vals[1]}% &rarr; ${vals[2]}%</span></div>
        <div class="mini-bars">
          ${vals.map((v, i) => `
            <div class="mini-line">
              <span>${labels[i]}</span>
              <div class="mini-track"><div class="mini-fill" style="width:${Math.min(100, (v / maxV) * 100).toFixed(1)}%;background:${colors[i]}"></div></div>
              <span style="text-align:right">${v.toFixed(1)}%</span>
            </div>
          `).join("")}
        </div>
      </div>
    `;
  }
  document.getElementById("tacticGrid").innerHTML = TACTICS.map(t => `
    <div class="tactic-col">
      <div class="tactic-head"><h4>${t.team}</h4><span class="tactic-meta ${t.tag.includes("unseen") ? "unseen" : ""}">${t.tag}</span></div>
      ${miniBlock("Defensive field", t.defField, ["#a8b0ab", "#a66c26", "#1b4d3e"], 45)}
      ${miniBlock("Short-pitched plan", t.shortPlan, ["#a8b0ab", "#a66c26", "#355e7a"], 40)}
      ${miniBlock("Attacking field", t.attField, ["#a8b0ab", "#a66c26", "#1b4d3e"], 50)}
    </div>
  `).join("");

  // Full table
  const fullRows = [
    ["All 300 World Cups", "Base gpt-oss-20b", "47/300 (15.7% [12-20%])", "704/1200 (58.7%)", "7.82%", "—", "—", false],
    ["All 300 World Cups", "Hand-Written Rules AI", "68/300 (22.7% [18-28%])", "751/1222 (61.5%)", "0.00%", "—", "—", false],
    ["All 300 World Cups", "Expert Iteration (R2)", "118/300 (39.3% [34-45%])", "943/1316 (71.7%)", "0.05%", "+23.7% [+17.7, +29.7]", "+16.7% [+10.0, +23.3]", false],
    ["All 300 World Cups", "Expert Iteration + GRPO", "137/300 (45.7% [40-51%])", "976/1330 (73.4%)", "0.02%", "+30.0% [+23.7, +36.3]", "+23.0% [+16.3, +29.3]", true],
    ["India · seen (100)", "Expert Iteration + GRPO", "58/100 (58.0% [48-67%])", "373/461 (80.9%)", "0.00%", "+35.0% [+22.0, +47.0]", "+27.0% [+15.0, +39.0]", true],
    ["Australia · unseen (100)", "Expert Iteration + GRPO", "53/100 (53.0% [43-62%])", "355/461 (77.0%)", "0.01%", "+34.0% [+22.0, +45.0]", "+34.0% [+23.0, +45.0]", true],
    ["South Africa · unseen (100)", "Expert Iteration + GRPO", "26/100 (26.0% [18-35%])", "248/408 (60.8%)", "0.06%", "+21.0% [+12.0, +30.0]", "+8.0% [-3.0, +19.0]", true],
  ];
  document.getElementById("fullTableBody").innerHTML = fullRows.map(r => `
    <tr class="${r[7] ? "row-win" : ""}">
      <td>${r[0]}</td><td>${r[1]}</td><td>${r[2]}</td><td>${r[3]}</td><td>${r[4]}</td><td>${r[5]}</td><td>${r[6]}</td>
    </tr>
  `).join("");

  // ---------------- REPLAY STUDIO ----------------
  const KEY_MOMENTS = {
    ind_aus_6246: [
      {
        inn: 0, over: 10, tag: "Inn 1 · Over 10 · 14-run + 2-wkt swing",
        title: "Balanced pacing vs reckless attack",
        summary: "Base told both Rohit Sharma and Hardik Pandya to attack blindly and lost both stars in one over (5/2). Our trained captain kept Pandya and Shivam Dube balanced and scored 19/0."
      },
      {
        inn: 1, over: 1, tag: "Inn 2 · Over 1 · Double-wicket maiden",
        title: "Targeting the stumps with Bumrah",
        summary: "Defending 199, Base bowled Jasprit Bumrah on a generic mix plan (0/1). Our trained captain targeted the stumps with an attacking field and took two wickets without conceding a run (0/2)."
      },
      {
        inn: 1, over: 6, tag: "Inn 2 · Over 6 · Powerplay breakthrough",
        title: "Bringing back Bumrah vs part-timer",
        summary: "In the final over of the powerplay, Base handed the ball to part-timer Shivam Dube (4/0). Our captain brought back strike bowler Bumrah for a tight 2/1 breakthrough, sealing a 3-run thriller."
      }
    ],
    ind_wi_6285: [
      {
        inn: 0, over: 1, tag: "Inn 1 · Over 1 · Opening strike",
        title: "Opening the Final with Bumrah",
        summary: "In the World Cup Final, Base opened the bowling with spinner Axar Patel and conceded 10/0. Our captain gave the new ball to Bumrah (stumps + attacking field) and struck immediately for 4/1."
      },
      {
        inn: 0, over: 14, tag: "Inn 1 · Over 14 · Spin + defensive field",
        title: "Choking settled hitters in the middle",
        summary: "Against set West Indies batters, Base stayed with pace (Hardik Pandya, balanced field) and gave away 16/0. Our captain switched to spinner Axar Patel with a defensive field — cutting it in half to 8/0."
      },
      {
        inn: 1, over: 12, tag: "Inn 2 · Over 12 · Championship surge",
        title: "Timing the Hit Out switch",
        summary: "Chasing 173 for the trophy, Base stayed passive (Suryakumar Yadav & Dube balanced: 7/1). Our captain flipped both set batters to Hit Out — blasting 17/0 to win the Final with 3 balls left."
      }
    ],
    ind_sa_6221: [
      {
        inn: 0, over: 13, tag: "Inn 1 · Over 13 · Middle-over spin",
        title: "Controlling the turning track with Axar",
        summary: "Base conceded 12/0 with Kuldeep Yadav as South Africa rebuilt. Our captain turned to Axar Patel on the turning surface and squeezed them to just 3/0."
      },
      {
        inn: 0, over: 19, tag: "Inn 1 · Over 19 · Hunting the tail",
        title: "Short pace + attacking field vs tailenders",
        summary: "Base bowled Arshdeep Singh with a standard balanced field and conceded 11/0 to South Africa's lower order. Our captain brought on Bumrah (short + attacking field) for 1/1, bowling SA out for 93."
      },
      {
        inn: 1, over: 9, tag: "Inn 2 · Over 9 · Reading a low target",
        title: "Safe rotation beats blind attacking",
        summary: "Chasing only 94 on a tricky pitch, Base kept attacking and collapsed to 85 all out (2/1 in Over 9). Our captain told Rohit Sharma and Rishabh Pant to simply rotate strike — scoring 13/0 risk-free to win by 9 wickets."
      }
    ]
  };

  let REPLAYS = [];
  let curMatchIdx = 0;
  let curInnIdx = 0;
  let curOver = 10;
  let playTimer = null;
  let hawkBase = null;
  let hawkGrpo = null;

  function ensureHawkEyes() {
    if (!window.HawkEyePitch) return;
    const cb = document.getElementById("hawkBase");
    const cg = document.getElementById("hawkGrpo");
    if (cb && !hawkBase) hawkBase = new window.HawkEyePitch(cb, { label: "Base gpt-oss-20b" });
    if (cg && !hawkGrpo) hawkGrpo = new window.HawkEyePitch(cg, { label: "Trained Captain" });
  }

  function renderBallStrip(elId, balls) {
    const el = document.getElementById(elId);
    if (!el) return;
    if (!balls || !balls.length) {
      el.innerHTML = `<span style="font-size:11.5px;color:var(--muted);">No balls bowled in this over</span>`;
      return;
    }
    el.innerHTML = balls.map(b => {
      const o = String(b.o ?? b.outcome ?? "0");
      const r = Number(b.r ?? b.runs ?? 0);
      const w = Boolean(b.w ?? b.wicket ?? (o === "W"));
      let cls = "ball-pip";
      let txt = o === "0" ? "•" : o;
      if (w) { cls += " wkt"; txt = "W"; }
      else if (r >= 6 || o === "6") { cls += " six"; txt = "6"; }
      else if (r === 4 || o === "4") { cls += " four"; txt = "4"; }
      else if (o === "0") { cls += " dot"; }
      return `<span class="${cls}">${txt}</span>`;
    }).join("");
  }

  function renderHawkSplit(match) {
    ensureHawkEyes();
    if (!hawkBase || !hawkGrpo) return;
    const driveOne = (hawk, key, metaId, ballsId) => {
      const data = match.captains[key];
      const inn = data.innings[curInnIdx];
      const wList = (inn && inn.worm) || [];
      const ovObj = wList.find(w => w.over === curOver);
      const humanBatting = inn && inn.batting === match.team;
      let field = "balanced", plan = "mix";
      if (!humanBatting) {
        const call = (data.bowling_calls || []).find(d => d.over === curOver && d.valid && d.action);
        if (call) { field = call.action.field || "balanced"; plan = call.action.plan || "mix"; }
      } else {
        field = "balanced";
        plan = "mix";
      }
      const metaEl = document.getElementById(metaId);
      if (metaEl) {
        metaEl.textContent = ovObj
          ? `Ov ${ovObj.over}: ${ovObj.runs}r/${ovObj.wickets}w (${ovObj.bowler})`
          : "Innings complete";
      }
      const balls = (ovObj && ovObj.balls) || [];
      renderBallStrip(ballsId, balls);
      hawk.setHeader(ovObj ? `${inn.batting} ${ovObj.score}/${ovObj.total_wickets} · ${ovObj.bowler}` : `${inn.batting} ${inn.runs}/${inn.wickets}`);
      hawk.playOver(balls, { field, plan });
    };
    driveOne(hawkBase, "base", "hawkBaseMeta", "hawkBaseBalls");
    driveOne(hawkGrpo, "grpo", "hawkGrpoMeta", "hawkGrpoBalls");
  }

  const OVER_MS = 4200;

  function restartProgressBar() {
    const fill = document.getElementById("playerProgressFill");
    if (!fill) return;
    fill.classList.remove("animating");
    void fill.offsetWidth;
    if (playTimer) fill.classList.add("animating");
  }

  function updatePlayerUI() {
    const bar = document.getElementById("playerBar");
    const btn = document.getElementById("autoPlayBtn");
    const txt = document.getElementById("playerStatusText");
    const playing = Boolean(playTimer);
    if (bar) bar.classList.toggle("is-playing", playing);
    if (btn) btn.innerHTML = playing ? "&#10074;&#10074; Pause" : "&#9654; Play";
    if (txt) txt.textContent = playing ? `Playing · Inn ${curInnIdx + 1} Ov ${curOver}` : `Paused · Inn ${curInnIdx + 1} Ov ${curOver}`;
  }

  function stopAutoPlay() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    updatePlayerUI();
    restartProgressBar();
    if (REPLAYS.length) {
      renderKeyMoments(REPLAYS[curMatchIdx]);
      renderOverGrid(REPLAYS[curMatchIdx]);
    }
  }

  function startAutoPlay() {
    if (!REPLAYS.length) return;
    if (playTimer) clearInterval(playTimer);
    playTimer = setInterval(() => {
      const replaysTab = document.getElementById("tab-replays");
      if (!replaysTab || !replaysTab.classList.contains("active")) {
        stopAutoPlay();
        return;
      }
      if (curOver < 20) {
        curOver += 1;
      } else if (curInnIdx === 0) {
        curInnIdx = 1;
        curOver = 1;
        document.querySelectorAll("#innPills .seg-btn").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
      } else {
        // Loop cleanly back to the match's opening turning point
        const firstKm = (KEY_MOMENTS[REPLAYS[curMatchIdx].id] || [{ inn: 0, over: 1 }])[0];
        curInnIdx = firstKm.inn;
        curOver = firstKm.over;
        document.querySelectorAll("#innPills .seg-btn").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
      }
      renderReplay();
      updatePlayerUI();
      restartProgressBar();
    }, OVER_MS);
    renderReplay();
    updatePlayerUI();
    restartProgressBar();
  }

  function renderKeyMoments(match) {
    const kms = KEY_MOMENTS[match.id] || [];
    const box = document.getElementById("keyMomentsBox");
    if (!box || !kms.length) return;
    const curPos = curInnIdx * 20 + curOver;
    const exactIdx = kms.findIndex(k => k.inn === curInnIdx && k.over === curOver);
    let activeIdx = exactIdx;
    if (activeIdx === -1) {
      // Keep the most recent chapter passed highlighted while playing through subsequent overs
      activeIdx = 0;
      kms.forEach((k, idx) => {
        if (k.inn * 20 + k.over <= curPos) activeIdx = idx;
      });
    }
    const activeKm = kms[activeIdx];
    const isExact = exactIdx !== -1;
    const isPlaying = Boolean(playTimer);
    const pillsHtml = kms.map((k, idx) => {
      const isCur = idx === activeIdx;
      const cls = `km-btn${isCur ? " active" : ""}${isCur && isPlaying ? " is-running" : ""}`;
      const livePill = isCur
        ? `<span class="km-live-tag">${isPlaying ? `● Playing · Ov ${curOver}` : (isExact ? "Viewing" : `At Ov ${curOver}`)}</span>`
        : "";
      return `
        <button class="${cls}" data-km="${idx}">
          <span class="km-idx">${idx + 1}</span>
          <span>
            <span class="km-tag-row"><small>${k.tag}</small>${livePill}</span>
            <strong>${k.title}</strong>
          </span>
        </button>
      `;
    }).join("");
    const spotHtml = isExact
      ? `<div class="km-note"><strong>Why this over mattered</strong>${activeKm.summary}</div>`
      : `<div class="km-note"><strong>Innings ${curInnIdx + 1}, Over ${curOver} (following Ch. ${activeIdx + 1})</strong>${activeKm.summary}</div>`;
    box.innerHTML = `<div class="km-pills">${pillsHtml}</div>${spotHtml}`;
    box.querySelectorAll("[data-km]").forEach(btn => {
      btn.addEventListener("click", () => {
        stopAutoPlay();
        const km = kms[Number(btn.dataset.km)];
        curInnIdx = km.inn;
        curOver = km.over;
        document.querySelectorAll("#innPills .seg-btn").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
        renderReplay();
      });
    });
  }

  function renderOverGrid(match) {
    const grid = document.getElementById("overGrid");
    if (!grid) return;
    const kms = KEY_MOMENTS[match.id] || [];
    const keyOvers = new Set(kms.filter(k => k.inn === curInnIdx).map(k => k.over));
    const isPlaying = Boolean(playTimer);
    let html = "";
    for (let ov = 1; ov <= 20; ov++) {
      const cls = `ov-cell${ov === curOver ? " active" : ""}${ov === curOver && isPlaying ? " is-live" : ""}${keyOvers.has(ov) ? " is-key" : ""}`;
      html += `<button class="${cls}" data-ov="${ov}" title="Over ${ov}${keyOvers.has(ov) ? " (Turning point)" : ""}">${ov}</button>`;
    }
    grid.innerHTML = html;
    grid.querySelectorAll("[data-ov]").forEach(btn => {
      btn.addEventListener("click", () => {
        stopAutoPlay();
        curOver = Number(btn.dataset.ov);
        renderReplay();
      });
    });
  }

  function formatDecisionChips(call, humanBatting) {
    if (!call) return `<div class="call-pills"><span class="call-chip" style="color:var(--muted);font-weight:500;">No call at Over ${curOver}</span></div>`;
    if (!call.valid) {
      return `
        <div class="call-pills"><span class="call-chip bad">Invalid fallback</span></div>
        <details class="raw-json-toggle"><summary>Inspect raw reply</summary><div class="call-box invalid">${String(call.reply + "\n" + (call.error || "")).replace(/</g, "&lt;")}</div></details>
      `;
    }
    const a = call.action || {};
    const chips = [];
    const cap = s => String(s || "").replace(/_/g, " ").replace(/^\w/, c => c.toUpperCase());
    if (humanBatting) {
      if (a.aggression && typeof a.aggression === "object") {
        Object.entries(a.aggression).forEach(([player, lvl]) => {
          const shortName = player.split(" ").slice(-1)[0];
          chips.push(`${shortName}: ${cap(lvl)}`);
        });
      } else {
        if (a.striker) chips.push(`Striker: ${cap(a.striker)}`);
        if (a.non_striker) chips.push(`Partner: ${cap(a.non_striker)}`);
        if (!chips.length) {
          Object.entries(a).forEach(([k, v]) => {
            if (typeof v === "object" && v !== null) {
              Object.entries(v).forEach(([sk, sv]) => chips.push(`${sk.split(" ").slice(-1)[0]}: ${cap(sv)}`));
            } else {
              chips.push(`${cap(k)}: ${cap(v)}`);
            }
          });
        }
      }
    } else {
      if (a.bowler) chips.push(a.bowler);
      if (a.plan) chips.push(`${cap(a.plan)} plan`);
      if (a.field) chips.push(`${cap(a.field)} field`);
    }
    const raw = JSON.stringify(a).replace(/</g, "&lt;");
    return `
      <div class="call-pills">${chips.map(ch => `<span class="call-chip">${ch}</span>`).join("")}</div>
      <details class="raw-json-toggle"><summary>Raw JSON</summary><div class="call-box">${raw}</div></details>
    `;
  }

  function renderWorm(match) {
    const svg = document.getElementById("wormSvg");
    const W = 900, H = 210, PL = 44, PR = 20, PT = 14, PB = 26;
    const series = [
      { key: "base",  color: "#9aa39e" },
      { key: "rules", color: "#355e7a" },
      { key: "grpo",  color: "#1b4d3e" },
    ];
    let maxRuns = 160;
    series.forEach(s => {
      const inn = match.captains[s.key].innings[curInnIdx];
      if (inn && inn.runs > maxRuns) maxRuns = inn.runs;
    });
    maxRuns = Math.ceil(maxRuns / 20) * 20;

    const xOf = ov => PL + (ov / 20) * (W - PL - PR);
    const yOf = r => H - PB - (r / maxRuns) * (H - PT - PB);

    let out = "";
    for (let g = 0; g <= 4; g++) {
      const rv = Math.round((maxRuns * g) / 4);
      const y = yOf(rv);
      out += `<line x1="${PL}" y1="${y}" x2="${W - PR}" y2="${y}" stroke="#ece8df" stroke-width="1"/>`;
      out += `<text x="${PL - 8}" y="${y + 4}" text-anchor="end" fill="#66706a" font-size="11" font-family="JetBrains Mono">${rv}</text>`;
    }
    for (let ov = 0; ov <= 20; ov += 5) {
      const x = xOf(ov);
      out += `<text x="${x}" y="${H - 6}" text-anchor="middle" fill="#66706a" font-size="11" font-family="JetBrains Mono">Ov ${ov}</text>`;
    }
    const cx = xOf(curOver);
    out += `<line x1="${cx}" y1="${PT}" x2="${cx}" y2="${H - PB}" stroke="#a66c26" stroke-width="1.25" stroke-dasharray="3 3"/>`;

    series.forEach(s => {
      const inn = match.captains[s.key].innings[curInnIdx];
      if (!inn) return;
      const pts = [[0, 0]];
      (inn.worm || []).forEach(w => { if (w.over <= curOver) pts.push([w.over, w.score]); });
      const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(p[0]).toFixed(1)},${yOf(p[1]).toFixed(1)}`).join(" ");
      out += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.key === "grpo" ? 2.8 : 1.9}" stroke-linecap="round" stroke-linejoin="round"/>`;
      const last = pts[pts.length - 1];
      out += `<circle cx="${xOf(last[0]).toFixed(1)}" cy="${yOf(last[1]).toFixed(1)}" r="${s.key === "grpo" ? 4.5 : 3.5}" fill="${s.color}"/>`;
      (inn.worm || []).forEach(w => {
        if (w.over <= curOver && w.wickets > 0) {
          out += `<circle cx="${xOf(w.over).toFixed(1)}" cy="${yOf(w.score).toFixed(1)}" r="3.2" fill="#9e3428" stroke="#ffffff" stroke-width="1"/>`;
        }
      });
    });

    svg.innerHTML = out;
    const grpoInn = match.captains.grpo.innings[curInnIdx];
    document.getElementById("wormNote").textContent =
      grpoInn ? `Innings ${curInnIdx + 1}: ${grpoInn.batting} batting vs ${grpoInn.bowling} (red dots = wickets)` : "";
  }

  function renderReplayCards(match) {
    const caps = [
      { key: "base",  cls: "base",  title: "Base gpt-oss-20b" },
      { key: "rules", cls: "rules", title: "Hand-Written Rules AI" },
      { key: "grpo",  cls: "grpo",  title: "Trained Captain (Final)" },
    ];
    document.getElementById("replayCompare").innerHTML = caps.map(c => {
      const data = match.captains[c.key];
      const inn = data.innings[curInnIdx];
      const humanBatting = inn && inn.batting === match.team;
      const wList = (inn && inn.worm) || [];
      const ovObj = wList.find(w => w.over === curOver) || wList[wList.length - 1];
      const scoreAtOver = ovObj ? `${ovObj.score}/${ovObj.total_wickets}` : `${inn.runs}/${inn.wickets}`;
      const ovDetail = ovObj ? `Over ${ovObj.over}: ${ovObj.runs} runs, ${ovObj.wickets} wkt (${ovObj.bowler})` : "Innings already finished";

      const calls = humanBatting ? data.batting_calls : data.bowling_calls;
      const call = calls.find(d => d.over === curOver);
      const callHtml = formatDecisionChips(call, humanBatting);
      const won = data.winner === match.team;
      const fc = data.field_counts;
      const pc = data.plan_counts;
      return `
        <div class="cap-card ${c.cls}">
          <div class="cap-top">
            <span class="cap-name">${c.title}</span>
            <span class="outcome-lbl ${won ? "win" : "loss"}">${won ? "Won" : "Lost"}</span>
          </div>
          <div class="cap-score">${inn.batting} ${scoreAtOver}</div>
          <div class="cap-result">Final: ${data.result}</div>
          <div class="cap-over-summary">${ovDetail}</div>
          ${callHtml}
          <div class="cap-foot">Fields: def ${fc.defensive} · bal ${fc.balanced} · att ${fc.attacking} | Plans: wide ${pc.wide} · stumps ${pc.stumps}</div>
        </div>
      `;
    }).join("");
  }

  function renderReplay() {
    if (!REPLAYS.length) return;
    const match = REPLAYS[curMatchIdx];
    document.getElementById("overDisplay").textContent = `Over ${curOver}`;
    document.getElementById("overSlider").value = String(curOver);
    document.getElementById("replayHeader").innerHTML = `
      <h3>${match.title}</h3>
      <p>${match.subtitle}</p>
    `;
    renderKeyMoments(match);
    renderOverGrid(match);
    renderHawkSplit(match);
    renderWorm(match);
    renderReplayCards(match);
    updatePlayerUI();
  }

  fetch("/space/data/replays.json")
    .then(r => r.json())
    .then(data => {
      REPLAYS = data;
      document.getElementById("replayPicker").innerHTML = REPLAYS.map((m, i) => `
        <button class="replay-tab ${i === 0 ? "active" : ""}" data-midx="${i}">
          <div class="replay-tab-top">
            <span class="replay-kicker">${m.badge}</span>
            <span class="flip-tag">Base Lost &rarr; Trained Won</span>
          </div>
          <h4>${m.team} vs ${m.opp}</h4>
          <p>${m.captains.grpo.result}</p>
        </button>
      `).join("");
      document.querySelectorAll(".replay-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          curMatchIdx = Number(btn.dataset.midx);
          const firstKm = (KEY_MOMENTS[REPLAYS[curMatchIdx].id] || [{ inn: 0, over: 10 }])[0];
          curInnIdx = firstKm.inn;
          curOver = firstKm.over;
          document.querySelectorAll(".replay-tab").forEach(x => x.classList.remove("active"));
          btn.classList.add("active");
          document.querySelectorAll("#innPills .seg-btn").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
          startAutoPlay();
        });
      });
      const initKm = (KEY_MOMENTS[REPLAYS[0].id] || [{ inn: 0, over: 10 }])[0];
      curInnIdx = initKm.inn;
      curOver = initKm.over;
      renderReplay();
      const replaysTab = document.getElementById("tab-replays");
      if (replaysTab && replaysTab.classList.contains("active")) startAutoPlay();
    });

  document.querySelectorAll("#innPills .seg-btn").forEach(p => {
    p.addEventListener("click", () => {
      stopAutoPlay();
      curInnIdx = Number(p.dataset.inn);
      document.querySelectorAll("#innPills .seg-btn").forEach(x => x.classList.remove("active"));
      p.classList.add("active");
      renderReplay();
    });
  });

  document.getElementById("overSlider").addEventListener("input", e => {
    stopAutoPlay();
    curOver = Number(e.target.value);
    renderReplay();
  });

  const prevOverBtn = document.getElementById("prevOverBtn");
  const nextOverBtn = document.getElementById("nextOverBtn");
  if (prevOverBtn) {
    prevOverBtn.addEventListener("click", () => {
      stopAutoPlay();
      curOver = curOver > 1 ? curOver - 1 : 20;
      renderReplay();
    });
  }
  if (nextOverBtn) {
    nextOverBtn.addEventListener("click", () => {
      stopAutoPlay();
      curOver = curOver < 20 ? curOver + 1 : 1;
      renderReplay();
    });
  }

  document.addEventListener("keydown", e => {
    const replaysTab = document.getElementById("tab-replays");
    if (!replaysTab || !replaysTab.classList.contains("active")) return;
    if (e.target && ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      stopAutoPlay();
      curOver = Math.max(1, curOver - 1);
      renderReplay();
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      stopAutoPlay();
      curOver = Math.min(20, curOver + 1);
      renderReplay();
    } else if (e.code === "Space") {
      e.preventDefault();
      if (playTimer) stopAutoPlay(); else startAutoPlay();
    }
  });

  const wormSvg = document.getElementById("wormSvg");
  if (wormSvg) {
    wormSvg.addEventListener("click", e => {
      const rect = wormSvg.getBoundingClientRect();
      const relX = (e.clientX - rect.left) / rect.width;
      const svgX = relX * 900;
      const frac = Math.max(0, Math.min(1, (svgX - 44) / (900 - 44 - 20)));
      stopAutoPlay();
      curOver = Math.max(1, Math.min(20, Math.round(frac * 20)));
      renderReplay();
    });
  }

  const replayBallsBtn = document.getElementById("replayBallsBtn");
  if (replayBallsBtn) {
    replayBallsBtn.addEventListener("click", () => {
      if (REPLAYS.length) renderHawkSplit(REPLAYS[curMatchIdx]);
    });
  }

  document.getElementById("autoPlayBtn").addEventListener("click", () => {
    if (playTimer) { stopAutoPlay(); return; }
    startAutoPlay();
  });

  // Active section highlight in Writeup sticky TOC
  const tocLinks = Array.from(document.querySelectorAll("#writeupToc a"));
  if (tocLinks.length) {
    const sections = tocLinks.map(a => document.querySelector(a.getAttribute("href"))).filter(Boolean);
    const updateToc = () => {
      const tab = document.getElementById("tab-writeup");
      if (!tab || !tab.classList.contains("active")) return;
      let activeId = sections[0] ? sections[0].id : "";
      for (const sec of sections) {
        if (sec.getBoundingClientRect().top <= 130) activeId = sec.id;
      }
      tocLinks.forEach(a => a.classList.toggle("active", a.getAttribute("href") === "#" + activeId));
    };
    window.addEventListener("scroll", updateToc, { passive: true });
    tocLinks.forEach(a => a.addEventListener("click", () => {
      tocLinks.forEach(x => x.classList.toggle("active", x === a));
    }));
  }
})();
