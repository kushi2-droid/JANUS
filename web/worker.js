/* Dedicated Web Worker for the JANUS browser compiler.
 * Runs Pyodide off the main thread so Stop and timeouts can terminate
 * long-running or infinite-loop programs immediately.
 */

const PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
const COMPILER_FILES = [
  "compiler/__init__.py",
  "compiler/diagnostics.py",
  "compiler/ast_nodes.py",
  "compiler/lexer.py",
  "compiler/parser.py",
  "compiler/modules.py",
  "compiler/monomorph.py",
  "compiler/checker.py",
  "compiler/emitter.py",
  "runner.py"
];

const STDLIB_FILES = [
  "stdlib/strings.jn",
  "stdlib/collections.jn",
  "stdlib/math.jn",
  "stdlib/files.jn",
  "stdlib/args.jn",
  "stdlib/time.jn",
  "stdlib/csv.jn",
  "stdlib/json.jn"
];

/* Approximate uncompressed size of Pyodide core files plus the JANUS compiler.
 * jsDelivr omits Content-Length on compressed chunked responses, so we report
 * real bytes read from ReadableStream against this baseline.
 */
const APPROX_TOTAL_BYTES = 24 * 1024 * 1024;

let pyodide = null;

function formatError(err) {
  if (err === null || err === undefined) return String(err);
  if (typeof err === "string") return err;
  const parts = [];
  if (err.name) parts.push(err.name);
  if (err.errno !== undefined) parts.push(`errno=${err.errno}`);
  if (err.message) parts.push(err.message);
  const head = parts.join(": ");
  if (err.stack) return head ? `${head}\n${err.stack}` : String(err.stack);
  if (head) return head;
  try {
    return JSON.stringify(err, Object.getOwnPropertyNames(err), 2);
  } catch {
    return String(err);
  }
}

async function fetchWithProgress(url, onChunk) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status} fetching ${url}`);
  if (!res.body || !res.body.getReader) {
    const buf = await res.arrayBuffer();
    onChunk(buf.byteLength);
    return buf;
  }
  const reader = res.body.getReader();
  const chunks = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    total += value.byteLength;
    onChunk(value.byteLength);
  }
  const out = new Uint8Array(total);
  let offset = 0;
  for (const c of chunks) {
    out.set(c, offset);
    offset += c.byteLength;
  }
  return out.buffer;
}

async function init(baseUrl) {
  let stage = "download";
  let loadedBytes = 0;
  let lastPost = 0;

  const postProgress = (label, force = false) => {
    const now = Date.now();
    if (!force && now - lastPost < 80) return;
    lastPost = now;
    self.postMessage({
      type: "progress",
      loaded: loadedBytes,
      total: Math.max(APPROX_TOTAL_BYTES, loadedBytes),
      label
    });
  };

  try {
    postProgress("Downloading compiler runtime", true);

    /* Warm HTTP cache while reading real decoded byte counts.
     * jsDelivr serves immutable headers for versioned Pyodide URLs.
     */
    const coreFiles = [
      "pyodide-lock.json",
      "pyodide.asm.js",
      "python_stdlib.zip",
      "pyodide.asm.wasm"
    ];
    await Promise.all(
      coreFiles.map((f) =>
        fetchWithProgress(PYODIDE_BASE + f, (n) => {
          loadedBytes += n;
          postProgress("Downloading compiler runtime");
        })
      )
    );

    stage = "fetch_compiler";
    const compilerSources = await Promise.all(
      [...COMPILER_FILES, ...STDLIB_FILES].map(async (path) => {
        const res = await fetch(`${baseUrl}${path}`, { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status} fetching ${path}`);
        const text = await res.text();
        loadedBytes += text.length;
        postProgress("Downloading JANUS compiler");
        return { path, text };
      })
    );

    stage = "loadPyodide";
    postProgress("Starting compiler", true);
    importScripts(PYODIDE_BASE + "pyodide.js");
    pyodide = await loadPyodide({ indexURL: PYODIDE_BASE });

    stage = "writeFile";
    const root = "/janus";
    pyodide.FS.mkdirTree(`${root}/compiler`);
    pyodide.FS.mkdirTree(`${root}/stdlib`);
    const encoder = new TextEncoder();
    for (const item of compilerSources) {
      pyodide.FS.writeFile(`${root}/${item.path}`, encoder.encode(item.text));
    }

    stage = "import";
    await pyodide.runPythonAsync(`
import importlib, sys
if "/janus" not in sys.path:
    sys.path.insert(0, "/janus")
importlib.invalidate_caches()
from runner import run_janus, compile_only
_jn_mem_fs = {}
`);

    self.postMessage({ type: "ready" });
  } catch (err) {
    self.postMessage({
      type: "init_error",
      stage,
      message: formatError(err)
    });
  }
}

async function handleRun(msg) {
  if (!pyodide) {
    self.postMessage({
      type: "result",
      runId: msg.runId,
      ok: false,
      stage: "init",
      stdout: "",
      stderr: "Compiler is not ready yet.",
      c_code: "",
      elapsedMs: 0
    });
    return;
  }

  const t0 = performance.now();
  try {
    pyodide.globals.set("_jn_src", msg.source);
    pyodide.globals.set("_jn_stdin", msg.stdin || "");
    pyodide.globals.set("_jn_file", msg.filename || "main.jn");
    const expr = msg.compileOnly
      ? 'compile_only(_jn_src, _jn_file, stdlib_dir="/janus/stdlib")'
      : 'run_janus(_jn_src, _jn_stdin, _jn_file, mem_fs=_jn_mem_fs, stdlib_dir="/janus/stdlib")';
    const pyRes = await pyodide.runPythonAsync(expr);
    const res = pyRes.toJs({ dict_converter: Object.fromEntries });
    pyRes.destroy();
    self.postMessage({
      type: "result",
      runId: msg.runId,
      compileOnly: Boolean(msg.compileOnly),
      ok: Boolean(res.ok),
      stage: res.stage || "ok",
      stdout: res.stdout || "",
      stderr: res.stderr || "",
      c_code: res.c_code || "",
      elapsedMs: performance.now() - t0
    });
  } catch (err) {
    self.postMessage({
      type: "result",
      runId: msg.runId,
      compileOnly: Boolean(msg.compileOnly),
      ok: false,
      stage: "internal",
      stdout: "",
      stderr: formatError(err),
      c_code: "",
      elapsedMs: performance.now() - t0
    });
  }
}

self.addEventListener("message", (event) => {
  const msg = event.data;
  if (!msg) return;
  if (msg.type === "init") {
    init(msg.baseUrl);
  } else if (msg.type === "run") {
    handleRun(msg);
  }
});
