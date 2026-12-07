"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const INTENT_NAME = { defend: "Defend", normal: "Normal", attack: "Attack", all_out: "All out" };
const FIELD_NAME = { attacking: "Attacking", balanced: "Balanced", defensive: "Defensive" };

let presets = [];
let chosen = null;
let state = null;
let events = [];
let busy = false;
let tab = 0;
let pick = { bowler: null, field: null };

async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `request failed (${res.status})`);
  return data;
}

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 4000);
}

// ---------- setup ----------

async function loadPresets() {
  presets = await api("/api/presets");
  const list = $("presetList");
  list.innerHTML = presets.map((p) => `
    <button class="preset" role="radio" aria-checked="false" data-id="${p.id}">
      <strong>${esc(p.title)}</strong>
      <span>${esc(p.result)}</span>
      ${p.showcase ? '<span class="star"> Showcase</span>' : ""}
    </button>`).join("");
  list.querySelectorAll(".preset").forEach((b) => b.addEventListener("click", () => choosePreset(b.dataset.id)));
  choosePreset((presets.find((p) => p.showcase) || presets[0]).id);
}

function choosePreset(id) {
  chosen = presets.find((p) => p.id === id);
  document.querySelectorAll(".preset").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.id === id)));
  const sides = [...chosen.teams.map((t) => [t, t]), ["none", "Neither: watch"]];
  const prefer = chosen.teams.includes("CSK") ? "CSK" : chosen.teams[0];
  $("sideChoice").innerHTML = sides.map(([v, label]) =>
    `<label><input type="radio" name="side" value="${v}" ${v === prefer ? "checked" : ""}><span>${esc(label)}</span></label>`).join("");
}

async function start() {
  const human = document.querySelector('input[name="side"]:checked').value;
  const opponent = document.querySelector('input[name="opp"]:checked').value;
  busy = true;
  $("startBtn").disabled = true;
  try {
    const s = await api("/api/new", { preset: chosen.id, human, opponent, seed: $("seed").value.trim() });
    events = [];
    tab = 0;
    $("setup").hidden = true;
    $("game").hidden = false;
    $("newBtn").hidden = false;
    $("subtitle").textContent = `${s.title}, ${s.venue}. Real result: ${s.real_result}.`;
    await receive(s);
  } catch (e) {
    toast(e.message);
  } finally {
    busy = false;
    $("startBtn").disabled = false;
    render();
  }
}

async function act(action) {
  if (busy || !state) return;
  busy = true;
  renderCall();
  try {
    const s = await api("/api/act", { id: state.id, action, since: events.length });
    await receive(s, action.kind === "finish");
  } catch (e) {
    toast(e.message);
  } finally {
    busy = false;
    render();
  }
}

// ---------- receiving and animating ----------

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function receive(s, instant = false) {
  const fresh = s.events.filter((e) => e.i >= events.length);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const prev = state;
  state = s;
  pick = { bowler: null, field: s.pending && s.pending.suggested_field ? s.pending.suggested_field : null };
  if (instant || reduce || !prev || fresh.length > 30) {
    events.push(...fresh);
    render();
    return;
  }
  const delay = fresh.length > 14 ? 120 : 330;
  for (const e of fresh) {
    events.push(e);
    tickBoard(e);
    await sleep(delay);
  }
  render();
}

function teamOf(short) {
  return state.teams.find((t) => t.short === short);
}

function setTeamColors(short) {
  const t = teamOf(short);
  document.documentElement.style.setProperty("--team", t.color);
  document.documentElement.style.setProperty("--team-ink", t.ink);
}

function ballToken(e, isNew) {
  const label = { W: "W", wd: "wd", nb: "nb", bye: "1lb" }[e.outcome] ?? e.outcome;
  const cls = e.outcome === "4" ? "b4" : e.outcome === "6" ? "b6" : e.outcome === "W" ? "bW"
    : ["wd", "nb", "bye"].includes(e.outcome) ? "bx" : "";
  return `<span class="ball ${cls} ${isNew ? "new" : ""}" title="${esc(e.text || "")}">${esc(label === "0" ? "•" : label)}</span>`;
}

function tickBoard(e) {
  const inn = state.innings[e.innings - 1];
  setTeamColors(inn.batting);
  $("bTeam").textContent = teamOf(inn.batting).name;
  $("bRuns").textContent = e.score;
  $("bWkts").textContent = e.wickets;
  const legalBall = !["wd", "nb"].includes(e.outcome);
  $("bOvers").textContent = legalBall ? (e.ball === 6 ? `${e.over + 1}.0` : `${e.over}.${e.ball}`) : $("bOvers").textContent;
  const same = events.filter((x) => x.innings === e.innings && x.over === e.over);
  $("thisOver").innerHTML = same.map((x, k) => ballToken(x, k === same.length - 1)).join("");
  addFeed(e, true);
}

// ---------- rendering ----------

function render() {
  if (!state) return;
  renderBoard();
  renderCall();
  renderFeed();
  renderCharts();
  renderTabs();
}

function renderBoard() {
  const inn = state.innings[state.innings.length - 1];
  setTeamColors(inn.batting);
  $("bTeam").textContent = teamOf(inn.batting).name;
  $("bRuns").textContent = inn.runs;
  $("bWkts").textContent = inn.wickets;
  $("bOvers").textContent = inn.overs;
  $("thisOver").innerHTML = state.this_over.map((e) => ballToken(e, false)).join("");
  let chase = "";
  if (state.result) chase = state.result;
  else if (inn.target) chase = `Need ${state.need} off ${state.balls_left} balls. Required rate ${state.rrr != null ? state.rrr.toFixed(2) : "-"}`;
  else chase = inn.legal ? `Run rate ${state.crr.toFixed(2)}. First innings of ${inn.overs_limit} overs` : `First innings of ${inn.overs_limit} overs`;
  $("bChase").textContent = chase;
  const bat = (n) => {
    const b = inn.batters.find((x) => x.name === n);
    return b ? `<b>${esc(b.name)}</b> ${b.runs} (${b.balls})` : "";
  };
  $("bPair").innerHTML = state.result ? "" :
    `${bat(state.striker)}${state.striker ? " on strike" : ""}${state.non_striker ? `, ${bat(state.non_striker)}` : ""}` +
    (state.bowler ? `. ${esc(state.bowler)} bowling` : "");
  const a = teamOf(state.first);
  const b = state.teams.find((t) => t.short !== state.first);
  const wp = state.winprob[state.winprob.length - 1];
  const p = wp ? wp.p : 0.5;
  $("pA").textContent = `${a.short} ${Math.round(100 * p)}%`;
  $("pB").textContent = `${Math.round(100 * (1 - p))}% ${b.short}`;
  const bar = $("probBar");
  bar.style.setProperty("--a-color", a.color);
  bar.style.setProperty("--b-color", b.color);
  bar.setAttribute("aria-label", `${a.short} ${Math.round(100 * p)} percent, ${b.short} ${Math.round(100 * (1 - p))} percent`);
  $("probFill").style.width = `${100 * p}%`;
}

function pips(left, quota) {
  return `<span class="pips" aria-label="${left} of ${quota} overs left">${Array.from({ length: quota }, (_, k) =>
    `<span class="pip ${k < quota - left ? "used" : ""}"></span>`).join("")}</span>`;
}

function renderCall() {
  const box = $("callBox");
  if (!state) return;
  const p = state.pending;
  const dis = busy ? "disabled" : "";
  if (state.result) {
    const won = state.human && state.winner === state.human;
    box.innerHTML = `<div class="result">
      <h2>${esc(state.result)}</h2>
      <p>${state.human ? (won ? "Your side won." : state.winner === "tie" ? "Tied." : "Your side lost.") : "Simulation finished."}</p>
      <p>The real final: ${esc(state.real_result)}.</p>
      <div class="actions"><button class="primary" onclick="location.reload()">Play another</button></div></div>`;
    return;
  }
  if (!p) {
    box.innerHTML = `<div class="call-head"><h2>${state.human ? "Play is on" : "You are watching"}</h2>
      <p>${state.human ? "Waiting for the next decision" : "Both sides use the AI captain"}</p></div>
      <div class="actions">
        <button class="primary" ${dis} onclick="act({kind:'over'})">Play next over</button>
        <button class="ghost" ${dis} onclick="act({kind:'finish'})">Play to the end</button>
      </div>`;
    return;
  }
  const inn = state.innings[state.innings.length - 1];
  if (p.kind === "bowling") {
    const over = inn.legal / 6 + 1;
    box.innerHTML = `<div class="call-head"><h2>Who bowls over ${over}?</h2><p>${esc(teamOf(p.team).name)} in the field</p></div>
      <div class="options">${p.bowlers.map((b) => `
        <button class="opt" ${b.allowed && !busy ? "" : "disabled"} aria-pressed="${pick.bowler === b.name}" data-bowler="${esc(b.name)}">
          <span class="name">${esc(b.name)} ${pips(b.overs_left, b.quota)}</span>
          <span class="proj"><b>${b.exp_runs}</b><small>runs, ${Math.round(100 * b.exp_wicket)}% wkt</small></span>
          <span class="meta">${b.today ? `Today ${b.today}. ` : "Not bowled yet. "}Career economy ${b.career_econ ?? "n/a"}</span>
          ${b.reason ? `<span class="why">${esc(b.reason)}</span>` : ""}
        </button>`).join("")}</div>
      <p class="hint">Projection: this over against the current pair, normal batting, balanced field.</p>
      <div class="fieldrow"><div class="segmented" role="radiogroup" aria-label="Field setting">${p.fields.map((f) =>
        `<label title="${esc(f.text)}"><input type="radio" name="field" value="${f.id}" ${pick.field === f.id ? "checked" : ""} ${dis}><span>${FIELD_NAME[f.id]}</span></label>`).join("")}</div>
        <p class="hint" id="fieldHint">${esc((p.fields.find((f) => f.id === pick.field) || {}).text || "")}</p></div>
      <div class="actions">
        <button class="primary" id="bowlBtn" ${pick.bowler && !busy ? "" : "disabled"}>${pick.bowler ? `Bowl ${esc(pick.bowler)}` : "Pick a bowler"}</button>
        <button class="ghost" ${dis} onclick="act({kind:'auto'})">Let the AI captain choose</button>
      </div>`;
    box.querySelectorAll(".opt").forEach((o) => o.addEventListener("click", () => { pick.bowler = o.dataset.bowler; renderCall(); }));
    box.querySelectorAll('input[name="field"]').forEach((r) => r.addEventListener("change", () => { pick.field = r.value; renderCall(); }));
    const bb = $("bowlBtn");
    if (bb) bb.addEventListener("click", () => act({ kind: "decide", bowler: pick.bowler, field: pick.field || "balanced" }));
    return;
  }
  if (p.kind === "batting") {
    box.innerHTML = `<div class="call-head"><h2>How should ${esc(p.team)} bat this over?</h2>
      <p>${esc(p.bowler)} to bowl, ${FIELD_NAME[p.field].toLowerCase()} field</p></div>
      <div class="options">${p.intents.map((i) => `
        <button class="opt" ${dis} data-intent="${i.id}">
          <span class="name">${INTENT_NAME[i.id]}</span>
          <span class="proj"><b>${i.exp_runs}</b><small>runs, ${Math.round(100 * i.exp_wicket)}% wkt</small></span>
          <span class="meta">${esc(i.text)}</span>
        </button>`).join("")}</div>
      <p class="hint">Projection for this over against ${esc(p.bowler)}.</p>
      <div class="actions"><button class="ghost" ${dis} onclick="act({kind:'auto'})">Let the AI captain choose</button></div>`;
    box.querySelectorAll(".opt").forEach((o) => o.addEventListener("click", () => act({ kind: "decide", intent: o.dataset.intent })));
    return;
  }
  box.innerHTML = `<div class="call-head"><h2>Wicket. Who goes in?</h2><p>${inn.wickets} down, ${state.balls_left} balls left</p></div>
    <div class="options">${p.batters.map((b) => `
      <button class="opt" ${dis} data-batter="${esc(b.name)}">
        <span class="name">${esc(b.name)}</span>
        <span class="proj"><b>${b.bat_sr ?? "n/a"}</b><small>strike rate</small></span>
        <span class="meta">${b.balls_batted ? `${b.balls_batted} balls in the last four seasons, out every ${b.bat_balls_per_out} balls` : "Little or no IPL batting data"}</span>
      </button>`).join("")}</div>
    <div class="actions"><button class="ghost" ${dis} onclick="act({kind:'auto'})">Let the AI captain choose</button></div>`;
  box.querySelectorAll(".opt").forEach((o) => o.addEventListener("click", () => act({ kind: "decide", batter: o.dataset.batter })));
}

function feedItem(e) {
  const cls = e.outcome === "W" ? "W" : e.outcome === "4" ? "b4" : e.outcome === "6" ? "b6" : "";
  const text = esc(e.text).replace(/(FOUR|SIX)/, "<b>$1</b>");
  return `<li class="${cls}">${text} <span class="muted">(${e.score}/${e.wickets})</span></li>`;
}

function addFeed(e, prepend) {
  const feed = $("feed");
  const html = feedItem(e);
  if (prepend) feed.insertAdjacentHTML("afterbegin", html);
}

function renderFeed() {
  const out = [];
  let lastKey = null;
  for (const e of events) {
    const key = `${e.innings}-${e.over}`;
    if (key !== lastKey && lastKey !== null) {
      const prev = events[events.indexOf(e) - 1];
      out.push(`<li class="over">End of over ${prev.over + 1}: ${prev.score}/${prev.wickets}</li>`);
    }
    if (lastKey && e.innings !== Number(lastKey.split("-")[0])) {
      out.push(`<li class="over">Innings break. Target ${state.innings[1].target}</li>`);
    }
    lastKey = key;
    out.push(feedItem(e));
  }
  $("feed").innerHTML = out.length ? out.reverse().join("") : '<li class="over">Ball-by-ball commentary appears here once play starts.</li>';
}

function renderCharts() {
  const a = teamOf(state.first);
  const b = state.teams.find((t) => t.short !== state.first);
  const o1 = state.innings[0].overs_limit;
  const o2 = state.innings[1] ? state.innings[1].overs_limit : o1;
  const W = 400, H = 150, L = 30, R = 8, T = 8, B = 20;
  const X = (x) => L + (W - L - R) * x / (o1 + o2);
  const Y = (p) => T + (H - T - B) * (1 - p);
  const pts = state.winprob.map((w) => [X(w.x), Y(w.p)]);
  let svg = `<rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="${b.color}" opacity=".22"/>`;
  if (pts.length) {
    const area = `M${pts[0][0]},${Y(0)} ` + pts.map((p) => `L${p[0]},${p[1]}`).join(" ") + ` L${pts[pts.length - 1][0]},${Y(0)} Z`;
    svg += `<path d="${area}" fill="${a.color}" opacity=".45"/>`;
    svg += `<polyline points="${pts.map((p) => p.join(",")).join(" ")}" fill="none" stroke="#16301F" stroke-width="2"/>`;
  }
  svg += `<line x1="${L}" x2="${W - R}" y1="${Y(0.5)}" y2="${Y(0.5)}" stroke="#16301F" stroke-dasharray="3 4" opacity=".5"/>`;
  svg += `<line x1="${X(o1)}" x2="${X(o1)}" y1="${T}" y2="${H - B}" stroke="#16301F" opacity=".35"/>`;
  svg += `<text x="${L - 4}" y="${Y(0.5) + 4}" text-anchor="end" font-size="11" fill="#5D7064">50%</text>`;
  svg += `<text x="${L + 4}" y="${T + 13}" font-size="12" font-weight="600" fill="#16301F">${esc(b.short)} ahead above the line</text>`;
  svg += `<text x="${X(o1 / 2)}" y="${H - 5}" text-anchor="middle" font-size="11" fill="#5D7064">${esc(a.short)} bat</text>`;
  svg += `<text x="${X(o1 + o2 / 2)}" y="${H - 5}" text-anchor="middle" font-size="11" fill="#5D7064">${esc(b.short)} chase</text>`;
  $("wpChart").innerHTML = svg;

  const H2 = 130, B2 = 18;
  const n = Math.max(o1, o2);
  const logs = state.innings.map((i) => i.overs_log);
  const max = Math.max(20, ...logs.flat().map((o) => o.runs));
  const slot = (W - L - R) / n;
  let m = "";
  logs.forEach((log, k) => {
    const col = k === 0 ? a.color : b.color;
    log.forEach((o) => {
      const h = (H2 - T - B2) * o.runs / max;
      const x = L + slot * (o.over - 1) + (k ? slot / 2 : 1);
      m += `<rect x="${x}" y="${H2 - B2 - h}" width="${slot / 2 - 1.5}" height="${h}" fill="${col}" stroke="#16301F" stroke-width=".5"><title>${esc(state.innings[k].batting)} over ${o.over}: ${o.runs} runs, ${o.wickets} wkts</title></rect>`;
      for (let w = 0; w < o.wickets; w++) m += `<circle cx="${x + slot / 4}" cy="${H2 - B2 - h - 5 - w * 8}" r="3.2" fill="#B3261E"/>`;
    });
  });
  for (let v = 0; v <= max; v += 10) {
    const y = H2 - B2 - (H2 - T - B2) * v / max;
    m += `<text x="${L - 4}" y="${y + 4}" text-anchor="end" font-size="10" fill="#5D7064">${v}</text>`;
  }
  for (let o = 5; o <= n; o += 5) m += `<text x="${L + slot * (o - 0.5)}" y="${H2 - 4}" text-anchor="middle" font-size="10" fill="#5D7064">${o}</text>`;
  $("manChart").innerHTML = m;
}

function renderTabs() {
  const tabs = $("tabs");
  if (tab >= state.innings.length) tab = state.innings.length - 1;
  if (!renderTabs.userPicked) tab = state.innings.length - 1;
  tabs.innerHTML = state.innings.map((i, k) =>
    `<button class="tab" role="tab" aria-selected="${k === tab}" data-k="${k}">${esc(i.batting)} ${i.runs}/${i.wickets}</button>`).join("");
  tabs.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => { tab = Number(t.dataset.k); renderTabs.userPicked = true; renderTabs(); }));
  const i = state.innings[tab];
  const live = !state.result && tab === state.innings.length - 1;
  $("cardBox").innerHTML = `<div class="sc">
    <table><thead><tr><th>${esc(teamOf(i.batting).name)}</th><th></th><th>R</th><th>B</th><th>4s</th><th>6s</th><th>SR</th></tr></thead>
    <tbody>${i.batters.map((b) => `<tr class="${live && b.at_crease ? "live" : ""}"><td>${esc(b.name)}</td>
      <td class="how">${esc(b.dismissal || (b.at_crease || i.done ? "not out" : ""))}</td>
      <td>${b.runs}</td><td>${b.balls}</td><td>${b.fours}</td><td>${b.sixes}</td><td>${b.sr ?? "-"}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td>Extras</td><td></td><td>${i.extras}</td><td colspan="4"></td></tr>
      <tr><td>Total</td><td class="how">${i.overs} overs${i.target ? `, target ${i.target}` : ""}</td><td>${i.runs}/${i.wickets}</td><td colspan="4"></td></tr></tfoot></table>
    <div>
      <table><thead><tr><th>Bowling</th><th>O</th><th>M</th><th>R</th><th>W</th><th>Econ</th></tr></thead>
      <tbody>${i.bowlers.map((b) => `<tr class="${live && b.bowling ? "live" : ""}"><td>${esc(b.name)}</td><td>${b.overs}</td><td>${b.maidens}</td><td>${b.runs}</td><td>${b.wickets}</td><td>${b.econ ?? "-"}</td></tr>`).join("")}</tbody></table>
      ${i.fow.length ? `<p class="fow">Fall of wickets: ${i.fow.map((f) => `${f.score}-${f.wicket} (${esc(f.player)}, ${f.over})`).join(", ")}</p>` : ""}
      ${i.yet_to_bat.length && !i.done ? `<p class="fow">Yet to bat: ${i.yet_to_bat.map(esc).join(", ")}</p>` : ""}
    </div></div>`;
}

$("startBtn").addEventListener("click", start);
$("newBtn").addEventListener("click", () => location.reload());
loadPresets().catch((e) => toast(`Could not load matches: ${e.message}`));
