/**
 * Hawk-Eye 3D-Projected Cricket Stadium & Ball Trajectory Canvas Engine.
 * Pure vanilla JS + HTML5 Canvas (zero external dependencies).
 * Powers both the live playable Captain's Call game and the Space Match Replays.
 */
(function (global) {
  const FIELDS = {
    attacking: [
      [-6.5, 16.5], [-10.5, 15.0], [-15.5, 11.5], // 2 slips + gully
      [-18.0, 2.0], [-14.0, -14.0], [13.5, -13.5], // short cover, mid-off, mid-on
      [17.5, 7.5], [14.5, 22.0], [-25.0, 28.0],    // short sq leg, fine leg, third
    ],
    balanced: [
      [-7.0, 16.0], [-23.0, 4.0], [-16.0, -21.0],
      [16.0, -21.0], [24.0, 3.0], [22.0, 25.0],
      [-48.0, -14.0], [36.0, -48.0], [50.0, 14.0], // 3 boundary riders
    ],
    defensive: [
      [-24.0, 12.0], [-18.0, -19.0], [18.0, -19.0], [24.0, 12.0], // 4 ring savers
      [-55.0, -10.0], [-36.0, -52.0], [36.0, -52.0],              // deep cover, long-off, long-on
      [54.0, -8.0], [52.0, 22.0],                                  // deep mid-wicket, deep sq leg
    ],
  };

  function hashAngle(seedStr) {
    let h = 2166136261;
    for (let i = 0; i < seedStr.length; i++) {
      h ^= seedStr.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return ((h >>> 0) % 1000) / 1000;
  }

  class HawkEyePitch {
    constructor(canvas, opts = {}) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.field = opts.field || "balanced";
      this.plan = opts.plan || "mix";
      this.label = opts.label || "";
      this.sublabel = opts.sublabel || "";
      this.fielders = FIELDS[this.field].map(([x, y]) => ({ x, y }));
      this.targets = FIELDS[this.field].map(([x, y]) => ({ x, y }));
      this.trails = []; // wagon-wheel & pitch dots for current over
      this.activeBall = null;
      this.queue = [];
      this.stumpFlash = 0;
      this.callout = null; // { text, color, ttl }
      this.ballCounter = 0;
      this._raf = null;
      this._lastTs = 0;
      this._loop = this._loop.bind(this);
      this._start();
    }

    _start() {
      if (!this._raf) {
        this._lastTs = performance.now();
        this._raf = requestAnimationFrame(this._loop);
      }
    }

    destroy() {
      if (this._raf) cancelAnimationFrame(this._raf);
      this._raf = null;
    }

    setHeader(label, sublabel) {
      this.label = label || "";
      this.sublabel = sublabel || "";
    }

    setTactics(field, plan) {
      const f = FIELDS[field] ? field : "balanced";
      this.field = f;
      if (plan) this.plan = plan;
      this.targets = FIELDS[f].map(([x, y]) => ({ x, y }));
    }

    clearOver() {
      this.trails = [];
      this.queue = [];
      this.activeBall = null;
      this.callout = null;
      this.stumpFlash = 0;
    }

    enqueueBall(ball) {
      this.queue.push(ball);
    }

    playOver(balls, { field, plan } = {}) {
      this.clearOver();
      if (field || plan) this.setTactics(field || this.field, plan || this.plan);
      (balls || []).forEach((b, idx) => {
        this.queue.push({
          outcome: String(b.o ?? b.outcome ?? "0"),
          runs: Number(b.r ?? b.runs ?? 0),
          wicket: Boolean(b.w ?? b.wicket ?? (String(b.o ?? b.outcome) === "W")),
          plan: b.plan || this.plan,
          seed: `${this.label}:${idx}:${b.o ?? b.outcome}:${b.r ?? b.runs}`,
        });
      });
    }

    // True 3D perspective camera behind bowler's end, framed cleanly inside the viewport
    project(x, y, z, W, H) {
      const camY = -148;
      const camZ = 96;
      const tilt = 0.62;
      const dy = y - camY;
      const dz = z - camZ;
      const cosT = Math.cos(tilt);
      const sinT = Math.sin(tilt);
      const depth = dy * cosT - dz * sinT;
      const up = dy * sinT + dz * cosT;
      const fov = Math.min(W * 0.92, H * 1.18);
      const scale = fov / Math.max(40, depth);
      return {
        sx: W * 0.5 + x * scale,
        sy: H * 0.44 - up * scale,
        scale,
      };
    }

    _spawnNextBall() {
      const b = this.queue.shift();
      if (!b) return;
      this.ballCounter += 1;
      const plan = b.plan || this.plan || "mix";
      const h = hashAngle(b.seed || `${this.ballCounter}:${b.outcome}:${b.runs}`);
      // Bounce point on 22-yard pitch (y from -10 bowler to +10 batter)
      let bx = (h - 0.5) * 0.9;
      let by = 4.2 + (h - 0.5) * 2.4;
      let apex1 = 2.6;
      if (plan === "stumps") { bx = (h - 0.5) * 0.35; by = 6.2; apex1 = 2.2; }
      else if (plan === "wide") { bx = -1.65 - h * 0.45; by = 5.4; apex1 = 2.3; }
      else if (plan === "short") { bx = (h - 0.5) * 0.8; by = -0.8; apex1 = 3.1; }

      // Shot target in outfield
      const angle = (h * 2.0 - 1.0) * Math.PI * 0.82; // spread around ground
      let shotDist = 18;
      let shotApex = 1.2;
      if (b.wicket) { shotDist = 0; shotApex = 0; }
      else if (b.runs >= 6 || b.outcome === "6") { shotDist = 74; shotApex = 22; }
      else if (b.runs === 4 || b.outcome === "4") { shotDist = 66; shotApex = 2.6; }
      else if (b.runs > 0) { shotDist = 26 + b.runs * 8; shotApex = 3.2; }
      else { shotDist = 13; shotApex = 0.8; }

      const tx = Math.sin(angle) * shotDist;
      const ty = 10.0 - Math.cos(angle) * shotDist;

      this.activeBall = {
        ...b,
        plan,
        t: 0,
        dur: b.wicket ? 0.95 : (b.runs >= 4 ? 1.15 : 0.85),
        bx, by, apex1,
        tx, ty, shotApex,
        recorded: false,
      };
    }

    _update(dt) {
      // Smoothly glide fielders into target positions
      const k = Math.min(1, dt * 6.5);
      for (let i = 0; i < this.fielders.length; i++) {
        this.fielders[i].x += (this.targets[i].x - this.fielders[i].x) * k;
        this.fielders[i].y += (this.targets[i].y - this.fielders[i].y) * k;
      }

      if (this.stumpFlash > 0) this.stumpFlash = Math.max(0, this.stumpFlash - dt * 1.4);
      if (this.callout) {
        this.callout.ttl -= dt;
        if (this.callout.ttl <= 0) this.callout = null;
      }

      if (!this.activeBall && this.queue.length) {
        this._spawnNextBall();
      }
      if (this.activeBall) {
        const ab = this.activeBall;
        ab.t += dt / ab.dur;
        if (ab.t >= 0.42 && !ab.recorded) {
          ab.recorded = true;
          if (ab.wicket) {
            this.stumpFlash = 1.0;
            this.callout = { text: "WICKET", color: "#9e3428", ttl: 1.1 };
          } else if (ab.runs >= 6 || ab.outcome === "6") {
            this.callout = { text: "SIX  +6", color: "#a66c26", ttl: 1.0 };
          } else if (ab.runs === 4 || ab.outcome === "4") {
            this.callout = { text: "FOUR  +4", color: "#355e7a", ttl: 0.9 };
          }
          this.trails.push({
            bx: ab.bx, by: ab.by, tx: ab.tx, ty: ab.ty,
            shotApex: ab.shotApex, wicket: ab.wicket, runs: ab.runs, outcome: ab.outcome,
          });
          if (this.trails.length > 8) this.trails.shift();
        }
        if (ab.t >= 1.0) {
          this.activeBall = null;
        }
      }
    }

    _drawOval(ctx, W, H, rx, ry, fill, stroke, lineW = 1, dash = null) {
      ctx.beginPath();
      const N = 72;
      for (let i = 0; i <= N; i++) {
        const a = (i / N) * Math.PI * 2;
        const p = this.project(Math.cos(a) * rx, Math.sin(a) * ry, 0, W, H);
        if (i === 0) ctx.moveTo(p.sx, p.sy);
        else ctx.lineTo(p.sx, p.sy);
      }
      ctx.closePath();
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) {
        ctx.save();
        if (dash) ctx.setLineDash(dash);
        ctx.strokeStyle = stroke;
        ctx.lineWidth = lineW;
        ctx.stroke();
        ctx.restore();
      }
    }

    _drawStumps(ctx, W, H, yPos, shattered = 0) {
      const xs = [-0.28, 0, 0.28];
      ctx.save();
      ctx.strokeStyle = shattered > 0.05 ? "#e56b5b" : "#f5efe4";
      ctx.lineWidth = 2.0;
      xs.forEach((sx, idx) => {
        const base = this.project(sx, yPos, 0, W, H);
        const tiltX = shattered > 0 ? (idx - 1) * shattered * 1.4 : 0;
        const top = this.project(sx + tiltX, yPos + shattered * 0.9, 1.85 * (1 - shattered * 0.35), W, H);
        ctx.beginPath();
        ctx.moveTo(base.sx, base.sy);
        ctx.lineTo(top.sx, top.sy);
        ctx.stroke();
      });
      ctx.restore();
    }

    _draw() {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const cw = this.canvas.clientWidth || 440;
      const ch = this.canvas.clientHeight || 260;
      if (this.canvas.width !== Math.round(cw * dpr) || this.canvas.height !== Math.round(ch * dpr)) {
        this.canvas.width = Math.round(cw * dpr);
        this.canvas.height = Math.round(ch * dpr);
      }
      const ctx = this.ctx;
      ctx.save();
      ctx.scale(dpr, dpr);
      const W = cw, H = ch;

      // Subtle stadium background
      ctx.fillStyle = "#112b23";
      ctx.fillRect(0, 0, W, H);

      // Outer stadium apron & mowed Lord's turf rings
      this._drawOval(ctx, W, H, 72, 78, "#14372c", "rgba(250,248,244,0.12)", 1);
      this._drawOval(ctx, W, H, 66, 72, "#1c4d3c", "rgba(250,248,244,0.65)", 1.6); // Boundary rope
      this._drawOval(ctx, W, H, 52, 57, "#184636", null);
      this._drawOval(ctx, W, H, 38, 42, "#1e5341", null);
      // 30-yard Powerplay inner circle
      this._drawOval(ctx, W, H, 27.5, 31, "#215a46", "rgba(250,248,244,0.45)", 1.1, [4, 4]);

      // 22-yard warm clay pitch
      const p1 = this.project(-2.3, -11.5, 0, W, H);
      const p2 = this.project(2.3, -11.5, 0, W, H);
      const p3 = this.project(2.3, 11.5, 0, W, H);
      const p4 = this.project(-2.3, 11.5, 0, W, H);
      ctx.beginPath();
      ctx.moveTo(p1.sx, p1.sy); ctx.lineTo(p2.sx, p2.sy);
      ctx.lineTo(p3.sx, p3.sy); ctx.lineTo(p4.sx, p4.sy);
      ctx.closePath();
      ctx.fillStyle = "#d9c6a3";
      ctx.fill();
      ctx.strokeStyle = "rgba(250,248,244,0.65)";
      ctx.lineWidth = 1;
      ctx.stroke();

      // Popping creases
      for (const cy of [-9.4, 9.4]) {
        const cL = this.project(-2.8, cy, 0, W, H);
        const cR = this.project(2.8, cy, 0, W, H);
        ctx.beginPath();
        ctx.moveTo(cL.sx, cL.sy); ctx.lineTo(cR.sx, cR.sy);
        ctx.strokeStyle = "rgba(250,248,244,0.85)";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }

      // Past wagon-wheel trails & pitch-map bounce dots for this over
      this.trails.forEach((tr, idx) => {
        const alpha = 0.25 + (idx / Math.max(1, this.trails.length)) * 0.5;
        const bp = this.project(tr.bx, tr.by, 0.05, W, H);
        ctx.beginPath();
        ctx.arc(bp.sx, bp.sy, 2.6, 0, Math.PI * 2);
        ctx.fillStyle = tr.wicket ? `rgba(229,107,91,${alpha + 0.2})` : `rgba(250,248,244,${alpha})`;
        ctx.fill();

        if (!tr.wicket) {
          ctx.beginPath();
          const steps = 18;
          for (let s = 0; s <= steps; s++) {
            const u = s / steps;
            const x = tr.tx * u;
            const y = 10.0 + (tr.ty - 10.0) * u;
            const z = Math.sin(Math.PI * u) * tr.shotApex;
            const pt = this.project(x, y, z, W, H);
            if (s === 0) ctx.moveTo(pt.sx, pt.sy);
            else ctx.lineTo(pt.sx, pt.sy);
          }
          ctx.strokeStyle = tr.runs >= 6 ? `rgba(232,184,109,${alpha + 0.15})`
            : tr.runs === 4 ? `rgba(125,185,222,${alpha + 0.15})`
            : `rgba(250,248,244,${alpha * 0.55})`;
          ctx.lineWidth = tr.runs >= 4 ? 1.8 : 1.0;
          ctx.stroke();
        }
      });

      // Stumps (bowler end & striker end)
      this._drawStumps(ctx, W, H, -10.0, 0);
      this._drawStumps(ctx, W, H, 10.0, this.stumpFlash);

      // Fielders (9 outfielders + keeper + bowler)
      const drawPlayer = (x, y, fill, ring) => {
        const p = this.project(x, y, 0, W, H);
        const r = Math.max(3.2, Math.min(5.2, p.scale * 1.1));
        ctx.beginPath();
        ctx.ellipse(p.sx, p.sy + r * 0.45, r * 1.1, r * 0.45, 0, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(0,0,0,0.32)";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(p.sx, p.sy - r * 0.35, r, 0, Math.PI * 2);
        ctx.fillStyle = fill;
        ctx.fill();
        ctx.strokeStyle = ring;
        ctx.lineWidth = 1.2;
        ctx.stroke();
      };

      this.fielders.forEach(f => drawPlayer(f.x, f.y, "#faf8f4", "#112b23"));
      drawPlayer(0, 14.5, "#e2ded5", "#112b23"); // Wicketkeeper
      drawPlayer(0.8, -11.2, "#d6ebe3", "#112b23"); // Bowler
      drawPlayer(-0.5, 9.5, "#e4b679", "#161b18"); // Striker batter

      // Active animated 3D ball
      if (this.activeBall) {
        const ab = this.activeBall;
        let x, y, z;
        if (ab.t < 0.42) {
          const u = ab.t / 0.42;
          if (u < 0.65) {
            const v = u / 0.65;
            x = 0.6 * (1 - v) + ab.bx * v;
            y = -10.5 * (1 - v) + ab.by * v;
            z = 2.1 * (1 - v) + Math.sin(Math.PI * v) * 0.35;
          } else {
            const v = (u - 0.65) / 0.35;
            x = ab.bx * (1 - v) + (ab.plan === "wide" ? -1.4 : 0) * v;
            y = ab.by * (1 - v) + 10.0 * v;
            z = Math.sin(Math.PI * 0.5 * v) * (ab.plan === "short" ? 1.7 : 0.95);
          }
        } else if (!ab.wicket) {
          const u = (ab.t - 0.42) / 0.58;
          x = ab.tx * u;
          y = 10.0 + (ab.ty - 10.0) * u;
          z = Math.sin(Math.PI * u) * ab.shotApex;
        } else {
          x = 0; y = 10.6; z = 0.7;
        }
        // Ground shadow
        const sh = this.project(x, y, 0, W, H);
        ctx.beginPath();
        ctx.ellipse(sh.sx, sh.sy, 4.2, 1.8, 0, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(0,0,0,0.42)";
        ctx.fill();
        // Leather ball
        const bp = this.project(x, y, z, W, H);
        ctx.beginPath();
        ctx.arc(bp.sx, bp.sy, 4.2, 0, Math.PI * 2);
        ctx.fillStyle = "#d94532";
        ctx.fill();
        ctx.strokeStyle = "#faf8f4";
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }

      // Broadcast overlay badges (clean editorial mono, zero neon)
      ctx.font = "600 11px 'JetBrains Mono', monospace";
      const fTxt = `${this.field.toUpperCase()} FIELD · ${(this.plan || "mix").toUpperCase()} PLAN`;
      const tw = ctx.measureText(fTxt).width + 16;
      ctx.fillStyle = "rgba(17, 43, 35, 0.86)";
      ctx.fillRect(10, 10, tw, 22);
      ctx.strokeStyle = "rgba(250,248,244,0.22)";
      ctx.strokeRect(10, 10, tw, 22);
      ctx.fillStyle = "#faf8f4";
      ctx.fillText(fTxt, 18, 25);

      if (this.label) {
        ctx.font = "600 12px 'Inter', sans-serif";
        ctx.fillStyle = "rgba(250,248,244,0.92)";
        ctx.fillText(this.label, 12, H - 12);
      }

      if (this.callout) {
        ctx.font = "700 12px 'JetBrains Mono', monospace";
        const cw2 = ctx.measureText(this.callout.text).width + 20;
        ctx.fillStyle = this.callout.color;
        ctx.fillRect(W - cw2 - 12, 10, cw2, 24);
        ctx.fillStyle = "#faf8f4";
        ctx.fillText(this.callout.text, W - cw2 - 2, 26);
      }

      ctx.restore();
    }

    _loop(ts) {
      const dt = Math.min(0.05, Math.max(0.001, (ts - this._lastTs) / 1000));
      this._lastTs = ts;
      this._update(dt);
      this._draw();
      this._raf = requestAnimationFrame(this._loop);
    }
  }

  global.HawkEyePitch = HawkEyePitch;
})(window);
