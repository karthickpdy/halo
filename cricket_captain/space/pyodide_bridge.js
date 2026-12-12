/* Pyodide WebAssembly bridge for Captain's Call (runs exact Python engine in-browser).
 * Intercepts /api/* fetch calls before play_app.js loads and routes them through
 * cricket_captain.server.api() inside Pyodide with pre-fitted World Cup ratings.
 */
(() => {
  const PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/";
  const PY_FILES = [
    "__init__.py",
    "ballmodel.py",
    "cricsheet.py",
    "mechanics.py",
    "squads.py",
    "engine.py",
    "records.py",
    "game.py",
    "tournament.py",
    "server.py",
    "wasm_runtime.py",
  ];

  const nativeFetch = window.fetch.bind(window);
  let readyPromise = null;

  function createLoaderOverlay() {
    if (document.getElementById("wasmLoader")) return;
    const el = document.createElement("div");
    el.id = "wasmLoader";
    el.style.cssText = [
      "position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;",
      "background:rgba(250,248,244,0.92);backdrop-filter:blur(4px);padding:24px;",
      "font-family:'Inter',system-ui,-apple-system,sans-serif;color:#1C1917;",
    ].join("");
    el.innerHTML = `
      <div style="max-width:440px;width:100%;background:#FFFFFF;border:1px solid #E5E0D6;border-radius:10px;padding:24px 26px;box-shadow:0 8px 30px rgba(28,25,23,0.06);">
        <div style="font-size:11px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:#1B4D3E;margin-bottom:6px;">
          Live In-Browser Engine &middot; WebAssembly
        </div>
        <div style="font-family:'Newsreader',Georgia,serif;font-size:22px;font-weight:500;line-height:1.25;margin-bottom:8px;">
          Starting Captain's Call
        </div>
        <div id="wasmLoaderMsg" style="font-size:13.5px;color:#57534E;margin-bottom:14px;">
          Loading Python WebAssembly runtime&hellip;
        </div>
        <div style="height:6px;background:#EFECE5;border-radius:999px;overflow:hidden;">
          <div id="wasmLoaderBar" style="height:100%;width:14%;background:#1B4D3E;border-radius:999px;transition:width .25s ease;"></div>
        </div>
        <div style="font-size:12px;color:#78716C;margin-top:10px;">
          Runs our exact Cricsheet-calibrated Python simulator locally in your tab &mdash; zero server lag after first load.
        </div>
      </div>
    `;
    (document.body || document.documentElement).appendChild(el);
  }

  function setStatus(msg, pct) {
    const m = document.getElementById("wasmLoaderMsg");
    const b = document.getElementById("wasmLoaderBar");
    if (m) m.textContent = msg;
    if (b && typeof pct === "number") b.style.width = `${pct}%`;
  }

  function hideLoader() {
    const el = document.getElementById("wasmLoader");
    if (!el) return;
    el.style.transition = "opacity .25s ease";
    el.style.opacity = "0";
    setTimeout(() => el.remove(), 260);
  }

  function showLoaderError(err) {
    const m = document.getElementById("wasmLoaderMsg");
    if (m) {
      m.style.color = "#9F1239";
      m.innerHTML = `Could not start in-browser Python engine (${String(err)}). `
        + `You can still run locally via <code>python3 -m cricket_captain.space.server</code>.`;
    }
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => reject(new Error(`Failed to load ${src}`));
      document.head.appendChild(s);
    });
  }

  async function bootPyodide() {
    if (document.readyState === "loading") {
      await new Promise((r) => document.addEventListener("DOMContentLoaded", r, { once: true }));
    }
    createLoaderOverlay();
    try {
      setStatus("Fetching Python WebAssembly runtime…", 18);
      if (typeof window.loadPyodide !== "function") {
        await loadScript(`${PYODIDE_CDN}pyodide.js`);
      }

      setStatus("Initializing Python environment…", 42);
      const [pyodide, modelsText, ...pyTexts] = await Promise.all([
        window.loadPyodide({ indexURL: PYODIDE_CDN }),
        nativeFetch("./data/wc_models.json").then((r) => {
          if (!r.ok) throw new Error(`wc_models.json HTTP ${r.status}`);
          return r.text();
        }),
        ...PY_FILES.map((name) =>
          nativeFetch(`./py/${name}`).then((r) => {
            if (!r.ok) throw new Error(`py/${name} HTTP ${r.status}`);
            return r.text();
          })
        ),
      ]);

      setStatus("Loading 2024 World Cup Cricsheet ratings…", 76);
      const pkgDir = "/home/pyodide/cricket_captain";
      pyodide.FS.mkdirTree(pkgDir);
      PY_FILES.forEach((name, idx) => {
        pyodide.FS.writeFile(`${pkgDir}/${name}`, pyTexts[idx]);
      });
      pyodide.FS.writeFile("/home/pyodide/wc_models.json", modelsText);

      setStatus("Starting match simulator…", 92);
      await pyodide.runPythonAsync(`
import sys
if "/home/pyodide" not in sys.path:
    sys.path.insert(0, "/home/pyodide")
from cricket_captain import wasm_runtime as _wr
_wr.init("/home/pyodide/wc_models.json")
__wasm_dispatch = _wr.dispatch
      `);

      const dispatch = pyodide.globals.get("__wasm_dispatch");
      setStatus("Ready!", 100);
      hideLoader();
      return dispatch;
    } catch (err) {
      showLoaderError(err);
      throw err;
    }
  }

  function ensureReady() {
    if (!readyPromise) readyPromise = bootPyodide();
    return readyPromise;
  }

  window.fetch = async function patchedFetch(input, init) {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    const parsed = new URL(url, window.location.href);
    if (!parsed.pathname.startsWith("/api/")) {
      return nativeFetch(input, init);
    }
    const dispatch = await ensureReady();
    const bodyStr = init && typeof init.body === "string" ? init.body : "{}";
    const raw = dispatch(parsed.pathname, bodyStr);
    const out = JSON.parse(raw);
    return new Response(JSON.stringify(out.body), {
      status: out.status,
      headers: { "Content-Type": "application/json" },
    });
  };
})();
