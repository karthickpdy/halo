"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NAME = {
  block: "Block", rotate: "Rotate", balanced: "Balanced", attack: "Attack", hit_out: "Hit out",
  stumps: "Stumps", wide: "Wide line", short: "Short", mix: "Mix",
  attacking: "Attacking", defensive: "Defensive",
  opener: "Opener", anchor: "Anchor", floater: "Floater", finisher: "Finisher", tail: "Tail",
};
const LEVELS = ["block", "rotate", "balanced", "attack", "hit_out"];
const STYLE_SHORT = { pace_r: "RA pace", pace_l: "LA pace", off: "Off-spin", leg: "Leg-spin", slo: "LA orthodox", lwr: "LA wrist" };
const DELAY = { 1: 1300, 2: 600, 4: 220 };

const S = {
  setup: null, xi: [], roles: {}, sel: null,
  game: null, events: [], nNotices: 0,
  playing: false, speed: 1, busy: false, chain: Promise.resolve(),
  callPick: null, callLevel: null, callTimer: null, tab: null, tabPicked: false,
};

// ---------- plumbing ----------

async function api(path, body) {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `request failed (${res.status})`);
  return data;
}
function serial(fn) {           // one request at a time, in order
  const run = S.chain.then(fn, fn);
  S.chain = run.catch(() => {});
  return run;
}
function toast(msg, error = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = error ? "error" : "";
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), error ? 5000 : 3500);
}
function show(id) {
  for (const s of ["home", "cup", "sheet", "toss", "match"]) $(s).hidden = s !== id;
  $("newBtn").hidden = id === "home";
  window.scrollTo(0, 0);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const pct = (x) => `${Math.round(100 * x)}%`;

function badges(p) {
  const hand = p.bat || p.hand;
  const b = hand === "L" ? ['<span class="badge lhb">Left-hander</span>'] : [];
  if (p.bowl) b.push(`<span class="badge ${p.spinner ? "spin" : ""}">${esc(STYLE_SHORT[p.bowl] || p.bowl)}</span>`);
  if (p.keeper) b.push('<span class="badge wk">Keeper</span>');
  return `<span class="badges">${b.join("")}</span>`;
}
function statLine(p) {
  const parts = [];
  if (p.bat_sr && p.balls_batted >= 60) parts.push(`Bats: strike rate ${Math.round(p.bat_sr)}, out every ${Math.round(p.bat_avg_balls)} balls`);
  if (p.bowl_econ) parts.push(`Bowls: ${p.bowl_econ.toFixed(1)} an over, wicket every ${Math.round(p.bowl_balls_per_wkt)} balls`);
  return parts.join(". ") || "Little recent data";
}

// ---------- home ----------

async function initHome() {
  const list = await api("/api/scenarios");
  const sc = list[0];
  S.scenario = sc;
  $("scenarioCard").innerHTML = `<h2>Just the final</h2><p>${esc(sc.title)}, ${esc(sc.subtitle.replace("T20 World Cup final 2024, ", ""))}.</p>
    <p class="hint">One match. The real final: ${esc(sc.real_result)}.</p>`;
}

// ---------- World Cup ----------

const cupTeam = (short) => (S.cup && S.cup.teams[short]) || null;
const teamName = (short) => (cupTeam(short) ? cupTeam(short).country : short);
const chip = (short) => {
  const t = cupTeam(short);
  return t ? `<span class="chip-team" style="background:${t.color};color:${t.ink}">${esc(t.short)}</span>`
    : `<span class="chip-team tbd" title="${esc(short)}">?</span>`;
};
const fmtDate = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const OUT_AT = { "Super 8": "India went out in the Super 8.", "Semi-final": "India lost in the semi-final.",
  "Final": "India lost the final.", "Champions": "" };

$("startCup").addEventListener("click", async () => {
  $("startCup").disabled = true;
  try {
    S.cup = await api("/api/cup/new", { seed: $("seed").value.trim() });
    S.lastXi = null;
    renderCup();
    show("cup");
  } catch (e) { toast(e.message, true); } finally { $("startCup").disabled = false; }
});

function cupOutcome(stage, won) {
  if (stage.startsWith("Group")) return won ? "Two points for India." : "No points for India from this one.";
  if (stage === "Final") return won ? "India are world champions." : "India lose the final.";
  return won ? "India are through to the final." : "India are out of the World Cup.";
}

async function backToCup() {
  try {
    S.cup = await api("/api/cup/state", { cup: S.cup.cup });
    closeOverlay();
    renderCup();
    show("cup");
  } catch (e) { toast(e.message, true); }
}

async function cupContinue(btn) {
  btn.disabled = true;
  try {
    const r = await api("/api/cup/next", { cup: S.cup.cup });
    S.cup = r.cup;
    if (!r.setup) { renderCup(); return; }
    openSheet(r.setup);
  } catch (e) { toast(e.message, true); btn.disabled = false; }
}

function renderCup() {
  const c = S.cup;
  $("subtitle").textContent = `${c.title}: Super 8, semi-finals and final`;
  const mine = c.fixtures.find((f) => !f.result && f.known && f.human);
  let next;
  if (c.finished) {
    const won = c.champion === c.human;
    next = `<div class="cup-banner ${won ? "won" : ""}">
      <h2>${won ? "India are world champions" : `${esc(teamName(c.champion))} won the World Cup`}</h2>
      <p>${won ? "You captained India through the Super 8, the semi-final and the final." : esc(OUT_AT[c.stage_reached])}</p>
      <button class="primary" id="cupNew">Start a new World Cup</button></div>`;
  } else if (!c.alive) {
    next = `<div class="cup-banner"><h2>India are out</h2><p>${esc(OUT_AT[c.stage_reached])} The rest of the tournament is still to play.</p>
      <button class="primary" id="cupGo">Play out the tournament</button></div>`;
  } else if (mine) {
    const before = c.fixtures.filter((f) => !f.result && c.fixtures.indexOf(f) < c.fixtures.indexOf(mine)).length;
    const opp = mine.a === c.human ? mine.b : mine.a;
    next = `<div class="next-card">
      <p class="hint">Your next match: ${esc(mine.stage)}, ${fmtDate(mine.date)}</p>
      <h2>${chip(c.human)} India v ${esc(teamName(opp))} ${chip(opp)}</h2>
      <p>${esc(mine.venue)}. ${esc(mine.pitch[0].toUpperCase() + mine.pitch.slice(1))} pitch.</p>
      ${before ? `<p class="hint">${before} other match${before > 1 ? "es are" : " is"} played first.</p>` : ""}
      <button class="primary" id="cupGo">Pick your XI</button></div>`;
  } else {
    next = `<div class="cup-banner"><p>Waiting for the group to finish.</p><button class="primary" id="cupGo">Continue</button></div>`;
  }
  $("cupNext").innerHTML = next;
  const go = $("cupGo");
  if (go) go.addEventListener("click", () => cupContinue(go));
  const nw = $("cupNew");
  if (nw) nw.addEventListener("click", () => $("startCup").click());

  $("cupGroups").innerHTML = Object.entries(c.groups).map(([g, rows]) => {
    const done = c.fixtures.filter((f) => f.stage === g).every((f) => f.result);
    return `<section class="group"><h3>${esc(g)}</h3><table>
      <thead><tr><th>Team</th><th title="Played">P</th><th title="Won">W</th><th title="Lost">L</th><th title="Points">Pts</th><th title="Net run rate">NRR</th></tr></thead>
      <tbody>${rows.map((r, k) => `<tr class="${r.team === c.human ? "you" : ""} ${done && k < 2 ? "through" : ""}">
        <td>${chip(r.team)} ${esc(teamName(r.team))}</td><td>${r.p}</td><td>${r.w}</td><td>${r.l}</td><td><b>${r.pts}</b></td>
        <td>${r.p ? (r.nrr > 0 ? "+" : "") + r.nrr.toFixed(2) : "-"}</td></tr>`).join("")}</tbody></table>
      <p class="hint">${done ? "Top two go through to the semi-finals." : "Two points a win. Ties on points go to net run rate."}</p></section>`;
  }).join("");

  const ko = c.fixtures.filter((f) => !f.stage.startsWith("Group"));
  $("cupBracket").innerHTML = `<h3>Knockouts</h3>` + ko.map((f) => {
    const side = (t) => `<div class="ko-team ${f.result && f.result.winner === t ? "won" : ""} ${t === c.human ? "you" : ""}">
      ${chip(t)} <span>${esc(f.known ? teamName(t) : t)}</span><b>${f.result ? esc(f.result.scores[t] || "") : ""}</b></div>`;
    return `<div class="ko ${f.id === "final" ? "final" : ""}"><p class="hint">${esc(f.stage)}, ${fmtDate(f.date)}, ${esc(f.venue.split(", ").pop())}</p>
      ${side(f.a)}${side(f.b)}${f.result && f.result.super_over ? `<p class="hint">${esc(f.result.text)}</p>` : ""}</div>`;
  }).join("");

  $("cupFixtures").innerHTML = c.fixtures.map((f) => `<li class="${f.human ? "you" : ""}">
    <span class="when">${fmtDate(f.date)}</span>
    <span class="what">${chip(f.a)} ${chip(f.b)} <b>${esc(f.known ? `${teamName(f.a)} v ${teamName(f.b)}` : `${f.a} v ${f.b}`)}</b>
      <span class="hint">${esc(f.stage)}, ${esc(f.venue)}</span></span>
    <span class="res">${f.result ? `${esc(f.result.text)}<span class="real">${Object.entries(f.result.scores).map(([t, sc]) => `${esc(t)} ${esc(sc)}`).join(", ")}</span>` : '<span class="hint">To play</span>'}
      <span class="real">In 2024: ${esc(f.real)}</span></span></li>`).join("");
}

$("toSheet").addEventListener("click", async () => {
  $("toSheet").disabled = true;
  try {
    const cond = document.querySelector('input[name="cond"]:checked').value;
    S.cup = null;
    openSheet(await api("/api/lobby", { scenario: S.scenario.id, conditions: cond, seed: $("seed").value.trim() }));
  } catch (e) { toast(e.message, true); } finally { $("toSheet").disabled = false; }
});

function openSheet(setup) {
  S.setup = setup;
  const names = new Set(setup.you.players.map((p) => p.name));
  // In the World Cup, start from the XI you picked last time; otherwise the real XI or a suggestion.
  const last = S.lastXi && S.lastXi.every((n) => names.has(n)) ? S.lastXi : null;
  S.xi = [...(last || (setup.real_xi.length ? setup.real_xi : setup.suggested_xi))];
  S.roles = last ? { ...S.lastRoles } : {};
  S.sel = null;
  $("useReal").hidden = !setup.real_xi.length;
  $("subtitle").textContent = `${setup.title}: ${setup.subtitle}`;
  renderSheet();
  show("sheet");
  if (last) toast("Your XI from the last match. Check it suits this ground.");
}

// ---------- team sheet ----------

const player = (name) => S.setup.you.players.find((p) => p.name === name);
const roleOf = (name) => S.roles[name] || player(name).role;

function sheetProblems() {
  const picked = S.xi.map(player);
  const out = [];
  if (picked.length !== 11) out.push(`Pick ${11 - picked.length} more player${picked.length === 10 ? "" : "s"}`);
  if (!picked.some((p) => p.keeper)) out.push("Pick a wicketkeeper");
  const bowlers = picked.filter((p) => p.bowl).length;
  if (bowlers < 5) out.push(`Pick at least 5 bowlers to cover 20 overs (you have ${bowlers})`);
  return out;
}

function renderSheet() {
  const c = S.setup.conditions;
  $("condBar").innerHTML = `
    <div><b>${esc(c.venue)}</b>${esc(c.note)}</div>
    <div><b>Pitch: ${esc(c.pitch)}</b>${esc(c.pitch_text)}</div>
    <div><b>Dew: ${esc(c.dew)}</b>${esc(c.dew_text)}</div>
    <div><b>Opponent</b>${esc(S.setup.them.country)} pick their XI in secret</div>`;
  const rows = [];
  for (let i = 0; i < 11; i++) {
    const n = S.xi[i];
    if (!n) { rows.push(`<li class="empty"><span class="pos">${i + 1}</span><span>Empty: pick from the bench</span><span></span><span></span></li>`); continue; }
    const p = player(n);
    rows.push(`<li class="${S.sel === i ? "sel" : ""}" data-i="${i}">
      <span class="pos">${i + 1}</span>
      <span class="who" data-i="${i}" role="button" tabindex="0" aria-pressed="${S.sel === i}"><b>${esc(p.full)}</b>${badges(p)}<span class="stat">${esc(statLine(p))}</span></span>
      <select aria-label="Role for ${esc(p.full)}" data-role="${esc(n)}">${["opener", "anchor", "floater", "finisher", "tail"].map((r) =>
        `<option value="${r}" ${roleOf(n) === r ? "selected" : ""}>${NAME[r]}</option>`).join("")}</select>
      <span class="moves">
        <button class="icon" data-up="${i}" aria-label="Move ${esc(p.full)} up" ${i === 0 ? "disabled" : ""}>↑</button>
        <button class="icon" data-down="${i}" aria-label="Move ${esc(p.full)} down" ${i >= S.xi.length - 1 ? "disabled" : ""}>↓</button>
        <button class="icon" data-out="${i}" aria-label="Drop ${esc(p.full)}">✕</button>
      </span></li>`);
  }
  $("xiList").innerHTML = rows.join("");
  const picked = S.xi.map(player);
  const bowlers = picked.filter((p) => p.bowl);
  const spin = bowlers.filter((p) => p.spinner).length;
  const lefties = picked.slice(0, 7).filter((p) => p.bat === "L").length;
  const keeper = picked.some((p) => p.keeper);
  $("balance").innerHTML = `
    <span class="${keeper ? "ok" : "bad"}">${keeper ? "Keeper picked" : "No keeper"}</span>
    <span class="${bowlers.length >= 5 ? "ok" : "bad"}">${bowlers.length} bowling options (need 5)</span>
    <span>${spin} spin, ${bowlers.length - spin} pace</span>
    <span>${lefties} left-handers in the top 7</span>`;
  const bench = S.setup.you.players.filter((p) => !S.xi.includes(p.name));
  $("bench").innerHTML = bench.map((p) => `<li><button data-in="${esc(p.name)}"><b>${esc(p.full)}</b>${badges(p)}
    <span class="stat">${NAME[p.role]}. ${esc(statLine(p))}</span></button></li>`).join("");
  $("benchHint").textContent = S.xi.length < 11 ? "Tap a player to add them at the end of your order."
    : S.sel !== null ? `Tap a player to swap them in for ${player(S.xi[S.sel]).full}.` : "Select a player in your XI first, then tap a bench player to swap.";
  $("oppSummary").textContent = `${S.setup.them.country}'s squad of 15`;
  $("oppList").innerHTML = S.setup.them.players.map((p) => `<li><b>${esc(p.full)}</b>${badges(p)}<span class="stat">${esc(statLine(p))}</span></li>`).join("");
  const probs = sheetProblems();
  $("sheetProblem").textContent = probs.join(". ");
  $("toToss").disabled = probs.length > 0;
}

$("sheet").addEventListener("click", (e) => {
  const t = e.target.closest("[data-up],[data-down],[data-out],[data-in],.who");
  if (!t) return;
  if (t.dataset.up) { const i = +t.dataset.up; [S.xi[i - 1], S.xi[i]] = [S.xi[i], S.xi[i - 1]]; S.sel = i - 1; }
  else if (t.dataset.down) { const i = +t.dataset.down; [S.xi[i + 1], S.xi[i]] = [S.xi[i], S.xi[i + 1]]; S.sel = i + 1; }
  else if (t.dataset.out) { S.xi.splice(+t.dataset.out, 1); S.sel = null; }
  else if (t.dataset.in) {
    if (S.xi.length < 11) S.xi.push(t.dataset.in);
    else if (S.sel !== null) S.xi[S.sel] = t.dataset.in;
    else { toast("Select the player in your XI to swap out first"); return; }
  } else if (t.classList.contains("who")) { const i = +t.dataset.i; S.sel = S.sel === i ? null : i; }
  renderSheet();
});
$("sheet").addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.classList.contains("who")) e.target.click(); });
$("sheet").addEventListener("change", (e) => { if (e.target.dataset.role) S.roles[e.target.dataset.role] = e.target.value; });
$("useSuggested").addEventListener("click", () => { S.xi = [...S.setup.suggested_xi]; S.sel = null; renderSheet(); toast("Suggested XI for these conditions"); });
$("useReal").addEventListener("click", () => { S.xi = [...S.setup.real_xi]; S.sel = null; renderSheet(); toast("India's XI from the real final"); });
$("toToss").addEventListener("click", () => {
  $("tossTitle").textContent = "Call the toss";
  $("tossText").textContent = `Rohit Sharma walks out with ${S.setup.them.country}'s captain.`;
  $("tossActions").innerHTML = `<button class="primary" data-call="heads">Heads</button><button class="primary" data-call="tails">Tails</button>`;
  $("theirXi").hidden = true;
  $("coin").querySelector("span").textContent = "?";
  show("toss");
});

// ---------- toss ----------

$("tossActions").addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.call) {
    $("tossActions").querySelectorAll("button").forEach((x) => (x.disabled = true));
    try {
      const t = await api("/api/toss", { lobby: S.setup.lobby, xi: S.xi, roles: S.roles, call: b.dataset.call });
      S.lastXi = [...S.xi]; S.lastRoles = { ...S.roles };
      const coin = $("coin");
      coin.classList.remove("flip"); void coin.offsetWidth; coin.classList.add("flip");
      await sleep(matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1100);
      coin.querySelector("span").textContent = t.coin === "heads" ? "H" : "T";
      const them = S.setup.them.country;
      $("theirXi").innerHTML = `<h3>${esc(them)}'s XI</h3><ol>${t.their_xi.map((p) =>
        `<li>${esc(p.full)} <span class="hint">${p.bat === "L" ? "LHB" : "RHB"}${p.bowl_text ? `, ${esc(p.bowl_text)}` : ""}${p.keeper ? ", keeper" : ""}</span></li>`).join("")}</ol>`;
      $("theirXi").hidden = false;
      const c = S.setup.conditions;
      if (t.won) {
        $("tossTitle").textContent = `It's ${t.coin}. You won the toss`;
        $("tossText").textContent = c.dew === "heavy" ? "Heavy dew is forecast: chasing is easier once the ball gets wet."
          : `The ${c.pitch} pitch should get slower: setting a total is the usual choice here.`;
        $("tossActions").innerHTML = `<button class="primary" data-choice="bat">Bat first</button><button class="primary" data-choice="bowl">Bowl first</button>`;
      } else {
        $("tossTitle").textContent = `It's ${t.coin}. ${them} won the toss`;
        $("tossText").textContent = `${them} chose to ${t.ai_choice} first.`;
        $("tossActions").innerHTML = `<button class="primary" data-choice="">Start the match</button>`;
      }
    } catch (err) { toast(err.message, true); $("tossActions").querySelectorAll("button").forEach((x) => (x.disabled = false)); }
    return;
  }
  if ("choice" in b.dataset) {
    b.disabled = true;
    try {
      const s = await api("/api/start", { lobby: S.setup.lobby, choice: b.dataset.choice || null });
      S.events = []; S.nNotices = 0; S.playing = false; S.tabPicked = false; S.callPick = null;
      S.game = s;
      S.events.push(...s.events);
      show("match");
      render();
      toast("Press Play when you are ready. You can change plans at any time.");
    } catch (err) { toast(err.message, true); b.disabled = false; }
  }
});

// ---------- live loop ----------

function setPlaying(on) {
  S.playing = on;
  $("playBtn").textContent = on ? "Pause" : "Play";
  if (on) tick();
}
$("playBtn").addEventListener("click", () => setPlaying(!S.playing));
document.querySelectorAll('input[name="speed"]').forEach((r) => r.addEventListener("change", () => (S.speed = +r.value)));
$("overBtn").addEventListener("click", () => jump("over"));
$("callBtn").addEventListener("click", () => jump("call"));

async function tick() {
  if (!S.playing || S.busy || !S.game || S.game.call || S.game.result) return;
  S.busy = true;
  let overEnd = false;
  try {
    const s = await serial(() => api("/api/play", { id: S.game.id, balls: 1, since: S.events.length, notices_since: S.nNotices }));
    const last = s.events[s.events.length - 1];
    overEnd = !!last && last.ball === 6 && !["wd", "nb"].includes(last.outcome);
    receive(s, true);
  } catch (e) { toast(e.message, true); setPlaying(false); }
  S.busy = false;
  if (S.playing) setTimeout(tick, DELAY[S.speed] + (overEnd ? DELAY[S.speed] * 0.7 : 0));
}

async function jump(until) {
  if (!S.game || S.game.result || S.busy) return;
  if (S.game.call) { toast("Pick the next batter first"); return; }
  const was = S.playing;
  S.playing = false;
  S.busy = true;
  try {
    const s = await serial(() => api("/api/play", { id: S.game.id, until, since: S.events.length, notices_since: S.nNotices }));
    receive(s, false);
  } catch (e) { toast(e.message, true); }
  S.busy = false;
  if (was && !S.game.call && !S.game.result && S.game.stopped !== "innings") setPlaying(true);
  else $("playBtn").textContent = "Play";
}

function receive(s, animate) {
  const fresh = s.events.filter((e) => e.i >= S.events.length);
  S.events.push(...fresh);
  if (s.notices && s.notices.length) s.notices.forEach((n) => toast(n));
  S.nNotices = s.n_notices;
  S.game = s;
  render(animate ? fresh : []);
  if (s.stopped === "innings" && !s.result) { setPlaying(false); inningsBreak(); }
  else if (s.result) { setPlaying(false); matchOver(); }
  else if (s.call && S.playing) startCallTimer();
}

async function sendOrders(body) {
  try {
    const s = await serial(() => api("/api/orders", { id: S.game.id, since: S.events.length, notices_since: S.nNotices, ...body }));
    const fresh = s.events.filter((e) => e.i >= S.events.length);
    S.events.push(...fresh);
    S.game = s;
    render();
  } catch (e) { toast(e.message, true); }
}

// ---------- calls ----------

function startCallTimer() {
  clearInterval(S.callTimer);
  const total = Math.max(8000, 15000 / S.speed);
  const started = Date.now();
  S.callTimer = setInterval(() => {
    const bar = document.querySelector(".countdown div");
    const left = 1 - (Date.now() - started) / total;
    if (bar) bar.style.width = `${Math.max(0, 100 * left)}%`;
    if (left <= 0) { clearInterval(S.callTimer); sendIn(); }
  }, 100);
}
function holdCall() { clearInterval(S.callTimer); const bar = document.querySelector(".countdown"); if (bar) bar.hidden = true; }

async function sendIn() {
  const c = S.game.call;
  if (!c) return;
  clearInterval(S.callTimer);
  const pick = S.callPick || c.options[0].name;
  const opt = c.options.find((o) => o.name === pick);
  const level = S.callLevel || opt.preset || null;     // null: the batter stays on auto
  try {
    const s = await serial(() => api("/api/pick", { id: S.game.id, batter: pick, aggression: level, since: S.events.length, notices_since: S.nNotices }));
    S.callPick = null; S.callLevel = null;
    S.game = s;
    render();
    if (S.playing) tick();
  } catch (e) { toast(e.message, true); }
}

// ---------- rendering ----------

function teamColors(short) {
  const t = S.game.teams[short];
  document.documentElement.style.setProperty("--team", t.color);
  document.documentElement.style.setProperty("--team-ink", t.ink);
}
function ballToken(e, isNew) {
  const label = { W: "W", wd: "wd", nb: "nb", bye: "lb" }[e.outcome] ?? e.outcome;
  const cls = e.outcome === "4" ? "b4" : e.outcome === "6" ? "b6" : e.outcome === "W" ? "bW" : ["wd", "nb", "bye"].includes(e.outcome) ? "bx" : "";
  return `<span class="ball ${cls} ${isNew ? "new" : ""}" title="${esc(e.text || "")}">${esc(label === "0" ? "•" : label)}</span>`;
}

let HAWK = null;
let HAWK_OVER = -1;

function renderHawkEye(fresh = []) {
  const cvs = $("hawkEyeCanvas");
  if (!cvs || !window.HawkEyePitch || !S.game) return;
  if (!HAWK) HAWK = new window.HawkEyePitch(cvs);
  const g = S.game;
  const L = g.live;
  const bow = L && L.bowler;
  const ov = L ? L.over : -1;
  if (ov !== HAWK_OVER && ov >= 0) {
    HAWK_OVER = ov;
    HAWK.clearOver();
  }
  if (bow) {
    HAWK.setTactics(bow.field || "balanced", bow.plan || "mix");
    HAWK.setHeader(`${bow.full} bowling · Over ${ov + 1}`);
  }
  (fresh || []).forEach((e, idx) => {
    if (!e || e.outcome == null) return;
    HAWK.enqueueBall({
      outcome: String(e.outcome),
      runs: Number(e.runs || 0),
      wicket: String(e.outcome) === "W" || Boolean(e.wicket),
      plan: (bow && bow.plan) || "mix",
      seed: `live:${ov}:${g.this_over.length}:${idx}:${e.outcome}`,
    });
  });
}

function render(fresh = []) {
  if (!S.game) return;
  renderBoard(fresh);
  renderHawkEye(fresh);
  renderCall();
  renderControls();
  renderFeed();
  renderCharts();
  renderCards();
}

function renderBoard(fresh) {
  const g = S.game;
  const inn = g.innings[g.innings.length - 1];
  teamColors(inn.batting);
  $("bTeam").textContent = g.teams[inn.batting].name;
  $("bRuns").textContent = inn.runs;
  $("bWkts").textContent = inn.wickets;
  $("bOvers").textContent = inn.overs;
  $("thisOver").innerHTML = g.this_over.map((e, k) => ballToken(e, fresh.length > 0 && k === g.this_over.length - 1)).join("");
  let chase;
  if (g.result) chase = g.result;
  else if (inn.target) chase = `Need ${g.need} off ${g.balls_left} balls. Required rate ${g.rrr != null ? g.rrr.toFixed(2) : "-"}`;
  else chase = inn.legal ? `Run rate ${g.crr.toFixed(2)}. First innings` : "First innings";
  $("bChase").textContent = chase;
  const crease = (g.live && g.live.crease) || [];
  const bow = g.live && g.live.bowler;
  $("bPair").innerHTML = crease.map((b) => `<b>${esc(b.full)}</b> ${b.runs} (${b.balls})${b.on_strike ? " on strike" : ""}`).join(", ")
    + (bow && !bow.between_overs ? `. ${esc(bow.full)} bowling` : "");
  const wp = g.winprob;
  const p = wp.length ? wp[wp.length - 1].p : 0.5;
  $("pYou").textContent = pct(p);
  $("probFill").style.width = `${100 * p}%`;
  $("probBar").setAttribute("aria-label", `Your win chance ${pct(p)}`);
  const prev = wp.length > 1 ? wp[wp.length - 2].p : null;
  $("probCaption").textContent = prev === null ? "If both captains keep playing to plan" :
    (() => { const d = Math.abs(Math.round(100 * (p - prev))); return d === 0 ? "No change since the last over" : `${p >= prev ? "Up" : "Down"} ${d} point${d === 1 ? "" : "s"} since the last over`; })();
}

function levelButtons(name, current, auto, suggested) {
  return `<div class="seg-btns" role="group" aria-label="Aggression for ${esc(name)}">${LEVELS.map((l) =>
    `<button data-agg="${l}" data-bat="${esc(name)}" aria-pressed="${l === current}" class="${auto && l === suggested ? "auto-mark" : ""}">${NAME[l]}</button>`).join("")}</div>`;
}
function matchupClass(text) { return text.includes("bowler") ? "bowler" : text.includes("batter") ? "batter" : ""; }
function projText(b, level) {
  const p = b.projection && b.projection[level];
  return p ? `<b>${NAME[level]}</b>: about ${p.runs} runs an over against this bowler, ${pct(p.wicket)} chance of losing ${esc(b.short)} each over` : "";
}

function renderCall() {
  const g = S.game;
  const box = $("callBox");
  if (!g.call) { box.hidden = true; box.innerHTML = ""; return; }
  const c = g.call;
  const pick = S.callPick || c.options[0].name;
  const opt = c.options.find((o) => o.name === pick);
  const level = S.callLevel || opt.preset || opt.auto_level;
  box.hidden = false;
  box.innerHTML = `<div class="call">
    <div class="panel-head"><h2>Wicket! Who goes in next?</h2><p>${c.bowler ? `${esc(c.bowler)} (${esc(c.bowler_style)}) to bowl` : ""}</p></div>
    <p class="out">${esc(c.out)}</p>
    <div class="call-top-actions">
      <button class="primary" id="sendIn">Send in ${esc(opt.short)} &rarr;</button>
      <button class="ghost small" id="holdCall">Pause to think</button>
      ${S.playing ? '<span class="hint" style="margin:0;">Auto-selecting soon unless you click</span>' : '<span class="hint" style="margin:0;">Paused until you choose</span>'}
    </div>
    ${S.playing ? '<div class="countdown"><div></div></div>' : ''}
    <div class="setting"><div class="lbl">1. How should ${esc(opt.short)} start?</div>${levelButtons(opt.name, level, false, null)}</div>
    <div class="setting"><div class="lbl">2. Or pick a different batter</div>
      <div class="opts">${c.options.slice(0, 6).map((o, k) => `
        <button class="opt" data-pick="${esc(o.name)}" aria-pressed="${o.name === pick}">
          <span><b>${esc(o.full)}</b>${badges(o)}<br><small>${k === 0 ? "Next in order · " : ""}${NAME[o.role] || ""} · Matchup: ${esc(o.matchup || "neutral")}</small></span>
          <span>${o.projection ? `<b>${o.projection.runs}</b> <small>r/ov</small><br><small>${pct(o.projection.wicket)} out</small>` : ""}</span>
        </button>`).join("")}</div>
    </div></div>`;
  box.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", () => { holdCall(); S.callPick = b.dataset.pick; S.callLevel = null; renderCall(); holdCall(); }));
  box.querySelectorAll("[data-agg]").forEach((b) => b.addEventListener("click", () => { holdCall(); S.callLevel = b.dataset.agg; renderCall(); holdCall(); }));
  $("sendIn").addEventListener("click", sendIn);
  $("holdCall").addEventListener("click", holdCall);
}

function tacticLine(L, kind, key) {
  const t = L.tactics && L.tactics[kind] && L.tactics[kind][key];
  return t ? `<small class="proj">${t.runs} r, ${Math.round(100 * t.wicket)}%</small>` : "";
}

function renderControls() {
  const g = S.game;
  const box = $("controlBox");
  const L = g.live;
  if (!L) {
    const text = (g.cup && g.cup.result) || g.result;
    box.innerHTML = g.result ? `<div class="now-card"><b class="nm">${esc(text)}</b><p style="display:flex;gap:.6rem;flex-wrap:wrap">
      ${g.cup ? '<button class="primary" id="ctlCup">Back to the World Cup</button>' : ""}
      <button class="${g.cup ? "ghost" : "primary"}" id="openReport">See your captain's report</button></p></div>` : "";
    const r = $("openReport");
    if (r) r.addEventListener("click", showReport);
    if ($("ctlCup")) $("ctlCup").addEventListener("click", backToCup);
    return;
  }
  const bow = L.bowler;
  if (L.human_batting) {
    box.innerHTML = `
      <div class="panel-head"><h2>You're batting</h2><p>${L.phase}, over ${L.over + 1}${bow ? `. Facing ${esc(bow.full)}, ${esc(bow.style)}` : ""}</p></div>
      <div class="crease">${L.crease.map((b) => `
        <div class="bat-card ${b.on_strike ? "strike" : ""}">
          <div class="nm"><b>${esc(b.full)}</b><span class="score-sm">${b.runs} (${b.balls})</span></div>
          <div class="meta">${b.hand === "L" ? "Left" : "Right"}-hander · ${NAME[b.role] || ""} · ${esc(b.form)}${b.on_strike ? " · On strike" : ""}</div>
          ${levelButtons(b.name, b.aggression, b.auto, b.aggression)}
          <div class="proj" data-proj="${esc(b.name)}">${projText(b, b.aggression)}</div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:4px;flex-wrap:wrap;">
            <span class="matchup ${matchupClass(b.matchup || "")}" style="margin:0;">Matchup: ${esc(b.matchup || "neutral")}</span>
            <label class="autotoggle" style="margin:0;"><input type="checkbox" data-auto="${esc(b.name)}" ${b.auto ? "checked" : ""}> Auto</label>
          </div>
        </div>`).join("")}</div>
      <details class="drawer" style="margin-top:12px;">
        <summary>Upcoming Batting Order (click to reorder)</summary>
        <div class="drawer-body">
          <ol class="order">${(L.order || []).map((p, i, arr) => `<li>
            <span class="pos">${i === 0 ? "Next" : i + 1}</span>
            <span><b>${esc(p.full)}</b>${badges(p)}<span class="stat">${NAME[p.role] || ""}</span></span>
            <select data-preset="${esc(p.name)}" aria-label="Starting approach for ${esc(p.full)}">
              <option value="">Auto</option>${LEVELS.map((l) => `<option value="${l}" ${p.preset === l ? "selected" : ""}>${NAME[l]}</option>`).join("")}</select>
            <span class="moves"><button class="icon" data-oup="${i}" ${i === 0 ? "disabled" : ""} aria-label="Move ${esc(p.full)} up">↑</button><button class="icon" data-odown="${i}" ${i === arr.length - 1 ? "disabled" : ""} aria-label="Move ${esc(p.full)} down">↓</button></span>
          </li>`).join("") || "<li>Everyone has batted</li>"}</ol>
        </div>
      </details>`;
    box.querySelectorAll("[data-agg]").forEach((btn) => {
      btn.addEventListener("click", () => sendOrders({ aggression: { [btn.dataset.bat]: btn.dataset.agg } }));
      btn.addEventListener("mouseenter", () => {
        const b = L.crease.find((x) => x.name === btn.dataset.bat);
        const el = box.querySelector(`[data-proj="${CSS.escape(btn.dataset.bat)}"]`);
        if (b && el) el.innerHTML = projText(b, btn.dataset.agg);
      });
    });
    box.querySelectorAll("[data-auto]").forEach((cb) => cb.addEventListener("change", () => {
      const b = L.crease.find((x) => x.name === cb.dataset.auto);
      sendOrders({ aggression: { [cb.dataset.auto]: cb.checked ? null : b.aggression } });
    }));
    box.querySelectorAll("[data-preset]").forEach((sel) => sel.addEventListener("change", () => sendOrders({ aggression: { [sel.dataset.preset]: sel.value || null } })));
    const reorder = (i, j) => {
      const names = L.order.map((p) => p.name);
      [names[i], names[j]] = [names[j], names[i]];
      const inn = g.innings[g.innings.length - 1];
      sendOrders({ order: [...inn.batters.map((b) => b.name), ...names] });
    };
    box.querySelectorAll("[data-oup]").forEach((b) => b.addEventListener("click", () => reorder(+b.dataset.oup, +b.dataset.oup - 1)));
    box.querySelectorAll("[data-odown]").forEach((b) => b.addEventListener("click", () => reorder(+b.dataset.odown, +b.dataset.odown + 1)));
    return;
  }
  // bowling
  const nxt = L.next_over;
  const roster = L.roster || [];
  const planned = L.planned;
  const now = bow && !bow.between_overs ? bow : null;
  const shortOf = (who) => { const r = roster.find((x) => x.name === who); return r ? r.short : (who || "auto"); };
  box.innerHTML = `
    <div class="panel-head"><h2>You're bowling</h2><p>${L.phase}, over ${L.over + 1}</p></div>
    ${now ? `<div class="now-card">
      <div class="row"><b class="nm">${esc(now.full)}</b><span>${esc(now.style)}. ${esc(now.figures)}. ${esc(now.form)}</span></div>
      <div class="setting"><div class="lbl">Plan for ${esc(now.full)}</div><div class="seg-btns">${g.plans.map((p) =>
        `<button data-plan="${p}" title="${esc(g.plan_text[p])}" aria-pressed="${now.plan === p}">${NAME[p]}${tacticLine(L, "plans", p)}</button>`).join("")}</div>
        <p class="hint">${esc(g.plan_text[now.plan])}</p></div>
      <div class="setting"><div class="lbl">Field</div><div class="seg-btns">${g.fields.map((f) =>
        `<button data-field="${f}" title="${esc(g.field_text[f])}" aria-pressed="${now.field === f}">${NAME[f] || "Balanced"}${tacticLine(L, "fields", f)}</button>`).join("")}</div>
        <p class="hint">Under each option: runs expected this over, and the chance of a wicket.</p>
        <p class="hint">${esc(g.field_text[now.field])}</p></div>
    </div>` : ""}
    <div class="panel-head"><h3>Over ${nxt + 1}: who bowls?</h3><p>${L.crease.map((b) => `${esc(b.short)} ${b.hand === "L" ? "LHB" : "RHB"}, ${NAME[b.aggression].toLowerCase()}`).join("; ")}</p></div>
    <div class="roster">${roster.map((r) => `
      <button class="chip" data-next="${esc(r.name)}" aria-pressed="${planned === r.name}" ${r.status ? "disabled" : ""}>
        <b>${esc(r.short)}</b><span class="pips">${Array.from({ length: r.quota }, (_, k) => `<span class="pip ${k < r.used ? "used" : ""}"></span>`).join("")}</span>
        <span class="sub">${esc(r.style)}${r.figures ? `. ${esc(r.figures)}` : ""}</span>
        ${r.exp_runs != null ? `<span class="sub">About ${r.exp_runs} runs, ${pct(r.exp_wicket)} wicket vs this pair</span>` : ""}
        ${r.status ? `<span class="why">${esc(r.status)}</span>` : ""}
      </button>`).join("")}</div>
    <details class="drawer" style="margin-top:12px;">
      <summary>Full 20-Over Bowling Plan (tap an over to edit)</summary>
      <div class="drawer-body">
        <div class="strip">${L.plan_strip.map((c) => {
          const past = c.over < (now ? L.over : nxt);
          const current = now && c.over === L.over;
          const who = past || current ? (c.actual || (current ? now.name : null)) : c.bowler;
          return `<div class="cell ${past ? "past" : ""} ${c.over === nxt ? "next" : ""} ${c.conflict && !past ? "conflict" : ""}">
            <small>${c.over + 1}</small><span title="${esc(shortOf(who))}">${esc(shortOf(who).split(" ").pop().slice(0, 4))}</span>
            ${past || current ? "" : `<select data-cell="${c.over}" aria-label="Bowler for over ${c.over + 1}"><option value="">Auto</option>${roster.map((x) =>
              `<option value="${esc(x.name)}" ${x.name === c.bowler ? "selected" : ""}>${esc(x.full)}</option>`).join("")}</select>`}
          </div>`;
        }).join("")}</div>
        <div class="strip-foot"><span class="hint">${L.plan_strip.some((c) => c.conflict) ? "Red overs break a rule (same bowler twice in a row, or more than 4 overs). The AI steps in unless fixed." : "Your 20-over plan is legal."}</span>
          <button class="ghost small" id="replan">Fix remaining plan</button></div>
      </div>
    </details>`;
  box.querySelectorAll("[data-plan]").forEach((b) => b.addEventListener("click", () => sendOrders({ plan: { [now.name]: b.dataset.plan } })));
  box.querySelectorAll("[data-field]").forEach((b) => b.addEventListener("click", () => sendOrders({ field: { [now.name]: b.dataset.field } })));
  box.querySelectorAll("[data-next]").forEach((b) => b.addEventListener("click", () => sendOrders({ bowling_plan: { [nxt]: b.dataset.next } })));
  box.querySelectorAll("[data-cell]").forEach((s) => s.addEventListener("change", () => sendOrders({ bowling_plan: { [s.dataset.cell]: s.value || null } })));
  $("replan").addEventListener("click", () => sendOrders({ replan: true }));
}

function renderFeed() {
  const out = [];
  let prev = null;
  for (const e of S.events) {
    if (prev && (prev.innings !== e.innings || prev.over !== e.over)) {
      out.push(`<li class="over">End of over ${prev.over + 1}: ${prev.score}/${prev.wickets}</li>`);
      if (prev.innings !== e.innings) out.push(`<li class="over">Innings break</li>`);
    }
    const cls = e.outcome === "W" ? "W" : e.tags.includes("dropped") ? "dropped" : ["4", "6"].includes(e.outcome) ? "big" : "";
    out.push(`<li class="${cls}">${esc(e.text).replace(/(FOUR|SIX)/, "<b>$1</b>")} <span class="hint">${e.score}/${e.wickets}</span></li>`);
    prev = e;
  }
  $("feed").innerHTML = out.length ? out.reverse().join("") : '<li class="over">Press Play to start. Commentary appears here.</li>';
}

function renderCharts() {
  const g = S.game;
  const you = g.teams[g.human];
  const o1 = g.innings[0].overs_limit, o2 = g.innings[1] ? g.innings[1].overs_limit : o1;
  const W = 400, H = 140, L = 30, R = 8, T = 8, B = 18;
  const X = (x) => L + (W - L - R) * x / (o1 + o2);
  const Y = (p) => T + (H - T - B) * (1 - p);
  const pts = g.winprob.map((w) => [X(w.x), Y(w.p)]);
  let svg = `<rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="#16301F" opacity=".06"/>`;
  if (pts.length) {
    svg += `<path d="M${pts[0][0]},${Y(0)} ${pts.map((p) => `L${p[0]},${p[1]}`).join(" ")} L${pts[pts.length - 1][0]},${Y(0)} Z" fill="${you.color}" opacity=".3"/>`;
    svg += `<polyline points="${pts.map((p) => p.join(",")).join(" ")}" fill="none" stroke="${you.color}" stroke-width="2.2"/>`;
  }
  svg += `<line x1="${L}" x2="${W - R}" y1="${Y(.5)}" y2="${Y(.5)}" stroke="#16301F" stroke-dasharray="3 4" opacity=".45"/>`;
  svg += `<line x1="${X(o1)}" x2="${X(o1)}" y1="${T}" y2="${H - B}" stroke="#16301F" opacity=".3"/>`;
  svg += `<text x="${L - 4}" y="${Y(.5) + 4}" text-anchor="end" font-size="11" fill="#5D7064">50%</text>`;
  svg += `<text x="${L - 4}" y="${Y(1) + 9}" text-anchor="end" font-size="11" fill="#5D7064">100</text>`;
  const first = g.innings[0].batting;
  svg += `<text x="${X(o1 / 2)}" y="${H - 4}" text-anchor="middle" font-size="11" fill="#5D7064">${esc(first)} bat</text>`;
  svg += `<text x="${X(o1 + o2 / 2)}" y="${H - 4}" text-anchor="middle" font-size="11" fill="#5D7064">${esc(first === g.human ? g.ai : g.human)} chase</text>`;
  $("wpChart").innerHTML = svg;

  const H2 = 120, B2 = 16;
  const n = Math.max(o1, o2);
  const logs = g.innings.map((i) => i.overs_log);
  const max = Math.max(20, ...logs.flat().map((o) => o.runs));
  const slot = (W - L - R) / n;
  let m = "";
  logs.forEach((log, k) => {
    const col = g.teams[g.innings[k].batting].color;
    log.forEach((o) => {
      const h = (H2 - T - B2) * o.runs / max;
      const x = L + slot * (o.over - 1) + (k ? slot / 2 : 1);
      m += `<rect x="${x}" y="${H2 - B2 - h}" width="${slot / 2 - 1.5}" height="${h}" fill="${col}"><title>${esc(g.innings[k].batting)} over ${o.over}: ${o.runs} runs, ${o.wickets} wickets</title></rect>`;
      for (let w = 0; w < o.wickets; w++) m += `<circle cx="${x + slot / 4}" cy="${H2 - B2 - h - 5 - w * 8}" r="3.2" fill="#B3261E"/>`;
    });
  });
  for (let v = 0; v <= max; v += 10) m += `<text x="${L - 4}" y="${H2 - B2 - (H2 - T - B2) * v / max + 4}" text-anchor="end" font-size="10" fill="#5D7064">${v}</text>`;
  for (let o = 5; o <= n; o += 5) m += `<text x="${L + slot * (o - .5)}" y="${H2 - 3}" text-anchor="middle" font-size="10" fill="#5D7064">${o}</text>`;
  $("manChart").innerHTML = m;
}

function renderCards() {
  const g = S.game;
  if (!S.tabPicked || S.tab >= g.innings.length) S.tab = g.innings.length - 1;
  $("tabs").innerHTML = g.innings.map((i, k) => `<button class="tab" role="tab" aria-selected="${k === S.tab}" data-k="${k}">${esc(g.teams[i.batting].name)} ${i.runs}/${i.wickets}</button>`).join("");
  $("tabs").querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => { S.tab = +t.dataset.k; S.tabPicked = true; renderCards(); }));
  const i = g.innings[S.tab];
  const live = !g.result && S.tab === g.innings.length - 1;
  $("cardBox").innerHTML = `<div class="sc">
    <table><thead><tr><th>${esc(g.teams[i.batting].name)}</th><th></th><th>R</th><th>B</th><th>4s</th><th>6s</th><th>SR</th></tr></thead>
    <tbody>${i.batters.map((b) => `<tr class="${live && b.at_crease ? "live" : ""}"><td>${esc(b.full)}</td>
      <td class="how">${esc(b.dismissal || "not out")}</td><td>${b.runs}</td><td>${b.balls}</td><td>${b.fours}</td><td>${b.sixes}</td><td>${b.sr ?? "-"}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td>Extras</td><td></td><td>${i.extras}</td><td colspan="4"></td></tr>
      <tr><td>Total</td><td class="how">${i.overs} overs${i.target ? `, target ${i.target}` : ""}</td><td>${i.runs}/${i.wickets}</td><td colspan="4"></td></tr></tfoot></table>
    <div><table><thead><tr><th>Bowling</th><th>O</th><th>M</th><th>R</th><th>W</th><th>Econ</th></tr></thead>
      <tbody>${i.bowlers.map((b) => `<tr class="${live && b.bowling ? "live" : ""}"><td>${esc(b.full)}</td><td>${b.overs}</td><td>${b.maidens}</td><td>${b.runs}</td><td>${b.wickets}</td><td>${b.econ ?? "-"}</td></tr>`).join("")}</tbody></table>
      ${i.fow.length ? `<p class="fow">Fall of wickets: ${i.fow.map((f) => `${f.score}-${f.wicket} (${esc(f.full)}, ${f.over})`).join(", ")}</p>` : ""}
      ${i.yet_to_bat.length && !i.done ? `<p class="fow">Yet to bat: ${i.yet_to_bat.map((b) => esc(b.full)).join(", ")}</p>` : ""}
    </div></div>`;
}

// ---------- overlays ----------

function overlay(html) { $("overlayBox").innerHTML = html; $("overlay").hidden = false; const f = $("overlayBox").querySelector("button"); if (f) f.focus(); }
function closeOverlay() { $("overlay").hidden = true; }

function inningsBreak() {
  const g = S.game;
  const first = g.innings[0];
  const youBat = g.innings[1].batting === g.human;
  overlay(`<h2>Innings break</h2>
    <p>${esc(g.teams[first.batting].name)} made ${first.runs}/${first.wickets}. ${esc(g.teams[g.innings[1].batting].name)} need ${first.runs + 1} to win.</p>
    <p class="hint">${youBat ? "Check your batting order and how each batter should start before you go." : "Your bowling plan is ready: check it, then take the field."}</p>
    <button class="primary" id="goOn">${youBat ? "Start the chase" : "Take the field"}</button>`);
  $("goOn").addEventListener("click", () => { closeOverlay(); render(); });
}

function matchOver() {
  const g = S.game;
  const won = g.winner === g.human;
  if (g.cup) {
    const r = g.cup.result || g.result;
    const youWon = r.includes(`${teamName(g.human)} won`) || (won && !r.startsWith("Match tied"));
    overlay(`<h2>${esc(r)}</h2>
      <p>${esc(cupOutcome(g.cup.stage, youWon))} ${esc(g.real_result)}.</p>
      <div style="display:flex;gap:.6rem;flex-wrap:wrap"><button class="primary" id="goCup">Back to the World Cup</button>
      <button class="ghost" id="goReport">See your captain's report</button>
      <button class="ghost" id="closeOv">Look at the scorecard</button></div>`);
    $("goCup").addEventListener("click", backToCup);
  } else {
    overlay(`<h2>${esc(g.result)}</h2>
      <p>${won ? "You won the final." : g.winner === "tie" ? "A tie." : "Not this time."} The real final: ${esc(g.real_result)}.</p>
      <div style="display:flex;gap:.6rem;flex-wrap:wrap"><button class="primary" id="goReport">See your captain's report</button>
      <button class="ghost" id="closeOv">Look at the scorecard</button></div>`);
  }
  $("goReport").addEventListener("click", showReport);
  $("closeOv").addEventListener("click", closeOverlay);
}

async function showReport() {
  const wait = (p) => overlay(`<h2>Captain's report</h2>
    <p>Replaying the match from each of your decisions with every alternative, on the same luck ball for ball.</p>
    <div class="progress"><div style="width:${Math.round(100 * p)}%"></div></div>
    <p class="hint">${Math.round(100 * p)}% of your calls graded</p>`);
  wait(0);
  try {
    let r = await api("/api/report", { id: S.game.id });
    while (!r.ready) {
      wait(r.progress);
      await new Promise((ok) => setTimeout(ok, 700));
      r = await api("/api/report", { id: S.game.id });
    }
    renderReport(r);
  } catch (e) { toast(e.message, true); closeOverlay(); }
}

const pts = (x) => `${Math.max(1, Math.round(100 * x))} point${Math.round(100 * x) > 1 ? "s" : ""}`;
const VERDICT = { good: "Good call", costly: "Costly", close: "Too close to call",
  settled: "Match already settled", forced: "Only one option" };

function callLine(c) {
  if (c.verdict === "costly") {
    return `<li><b>${esc(c.label)}</b><br><span class="cost">Cost about ${pts(c.gain)}</span>:
      ${esc(c.alt)} gave ${pct(c.alt_value)}, your choice ${pct(c.chosen)}.</li>`;
  }
  if (c.verdict === "good") {
    return `<li><b>${esc(c.label)}</b><br><span class="gain">About ${pts(c.margin)} better</span>
      than ${esc(c.weak)}, the weakest option (${pct(c.chosen)} against ${pct(c.weak_value)}). No option was clearly better.</li>`;
  }
  return "";
}

function callRow(c) {
  let detail = "";
  if (c.verdict === "settled") {
    const p = c.chosen ?? c.live;
    detail = p != null ? `Your win chance was ${pct(p)} whatever you chose` : "";
  }
  else if (c.verdict === "close") detail = c.gain > 0
    ? `${esc(c.alt)} ${pct(c.alt_value)}, yours ${pct(c.chosen)}: inside the noise`
    : `Yours ${pct(c.chosen)}, no clear gap to the other options`;
  else if (c.verdict === "costly") detail = `${esc(c.alt)} was ${pts(c.gain)} better`;
  else if (c.verdict === "good") detail = `${pts(c.margin)} better than ${esc(c.weak)}`;
  return `<tr class="v-${c.verdict}"><td>${c.innings === 1 ? "1st" : "2nd"}</td><td>${esc(c.label)}</td>
    <td><span class="chip">${VERDICT[c.verdict]}</span></td><td>${detail}</td></tr>`;
}

function renderReport(r) {
  const k = r.counts;
  const mattered = k.good + k.costly;
  const summary = mattered
    ? `${mattered} of your ${r.n_calls} calls made a measurable difference.`
    : `None of your ${r.n_calls} calls made a measurable difference: every option was within a couple of points of the others.`;
  overlay(`<h2>Captain's report</h2>
    <p>${esc(r.result)}. ${summary}</p>
    <div class="bigstat">
      <div><b>${k.good}</b>good calls</div>
      <div><b>${k.costly}</b>costly calls</div>
      <div><b>${k.close}</b>too close to call</div>
      ${k.settled ? `<div><b>${k.settled}</b>after the match was settled</div>` : ""}
    </div>
    ${k.costly ? `<p>About <b>${pts(r.given_away)}</b> of win chance given away in total.</p>` : ""}
    <h3>Costliest calls</h3><ul class="calls">${r.costly_calls.map(callLine).join("") || "<li>None: no alternative was clearly better than what you chose.</li>"}</ul>
    <h3>Good calls</h3><ul class="calls">${r.good_calls.map(callLine).join("") || "<li>None stood out: where you chose, the options were close.</li>"}</ul>
    <details class="allcalls"><summary>All ${r.n_calls} calls</summary>
      <table class="calltable"><tbody>${r.calls.map(callRow).join("")}</tbody></table></details>
    <p class="hint">Each option was replayed ${r.rank_rollouts} times from the moment of the decision, every option meeting the same luck ball for ball. Your choice, the best and the weakest alternative were then replayed ${r.confirm_rollouts} times more on fresh luck. A call counts as good or costly only when the gap is over ${Math.round(100 * r.min_effect)} points and twice its noise. Calls made with the win chance under ${Math.round(100 * r.settled)}% or over ${100 - Math.round(100 * r.settled)}% are not graded.</p>
    <div style="display:flex;gap:.6rem;flex-wrap:wrap">${S.game.cup
      ? '<button class="primary" id="repCup">Back to the World Cup</button>'
      : '<button class="primary" onclick="location.reload()">Play again</button>'}<button class="ghost" id="closeRep">Close</button></div>`);
  $("closeRep").addEventListener("click", closeOverlay);
  if ($("repCup")) $("repCup").addEventListener("click", backToCup);
}

// ---------- keyboard ----------

document.addEventListener("keydown", (e) => {
  if ($("match").hidden || e.target.matches("input, select, textarea") || !$("overlay").hidden) return;
  if (e.code === "Space") { e.preventDefault(); if (S.game && !S.game.result) setPlaying(!S.playing); }
  const k = "12345".indexOf(e.key);
  const L = S.game && S.game.live;
  if (k >= 0 && L && L.human_batting) {
    const striker = L.crease.find((b) => b.on_strike);
    if (striker) sendOrders({ aggression: { [striker.name]: LEVELS[k] } });
  }
});
$("newBtn").addEventListener("click", () => location.reload());
initHome().catch((e) => toast(`Could not load: ${e.message}`, true));
