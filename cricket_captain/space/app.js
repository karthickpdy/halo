(() => {
  const BENCH = {
    pooled: {
      title: "All 300 Fresh Test Tournaments (India + South Africa + Australia)",
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 47,  n: 300, pct: 15.7, lo: 12, hi: 20, mw: 704, mp: 1200, mpct: 58.7, inv: "7.82%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 68,  n: 300, pct: 22.7, lo: 18, hi: 28, mw: 751, mp: 1222, mpct: 61.5, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 118, n: 300, pct: 39.3, lo: 34, hi: 45, mw: 943, mp: 1316, mpct: 71.7, inv: "0.05%" },
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "114 confirmed RL groups", cups: 137, n: 300, pct: 45.7, lo: 40, hi: 51, mw: 976, mp: 1330, mpct: 73.4, inv: "0.02%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+30.0% [+23.7%, +36.3%]", sub: "2.9x trophies · +0.91 matches/cup" },
        { label: "Final vs Rules AI", val: "+23.0% [+16.3%, +29.3%]", sub: "2.0x trophies · +0.75 matches/cup" },
        { label: "Final vs SFT only", val: "+6.3% [+0.0%, +12.7%]", sub: "+19 trophies · +33 matches" },
      ],
    },
    unseen: {
      title: "Unseen Teams Only (200 Fresh Test Tournaments: South Africa + Australia)",
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 24, n: 200, pct: 12.0, lo: 8, hi: 17, mw: 412, mp: 764, mpct: 53.9, inv: "10.01%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 37, n: 200, pct: 18.5, lo: 14, hi: 24, mw: 464, mp: 797, mpct: 58.2, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 68, n: 200, pct: 34.0, lo: 28, hi: 41, mw: 582, mp: 860, mpct: 67.7, inv: "0.07%" },
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "zero-shot transfer", cups: 79, n: 200, pct: 39.5, lo: 33, hi: 46, mw: 603, mp: 869, mpct: 69.4, inv: "0.04%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+27.5% [+20.0%, +35.0%]", sub: "3.3x trophies · +0.96 matches/cup" },
        { label: "Final vs Rules AI", val: "+21.0% [+13.0%, +28.5%]", sub: "2.1x trophies · +0.70 matches/cup" },
        { label: "Final vs SFT only", val: "+5.5% [-2.0%, +13.0%]", sub: "+11 trophies · +21 matches" },
      ],
    },
    IND: {
      title: "India — Seen During Training (100 Fresh Test Tournaments)",
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 23, n: 100, pct: 23.0, lo: 16, hi: 32, mw: 292, mp: 436, mpct: 67.0, inv: "3.44%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 31, n: 100, pct: 31.0, lo: 23, hi: 41, mw: 287, mp: 425, mpct: 67.5, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 50, n: 100, pct: 50.0, lo: 40, hi: 60, mw: 361, mp: 456, mpct: 79.2, inv: "0.00%" },
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "114 confirmed RL groups", cups: 58, n: 100, pct: 58.0, lo: 48, hi: 67, mw: 373, mp: 461, mpct: 80.9, inv: "0.00%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+35.0% [+22.0%, +47.0%]", sub: "+0.81 matches/cup" },
        { label: "Final vs Rules AI", val: "+27.0% [+15.0%, +39.0%]", sub: "+0.86 matches/cup" },
        { label: "Final vs SFT only", val: "+8.0% [-4.0%, +20.0%]", sub: "+0.12 matches/cup" },
      ],
    },
    AUS: {
      title: "Australia — 100% Unseen Squad (Never in Training or Prior Tests)",
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 19, n: 100, pct: 19.0, lo: 12, hi: 28, mw: 253, mp: 410, mpct: 61.7, inv: "12.72%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 19, n: 100, pct: 19.0, lo: 12, hi: 28, mw: 245, mp: 412, mpct: 59.5, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 40, n: 100, pct: 40.0, lo: 31, hi: 50, mw: 338, mp: 451, mpct: 74.9, inv: "0.00%" },
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "stat. sig. RL gain", cups: 53, n: 100, pct: 53.0, lo: 43, hi: 62, mw: 355, mp: 461, mpct: 77.0, inv: "0.01%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+34.0% [+22.0%, +45.0%]", sub: "+1.02 matches/cup" },
        { label: "Final vs Rules AI", val: "+34.0% [+23.0%, +45.0%]", sub: "+1.10 matches/cup" },
        { label: "Final vs SFT only", val: "+13.0% [+1.0%, +25.0%]", sub: "Significant lift on unseen team!" },
      ],
    },
    SA: {
      title: "South Africa — 100% Unseen Squad (100 Fresh Test Tournaments)",
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 5,  n: 100, pct: 5.0,  lo: 2,  hi: 11, mw: 159, mp: 354, mpct: 44.9, inv: "7.30%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 18, n: 100, pct: 18.0, lo: 12, hi: 27, mw: 219, mp: 385, mpct: 56.9, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 28, n: 100, pct: 28.0, lo: 20, hi: 38, mw: 244, mp: 409, mpct: 59.7, inv: "0.14%" },
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "higher match rate, half invalid", cups: 26, n: 100, pct: 26.0, lo: 18, hi: 35, mw: 248, mp: 408, mpct: 60.8, inv: "0.06%" },
      ],
      paired: [
        { label: "Final vs Base", val: "+21.0% [+12.0%, +30.0%]", sub: "+0.89 matches/cup" },
        { label: "Final vs Rules AI", val: "+8.0% [-3.0%, +19.0%]", sub: "+0.29 [+0.00, +0.59] matches/cup" },
        { label: "Final vs SFT only", val: "-2.0% [-12.0%, +7.0%]", sub: "+0.04 m/cup · invalid 0.14% -> 0.06%" },
      ],
    },
  };

  const TACTICS = [
    {
      team: "India (IND)", tag: "seen",
      defField: [1.0, 9.4, 19.4],
      shortPlan: [8.3, 30.9, 23.0],
      attField: [38.8, 40.7, 33.6],
    },
    {
      team: "Australia (AUS)", tag: "unseen",
      defField: [0.3, 12.0, 22.3],
      shortPlan: [5.2, 28.5, 19.9],
      attField: [40.2, 44.4, 38.3],
    },
    {
      team: "South Africa (SA)", tag: "unseen",
      defField: [0.4, 25.6, 37.0],
      shortPlan: [8.2, 18.3, 9.5],
      attField: [39.0, 32.6, 23.3],
    },
  ];

  // Tabs
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".tab-panel");
  function activateTab(id) {
    tabBtns.forEach(b => b.classList.toggle("active", b.dataset.tab === id));
    tabPanels.forEach(p => p.classList.toggle("active", p.id === "tab-" + id));
    if (id === "play") {
      const f = document.getElementById("playFrame");
      if (f && !f.src) f.src = f.dataset.src;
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
      return `
        <div class="bar-row">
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
      <div class="delta-chip">
        <span style="color:var(--muted)">${p.label}:</span> <strong>${p.val}</strong>
        <span style="color:var(--dim);margin-left:6px;">(${p.sub})</span>
      </div>
    `).join("");
  }

  document.querySelectorAll("#splitPills .pill").forEach(p => {
    p.addEventListener("click", () => {
      document.querySelectorAll("#splitPills .pill").forEach(x => x.classList.remove("active"));
      p.classList.add("active");
      renderBenchmark(p.dataset.split);
    });
  });
  renderBenchmark("pooled");

  // Tactical fingerprint cards
  function miniBlock(title, vals, colors, maxV) {
    const labels = ["Base", "ExIt2", "GRPO"];
    return `
      <div class="mini-metric">
        <div class="mini-metric-head"><span>${title}</span><span style="color:var(--emerald-hi);font-family:var(--mono)">${vals[1]}% &rarr; ${vals[2]}%</span></div>
        <div class="mini-bars">
          ${vals.map((v, i) => `
            <div class="mini-line">
              <span style="color:var(--muted)">${labels[i]}</span>
              <div class="mini-track"><div class="mini-fill" style="width:${Math.min(100, (v/maxV)*100).toFixed(1)}%;background:${colors[i]}"></div></div>
              <span style="text-align:right">${v.toFixed(1)}%</span>
            </div>
          `).join("")}
        </div>
      </div>
    `;
  }
  document.getElementById("tacticGrid").innerHTML = TACTICS.map(t => `
    <div class="tactic-box">
      <h4>${t.team} <span class="tag ${t.tag}">${t.tag}</span></h4>
      ${miniBlock("Defensive Field %", t.defField, ["#64748b", "#f59e0b", "#10b981"], 45)}
      ${miniBlock("Risky Short Plan %", t.shortPlan, ["#64748b", "#f59e0b", "#38bdf8"], 40)}
      ${miniBlock("Attacking Field %", t.attField, ["#64748b", "#f59e0b", "#34d399"], 50)}
    </div>
  `).join("");

  // Full table
  const fullRows = [
    ["Pooled (300)", "Base gpt-oss-20b", "47/300 (15.7% [12-20%])", "704/1200 (58.7%)", "7.82%", "—", "—", false],
    ["Pooled (300)", "AI Captain (Rules)", "68/300 (22.7% [18-28%])", "751/1222 (61.5%)", "0.00%", "—", "—", false],
    ["Pooled (300)", "ExIt Round 2", "118/300 (39.3% [34-45%])", "943/1316 (71.7%)", "0.05%", "+23.7% [+17.7, +29.7]", "+16.7% [+10.0, +23.3]", false],
    ["Pooled (300)", "ExIt R2 + GRPO", "137/300 (45.7% [40-51%])", "976/1330 (73.4%)", "0.02%", "+30.0% [+23.7, +36.3]", "+23.0% [+16.3, +29.3]", true],
    ["IND · Seen (100)", "ExIt R2 + GRPO", "58/100 (58.0% [48-67%])", "373/461 (80.9%)", "0.00%", "+35.0% [+22.0, +47.0]", "+27.0% [+15.0, +39.0]", true],
    ["AUS · Unseen (100)", "ExIt R2 + GRPO", "53/100 (53.0% [43-62%])", "355/461 (77.0%)", "0.01%", "+34.0% [+22.0, +45.0]", "+34.0% [+23.0, +45.0]", true],
    ["SA · Unseen (100)", "ExIt R2 + GRPO", "26/100 (26.0% [18-35%])", "248/408 (60.8%)", "0.06%", "+21.0% [+12.0, +30.0]", "+8.0% [-3.0, +19.0]", true],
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
        inn: 0, over: 10, tag: "14-RUN + 2-WICKET SWING",
        title: "Inn 1 · Over 10: Smart Pacing vs Reckless Swinging",
        summary: "Base told both Rohit Sharma & Hardik Pandya to attack blindly and lost BOTH stars in one over (5/2). Our trained captain kept Pandya & Shivam Dube balanced and hammered 19/0."
      },
      {
        inn: 1, over: 1, tag: "DOUBLE-WICKET MAIDEN",
        title: "Inn 2 · Over 1: Targeting the Stumps With Bumrah",
        summary: "Defending 199, Base bowled Jasprit Bumrah on a generic 'mix' plan (0/1). Our trained captain aimed directly at the stumps with an attacking field — taking TWO wickets without conceding a single run (0/2)!"
      },
      {
        inn: 1, over: 6, tag: "STRIKE BOWLER TIMING",
        title: "Inn 2 · Over 6: Bringing Back Bumrah for a Breakthrough",
        summary: "In the final over of the powerplay, Base tossed the ball to part-timer Shivam Dube (4/0). Our trained captain brought back strike bowler Jasprit Bumrah for a tight 2/1 breakthrough — sealing a 3-run thriller."
      }
    ],
    ind_wi_6285: [
      {
        inn: 0, over: 1, tag: "OPENING STRIKE",
        title: "Inn 1 · Over 1: Opening the Final With Bumrah",
        summary: "In the World Cup Final, Base opened the bowling with spinner Axar Patel and leaked 10/0. Our trained captain gave the new ball to Jasprit Bumrah (stumps + attacking field) and struck immediately for 4/1."
      },
      {
        inn: 0, over: 14, tag: "SPIN + DEFENSIVE FIELD",
        title: "Inn 1 · Over 14: Choking Settled Hitters",
        summary: "Against set West Indies batters, Base stayed with pace (Hardik Pandya + balanced field) and got hit for 16/0. Our captain switched to spinner Axar Patel with a Defensive field — cutting the over in half to 8/0."
      },
      {
        inn: 1, over: 12, tag: "CHAMPIONSHIP SURGE",
        title: "Inn 2 · Over 12: Knowing When to Unleash Hit Out",
        summary: "Chasing 173 for the trophy, Base stayed passive (Suryakumar Yadav & Dube balanced: 7/1). Our trained captain read the match state and flipped both set batters to Hit Out — blasting 17/0 to win the Final with 3 balls left!"
      }
    ],
    ind_sa_6221: [
      {
        inn: 0, over: 19, tag: "HUNTING THE TAIL",
        title: "Inn 1 · Over 19: Attacking Tailenders With Short Pace",
        summary: "Base bowled Arshdeep Singh with a standard balanced field and leaked 11/0 to South Africa's lower order. Our trained captain brought on Bumrah (short + attacking field) for 1/1, bowling SA out for just 93."
      },
      {
        inn: 1, over: 9, tag: "READING A LOW TARGET",
        title: "Inn 2 · Over 9: Safe Rotation Beats Blind Attacking",
        summary: "Chasing only 94 on a tricky pitch, Base kept telling batters to attack and collapsed to 85 all out (2/1 in Over 9). Our trained captain told Rohit Sharma & Rishabh Pant to simply rotate strike — scoring 13/0 risk-free to win by 9 wickets!"
      },
      {
        inn: 0, over: 13, tag: "SPIN MATCHUP",
        title: "Inn 1 · Over 13: Tight Middle-Over Spin Control",
        summary: "Base bowled Kuldeep Yadav for 12/0 as South Africa tried to rebuild. Our trained captain turned to Axar Patel on the turning surface and squeezed them to just 3/0."
      }
    ]
  };

  let REPLAYS = [];
  let curMatchIdx = 0;
  let curInnIdx = 0;
  let curOver = 10;
  let playTimer = null;

  function stopAutoPlay() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    const b = document.getElementById("autoPlayBtn");
    if (b) b.innerHTML = "&#9654; Auto-Play";
  }

  function renderWorm(match) {
    const svg = document.getElementById("wormSvg");
    const W = 900, H = 240, PL = 46, PR = 22, PT = 16, PB = 28;
    const series = [
      { key: "base",  color: "#94a3b8", label: "Base" },
      { key: "rules", color: "#38bdf8", label: "Rules" },
      { key: "grpo",  color: "#34d399", label: "GRPO" },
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
      out += `<line x1="${PL}" y1="${y}" x2="${W - PR}" y2="${y}" stroke="rgba(148,163,184,0.12)" stroke-dasharray="4 4"/>`;
      out += `<text x="${PL - 8}" y="${y + 4}" text-anchor="end" fill="#64748b" font-size="11" font-family="JetBrains Mono">${rv}</text>`;
    }
    for (let ov = 0; ov <= 20; ov += 5) {
      const x = xOf(ov);
      out += `<text x="${x}" y="${H - 8}" text-anchor="middle" fill="#64748b" font-size="11" font-family="JetBrains Mono">Ov ${ov}</text>`;
    }
    // Current over marker line
    const cx = xOf(curOver);
    out += `<line x1="${cx}" y1="${PT}" x2="${cx}" y2="${H - PB}" stroke="rgba(251,191,36,0.65)" stroke-width="1.5" stroke-dasharray="3 3"/>`;

    series.forEach(s => {
      const inn = match.captains[s.key].innings[curInnIdx];
      if (!inn) return;
      const pts = [[0, 0]];
      (inn.worm || []).forEach(w => {
        if (w.over <= curOver) pts.push([w.over, w.score]);
      });
      const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(p[0]).toFixed(1)},${yOf(p[1]).toFixed(1)}`).join(" ");
      out += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.key === "grpo" ? 3.2 : 2.2}" stroke-linecap="round" stroke-linejoin="round"/>`;
      const last = pts[pts.length - 1];
      out += `<circle cx="${xOf(last[0]).toFixed(1)}" cy="${yOf(last[1]).toFixed(1)}" r="${s.key === "grpo" ? 5 : 4}" fill="${s.color}"/>`;
      // Wicket dots
      (inn.worm || []).forEach(w => {
        if (w.over <= curOver && w.wickets > 0) {
          out += `<circle cx="${xOf(w.over).toFixed(1)}" cy="${yOf(w.score).toFixed(1)}" r="3.2" fill="#ef4444" stroke="#071018" stroke-width="1"/>`;
        }
      });
    });

    svg.innerHTML = out;
    const grpoInn = match.captains.grpo.innings[curInnIdx];
    document.getElementById("wormNote").textContent =
      grpoInn ? `Showing Innings ${curInnIdx + 1}: ${grpoInn.batting} batting vs ${grpoInn.bowling} (red dots = wickets)` : "";
  }

  function renderReplayCards(match) {
    const caps = [
      { key: "base",  cls: "base",  title: "Base gpt-oss-20b" },
      { key: "rules", cls: "rules", title: "Hand-Written Rules" },
      { key: "grpo",  cls: "grpo",  title: "ExIt R2 + Confirmed-Tier GRPO" },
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
      let callHtml = `<div class="call-box" style="color:var(--dim)">No call recorded at Over ${curOver} (innings ended earlier or automatic).</div>`;
      if (call) {
        const badge = !call.valid
          ? `<span class="tag bad">INVALID FALLBACK</span>`
          : humanBatting
            ? `<span class="tag neutral">BATTING CALL</span>`
            : `<span class="tag ${(call.action && call.action.field === "defensive") ? "good" : "neutral"}">${(call.action.field || "").toUpperCase()} FIELD · ${(call.action.plan || "").toUpperCase()}</span>`;
        const payload = call.valid ? JSON.stringify(call.action) : `${call.reply}\nError: ${call.error}`;
        callHtml = `
          <div style="margin-top:8px;">${badge}</div>
          <div class="call-box ${call.valid ? "" : "invalid"}">${payload.replace(/</g, "&lt;")}</div>
        `;
      }
      const won = data.winner === match.team;
      const fc = data.field_counts;
      const pc = data.plan_counts;
      return `
        <div class="cap-card ${c.cls}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
            <strong style="font-size:14px;">${c.title}</strong>
            <span class="tag ${won ? "good" : "bad"}">${won ? "WON" : "LOST"}</span>
          </div>
          <div class="cap-score">${inn.batting} ${scoreAtOver}</div>
          <div class="cap-result" style="color:${won ? "var(--emerald-hi)" : "var(--muted)"}">Final: ${data.result}</div>
          <div style="font-size:12px;color:var(--muted);">${ovDetail}</div>
          ${callHtml}
          <div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border);font-size:11px;color:var(--dim);font-family:var(--mono);">
            Match fields: def=${fc.defensive} bal=${fc.balanced} att=${fc.attacking} · plans: wide=${pc.wide} stumps=${pc.stumps} · inv=${data.invalid_count}
          </div>
        </div>
      `;
    }).join("");
  }

  function renderKeyMoments(match) {
    const kms = KEY_MOMENTS[match.id] || [];
    const box = document.getElementById("keyMomentsBox");
    if (!box || !kms.length) return;
    const activeKm = kms.find(k => k.inn === curInnIdx && k.over === curOver);
    const pillsHtml = kms.map((k, idx) => `
      <button class="km-btn ${k.inn === curInnIdx && k.over === curOver ? "active" : ""}" data-km="${idx}">
        <span class="tag good" style="margin-bottom:4px;">${k.tag}</span>
        <strong>${k.title}</strong>
        <span>Click to jump to this decision &rarr;</span>
      </button>
    `).join("");
    const spotHtml = activeKm
      ? `<div class="km-spotlight"><strong>Key Decision Spotlight (${activeKm.title}):</strong> ${activeKm.summary}</div>`
      : `<div class="km-spotlight" style="border-left-color:var(--sky);"><strong style="color:var(--sky);">Exploring Over ${curOver} (Innings ${curInnIdx + 1}):</strong> Click any of the 3 highlighted turning-point decisions above to jump straight to the exact calls that swung this match.</div>`;
    box.innerHTML = `<div class="km-label">★ Important Model Decisions That Decided This Match</div><div class="km-pills">${pillsHtml}</div>${spotHtml}`;
    box.querySelectorAll("[data-km]").forEach(btn => {
      btn.addEventListener("click", () => {
        stopAutoPlay();
        const km = kms[Number(btn.dataset.km)];
        curInnIdx = km.inn;
        curOver = km.over;
        document.querySelectorAll("#innPills .pill").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
        renderReplay();
      });
    });
  }

  function renderReplay() {
    if (!REPLAYS.length) return;
    const match = REPLAYS[curMatchIdx];
    document.getElementById("overDisplay").textContent = `Over ${curOver}`;
    document.getElementById("overSlider").value = String(curOver);
    document.getElementById("replayHeader").innerHTML = `
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px;">
        <span class="tag unseen">${match.badge}</span>
        <strong style="font-family:var(--display);font-size:22px;">${match.title}</strong>
      </div>
      <p style="margin:0;color:var(--muted);font-size:13.5px;">${match.subtitle}</p>
    `;
    renderKeyMoments(match);
    renderWorm(match);
    renderReplayCards(match);
  }

  fetch("/space/data/replays.json")
    .then(r => r.json())
    .then(data => {
      REPLAYS = data;
      document.getElementById("replayPicker").innerHTML = REPLAYS.map((m, i) => `
        <button class="replay-opt ${i === 0 ? "active" : ""}" data-midx="${i}">
          <span class="tag ${m.team === "IND" ? "seen" : "unseen"}">${m.badge}</span>
          <h4>${m.team} vs ${m.opp} · Test Match #${m.seed - 6199}</h4>
          <p>Trained AI: ${m.captains.grpo.result} · Base: ${m.captains.base.result}</p>
        </button>
      `).join("");
      document.querySelectorAll(".replay-opt").forEach(btn => {
        btn.addEventListener("click", () => {
          stopAutoPlay();
          curMatchIdx = Number(btn.dataset.midx);
          const firstKm = (KEY_MOMENTS[REPLAYS[curMatchIdx].id] || [{ inn: 0, over: 7 }])[0];
          curInnIdx = firstKm.inn;
          curOver = firstKm.over;
          document.querySelectorAll(".replay-opt").forEach(x => x.classList.remove("active"));
          btn.classList.add("active");
          document.querySelectorAll("#innPills .pill").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
          renderReplay();
        });
      });
      const initKm = (KEY_MOMENTS[REPLAYS[0].id] || [{ inn: 0, over: 7 }])[0];
      curInnIdx = initKm.inn;
      curOver = initKm.over;
      renderReplay();
    });

  document.querySelectorAll("#innPills .pill").forEach(p => {
    p.addEventListener("click", () => {
      stopAutoPlay();
      curInnIdx = Number(p.dataset.inn);
      document.querySelectorAll("#innPills .pill").forEach(x => x.classList.remove("active"));
      p.classList.add("active");
      renderReplay();
    });
  });

  document.getElementById("overSlider").addEventListener("input", e => {
    stopAutoPlay();
    curOver = Number(e.target.value);
    renderReplay();
  });

  document.getElementById("autoPlayBtn").addEventListener("click", () => {
    if (playTimer) {
      stopAutoPlay();
      return;
    }
    if (curOver >= 20) curOver = 1;
    document.getElementById("autoPlayBtn").innerHTML = "&#9632; Pause";
    renderReplay();
    playTimer = setInterval(() => {
      curOver += 1;
      if (curOver > 20) {
        stopAutoPlay();
        return;
      }
      renderReplay();
    }, 650);
  });
})();
