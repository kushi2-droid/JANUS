/* JANUS Online Compiler — powered by the real Python compiler in Pyodide (WASM). */

const COMPILER_FILES = [
  "compiler/__init__.py",
  "compiler/diagnostics.py",
  "compiler/ast_nodes.py",
  "compiler/lexer.py",
  "compiler/parser.py",
  "compiler/monomorph.py",
  "compiler/checker.py",
  "compiler/emitter.py",
  "runner.py"
];

let pyodide = null;

const $ = (sel) => document.querySelector(sel);
const editor = $("#code-editor");
const lineNums = $("#line-numbers");
const stdinEl = $("#stdin-input");
const stdoutView = $("#stdout-view");
const c11View = $("#c11-view");
const statusPill = $("#status-pill");
const runMeta = $("#run-meta");
const btnRun = $("#btn-run");
const btnC11 = $("#btn-c11");
const exampleSelect = $("#example-select");

function updateLineNumbers() {
  const count = editor.value.split("\n").length;
  let out = "";
  for (let i = 1; i <= count; i++) out += i + "\n";
  lineNums.textContent = out;
}

function setStatus(kind, text) {
  statusPill.className = "status-pill status-" + kind;
  statusPill.textContent = text;
}

function switchTab(tabName) {
  document.querySelectorAll(".nav-tab").forEach((b) => {
    const active = b.dataset.tab === tabName;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".view").forEach((v) => {
    v.classList.toggle("active", v.id === "tab-" + tabName);
  });
}

function switchOutTab(name) {
  document.querySelectorAll(".out-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.out === name);
  });
  stdoutView.classList.toggle("hidden", name !== "stdout");
  c11View.classList.toggle("hidden", name !== "c11");
}

function loadCode(code, stdinText = "") {
  editor.value = code;
  if (stdinText !== undefined) stdinEl.value = stdinText;
  updateLineNumbers();
}

function populateExamples() {
  for (const ex of window.JANUS_EXAMPLES) {
    const opt = document.createElement("option");
    opt.value = ex.id;
    opt.textContent = ex.title;
    exampleSelect.appendChild(opt);
  }
  exampleSelect.addEventListener("change", () => {
    const found = window.JANUS_EXAMPLES.find((e) => e.id === exampleSelect.value);
    if (found) loadCode(found.code, found.stdin);
  });

  // Restore shared code from URL hash if present.
  const hash = window.location.hash;
  if (hash && hash.startsWith("#code=")) {
    try {
      const decoded = decodeURIComponent(escape(atob(decodeURIComponent(hash.slice(6)))));
      loadCode(decoded, "");
      return;
    } catch {
      // fall through to default example
    }
  }
  const first = window.JANUS_EXAMPLES[0];
  if (first) loadCode(first.code, first.stdin);
}

function formatError(err) {
  if (err === null || err === undefined) return String(err);
  if (typeof err === "string") return err;
  const parts = [];
  if (err.name) parts.push(err.name);
  if (err.errno !== undefined) parts.push(`errno=${err.errno}`);
  if (err.message) parts.push(err.message);
  const header = parts.join(": ");
  if (err.stack) return header ? `${header}\n${err.stack}` : String(err.stack);
  if (header) return header;
  try {
    return JSON.stringify(err, Object.getOwnPropertyNames(err), 2);
  } catch {
    return String(err);
  }
}

async function initPyodide() {
  let stage = "loadPyodide";
  try {
    setStatus("loading", "Loading compiler…");
    pyodide = await loadPyodide({
      indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
    });

    stage = "mkdirTree";
    const FS_ROOT = "/janus";
    pyodide.FS.mkdirTree(`${FS_ROOT}/compiler`);

    stage = "fetch";
    const loaded = await Promise.all(
      COMPILER_FILES.map(async (path) => {
        const res = await fetch("./" + path, { cache: "no-store" });
        if (!res.ok) throw new Error(`Failed to load ${path} (${res.status})`);
        return { path, text: await res.text() };
      })
    );

    stage = "writeFile";
    const encoder = new TextEncoder();
    for (const item of loaded) {
      pyodide.FS.writeFile(`${FS_ROOT}/${item.path}`, encoder.encode(item.text));
    }

    stage = "import";
    await pyodide.runPythonAsync(`
import importlib, sys
if "/janus" not in sys.path:
    sys.path.insert(0, "/janus")
importlib.invalidate_caches()
from runner import run_janus, compile_only
`);

    setStatus("ready", "Compiler ready");
    btnRun.disabled = false;
    btnC11.disabled = false;
    stdoutView.textContent = 'Ready! Click "Run" (or press Ctrl+Enter).';
  } catch (err) {
    setStatus("error", "Load failed");
    stdoutView.classList.add("is-error");
    stdoutView.textContent = `Failed to initialize Pyodide compiler (stage: ${stage}):\n` + formatError(err);
  }
}

async function executeJanus(onlyCompile = false) {
  if (!pyodide) return;
  const src = editor.value;
  const stdinText = stdinEl.value;
  const t0 = performance.now();
  btnRun.disabled = true;
  btnC11.disabled = true;

  try {
    pyodide.globals.set("_jn_src", src);
    pyodide.globals.set("_jn_stdin", stdinText);
    const expr = onlyCompile
      ? `compile_only(_jn_src, "main.jn")`
      : `run_janus(_jn_src, _jn_stdin, "main.jn")`;
    const pyRes = await pyodide.runPythonAsync(expr);
    const res = pyRes.toJs({ dict_converter: Object.fromEntries });
    pyRes.destroy();
    const dt = (performance.now() - t0).toFixed(1);

    c11View.textContent = res.c_code || "// No C11 generated due to compile error.";
    c11View.classList.toggle("is-error", !res.c_code);

    if (onlyCompile) {
      if (res.ok) {
        switchOutTab("c11");
        runMeta.textContent = `C11 generated in ${dt} ms`;
      } else {
        stdoutView.textContent = res.stderr;
        stdoutView.classList.add("is-error");
        switchOutTab("stdout");
        runMeta.textContent = `Compile error (${dt} ms)`;
      }
      return;
    }

    switchOutTab("stdout");
    if (res.ok) {
      stdoutView.classList.remove("is-error");
      stdoutView.textContent = res.stdout || "(program produced no output)";
      runMeta.textContent = `Exited 0 in ${dt} ms`;
    } else {
      stdoutView.classList.add("is-error");
      const combined = (res.stdout ? res.stdout + "\n" : "") + res.stderr;
      stdoutView.textContent = combined;
      runMeta.textContent = `${res.stage} error (${dt} ms)`;
    }
  } catch (err) {
    stdoutView.classList.add("is-error");
    stdoutView.textContent = "Unexpected browser error:\n" + formatError(err);
    switchOutTab("stdout");
  } finally {
    btnRun.disabled = false;
    btnC11.disabled = false;
  }
}

// Wire events
editor.addEventListener("input", updateLineNumbers);
editor.addEventListener("scroll", () => {
  lineNums.scrollTop = editor.scrollTop;
});
editor.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    executeJanus(false);
    return;
  }
  if (e.key === "Tab") {
    e.preventDefault();
    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    editor.value = editor.value.slice(0, start) + "    " + editor.value.slice(end);
    editor.selectionStart = editor.selectionEnd = start + 4;
    updateLineNumbers();
  }
});

btnRun.addEventListener("click", () => executeJanus(false));
btnC11.addEventListener("click", () => executeJanus(true));

$("#btn-share").addEventListener("click", async () => {
  const b64 = btoa(unescape(encodeURIComponent(editor.value)));
  const url = `${window.location.origin}${window.location.pathname}#code=${encodeURIComponent(b64)}`;
  window.history.replaceState(null, "", url);
  try {
    await navigator.clipboard.writeText(url);
    runMeta.textContent = "Share link copied!";
  } catch {
    runMeta.textContent = "Share URL updated in address bar";
  }
});

$("#btn-download").addEventListener("click", () => {
  const blob = new Blob([editor.value], { type: "text/plain;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "main.jn";
  a.click();
  URL.revokeObjectURL(a.href);
});

$("#theme-toggle").addEventListener("click", () => {
  const root = document.documentElement;
  const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
  root.setAttribute("data-theme", next);
  $("#theme-toggle").textContent = next === "dark" ? "☀" : "☾";
});

document.querySelectorAll(".nav-tab").forEach((b) => {
  b.addEventListener("click", () => switchTab(b.dataset.tab));
});
document.querySelectorAll(".out-tab").forEach((b) => {
  b.addEventListener("click", () => switchOutTab(b.dataset.out));
});

// Guide "Try in Editor" buttons
document.querySelectorAll(".btn-try").forEach((btn) => {
  btn.addEventListener("click", () => {
    const card = btn.closest(".code-card");
    const code = card.querySelector("code").textContent;
    loadCode(code.trimEnd() + "\n", "");
    switchTab("playground");
    if (pyodide) executeJanus(false);
  });
});

// Guide search filter
$("#guide-search").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  document.querySelectorAll(".guide-section").forEach((sec) => {
    const match = !q || sec.textContent.toLowerCase().includes(q);
    sec.classList.toggle("hidden", !match);
  });
});

populateExamples();
initPyodide();
