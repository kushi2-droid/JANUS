/* JANUS Playground frontend.
 * Plain HTML/CSS/JS static app backed by a Pyodide Web Worker.
 * Keywords in KEYWORDS mirror compiler/lexer.py exactly.
 */

const RUN_TIMEOUT_MS = 10000;

const KEYWORDS = new Set([
  "fn", "let", "mut", "if", "else", "while", "true", "false",
  "struct", "return", "for", "in", "break", "continue", "weak",
  "and", "or", "not", "enum", "match", "none", "some", "ok",
  "err", "impl", "interface", "self", "import", "as"
]);

const BUILTIN_TYPES = new Set([
  "i64", "f64", "char", "bool", "String", "Result", "Map", "Set"
]);

const ICONS = {
  error: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="8" cy="8" r="6"/><path d="M8 5v3.5M8 11h.01"/></svg>',
  stopped: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="3" width="10" height="10"/><path d="M6.5 6.5h3v3h-3z" fill="currentColor" stroke="none"/></svg>',
  check: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 8.5l3 3 7-7"/></svg>',
  run: '<svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="8" cy="8" r="6" stroke-dasharray="9 6"/></svg>'
};

const $ = (id) => document.getElementById(id);

const els = {
  workspace: $("workspace"),
  exampleSelect: $("example-select"),
  btnLearn: $("btn-learn"),
  btnRun: $("btn-run"),
  btnStop: $("btn-stop"),
  btnShare: $("btn-share"),
  btnTheme: $("btn-theme"),
  phoneTabCode: $("phone-tab-code"),
  phoneTabLearn: $("phone-tab-learn"),
  guidePanel: $("guide-panel"),
  btnCloseGuide: $("btn-close-guide"),
  lessonSelect: $("lesson-select"),
  lessonCounter: $("lesson-counter"),
  lessonBody: $("lesson-body"),
  btnPrevLesson: $("btn-prev-lesson"),
  btnNextLesson: $("btn-next-lesson"),
  activeFileLabel: $("active-file-label"),
  dirtyIndicator: $("dirty-indicator"),
  confirmReplace: $("confirm-replace"),
  btnConfirmYes: $("btn-confirm-yes"),
  btnConfirmNo: $("btn-confirm-no"),
  lineNumbers: $("line-numbers"),
  errorLineBand: $("error-line-band"),
  highlightLayer: $("highlight-layer"),
  highlightCode: $("highlight-code"),
  editor: $("code-editor"),
  stdin: $("stdin-input"),
  tabOutput: $("tab-output"),
  tabC11: $("tab-c11"),
  downloadBanner: $("download-banner"),
  downloadLabel: $("download-label"),
  downloadBytes: $("download-bytes"),
  downloadBar: $("download-progressbar"),
  downloadFill: $("download-fill"),
  outputPanel: $("output-panel"),
  c11Panel: $("c11-panel"),
  statusbar: $("statusbar"),
  statusIcon: $("status-icon"),
  statusText: $("status-text"),
  statusRuntime: $("status-runtime"),
  statusExit: $("status-exit")
};

let worker = null;
let compilerReady = false;
let running = false;
let currentRunId = 0;
let runTimer = null;
let runStartedAt = 0;
let errorLine = null;
let currentFile = "main.jn";
let savedSource = "";
let currentLessonIndex = 0;
let pendingReplace = null;
const fileCache = new Map();

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

/* Lightweight tokenizer for JANUS syntax highlighting. */
function highlightJanus(source) {
  let out = "";
  let i = 0;
  const n = source.length;
  while (i < n) {
    const ch = source[i];

    // Line comment
    if (ch === "/" && source[i + 1] === "/") {
      const end = source.indexOf("\n", i);
      const slice = end === -1 ? source.slice(i) : source.slice(i, end);
      out += `<span class="tok-cmt">${escapeHtml(slice)}</span>`;
      i += slice.length;
      continue;
    }

    // String literal
    if (ch === '"') {
      let j = i + 1;
      while (j < n && source[j] !== "\n") {
        if (source[j] === "\\") {
          j += 2;
          continue;
        }
        if (source[j] === '"') {
          j += 1;
          break;
        }
        j += 1;
      }
      out += `<span class="tok-str">${escapeHtml(source.slice(i, j))}</span>`;
      i = j;
      continue;
    }

    // Char literal
    if (ch === "'") {
      let j = i + 1;
      while (j < n && source[j] !== "\n") {
        if (source[j] === "\\") {
          j += 2;
          continue;
        }
        if (source[j] === "'") {
          j += 1;
          break;
        }
        j += 1;
      }
      out += `<span class="tok-str">${escapeHtml(source.slice(i, j))}</span>`;
      i = j;
      continue;
    }

    // Number literal
    if (ch >= "0" && ch <= "9") {
      let j = i;
      while (j < n && source[j] >= "0" && source[j] <= "9") j += 1;
      if (source[j] === "." && source[j + 1] >= "0" && source[j + 1] <= "9") {
        j += 1;
        while (j < n && source[j] >= "0" && source[j] <= "9") j += 1;
      }
      out += `<span class="tok-num">${escapeHtml(source.slice(i, j))}</span>`;
      i = j;
      continue;
    }

    // Identifier / keyword / built-in type
    if ((ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch === "_") {
      let j = i;
      while (
        j < n &&
        ((source[j] >= "a" && source[j] <= "z") ||
          (source[j] >= "A" && source[j] <= "Z") ||
          (source[j] >= "0" && source[j] <= "9") ||
          source[j] === "_")
      ) {
        j += 1;
      }
      const word = source.slice(i, j);
      if (KEYWORDS.has(word)) {
        out += `<span class="tok-kw">${escapeHtml(word)}</span>`;
      } else if (BUILTIN_TYPES.has(word)) {
        out += `<span class="tok-type">${escapeHtml(word)}</span>`;
      } else {
        out += escapeHtml(word);
      }
      i = j;
      continue;
    }

    // Operators and arrows
    if ("+-*/%<>=!?:|.".includes(ch)) {
      out += `<span class="tok-op">${escapeHtml(ch)}</span>`;
      i += 1;
      continue;
    }

    out += escapeHtml(ch);
    i += 1;
  }

  // Keep trailing newline height aligned with textarea.
  return out + (source.endsWith("\n") ? " " : "");
}

function updateErrorBand() {
  if (!errorLine || errorLine < 1) {
    els.errorLineBand.classList.add("hidden");
    return;
  }
  const lineH = 21;
  const padTop = 12;
  const top = padTop + (errorLine - 1) * lineH - els.editor.scrollTop;
  els.errorLineBand.style.top = `${top}px`;
  els.errorLineBand.classList.remove("hidden");
}

function syncEditor() {
  const src = els.editor.value;
  const count = src.split("\n").length;
  let nums = "";
  for (let i = 1; i <= count; i += 1) nums += i + "\n";
  els.lineNumbers.textContent = nums;
  els.highlightCode.innerHTML = highlightJanus(src);
  els.dirtyIndicator.classList.toggle("hidden", src === savedSource);
  updateErrorBand();
}

function setStatus(state, label, runtimeText = "—", exitText = "exit —") {
  els.statusbar.dataset.state = state;
  els.statusText.textContent = label;
  els.statusRuntime.textContent = runtimeText;
  els.statusExit.textContent = exitText;
  if (state === "compile_error" || state === "runtime_error") {
    els.statusIcon.innerHTML = ICONS.error;
  } else if (state === "timeout") {
    els.statusIcon.innerHTML = ICONS.stopped;
  } else if (state === "success" || state === "ready") {
    els.statusIcon.innerHTML = ICONS.check;
  } else if (state === "running") {
    els.statusIcon.innerHTML = ICONS.run;
  } else {
    els.statusIcon.innerHTML = "";
  }
}

function switchOutputTab(tab) {
  const showOut = tab === "output";
  els.tabOutput.classList.toggle("active", showOut);
  els.tabOutput.setAttribute("aria-selected", String(showOut));
  els.tabC11.classList.toggle("active", !showOut);
  els.tabC11.setAttribute("aria-selected", String(!showOut));
  els.outputPanel.classList.toggle("hidden", !showOut);
  els.c11Panel.classList.toggle("hidden", showOut);
}

function showPlaceholder(text) {
  els.outputPanel.innerHTML = "";
  const p = document.createElement("p");
  p.className = "output-placeholder";
  p.textContent = text;
  els.outputPanel.appendChild(p);
}

function showStdout(text) {
  els.outputPanel.innerHTML = "";
  const pre = document.createElement("pre");
  pre.className = "output-stdout";
  pre.textContent = text || "(no output)";
  els.outputPanel.appendChild(pre);
}

function parseDiagnostic(stderr) {
  // Format: file:line:col: error: message\n  fix: suggestion
  const lines = stderr.trim().split("\n");
  const m = lines[0] && lines[0].match(/^([^:]+):(\d+):(\d+):\s*error:\s*(.+)$/);
  if (!m) return null;
  let fix = "";
  for (const l of lines.slice(1)) {
    const fm = l.trim().match(/^fix:\s*(.+)$/);
    if (fm) fix = fm[1];
  }
  return {
    file: m[1],
    line: Number(m[2]),
    col: Number(m[3]),
    message: m[4],
    fix
  };
}

function jumpToLineCol(line, col) {
  const lines = els.editor.value.split("\n");
  const targetLine = Math.max(1, Math.min(line, lines.length));
  let offset = 0;
  for (let i = 0; i < targetLine - 1; i += 1) {
    offset += lines[i].length + 1;
  }
  offset += Math.max(0, Math.min((col || 1) - 1, lines[targetLine - 1].length));
  els.editor.focus();
  els.editor.setSelectionRange(offset, offset);
  const targetScroll = Math.max(0, (targetLine - 4) * 21);
  els.editor.scrollTop = targetScroll;
  els.lineNumbers.scrollTop = targetScroll;
  els.highlightLayer.scrollTop = targetScroll;
  updateErrorBand();
}

function showCompileError(stderr) {
  const d = parseDiagnostic(stderr);
  errorLine = d ? d.line : null;
  updateErrorBand();

  els.outputPanel.innerHTML = "";
  const box = document.createElement("div");
  box.className = "diagnostic-box";

  const title = document.createElement("div");
  title.className = "diagnostic-title";
  title.innerHTML = `${ICONS.error}<span>Compile error</span>`;
  box.appendChild(title);

  if (d) {
    const loc = document.createElement("button");
    loc.type = "button";
    loc.className = "diagnostic-loc";
    loc.textContent = `${d.file}, line ${d.line}, column ${d.col}`;
    loc.addEventListener("click", () => jumpToLineCol(d.line, d.col));
    box.appendChild(loc);

    const msg = document.createElement("p");
    msg.className = "diagnostic-msg";
    msg.textContent = d.message;
    box.appendChild(msg);

    if (d.fix) {
      const fix = document.createElement("p");
      fix.className = "diagnostic-fix";
      fix.innerHTML = `<strong>Suggested fix:</strong> `;
      fix.appendChild(document.createTextNode(d.fix));
      box.appendChild(fix);
    }
  } else {
    const msg = document.createElement("p");
    msg.className = "diagnostic-msg";
    msg.textContent = stderr;
    box.appendChild(msg);
  }
  els.outputPanel.appendChild(box);
}

function showRuntimeError(stdout, stderr) {
  errorLine = null;
  updateErrorBand();
  els.outputPanel.innerHTML = "";

  if (stdout) {
    const pre = document.createElement("pre");
    pre.className = "output-stdout";
    pre.style.marginBottom = "12px";
    pre.textContent = stdout;
    els.outputPanel.appendChild(pre);
  }

  const box = document.createElement("div");
  box.className = "diagnostic-box";
  const title = document.createElement("div");
  title.className = "diagnostic-title";
  title.innerHTML = `${ICONS.error}<span>Runtime error</span>`;
  box.appendChild(title);

  const msg = document.createElement("p");
  msg.className = "diagnostic-msg";
  msg.textContent = stderr.replace(/^runtime error:\s*/, "");
  box.appendChild(msg);
  els.outputPanel.appendChild(box);
}

function showStopped(reason) {
  errorLine = null;
  updateErrorBand();
  els.outputPanel.innerHTML = "";
  const box = document.createElement("div");
  box.className = "diagnostic-box is-stopped";
  const title = document.createElement("div");
  title.className = "diagnostic-title";
  title.innerHTML = `${ICONS.stopped}<span>Program stopped</span>`;
  box.appendChild(title);
  const msg = document.createElement("p");
  msg.className = "diagnostic-msg";
  msg.textContent = reason;
  box.appendChild(msg);
  els.outputPanel.appendChild(box);
}

async function fetchExampleText(path) {
  if (fileCache.has(path)) return fileCache.get(path);
  const res = await fetch(path, { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to load ${path} (${res.status})`);
  const text = await res.text();
  fileCache.set(path, text);
  return text;
}

function applySource(source, filename, stdinText = "") {
  currentFile = filename;
  savedSource = source;
  els.activeFileLabel.textContent = filename;
  els.editor.value = source;
  els.stdin.value = stdinText;
  errorLine = null;
  syncEditor();
}

function requestLoadSource(source, filename, stdinText = "") {
  if (els.editor.value !== savedSource) {
    pendingReplace = { source, filename, stdinText };
    els.confirmReplace.classList.remove("hidden");
    els.btnConfirmYes.focus();
    return;
  }
  applySource(source, filename, stdinText);
}

function setRunningUI(isRunning) {
  running = isRunning;
  els.btnRun.classList.toggle("hidden", isRunning);
  els.btnStop.classList.toggle("hidden", !isRunning);
  els.btnRun.disabled = isRunning || !compilerReady;
}

function baseAppUrl() {
  return window.location.origin + window.location.pathname.replace(/[^/]*$/, "");
}

function spawnWorker() {
  if (worker) {
    worker.terminate();
    worker = null;
  }
  compilerReady = false;
  els.btnRun.disabled = true;
  els.downloadBanner.classList.remove("hidden");
  setStatus("loading", "Downloading compiler");

  worker = new Worker("./worker.js");
  worker.addEventListener("message", (event) => {
    const msg = event.data;
    if (!msg) return;

    if (msg.type === "progress") {
      const mb = (msg.loaded / (1024 * 1024)).toFixed(1);
      const totalMb = (msg.total / (1024 * 1024)).toFixed(0);
      const pct = Math.min(96, Math.round((msg.loaded / msg.total) * 100));
      els.downloadLabel.textContent = msg.label;
      els.downloadBytes.textContent = `${mb} MB / ~${totalMb} MB`;
      els.downloadFill.style.width = `${pct}%`;
      els.downloadBar.setAttribute("aria-valuenow", String(pct));
      return;
    }

    if (msg.type === "ready") {
      compilerReady = true;
      els.downloadFill.style.width = "100%";
      els.downloadBar.setAttribute("aria-valuenow", "100");
      els.downloadBanner.classList.add("hidden");
      if (!running) {
        els.btnRun.disabled = false;
        setStatus("ready", "Ready");
        if (!els.outputPanel.childElementCount) {
          showPlaceholder("Press Run (or Ctrl+Enter) to compile and run the code.");
        }
      }
      return;
    }

    if (msg.type === "init_error") {
      compilerReady = false;
      els.downloadBanner.classList.add("hidden");
      showRuntimeError("", `Could not load compiler (${msg.stage}): ${msg.message}`);
      setStatus("runtime_error", "Compiler failed to load", "—", "exit 1");
      return;
    }

    if (msg.type === "result" && msg.runId === currentRunId) {
      clearTimeout(runTimer);
      setRunningUI(false);
      const ms = `${msg.elapsedMs.toFixed(1)} ms`;
      els.c11Panel.textContent = msg.c_code || "// No C11 generated because compilation failed.";

      if (msg.ok) {
        errorLine = null;
        updateErrorBand();
        showStdout(msg.stdout);
        setStatus("success", "Finished", ms, "exit 0");
      } else if (msg.stage === "compile") {
        showCompileError(msg.stderr);
        setStatus("compile_error", "Compile error", ms, "exit 1");
      } else {
        showRuntimeError(msg.stdout, msg.stderr);
        setStatus("runtime_error", "Runtime error", ms, "exit 1");
      }
    }
  });

  worker.postMessage({ type: "init", baseUrl: baseAppUrl() });
}

function stopProgram(reason) {
  if (!running) return;
  clearTimeout(runTimer);
  const elapsed = `${(performance.now() - runStartedAt).toFixed(0)} ms`;
  currentRunId += 1;
  setRunningUI(false);
  showStopped(reason);
  setStatus("timeout", "Stopped", elapsed, "stopped");
  spawnWorker();
}

function runProgram() {
  if (!compilerReady || running) return;
  errorLine = null;
  updateErrorBand();
  switchOutputTab("output");
  currentRunId += 1;
  const runId = currentRunId;
  runStartedAt = performance.now();
  setRunningUI(true);
  setStatus("running", "Compiling and running", "…", "—");
  showPlaceholder("Compiling and running…");

  runTimer = setTimeout(() => {
    stopProgram(`Stopped after ${RUN_TIMEOUT_MS / 1000} seconds. Check for an infinite loop or try smaller input.`);
  }, RUN_TIMEOUT_MS);

  worker.postMessage({
    type: "run",
    runId,
    source: els.editor.value,
    stdin: els.stdin.value,
    filename: currentFile,
    compileOnly: false
  });
}

/* Inline markdown formatter for lesson prose (handles backticks only). */
function renderInlineCode(text) {
  const frag = document.createDocumentFragment();
  const parts = text.split(/(`[^`]+`)/g);
  for (const part of parts) {
    if (part.startsWith("`") && part.endsWith("`")) {
      const code = document.createElement("code");
      code.textContent = part.slice(1, -1);
      frag.appendChild(code);
    } else {
      frag.appendChild(document.createTextNode(part));
    }
  }
  return frag;
}

async function renderLesson(index) {
  const lessons = window.JANUS_LESSONS;
  currentLessonIndex = Math.max(0, Math.min(index, lessons.length - 1));
  const lesson = lessons[currentLessonIndex];
  els.lessonSelect.value = String(currentLessonIndex);
  els.lessonCounter.textContent = `${currentLessonIndex + 1} / ${lessons.length}`;
  els.btnPrevLesson.disabled = currentLessonIndex === 0;
  els.btnNextLesson.disabled = currentLessonIndex === lessons.length - 1;

  els.lessonBody.innerHTML = "";
  const h2 = document.createElement("h2");
  h2.className = "lesson-title";
  h2.textContent = `${currentLessonIndex + 1}. ${lesson.title}`;
  els.lessonBody.appendChild(h2);

  for (const para of lesson.body) {
    const p = document.createElement("p");
    p.className = "lesson-p";
    p.appendChild(renderInlineCode(para));
    els.lessonBody.appendChild(p);
  }

  let codeText = "";
  try {
    codeText = await fetchExampleText(lesson.file);
  } catch (err) {
    codeText = `// Could not load ${lesson.file}: ${err.message}`;
  }

  const codeWrap = document.createElement("div");
  codeWrap.className = "lesson-code-wrap";
  const bar = document.createElement("div");
  bar.className = "lesson-code-bar";
  const fileSpan = document.createElement("span");
  fileSpan.textContent = lesson.file.split("/").pop();
  const openBtn = document.createElement("button");
  openBtn.type = "button";
  openBtn.className = "btn btn-quiet btn-sm";
  openBtn.textContent = "Open in editor";
  openBtn.addEventListener("click", () => {
    requestLoadSource(codeText, lesson.file.split("/").pop(), "");
    setPhoneView("code");
  });
  bar.appendChild(fileSpan);
  bar.appendChild(openBtn);
  const pre = document.createElement("pre");
  pre.className = "lesson-code";
  pre.textContent = codeText.trimEnd();
  codeWrap.appendChild(bar);
  codeWrap.appendChild(pre);
  els.lessonBody.appendChild(codeWrap);

  if (lesson.note) {
    const note = document.createElement("p");
    note.className = "lesson-note";
    note.appendChild(renderInlineCode(lesson.note));
    els.lessonBody.appendChild(note);
  }

  const tryWrap = document.createElement("div");
  tryWrap.className = "lesson-try";
  const tryLabel = document.createElement("span");
  tryLabel.className = "lesson-try-label";
  tryLabel.textContent = "Try this";
  tryWrap.appendChild(tryLabel);
  tryWrap.appendChild(renderInlineCode(lesson.tryIt));
  els.lessonBody.appendChild(tryWrap);
  els.lessonBody.scrollTop = 0;
}

function setGuideOpen(open) {
  els.guidePanel.classList.toggle("hidden", !open);
  els.workspace.classList.toggle("guide-open", open);
  els.btnLearn.setAttribute("aria-expanded", String(open));
}

function setPhoneView(view) {
  document.body.dataset.phoneView = view;
  const isCode = view === "code";
  els.phoneTabCode.classList.toggle("active", isCode);
  els.phoneTabCode.setAttribute("aria-pressed", String(isCode));
  els.phoneTabLearn.classList.toggle("active", !isCode);
  els.phoneTabLearn.setAttribute("aria-pressed", String(!isCode));
  if (!isCode) {
    els.guidePanel.classList.remove("hidden");
  }
}

function populateMenus() {
  for (const ex of window.JANUS_PLAYGROUND_EXAMPLES) {
    const opt = document.createElement("option");
    opt.value = ex.id;
    opt.textContent = ex.label;
    els.exampleSelect.appendChild(opt);
  }
  window.JANUS_LESSONS.forEach((lesson, idx) => {
    const opt = document.createElement("option");
    opt.value = String(idx);
    opt.textContent = `${idx + 1}. ${lesson.title}`;
    els.lessonSelect.appendChild(opt);
  });
}

/* Optional deterministic state preview via ?state=... (no extra UI clutter). */
async function applyPreviewStateIfRequested(stateName) {
  const sampleHello = await fetchExampleText("./examples/01_hello_world.jn");
  if (stateName === "downloading") {
    els.downloadBanner.classList.remove("hidden");
    els.downloadLabel.textContent = "Downloading compiler runtime";
    els.downloadBytes.textContent = "14.2 MB / ~24 MB";
    els.downloadFill.style.width = "59%";
    els.downloadBar.setAttribute("aria-valuenow", "59");
    showPlaceholder("Compiler download in progress.");
    setStatus("loading", "Downloading compiler");
    return true;
  }
  if (stateName === "ready") {
    applySource(sampleHello, "01_hello_world.jn", "");
    els.downloadBanner.classList.add("hidden");
    els.btnRun.disabled = false;
    showPlaceholder("Press Run (or Ctrl+Enter) to compile and run the code.");
    setStatus("ready", "Ready");
    return true;
  }
  if (stateName === "running") {
    applySource(await fetchExampleText("./examples/infinite_loop.jn"), "infinite_loop.jn", "");
    els.downloadBanner.classList.add("hidden");
    compilerReady = true;
    setRunningUI(true);
    showPlaceholder("Compiling and running…");
    setStatus("running", "Compiling and running", "1.4 s", "—");
    return true;
  }
  if (stateName === "success") {
    applySource(sampleHello, "01_hello_world.jn", "");
    els.downloadBanner.classList.add("hidden");
    compilerReady = true;
    els.btnRun.disabled = false;
    showStdout("Hello from JANUS.\nNext stop: Lisbon\n");
    setStatus("success", "Finished", "18.4 ms", "exit 0");
    return true;
  }
  if (stateName === "compile_error") {
    applySource(await fetchExampleText("./examples/error_immutable.jn"), "error_immutable.jn", "");
    els.downloadBanner.classList.add("hidden");
    compilerReady = true;
    els.btnRun.disabled = false;
    showCompileError("error_immutable.jn:3:5: error: cannot assign to immutable variable 'limit'\n  fix: change 'let limit' to 'let mut limit'");
    setStatus("compile_error", "Compile error", "9.2 ms", "exit 1");
    return true;
  }
  if (stateName === "runtime_error") {
    applySource(await fetchExampleText("./examples/error_div_zero.jn"), "error_div_zero.jn", "");
    els.downloadBanner.classList.add("hidden");
    compilerReady = true;
    els.btnRun.disabled = false;
    showRuntimeError("", "runtime error: division by zero");
    setStatus("runtime_error", "Runtime error", "12.0 ms", "exit 1");
    return true;
  }
  if (stateName === "timeout") {
    applySource(await fetchExampleText("./examples/infinite_loop.jn"), "infinite_loop.jn", "");
    els.downloadBanner.classList.add("hidden");
    compilerReady = true;
    els.btnRun.disabled = false;
    showStopped("Stopped after 10 seconds. Check for an infinite loop or try smaller input.");
    setStatus("timeout", "Stopped", "10002 ms", "stopped");
    return true;
  }
  return false;
}

function wireEvents() {
  els.editor.addEventListener("input", () => {
    errorLine = null;
    syncEditor();
  });

  els.editor.addEventListener("scroll", () => {
    els.lineNumbers.scrollTop = els.editor.scrollTop;
    els.highlightLayer.scrollTop = els.editor.scrollTop;
    els.highlightLayer.scrollLeft = els.editor.scrollLeft;
    updateErrorBand();
  });

  els.editor.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (running) {
        stopProgram("Stopped by user.");
      } else {
        runProgram();
      }
      return;
    }
    if (e.key === "Tab") {
      e.preventDefault();
      const s = els.editor.selectionStart;
      const end = els.editor.selectionEnd;
      els.editor.value = els.editor.value.slice(0, s) + "    " + els.editor.value.slice(end);
      els.editor.selectionStart = els.editor.selectionEnd = s + 4;
      syncEditor();
    }
  });

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && document.activeElement !== els.editor) {
      e.preventDefault();
      runProgram();
    }
  });

  els.btnRun.addEventListener("click", runProgram);
  els.btnStop.addEventListener("click", () => stopProgram("Stopped by user."));

  els.btnShare.addEventListener("click", async () => {
    const encoded = btoa(unescape(encodeURIComponent(els.editor.value)));
    const url = `${window.location.origin}${window.location.pathname}#code=${encodeURIComponent(encoded)}`;
    window.history.replaceState(null, "", url);
    try {
      await navigator.clipboard.writeText(url);
      els.btnShare.textContent = "Link copied";
    } catch {
      els.btnShare.textContent = "URL updated";
    }
    setTimeout(() => {
      els.btnShare.textContent = "Copy link";
    }, 1800);
  });

  els.btnTheme.addEventListener("click", () => {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    els.btnTheme.textContent = next === "dark" ? "Light" : "Dark";
    els.btnTheme.setAttribute("aria-label", `Switch to ${next === "dark" ? "light" : "dark"} theme`);
  });

  els.exampleSelect.addEventListener("change", async () => {
    const ex = window.JANUS_PLAYGROUND_EXAMPLES.find((item) => item.id === els.exampleSelect.value);
    if (!ex) return;
    const src = await fetchExampleText(ex.file);
    requestLoadSource(src, ex.file.split("/").pop(), ex.stdin);
  });

  els.btnConfirmYes.addEventListener("click", () => {
    if (pendingReplace) {
      applySource(pendingReplace.source, pendingReplace.filename, pendingReplace.stdinText);
      pendingReplace = null;
    }
    els.confirmReplace.classList.add("hidden");
  });

  els.btnConfirmNo.addEventListener("click", () => {
    pendingReplace = null;
    els.confirmReplace.classList.add("hidden");
  });

  els.tabOutput.addEventListener("click", () => switchOutputTab("output"));
  els.tabC11.addEventListener("click", () => switchOutputTab("c11"));

  els.btnLearn.addEventListener("click", () => {
    const isOpen = !els.guidePanel.classList.contains("hidden");
    setGuideOpen(!isOpen);
  });
  els.btnCloseGuide.addEventListener("click", () => setGuideOpen(false));
  els.phoneTabCode.addEventListener("click", () => setPhoneView("code"));
  els.phoneTabLearn.addEventListener("click", () => setPhoneView("learn"));

  els.lessonSelect.addEventListener("change", () => renderLesson(Number(els.lessonSelect.value)));
  els.btnPrevLesson.addEventListener("click", () => renderLesson(currentLessonIndex - 1));
  els.btnNextLesson.addEventListener("click", () => renderLesson(currentLessonIndex + 1));
}

async function boot() {
  document.body.dataset.phoneView = "code";
  populateMenus();
  wireEvents();

  const params = new URLSearchParams(window.location.search);
  const previewState = params.get("state");

  // Restore shared snippet from hash if present.
  const hash = window.location.hash;
  if (hash && hash.startsWith("#code=")) {
    try {
      const decoded = decodeURIComponent(escape(atob(decodeURIComponent(hash.slice(6)))));
      applySource(decoded, "shared.jn", "");
    } catch {
      const hello = await fetchExampleText("./examples/01_hello_world.jn");
      applySource(hello, "01_hello_world.jn", "");
    }
  } else {
    const hello = await fetchExampleText("./examples/01_hello_world.jn");
    applySource(hello, "01_hello_world.jn", "");
  }

  await renderLesson(0);

  if (previewState && (await applyPreviewStateIfRequested(previewState))) {
    return;
  }

  showPlaceholder("Downloading the compiler. Once ready, press Run or Ctrl+Enter.");
  spawnWorker();
}

boot();
