/* CmdProof Report Card Web Worker.
 *
 * Loads a pinned Pyodide runtime from jsDelivr, preloads pydantic, packaging and
 * micropip from Pyodide's package index, installs the same-origin CmdProof
 * wheel with dependency resolution disabled, and runs the real
 * cmdproof.scan_text() Python API on text sent from the page.
 *
 * Text you paste or select is only passed to the local Python engine inside
 * this worker. It is never logged, stored or sent over the network, and the
 * commands it contains are never executed. The worker talks to the page only
 * through postMessage.
 */
"use strict";

var engine = null;
var bootStarted = false;

function post(message) {
  self.postMessage(message);
}

function errText(err) {
  if (!err) return "Unknown error";
  if (typeof err === "string") return err;
  return String(err.message || err);
}

async function boot(config) {
  post({ type: "status", stage: "runtime", message: "Downloading the pinned Pyodide runtime (Python in WebAssembly) from jsDelivr…" });
  // This file runs as a module worker: dynamic import() loads the pinned
  // Pyodide ES module from the CDN with CORS (jsDelivr sends ACAO: *).
  var pyodideModule = await import(config.pyodideBase + "pyodide.mjs");
  var pyodide = await pyodideModule.loadPyodide({ indexURL: config.pyodideBase });

  post({ type: "status", stage: "deps", message: "Loading pydantic, packaging and micropip from Pyodide's package index…" });
  await pyodide.loadPackage(["pydantic", "packaging", "micropip"]);

  post({ type: "status", stage: "wheel", message: "Installing the same-origin CmdProof " + config.wheelVersion + " wheel…" });
  pyodide.globals.set("__cp_wheel_url", config.wheelUrl);
  await pyodide.runPythonAsync(
    "import micropip as _rc_micropip\n" +
    "await _rc_micropip.install(__cp_wheel_url, deps=False)\n" +
    "del _rc_micropip\n" +
    "import cmdproof as _rc_cmdproof\n" +
    "import json as _rc_json\n" +
    "\n" +
    "if not hasattr(_rc_cmdproof, 'scan_text'):\n" +
    "    raise RuntimeError('This CmdProof wheel does not expose scan_text(); rebuild the site with a wheel that includes it.')\n" +
    "\n" +
    "def _cp_scan_batch(items_json):\n" +
    "    items = _rc_json.loads(items_json)\n" +
    "    results = []\n" +
    "    for item in items:\n" +
    "        filename = str(item.get('filename') or 'README.md')\n" +
    "        try:\n" +
    "            text = item.get('text')\n" +
    "            if not isinstance(text, str):\n" +
    "                raise ValueError('scan item is missing text')\n" +
    "            scan = _rc_cmdproof.scan_text(text, filename=filename, policy='warn')\n" +
    "            results.append({'ok': True, 'filename': filename, 'result': scan.model_dump(mode='json')})\n" +
    "        except Exception as exc:\n" +
    "            results.append({'ok': False, 'filename': filename, 'error': str(exc) or exc.__class__.__name__})\n" +
    "    return _rc_json.dumps(results, ensure_ascii=False)\n"
  );
  pyodide.globals.delete("__cp_wheel_url");

  var cmdproofVersion = pyodide.runPython("import cmdproof as _rc_mod; _rc_mod.__version__");
  var pythonVersion = pyodide.runPython("import sys as _rc_sys; '.'.join(map(str, _rc_sys.version_info[:3]))");
  engine = pyodide;
  post({
    type: "ready",
    cmdproofVersion: String(cmdproofVersion),
    pythonVersion: String(pythonVersion),
    pyodideVersion: String(pyodideModule.version || config.pyodideVersion)
  });
}

self.onmessage = function (event) {
  var msg = event.data || {};
  if (msg.type === "init") {
    if (bootStarted) return;
    bootStarted = true;
    boot(msg.config || {}).catch(function (err) {
      post({ type: "error", stage: "init", message: errText(err) });
    });
    return;
  }
  if (msg.type === "scan") {
    if (!engine) {
      post({ type: "error", id: msg.id, stage: "scan", message: "The validation engine is not ready." });
      return;
    }
    var items = Array.isArray(msg.items) ? msg.items : [];
    try {
      engine.globals.set("__cp_items_json", JSON.stringify(items));
      var out;
      try {
        out = engine.runPython("_cp_scan_batch(__cp_items_json)");
      } finally {
        engine.globals.delete("__cp_items_json");
      }
      post({ type: "scan-result", id: msg.id, json: String(out) });
    } catch (err) {
      post({ type: "error", id: msg.id, stage: "scan", message: errText(err) });
    }
  }
};
