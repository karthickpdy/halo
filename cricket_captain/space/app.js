(() => {
  const BENCH = {
    pooled: {
      rows: [
        { key: "base",  name: "Base gpt-oss-20b", sub: "before training · T=0", cups: 47,  n: 300, pct: 15.7, lo: 12, hi: 20, inv: "7.82%" },
        { key: "rules", name: "Hand-Written Rules AI", sub: "tactical baseline engine", cups: 68,  n: 300, pct: 22.7, lo: 18, hi: 28, inv: "0.00%" },
        { key: "r2",    name: "Expert Iteration (R2)", sub: "search & distill SFT", cups: 118, n: 300, pct: 39.3, lo: 34, hi: 45, inv: "0.05%" },
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "114 confirmed RL groups", cups: 137, n: 300, pct: 45.7, lo: 40, hi: 51, inv: "0.02%" },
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
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "zero-shot transfer", cups: 79, n: 200, pct: 39.5, lo: 33, hi: 46, inv: "0.04%" },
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
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "114 confirmed RL groups", cups: 58, n: 100, pct: 58.0, lo: 48, hi: 67, inv: "0.00%" },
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
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "stat. sig. RL gain", cups: 53, n: 100, pct: 53.0, lo: 43, hi: 62, inv: "0.01%" },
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
        { key: "grpo",  name: "ExIt R2 + Clean GRPO", sub: "higher match rate, half invalid", cups: 26, n: 100, pct: 26.0, lo: 18, hi: 35, inv: "0.06%" },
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
      <div class="paired-item">
        <span>${p.label}:</span> <strong>${p.val}</strong>
        <span class="note">(${p.sub})</span>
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
    const labels = ["Base", "ExIt2", "Final"];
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
      <div class="tactic-head"><h4>${t.team}</h4><span class="tactic-meta">${t.tag}</span></div>
      ${miniBlock("Defensive field", t.defField, ["#a8b0ab", "#a66c26", "#1b4d3e"], 45)}
      ${miniBlock("Short-pitched plan", t.shortPlan, ["#a8b0ab", "#a66c26", "#355e7a"], 40)}
      ${miniBlock("Attacking field", t.attField, ["#a8b0ab", "#a66c26", "#1b4d3e"], 50)}
    </div>
  `).join("");

  // Full table
  const fullRows = [
    ["All 300 tests", "Base gpt-oss-20b", "47/300 (15.7% [12-20%])", "704/1200 (58.7%)", "7.82%", "—", "—", false],
    ["All 300 tests", "Hand-Written Rules AI", "68/300 (22.7% [18-28%])", "751/1222 (61.5%)", "0.00%", "—", "—", false],
    ["All 300 tests", "Expert Iteration (R2)", "118/300 (39.3% [34-45%])", "943/1316 (71.7%)", "0.05%", "+23.7% [+17.7, +29.7]", "+16.7% [+10.0, +23.3]", false],
    ["All 300 tests", "ExIt R2 + Clean GRPO", "137/300 (45.7% [40-51%])", "976/1330 (73.4%)", "0.02%", "+30.0% [+23.7, +36.3]", "+23.0% [+16.3, +29.3]", true],
    ["India · seen (100)", "ExIt R2 + Clean GRPO", "58/100 (58.0% [48-67%])", "373/461 (80.9%)", "0.00%", "+35.0% [+22.0, +47.0]", "+27.0% [+15.0, +39.0]", true],
    ["Australia · unseen (100)", "ExIt R2 + Clean GRPO", "53/100 (53.0% [43-62%])", "355/461 (77.0%)", "0.01%", "+34.0% [+22.0, +45.0]", "+34.0% [+23.0, +45.0]", true],
    ["South Africa · unseen (100)", "ExIt R2 + Clean GRPO", "26/100 (26.0% [18-35%])", "248/408 (60.8%)", "0.06%", "+21.0% [+12.0, +30.0]", "+8.0% [-3.0, +19.0]", true],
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
        inn: 0, over: 19, tag: "Inn 1 · Over 19 · Hunting the tail",
        title: "Short pace + attacking field vs tailenders",
        summary: "Base bowled Arshdeep Singh with a standard balanced field and conceded 11/0 to South Africa's lower order. Our captain brought on Bumrah (short + attacking field) for 1/1, bowling SA out for 93."
      },
      {
        inn: 1, over: 9, tag: "Inn 2 · Over 9 · Reading a low target",
        title: "Safe rotation beats blind attacking",
        summary: "Chasing only 94 on a tricky pitch, Base kept attacking and collapsed to 85 all out (2/1 in Over 9). Our captain told Rohit Sharma and Rishabh Pant to simply rotate strike — scoring 13/0 risk-free to win by 9 wickets."
      },
      {
        inn: 0, over: 13, tag: "Inn 1 · Over 13 · Middle-over spin",
        title: "Controlling the turning track with Axar",
        summary: "Base conceded 12/0 with Kuldeep Yadav as South Africa rebuilt. Our captain turned to Axar Patel on the turning surface and squeezed them to just 3/0."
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

  function renderHawkSplit(match) {
    ensureHawkEyes();
    if (!hawkBase || !hawkGrpo) return;
    const driveOne = (hawk, key, metaId) => {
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
      hawk.setHeader(ovObj ? `${inn.batting} ${ovObj.score}/${ovObj.total_wickets} · ${ovObj.bowler}` : `${inn.batting} ${inn.runs}/${inn.wickets}`);
      hawk.playOver((ovObj && ovObj.balls) || [], { field, plan });
    };
    driveOne(hawkBase, "base", "hawkBaseMeta");
    driveOne(hawkGrpo, "grpo", "hawkGrpoMeta");
  }

  function stopAutoPlay() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    const b = document.getElementById("autoPlayBtn");
    if (b) b.textContent = "Play over-by-over";
  }

  function renderKeyMoments(match) {
    const kms = KEY_MOMENTS[match.id] || [];
    const box = document.getElementById("keyMomentsBox");
    if (!box || !kms.length) return;
    const activeKm = kms.find(k => k.inn === curInnIdx && k.over === curOver);
    const pillsHtml = kms.map((k, idx) => `
      <button class="km-btn ${k.inn === curInnIdx && k.over === curOver ? "active" : ""}" data-km="${idx}">
        <small>${k.tag}</small>
        <strong>${k.title}</strong>
      </button>
    `).join("");
    const spotHtml = activeKm
      ? `<div class="km-note"><strong>Why this over mattered:</strong> ${activeKm.summary}</div>`
      : `<div class="km-note">Inspecting Innings ${curInnIdx + 1}, Over ${curOver}. Select any of the three key turning-point decisions above to jump straight to the calls that swung the match.</div>`;
    box.innerHTML = `<div class="km-heading">Key cricket decisions that swung this match</div><div class="km-pills">${pillsHtml}</div>${spotHtml}`;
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

  function renderWorm(match) {
    const svg = document.getElementById("wormSvg");
    const W = 900, H = 230, PL = 44, PR = 20, PT = 14, PB = 26;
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
      { key: "grpo",  cls: "grpo",  title: "Trained Captain (ExIt + GRPO)" },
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
      let callHtml = `<div class="call-box" style="color:var(--muted)">No call recorded at Over ${curOver}.</div>`;
      if (call) {
        const lbl = !call.valid
          ? "Invalid fallback"
          : humanBatting
            ? "Batting aggression call"
            : `${call.action.field} field · ${call.action.plan} plan`;
        const payload = call.valid ? JSON.stringify(call.action) : `${call.reply}\nError: ${call.error}`;
        callHtml = `
          <div class="call-label">${lbl}</div>
          <div class="call-box ${call.valid ? "" : "invalid"}">${payload.replace(/</g, "&lt;")}</div>
        `;
      }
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
    renderHawkSplit(match);
    renderWorm(match);
    renderReplayCards(match);
  }

  fetch("/space/data/replays.json")
    .then(r => r.json())
    .then(data => {
      REPLAYS = data;
      document.getElementById("replayPicker").innerHTML = REPLAYS.map((m, i) => `
        <button class="replay-tab ${i === 0 ? "active" : ""}" data-midx="${i}">
          <div class="replay-kicker">${m.badge}</div>
          <h4>${m.team} vs ${m.opp}</h4>
          <p>Trained AI: ${m.captains.grpo.result}</p>
        </button>
      `).join("");
      document.querySelectorAll(".replay-tab").forEach(btn => {
        btn.addEventListener("click", () => {
          stopAutoPlay();
          curMatchIdx = Number(btn.dataset.midx);
          const firstKm = (KEY_MOMENTS[REPLAYS[curMatchIdx].id] || [{ inn: 0, over: 10 }])[0];
          curInnIdx = firstKm.inn;
          curOver = firstKm.over;
          document.querySelectorAll(".replay-tab").forEach(x => x.classList.remove("active"));
          btn.classList.add("active");
          document.querySelectorAll("#innPills .seg-btn").forEach((x, idx) => x.classList.toggle("active", idx === curInnIdx));
          renderReplay();
        });
      });
      const initKm = (KEY_MOMENTS[REPLAYS[0].id] || [{ inn: 0, over: 10 }])[0];
      curInnIdx = initKm.inn;
      curOver = initKm.over;
      renderReplay();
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

  const replayBallsBtn = document.getElementById("replayBallsBtn");
  if (replayBallsBtn) {
    replayBallsBtn.addEventListener("click", () => {
      if (REPLAYS.length) renderHawkSplit(REPLAYS[curMatchIdx]);
    });
  }

  document.getElementById("autoPlayBtn").addEventListener("click", () => {
    if (playTimer) { stopAutoPlay(); return; }
    if (curOver >= 20) curOver = 1;
    document.getElementById("autoPlayBtn").textContent = "Pause";
    renderReplay();
    playTimer = setInterval(() => {
      curOver += 1;
      if (curOver > 20) { stopAutoPlay(); return; }
      renderReplay();
    }, 650);
  });
})();
