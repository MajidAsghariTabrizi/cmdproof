/* CmdProof Playground Web Worker.
 *
 * Loads a pinned Pyodide runtime from jsDelivr, preloads pydantic, packaging and
 * micropip from Pyodide's package index, installs the same-origin CmdProof
 * wheel with dependency resolution disabled, and runs the real
 * cmdproof.validate_command() Python API.
 *
 * Command text is only passed to the local Python engine. It is never logged,
 * stored or sent over the network.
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
  post({ type: "status", stage: "runtime", message: "Downloading the Pyodide runtime (Python in WebAssembly)…" });
  // This file runs as a module worker: dynamic import() loads the pinned
  // Pyodide ES module from the CDN with CORS (jsDelivr sends ACAO: *).
  var pyodideModule = await import(config.pyodideBase + "pyodide.mjs");
  var pyodide = await pyodideModule.loadPyodide({ indexURL: config.pyodideBase });

  post({ type: "status", stage: "deps", message: "Loading pydantic, packaging and micropip from Pyodide's package index…" });
  await pyodide.loadPackage(["pydantic", "packaging", "micropip"]);

  post({ type: "status", stage: "wheel", message: "Installing the CmdProof " + config.wheelVersion + " wheel…" });
  pyodide.globals.set("__cp_wheel_url", config.wheelUrl);
  await pyodide.runPythonAsync(
    "import micropip as _cp_micropip\n" +
    "await _cp_micropip.install(__cp_wheel_url, deps=False)\n" +
    "del _cp_micropip\n" +
    "import cmdproof as _cp_cmdproof\n" +
    "import json as _cp_json\n" +
    "\n" +
    "def _cp_validate(cmd):\n" +
    "    result = _cp_cmdproof.validate_command(cmd)\n" +
    "    return _cp_json.dumps(result.model_dump(mode='json'), ensure_ascii=False)\n" +
    "\n" +
    "def _cp_correct(cmd):\n" +
    "    fn = getattr(_cp_cmdproof, 'build_correction', None)\n" +
    "    if fn is None:\n" +
    "        return ''\n" +
    "    plan = fn(cmd)\n" +
    "    return _cp_json.dumps(plan.model_dump(mode='json'), ensure_ascii=False)\n"
  );
  pyodide.globals.delete("__cp_wheel_url");

  var cmdproofVersion = pyodide.runPython("import cmdproof as _cp_mod; _cp_mod.__version__");
  var pythonVersion = pyodide.runPython("import sys as _cp_sys; '.'.join(map(str, _cp_sys.version_info[:3]))");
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
  if (msg.type === "validate") {
    if (!engine) {
      post({ type: "error", id: msg.id, stage: "validate", message: "The validation engine is not ready." });
      return;
    }
    try {
      engine.globals.set("__cp_command", String(msg.command || ""));
      var json;
      var correctionJson = "";
      try {
        json = engine.runPython("_cp_validate(__cp_command)");
        try {
          correctionJson = engine.runPython("_cp_correct(__cp_command)");
        } catch (corrErr) {
          correctionJson = "";
        }
      } finally {
        engine.globals.delete("__cp_command");
      }
      post({ type: "result", id: msg.id, json: String(json), correctionJson: correctionJson ? String(correctionJson) : "" });
    } catch (err) {
      post({ type: "error", id: msg.id, stage: "validate", message: errText(err) });
    }
  }
};
