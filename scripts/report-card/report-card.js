/* CmdProof Report Card controller.
 *
 * Turns Markdown, shell, YAML or Dockerfile text — or an existing
 * `cmdproof scan --format json` result — into a "Command Reliability Report
 * Card". Browser validation runs the real CmdProof Python package in a Web
 * Worker via Pyodide, lazily loaded on the first "Check my commands" click.
 *
 * Privacy by design: inputs stay in this tab and are never uploaded, logged,
 * written to storage or placed in a URL. The page installs no analytics.
 * Every number in the report comes from real CmdProof scan output. Commands
 * are never executed.
 */
(function () {
  "use strict";

  var app = document.getElementById("report-card-app");
  if (!app) return;

  /* ------------------------------------------------------------------ *
   * Configuration (placeholders are filled by build_site.py)            *
   * ------------------------------------------------------------------ */

  function resolveUrl(value) {
    try { return new URL(value, document.baseURI).href; } catch (e) { return value; }
  }

  var config = {
    root: (app.getAttribute("data-root") || ".").replace(/\/+$/, "") || ".",
    wheelUrl: resolveUrl(app.getAttribute("data-wheel-url") || ""),
    wheelAvailable: app.getAttribute("data-wheel-available") === "true",
    workerUrl: resolveUrl(app.getAttribute("data-worker-url") || ""),
    pyodideBase: app.getAttribute("data-pyodide-base") || "",
    pyodideVersion: app.getAttribute("data-pyodide-version") || "",
    wheelVersion: app.getAttribute("data-wheel-version") || "",
    actionRef: app.getAttribute("data-action-ref") || "MajidAsghariTabrizi/cmdproof"
  };
  if (!config.actionRef || config.actionRef.indexOf("cmdproof@") < 0) {
    config.actionRef = "MajidAsghariTabrizi/cmdproof";
  }

  var PYPI_URL = "https://pypi.org/project/cmdproof/";
  var RELEASES_URL = "https://github.com/MajidAsghariTabrizi/cmdproof/releases";
  var FEEDBACK_URL = "https://github.com/MajidAsghariTabrizi/cmdproof/issues/22";

  var MAX_FILES = 8;
  var MAX_FILE_BYTES = 150 * 1024;
  var MAX_PASTE_CHARS = 300000;
  var MAX_JSON_CHARS = 2000000;
  var MAX_OCCURRENCES = 5000;
  var MAX_SCANS = 50;

  var LIMITATION_NOTES = [
    "CmdProof validates simple POSIX-style commands statically against its bundled, version-aware specifications. It never executes the validated commands.",
    "VALID means the command matches the verified specification. It is not execution approval, and CmdProof is not a sandbox.",
    "UNVERIFIED means no verified specification, version or rule covers the command. CmdProof does not guess, and UNVERIFIED is not a pass.",
    "Compound shell syntax (pipelines, &&, ||, redirections, substitutions) is skipped as unsupported syntax and not validated.",
    "Template placeholders and shell builtins/utilities are skipped; skipped builtins are counted separately from occurrences.",
    "This report card is not a certification, compliance certificate or security audit. Static specs can produce false positives and false negatives.",
    "Generated locally in the browser; commands appear in exported files only because you chose to download them."
  ];

  /* ------------------------------------------------------------------ *
   * DOM references                                                      *
   * ------------------------------------------------------------------ */

  var tabs = [
    document.getElementById("rc-tab-paste"),
    document.getElementById("rc-tab-files"),
    document.getElementById("rc-tab-json")
  ];
  var pasteText = document.getElementById("rc-paste-text");
  var pasteFilename = document.getElementById("rc-paste-filename");
  var exampleNote = document.getElementById("rc-example-note");
  var fileInput = document.getElementById("rc-file-input");
  var folderInput = document.getElementById("rc-folder-input");
  var fileSummary = document.getElementById("rc-file-summary");
  var fileList = document.getElementById("rc-file-list");
  var fileNotices = document.getElementById("rc-file-notices");
  var jsonFileInput = document.getElementById("rc-json-file");
  var jsonText = document.getElementById("rc-json-text");
  var runBtn = document.getElementById("rc-run");
  var exampleBtn = document.getElementById("rc-example");
  var clearBtn = document.getElementById("rc-clear");
  var runHint = document.getElementById("rc-run-hint");
  var progressEl = document.getElementById("rc-progress");
  var resultsEl = document.getElementById("rc-results");
  var srStatus = document.getElementById("rc-sr-status");
  var engineBanner = document.getElementById("rc-engine-banner");
  var emptyTemplate = resultsEl.querySelector(".rc-empty").cloneNode(true);

  /* ------------------------------------------------------------------ *
   * State                                                               *
   * ------------------------------------------------------------------ */

  var state = {
    activeTab: "paste",
    files: [],
    notices: [],
    noticeOverflow: 0,
    running: false,
    engineState: "idle", // idle | loading | ready | failed
    engineInfo: null,
    scanId: 0,
    pendingScan: null,
    lastRequest: null,
    report: null
  };

  var MAX_NOTICES = 40;
  var workerRef = null;

  /* ------------------------------------------------------------------ *
   * Small helpers                                                       *
   * ------------------------------------------------------------------ */

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function announce(message) {
    if (!srStatus) return;
    srStatus.textContent = String(message || "");
  }

  function truncate(text, max) {
    var s = String(text === undefined || text === null ? "" : text);
    if (s.length <= max) return s;
    return s.slice(0, Math.max(0, max - 1)) + "…";
  }

  function shortDetail(message) {
    if (!message) return "";
    var s = String(message).replace(/\s+/g, " ").trim();
    return truncate(s, 220);
  }

  function formatBytes(n) {
    if (!n && n !== 0) return "";
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return (Math.round(n / 102.4) / 10) + " KB";
    return (Math.round((n / (1024 * 1024)) * 10) / 10) + " MB";
  }

  function pctText(num, den) {
    if (!den) return "—";
    var p = (num / den) * 100;
    var r = Math.round(p * 10) / 10;
    return (r % 1 === 0 ? r.toFixed(0) : r.toFixed(1)) + "%";
  }

  function pctValue(num, den) {
    if (!den) return 0;
    return Math.max(0, Math.min(100, (num / den) * 100));
  }

  function plural(n, one, many) {
    return n + " " + (n === 1 ? one : (many || one + "s"));
  }

  function safeHttpUrl(value) {
    if (typeof value !== "string") return null;
    var s = value.trim();
    if (!/^https?:\/\//i.test(s)) return null;
    try {
      var u = new URL(s);
      if (u.protocol !== "https:" && u.protocol !== "http:") return null;
      return u.href;
    } catch (e) {
      return null;
    }
  }

  function linkEl(href, label) {
    var a = el("a", null, label || href);
    a.href = href;
    a.rel = "noopener noreferrer";
    return a;
  }

  function copyText(text, btn, doneLabel) {
    function done() {
      var old = btn.getAttribute("data-label") || btn.textContent;
      btn.setAttribute("data-label", old);
      btn.textContent = doneLabel || "Copied";
      btn.classList.add("copied");
      announce("Copied to clipboard.");
      window.setTimeout(function () {
        btn.textContent = old;
        btn.classList.remove("copied");
      }, 1600);
    }
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } catch (e) { announce("Copy failed — select the text manually."); }
      document.body.removeChild(ta);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else {
      fallback();
    }
  }

  function downloadBlob(filename, blob) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 2500);
  }

  function downloadText(filename, text, mime) {
    downloadBlob(filename, new Blob([text], { type: mime || "text/plain;charset=utf-8" }));
  }

  function setBusy(isBusy) {
    resultsEl.setAttribute("aria-busy", isBusy ? "true" : "false");
  }

  function clearResults() {
    clear(resultsEl);
    setBusy(false);
  }

  function resetResultsPlaceholder() {
    clearResults();
    resultsEl.appendChild(emptyTemplate.cloneNode(true));
  }

  /* ------------------------------------------------------------------ *
   * Supported input types (mirrors cmdproof.scanner.classify_file)      *
   * ------------------------------------------------------------------ */

  function classifyFilename(name) {
    var rel = String(name || "").replace(/\\/g, "/").replace(/^\/+/, "");
    if (!rel) return null;
    var base = rel.split("/").pop().toLowerCase();
    if (base === "makefile" || base === "gnumakefile" || base.slice(-3) === ".mk") return "makefile";
    if (base === "dockerfile" || base.indexOf("dockerfile.") === 0 || base.slice(-11) === ".dockerfile") return "dockerfile";
    var parts = rel.toLowerCase().split("/");
    if ((base.slice(-4) === ".yml" || base.slice(-5) === ".yaml") && parts.indexOf(".github") >= 0 && parts.indexOf("workflows") >= 0) return "github-actions";
    if (base === ".gitlab-ci.yml") return "gitlab-ci";
    if (/^(docker-)?compose([.-].*)?\.ya?ml$/.test(base)) return "compose";
    var dot = base.lastIndexOf(".");
    var suffix = dot >= 0 ? base.slice(dot) : "";
    if ([".sh", ".bash", ".zsh", ".ksh"].indexOf(suffix) >= 0) return "shell";
    if ([".md", ".markdown", ".mdx"].indexOf(suffix) >= 0) return "markdown";
    return null;
  }

  function kindLabel(kind) {
    var labels = {
      markdown: "Markdown",
      shell: "shell script",
      dockerfile: "Dockerfile",
      makefile: "Makefile",
      "github-actions": "GitHub Actions workflow",
      "gitlab-ci": "GitLab CI",
      compose: "Compose YAML"
    };
    return labels[kind] || "file";
  }

  /* ------------------------------------------------------------------ *
   * Synthetic example (clearly labelled demo, validated for real)       *
   * ------------------------------------------------------------------ */

  var EXAMPLE_README = [
    "# Acme Widgets — synthetic demo README",
    "",
    "> This is a made-up example for the CmdProof Report Card. It is not a real",
    "> repository, and nothing here is executed.",
    "",
    "## Install",
    "",
    "```bash",
    "git clone https://github.com/example/acme-widgets.git",
    "cd acme-widgets",
    "python -m venv .venv",
    'pip install -e ".[dev]"',
    "```",
    "",
    "## Run the tests",
    "",
    "```bash",
    "pytest --verbsoe",
    "pytest --verbose",
    "```",
    "",
    "## Inspect the cluster",
    "",
    "```bash",
    "kubectl get pods --namespce prod",
    "kubectl get pods --namespace prod",
    "```",
    "",
    "## Deploy",
    "",
    "```bash",
    "docker compose up --invalid-flag",
    "docker compose up -d",
    "mytool --fast",
    "pytest --verbose && echo done",
    "```",
    "",
    "## Templates",
    "",
    "```bash",
    "deploy --env {{ENVIRONMENT}}",
    "```",
    ""
  ].join("\n");

  /* ------------------------------------------------------------------ *
   * Tabs and action bar                                                 *
   * ------------------------------------------------------------------ */

  function tabName(tab) {
    return tab.id.replace("rc-tab-", "");
  }

  function selectTab(name, focusTab) {
    state.activeTab = name;
    tabs.forEach(function (tab) {
      var active = tabName(tab) === name;
      tab.setAttribute("aria-selected", active ? "true" : "false");
      tab.tabIndex = active ? 0 : -1;
      var panel = document.getElementById(tab.getAttribute("aria-controls"));
      if (panel) panel.hidden = !active;
      if (active && focusTab) tab.focus();
    });
    refreshActionBar();
  }

  function refreshActionBar() {
    if (state.running) {
      runBtn.disabled = true;
      runBtn.textContent = state.engineState === "ready" && state.pendingScan ? "Checking…" : "Loading engine…";
    } else {
      runBtn.disabled = false;
      runBtn.textContent = state.activeTab === "json" ? "Build report from JSON" : "Check my commands";
    }
    if (state.activeTab === "paste") {
      runHint.textContent = "Runs the real CmdProof engine in your browser on the pasted text. Nothing is uploaded or stored.";
    } else if (state.activeTab === "files") {
      runHint.textContent = "Runs the real CmdProof engine in your browser on the selected files (up to 8, 150 KB each). Nothing is uploaded.";
    } else {
      runHint.textContent = "Renders the scan JSON you provide without an engine download and without re-validating.";
    }
  }

  function onTabKeydown(event) {
    var key = event.key;
    var idx = tabs.indexOf(event.currentTarget);
    if (idx < 0) return;
    var next = -1;
    if (key === "ArrowRight" || key === "ArrowDown") next = (idx + 1) % tabs.length;
    else if (key === "ArrowLeft" || key === "ArrowUp") next = (idx - 1 + tabs.length) % tabs.length;
    else if (key === "Home") next = 0;
    else if (key === "End") next = tabs.length - 1;
    if (next < 0) return;
    event.preventDefault();
    selectTab(tabName(tabs[next]), true);
  }

  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () { selectTab(tabName(tab), false); });
    tab.addEventListener("keydown", onTabKeydown);
  });

  /* ------------------------------------------------------------------ *
   * Engine banner / errors                                              *
   * ------------------------------------------------------------------ */

  function showEngineBanner() {
    if (!engineBanner || config.wheelAvailable) return;
    clear(engineBanner);
    engineBanner.hidden = false;
    engineBanner.appendChild(el("strong", null, "Browser engine unavailable in this build: "));
    engineBanner.appendChild(document.createTextNode(
      "the CmdProof wheel (cmdproof-" + config.wheelVersion + "-py3-none-any.whl) was not bundled with this site build, so the in-browser engine cannot start and this page will not fake a result. " +
      "You can still render imported cmdproof scan JSON in the JSON tab, install CmdProof locally, or download the release wheel."
    ));
    var links = el("p", "rc-links");
    links.appendChild(linkEl(PYPI_URL, "CmdProof on PyPI"));
    links.appendChild(linkEl(RELEASES_URL, "CmdProof releases on GitHub"));
    engineBanner.appendChild(links);
  }

  function renderError(opts) {
    clearResults();
    clearProgress();
    var card = el("div", "rc-card rc-error");
    card.appendChild(el("p", "rc-error-kicker", "Report card not generated"));
    card.appendChild(el("strong", "rc-error-title", opts.title || "Something went wrong."));
    if (opts.message) card.appendChild(el("p", "rc-error-msg", opts.message));
    if (opts.detail) card.appendChild(el("p", "rc-error-detail", "Technical detail: " + opts.detail));
    if (opts.retryLabel && typeof opts.onRetry === "function") {
      var retry = el("button", "rc-btn rc-btn-primary", opts.retryLabel);
      retry.type = "button";
      retry.addEventListener("click", opts.onRetry);
      card.appendChild(retry);
    }
    if (opts.links && opts.links.length) {
      var p = el("p", "rc-links");
      opts.links.forEach(function (item) { p.appendChild(linkEl(item.href, item.label)); });
      card.appendChild(p);
    }
    resultsEl.appendChild(card);
    setBusy(false);
    announce((opts.title || "Error") + (opts.message ? " " + opts.message : ""));
    try { resultsEl.focus(); } catch (e) { /* ignore */ }
  }

  function showEngineUnavailable() {
    renderError({
      title: "The CmdProof engine bundle is missing from this build of the site.",
      message: "The browser cannot run the real validator without the cmdproof-" + config.wheelVersion + "-py3-none-any.whl wheel, and this report card never fakes a result. You can still import `cmdproof scan --format json` output in the JSON tab, install CmdProof locally, or fetch the wheel from GitHub Releases.",
      links: [
        { href: PYPI_URL, label: "Install from PyPI" },
        { href: RELEASES_URL, label: "CmdProof releases on GitHub" }
      ]
    });
  }

  /* ------------------------------------------------------------------ *
   * Progress display                                                    *
   * ------------------------------------------------------------------ */

  var STAGES = [
    { key: "runtime", label: "Pyodide runtime", detail: "pinned " + config.pyodideVersion + " from jsDelivr" },
    { key: "deps", label: "Python packages", detail: "pydantic, packaging, micropip" },
    { key: "wheel", label: "CmdProof wheel", detail: "same-origin wheel, installed offline" },
    { key: "validating", label: "Static validation", detail: "cmdproof.scan_text(text, policy=\"warn\")" }
  ];

  function clearProgress() {
    clear(progressEl);
  }

  function renderProgress(activeKey, message, showFirstRunHint) {
    clear(progressEl);
    var activeIdx = 0;
    for (var i = 0; i < STAGES.length; i++) {
      if (STAGES[i].key === activeKey) { activeIdx = i; break; }
    }
    var card = el("div", "rc-progress-card");
    var spin = el("span", "rc-spinner");
    spin.setAttribute("aria-hidden", "true");
    card.appendChild(spin);
    var body = el("div", "rc-progress-body");
    body.appendChild(el("strong", "rc-progress-title", message || "Running the CmdProof engine locally…"));
    var list = el("ol", "rc-stages");
    STAGES.forEach(function (stage, idx) {
      var cls = idx < activeIdx ? "done" : (idx === activeIdx ? "active" : "pending");
      var li = el("li", "rc-stage " + cls);
      var mark = el("span", "rc-stage-mark");
      mark.setAttribute("aria-hidden", "true");
      mark.textContent = idx < activeIdx ? "✓" : (idx === activeIdx ? "" : "·");
      li.appendChild(mark);
      var textWrap = el("span", "rc-stage-text");
      textWrap.appendChild(el("span", "rc-stage-label", stage.label));
      textWrap.appendChild(el("span", "rc-stage-detail", stage.detail));
      if (idx < activeIdx) textWrap.appendChild(el("span", "rc-sr", " (done)"));
      if (idx === activeIdx) textWrap.appendChild(el("span", "rc-sr", " (in progress)"));
      li.appendChild(textWrap);
      list.appendChild(li);
    });
    body.appendChild(list);
    if (showFirstRunHint) {
      body.appendChild(el("p", "rc-hint",
        "First run downloads about 10 MB — the Pyodide runtime and Python packages from cdn.jsdelivr.net, plus the CmdProof wheel from this site — and can take 20–60 seconds on a slow connection. Your text stays in this tab and is never uploaded."));
    }
    card.appendChild(body);
    progressEl.appendChild(card);
  }

  /* ------------------------------------------------------------------ *
   * Worker lifecycle                                                    *
   * ------------------------------------------------------------------ */

  function failInit(detail) {
    if (workerRef) {
      try { workerRef.terminate(); } catch (e) { /* ignore */ }
      workerRef = null;
    }
    state.engineState = "failed";
    state.engineInfo = null;
    state.pendingScan = null;
    state.running = false;
    refreshActionBar();
    renderError({
      title: "The browser validation engine could not load.",
      message: "This usually means cdn.jsdelivr.net or the CmdProof wheel could not be downloaded (network or content blocker), or this wheel does not include the scanner API. Check your connection and try again — nothing you entered was uploaded.",
      detail: shortDetail(detail),
      retryLabel: "Retry loading the engine",
      onRetry: function () { retryLastRequest(); },
      links: [
        { href: PYPI_URL, label: "Install from PyPI" },
        { href: RELEASES_URL, label: "CmdProof releases on GitHub" }
      ]
    });
  }

  function failScan(detail) {
    state.pendingScan = null;
    state.running = false;
    refreshActionBar();
    renderError({
      title: "The browser engine could not finish scanning your input.",
      message: "Your text was not uploaded or stored. You can try again; if the problem repeats, check the technical detail or download CmdProof locally.",
      detail: shortDetail(detail),
      retryLabel: "Try again",
      onRetry: function () { retryLastRequest(); },
      links: [
        { href: PYPI_URL, label: "Install from PyPI" },
        { href: RELEASES_URL, label: "CmdProof releases on GitHub" }
      ]
    });
  }

  function retryLastRequest() {
    if (!state.lastRequest) return;
    startBrowserScan(state.lastRequest.items, state.lastRequest.meta);
  }

  function sendNextChunk() {
    var pending = state.pendingScan;
    if (!pending || !workerRef) return;
    var chunk = pending.chunks[pending.chunkIndex];
    if (!chunk || !chunk.length) {
      finishBrowserScan(pending.collected, pending.meta);
      return;
    }
    var doneCount = 0;
    for (var i = 0; i < pending.chunkIndex; i++) doneCount += pending.chunks[i].length;
    var from = doneCount + 1;
    var to = doneCount + chunk.length;
    var label;
    if (pending.items.length === 1) {
      label = chunk[0].filename;
    } else if (chunk.length === 1) {
      label = "file " + from + " of " + pending.items.length;
    } else {
      label = "files " + from + "–" + to + " of " + pending.items.length;
    }
    renderProgress("validating", "Validating " + label + " locally in your browser…", false);
    workerRef.postMessage({
      type: "scan",
      id: pending.id,
      items: chunk.map(function (item) { return { filename: item.filename, text: item.text }; })
    });
  }

  function makeChunks(items) {
    var chunks = [];
    var current = [];
    var chars = 0;
    items.forEach(function (item) {
      var len = item.text.length;
      if (current.length && (current.length >= 2 || chars + len > 180000)) {
        chunks.push(current);
        current = [];
        chars = 0;
      }
      current.push(item);
      chars += len;
    });
    if (current.length) chunks.push(current);
    return chunks;
  }

  function ensureWorker() {
    if (workerRef) return workerRef;
    workerRef = new Worker(config.workerUrl, { type: "module" });
    workerRef.onmessage = function (event) {
      var msg = event.data || {};
      if (msg.type === "status") {
        if (state.engineState === "loading") {
          var stage = msg.stage === "deps" || msg.stage === "wheel" ? msg.stage : "runtime";
          renderProgress(stage, msg.message || "Loading the engine…", true);
        }
        return;
      }
      if (msg.type === "ready") {
        state.engineState = "ready";
        state.engineInfo = {
          cmdproofVersion: String(msg.cmdproofVersion || ""),
          pythonVersion: String(msg.pythonVersion || ""),
          pyodideVersion: String(msg.pyodideVersion || config.pyodideVersion || "")
        };
        refreshActionBar();
        if (state.pendingScan) sendNextChunk();
        return;
      }
      if (msg.type === "scan-result") {
        var pending = state.pendingScan;
        if (!pending || msg.id !== pending.id) return;
        var parsed;
        try {
          parsed = JSON.parse(String(msg.json || "[]"));
        } catch (e) {
          failScan("The engine returned a response that could not be read.");
          return;
        }
        if (!Array.isArray(parsed)) {
          failScan("The engine returned an unexpected response shape.");
          return;
        }
        pending.collected = pending.collected.concat(parsed);
        pending.chunkIndex += 1;
        if (pending.chunkIndex < pending.chunks.length) sendNextChunk();
        else finishBrowserScan(pending.collected, pending.meta);
        return;
      }
      if (msg.type === "error") {
        if (msg.stage === "init") {
          failInit(msg.message);
          return;
        }
        if (state.pendingScan && (msg.id === undefined || msg.id === state.pendingScan.id)) {
          failScan(msg.message);
        }
      }
    };
    workerRef.onerror = function (event) {
      var detail = event && event.message ? event.message : "The worker script failed to start.";
      if (state.engineState === "ready" && state.pendingScan) {
        if (workerRef) { try { workerRef.terminate(); } catch (e) { /* ignore */ } }
        workerRef = null;
        state.engineState = "failed";
        failScan(detail);
      } else {
        failInit(detail);
      }
    };
    return workerRef;
  }

  function startBrowserScan(items, meta) {
    if (!config.wheelAvailable) {
      showEngineUnavailable();
      return;
    }
    state.lastRequest = { items: items, meta: meta };
    state.running = true;
    var scanId = ++state.scanId;
    state.pendingScan = {
      id: scanId,
      items: items,
      meta: meta,
      chunks: makeChunks(items),
      chunkIndex: 0,
      collected: []
    };
    setBusy(true);
    refreshActionBar();
    if (state.engineState === "ready" && workerRef) {
      sendNextChunk();
      return;
    }
    state.engineState = "loading";
    renderProgress("runtime", "Preparing the browser engine in your browser…", true);
    refreshActionBar();
    var w = ensureWorker();
    w.postMessage({
      type: "init",
      config: {
        pyodideBase: config.pyodideBase,
        wheelUrl: config.wheelUrl,
        pyodideVersion: config.pyodideVersion,
        wheelVersion: config.wheelVersion
      }
    });
  }

  function finishBrowserScan(collected, meta) {
    state.pendingScan = null;
    state.running = false;
    refreshActionBar();
    clearProgress();

    var okEntries = [];
    var skippedInputs = (meta.skippedInputs || []).slice();
    collected.forEach(function (item) {
      if (item && item.ok && item.result && typeof item.result === "object") {
        okEntries.push({ filename: String(item.filename || item.result.root || "input"), scan: item.result });
      } else {
        skippedInputs.push({
          name: String((item && item.filename) || "input"),
          code: "scan-error",
          detail: shortDetail((item && item.error) || "the engine could not scan this input")
        });
      }
    });
    if (!okEntries.length) {
      var first = skippedInputs.length ? skippedInputs[skippedInputs.length - 1] : null;
      renderError({
        title: "The browser engine could not scan any of your inputs.",
        message: "No commands were validated. Files are not uploaded or stored; fix the input and try again.",
        detail: first && first.detail ? shortDetail(first.detail) : "",
        retryLabel: "Try again",
        onRetry: function () { retryLastRequest(); }
      });
      return;
    }

    var toolVersions = uniqueStrings(okEntries.map(function (entry) { return entry.scan.tool_version ? String(entry.scan.tool_version) : ""; }));
    var fullMeta = {
      mode: "browser",
      inputMode: meta.inputMode || "paste",
      scanEntries: okEntries,
      inputs: meta.inputs || [],
      skippedInputs: skippedInputs,
      toolVersions: toolVersions,
      policies: ["warn"],
      filesScanned: okEntries.length,
      pyodideVersion: (state.engineInfo && state.engineInfo.pyodideVersion) || config.pyodideVersion,
      pythonVersion: (state.engineInfo && state.engineInfo.pythonVersion) || "",
      engineVersion: (state.engineInfo && state.engineInfo.cmdproofVersion) || (toolVersions[0] || ""),
      wheelVersion: config.wheelVersion,
      importedReport: false
    };
    var analysis = buildAnalysis(okEntries.map(function (entry) { return entry.scan; }), fullMeta);
    var report = { analysis: analysis, meta: fullMeta };
    state.report = report;
    renderReport(report);
  }

  function uniqueStrings(list) {
    var seen = {};
    var out = [];
    list.forEach(function (s) {
      if (s && !seen[s]) { seen[s] = true; out.push(s); }
    });
    return out;
  }

  /* ------------------------------------------------------------------ *
   * Paste / example / clear                                             *
   * ------------------------------------------------------------------ */

  function runPaste() {
    var text = pasteText.value;
    if (!text || !text.trim()) {
      renderError({
        title: "Paste some text first.",
        message: "Paste Markdown, shell, YAML or Dockerfile text, or press “Try a synthetic example” to load a labelled demo README."
      });
      pasteText.focus();
      return;
    }
    if (text.length > MAX_PASTE_CHARS) {
      renderError({
        title: "The pasted text is too large for the browser report card.",
        message: "The limit is " + MAX_PASTE_CHARS.toLocaleString("en-US") + " characters per run (pasted text is " + text.length.toLocaleString("en-US") + "). Split the document or scan files with CmdProof locally."
      });
      pasteText.focus();
      return;
    }
    var filename = (pasteFilename.value || "").trim() || "README.md";
    if (!classifyFilename(filename)) {
      renderError({
        title: "That filename is not a supported input type.",
        message: "Use Markdown (.md, .markdown, .mdx), shell (.sh, .bash, .zsh, .ksh), Dockerfile, Makefile, .github/workflows/*.yml, .gitlab-ci.yml or Compose YAML. The filename only selects the extractor."
      });
      pasteFilename.focus();
      return;
    }
    if (!config.wheelAvailable) {
      showEngineUnavailable();
      return;
    }
    startBrowserScan([{ filename: filename, text: text }], {
      inputMode: "paste",
      inputs: [{ filename: filename, size: text.length, kind: classifyFilename(filename) }],
      skippedInputs: []
    });
  }

  function runFiles() {
    if (!state.files.length) {
      renderError({
        title: "Choose at least one file first.",
        message: "Use the file picker or the folder picker above. Files are read in your browser only and are never uploaded."
      });
      fileInput.focus();
      return;
    }
    if (!config.wheelAvailable) {
      showEngineUnavailable();
      return;
    }
    startBrowserScan(
      state.files.map(function (f) { return { filename: f.filename, text: f.text }; }),
      {
        inputMode: "files",
        inputs: state.files.map(function (f) { return { filename: f.filename, size: f.size, kind: classifyFilename(f.filename) || "file" }; }),
        skippedInputs: snapshotNotices()
      }
    );
  }

  function loadExampleAndRun() {
    if (state.running) return;
    selectTab("paste", false);
    pasteFilename.value = "README.md";
    pasteText.value = EXAMPLE_README;
    if (exampleNote) exampleNote.hidden = false;
    if (!config.wheelAvailable) {
      showEngineUnavailable();
      return;
    }
    runPaste();
  }

  function clearAll() {
    if (state.running) {
      announce("Please wait for the current check to finish before clearing inputs.");
      return;
    }
    pasteFilename.value = "README.md";
    pasteText.value = "";
    if (exampleNote) exampleNote.hidden = true;
    state.files = [];
    state.notices = [];
    state.noticeOverflow = 0;
    fileInput.value = "";
    folderInput.value = "";
    jsonFileInput.value = "";
    jsonText.value = "";
    renderFileList();
    clearProgress();
    resetResultsPlaceholder();
    state.report = null;
    state.lastRequest = null;
    announce("Inputs cleared. Nothing is stored in this browser.");
  }

  /* ------------------------------------------------------------------ *
   * Local file selection (in-memory only)                               *
   * ------------------------------------------------------------------ */

  function looksBinary(bytes) {
    var n = Math.min(bytes.length, 8192);
    for (var i = 0; i < n; i++) {
      if (bytes[i] === 0) return true;
    }
    return false;
  }

  function noticeText(notice) {
    switch (notice.code) {
      case "limit": return "skipped: limit of " + MAX_FILES + " files reached";
      case "too-large": return "skipped: larger than the 150 KB per-file limit" + (notice.detail ? " (" + notice.detail + ")" : "");
      case "unsupported": return "skipped: unsupported file type for CmdProof's scanner";
      case "binary": return "skipped: binary or non-text content";
      case "empty": return "skipped: empty file";
      case "duplicate": return "skipped: a file with this name is already selected";
      case "scan-error": return "not scanned: " + (notice.detail || "the engine rejected this input");
      case "more-skipped": return "skipped: " + (notice.detail || "additional files were skipped");
      default: return "skipped: " + (notice.detail || notice.code || "not supported");
    }
  }

  function processPickedFile(file, fromFolder) {
    var displayName = file.name || "file";
    if (fromFolder) {
      var rel = file.webkitRelativePath || "";
      if (rel) {
        var parts = rel.split("/");
        if (parts.length > 1) parts.shift();
        displayName = parts.join("/");
      }
    }
    displayName = String(displayName).replace(/\\/g, "/");

    function skip(code, detail) {
      if (state.notices.length < MAX_NOTICES) {
        state.notices.push({ name: displayName || "file", code: code, detail: detail || "" });
      } else {
        state.noticeOverflow += 1;
      }
    }

    if (state.files.some(function (f) { return f.filename === displayName; })) {
      skip("duplicate");
      return Promise.resolve();
    }
    if (state.files.length >= MAX_FILES) {
      skip("limit");
      return Promise.resolve();
    }
    if (!file.size) {
      skip("empty");
      return Promise.resolve();
    }
    if (file.size > MAX_FILE_BYTES) {
      skip("too-large", formatBytes(file.size));
      return Promise.resolve();
    }
    if (!classifyFilename(displayName)) {
      skip("unsupported");
      return Promise.resolve();
    }

    var readPromise;
    if (typeof file.arrayBuffer === "function") {
      readPromise = file.arrayBuffer();
    } else {
      readPromise = new Promise(function (resolve, reject) {
        var reader = new FileReader();
        reader.onload = function () { resolve(reader.result); };
        reader.onerror = function () { reject(new Error("Could not read file")); };
        reader.readAsArrayBuffer(file);
      });
    }
    return readPromise.then(function (buffer) {
      var bytes = new Uint8Array(buffer);
      if (looksBinary(bytes)) {
        skip("binary");
        return;
      }
      var text;
      try {
        text = new TextDecoder("utf-8").decode(bytes);
      } catch (e) {
        skip("binary");
        return;
      }
      if (!text || !text.trim()) {
        skip("empty");
        return;
      }
      if (state.files.length >= MAX_FILES) {
        skip("limit");
        return;
      }
      state.files.push({ filename: displayName, text: text, size: file.size });
    }, function () {
      skip("unsupported", "the file could not be read");
    });
  }

  function handlePickedFiles(fileListObj, fromFolder) {
    var picked = Array.prototype.slice.call(fileListObj || []);
    if (!picked.length) return;
    var chain = Promise.resolve();
    var before = state.files.length;
    picked.forEach(function (file) {
      chain = chain.then(function () { return processPickedFile(file, fromFolder); });
    });
    chain.then(function () {
      renderFileList();
      var added = state.files.length - before;
      announce(added ? added + " file" + (added === 1 ? "" : "s") + " added to this tab. Nothing was uploaded." : "No files were added.");
    });
  }

  function renderFileList() {
    clear(fileList);
    clear(fileNotices);
    if (!state.files.length) {
      fileSummary.textContent = "No files selected yet.";
    } else {
      var skippedCount = state.notices.length + state.noticeOverflow;
      fileSummary.textContent = state.files.length + " of " + MAX_FILES + " files ready" + (skippedCount ? " · " + plural(skippedCount, "file") + " skipped" : "");
    }
    state.files.forEach(function (entry, idx) {
      var li = el("li", "rc-file-item");
      var info = el("div", "rc-file-info");
      info.appendChild(el("span", "rc-file-name", entry.filename));
      var kind = classifyFilename(entry.filename);
      info.appendChild(el("span", "rc-file-meta", formatBytes(entry.size) + " · " + kindLabel(kind)));
      li.appendChild(info);
      var remove = el("button", "rc-btn rc-btn-quiet rc-btn-small", "Remove");
      remove.type = "button";
      remove.setAttribute("aria-label", "Remove " + entry.filename + " from the selection");
      remove.addEventListener("click", function () {
        state.files.splice(idx, 1);
        renderFileList();
        announce("Removed " + entry.filename + " from the selection.");
      });
      li.appendChild(remove);
      fileList.appendChild(li);
    });
    state.notices.forEach(function (notice) {
      var li = el("li", "rc-notice");
      li.appendChild(el("span", "rc-notice-name", notice.name));
      li.appendChild(el("span", "rc-notice-reason", noticeText(notice)));
      fileNotices.appendChild(li);
    });
    if (state.noticeOverflow > 0) {
      var more = el("li", "rc-notice rc-notice-more");
      more.textContent = "… and " + state.noticeOverflow + " more skipped file" + (state.noticeOverflow === 1 ? "" : "s") + " (list capped at " + MAX_NOTICES + ").";
      fileNotices.appendChild(more);
    }
  }

  function snapshotNotices() {
    var list = state.notices.slice();
    if (state.noticeOverflow > 0) {
      list.push({ name: "other files", code: "more-skipped", detail: state.noticeOverflow + " additional files skipped" });
    }
    return list;
  }

  /* ------------------------------------------------------------------ *
   * JSON import                                                         *
   * ------------------------------------------------------------------ */

  function isPlainObject(value) {
    return !!value && typeof value === "object" && !Array.isArray(value);
  }

  function validateScanShape(scan, label) {
    if (!isPlainObject(scan)) {
      throw new Error(label + " is not a JSON object.");
    }
    if (scan.schema_version !== undefined && scan.schema_version !== null && String(scan.schema_version) !== "1") {
      throw new Error(label + " has unsupported schema_version " + JSON.stringify(truncate(String(scan.schema_version), 20)) + "; this page understands schema_version 1.");
    }
    if (!Array.isArray(scan.occurrences)) {
      throw new Error(label + " has no occurrences array. Expected a CmdProof ScanResult from `cmdproof scan --format json`.");
    }
    if (scan.occurrences.length > MAX_OCCURRENCES) {
      throw new Error(label + " contains more than " + MAX_OCCURRENCES.toLocaleString("en-US") + " occurrences, above this page's limit.");
    }
    for (var i = 0; i < scan.occurrences.length; i++) {
      var o = scan.occurrences[i];
      if (!isPlainObject(o)) throw new Error(label + ": occurrence " + (i + 1) + " is not an object.");
      if (typeof o.command !== "string") throw new Error(label + ": occurrence " + (i + 1) + " has no command string.");
      if (o.file !== undefined && o.file !== null && typeof o.file !== "string") throw new Error(label + ": occurrence " + (i + 1) + " has a non-string file.");
      if (o.line !== undefined && o.line !== null && (typeof o.line !== "number" || !isFinite(o.line))) throw new Error(label + ": occurrence " + (i + 1) + " has a non-numeric line.");
      if (o.status !== undefined && o.status !== null && ["VALID", "INVALID", "UNVERIFIED", "UNSUPPORTED"].indexOf(o.status) < 0) {
        throw new Error(label + ": occurrence " + (i + 1) + " has an unknown status " + JSON.stringify(truncate(String(o.status), 24)) + ".");
      }
      if (o.skipped_reason !== undefined && o.skipped_reason !== null && typeof o.skipped_reason !== "string") {
        throw new Error(label + ": occurrence " + (i + 1) + " has a non-string skipped_reason.");
      }
      if (o.findings !== undefined && o.findings !== null) {
        if (!Array.isArray(o.findings)) throw new Error(label + ": occurrence " + (i + 1) + " has a malformed findings list.");
        for (var j = 0; j < o.findings.length; j++) {
          if (!isPlainObject(o.findings[j])) throw new Error(label + ": occurrence " + (i + 1) + " has a malformed finding.");
        }
      }
    }
    if (scan.counts !== undefined && scan.counts !== null) {
      if (!isPlainObject(scan.counts)) throw new Error(label + " has a malformed counts object.");
      var keys = Object.keys(scan.counts);
      for (var k = 0; k < keys.length; k++) {
        if (typeof scan.counts[keys[k]] !== "number" || !isFinite(scan.counts[keys[k]])) {
          throw new Error(label + " has a non-numeric counts." + truncate(keys[k], 40) + " value.");
        }
      }
    }
    if (scan.tool_version !== undefined && scan.tool_version !== null && typeof scan.tool_version !== "string") {
      throw new Error(label + " has a non-string tool_version.");
    }
    if (scan.policy !== undefined && scan.policy !== null && typeof scan.policy !== "string") {
      throw new Error(label + " has a non-string policy.");
    }
    if (scan.files_scanned !== undefined && scan.files_scanned !== null && (typeof scan.files_scanned !== "number" || !isFinite(scan.files_scanned))) {
      throw new Error(label + " has a non-numeric files_scanned.");
    }
    return scan;
  }

  function buildFromImportedJson(parsed) {
    var entries = [];
    var skippedInputs = [];
    var scannedFiles = 0;
    var importedReport = false;

    function addScan(scan, fallbackName) {
      validateScanShape(scan, "Scan result" + (fallbackName ? " (" + truncate(fallbackName, 60) + ")" : ""));
      entries.push({ filename: fallbackName || (typeof scan.root === "string" && scan.root ? scan.root : "scan"), scan: scan });
      if (typeof scan.files_scanned === "number" && isFinite(scan.files_scanned)) scannedFiles += Math.max(0, Math.floor(scan.files_scanned));
    }

    if (Array.isArray(parsed)) {
      if (!parsed.length) return { ok: false, title: "That JSON array is empty.", message: "There are no scan results to render." };
      if (parsed.length > MAX_SCANS) return { ok: false, title: "Too many scan results in one import.", message: "This page accepts at most " + MAX_SCANS + " ScanResult objects at once." };
      for (var i = 0; i < parsed.length; i++) addScan(parsed[i], "");
    } else if (isPlainObject(parsed) && parsed.kind === "cmdproof-report-card") {
      if (!Array.isArray(parsed.files)) {
        return { ok: false, title: "That exported report has no files list.", message: "Expected the JSON report downloaded from this page." };
      }
      if (!parsed.files.length) return { ok: false, title: "That exported report contains no scan results.", message: "Nothing to render." };
      if (parsed.files.length > MAX_SCANS) return { ok: false, title: "Too many scan results in one import.", message: "This page accepts at most " + MAX_SCANS + " scan results at once." };
      for (var f = 0; f < parsed.files.length; f++) {
        var fileEntry = parsed.files[f];
        if (!isPlainObject(fileEntry) || !isPlainObject(fileEntry.scan)) {
          return { ok: false, title: "That exported report is malformed.", message: "files[" + f + "] has no scan object." };
        }
        addScan(fileEntry.scan, typeof fileEntry.filename === "string" ? fileEntry.filename : "");
      }
      if (Array.isArray(parsed.skipped_inputs)) {
        parsed.skipped_inputs.forEach(function (item) {
          if (isPlainObject(item)) {
            skippedInputs.push({
              name: typeof item.filename === "string" ? item.filename : (typeof item.name === "string" ? item.name : "input"),
              code: typeof item.code === "string" ? item.code : "skipped",
              detail: typeof item.detail === "string" ? truncate(item.detail, 200) : ""
            });
          }
        });
      }
      importedReport = true;
    } else if (isPlainObject(parsed)) {
      addScan(parsed, "");
    } else {
      return { ok: false, title: "That JSON does not look like CmdProof scan output.", message: "Expected a ScanResult object with an occurrences array, a JSON array of them, or a report exported from this page." };
    }

    var totalOccurrences = 0;
    entries.forEach(function (entry) { totalOccurrences += entry.scan.occurrences.length; });
    if (totalOccurrences > MAX_OCCURRENCES) {
      return { ok: false, title: "That import has too many occurrences for the browser report card.", message: "The limit is " + MAX_OCCURRENCES.toLocaleString("en-US") + " occurrences per report; this import has " + totalOccurrences.toLocaleString("en-US") + "." };
    }

    var occurrenceFiles = [];
    var seenFiles = {};
    entries.forEach(function (entry) {
      entry.scan.occurrences.forEach(function (o) {
        if (typeof o.file === "string" && o.file && !seenFiles[o.file]) {
          seenFiles[o.file] = true;
          occurrenceFiles.push(o.file);
        }
      });
    });

    return {
      ok: true,
      entries: entries,
      skippedInputs: skippedInputs,
      scannedFiles: scannedFiles,
      occurrenceFiles: occurrenceFiles,
      importedReport: importedReport
    };
  }

  function showImportError(title, message) {
    renderError({
      title: title,
      message: message + " Expected: a CmdProof ScanResult (schema_version 1) produced by `cmdproof scan --format json .`.",
      links: [{ href: config.root + "/github-actions/", label: "GitHub Actions guide" }]
    });
  }

  function runImportJson() {
    if (state.running) return;
    var raw = jsonText.value;
    if (!raw || !raw.trim()) {
      renderError({
        title: "Paste or load CmdProof scan JSON first.",
        message: "Generate it with `cmdproof scan --format json .` and paste it above, or choose a .json file."
      });
      jsonText.focus();
      return;
    }
    if (raw.length > MAX_JSON_CHARS) {
      renderError({
        title: "That JSON is too large for the browser report card.",
        message: "The limit is 2 MB of JSON text. Trim the scan output or run CmdProof locally for very large repositories. Nothing was uploaded."
      });
      return;
    }
    var parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (e) {
      showImportError("That text is not valid JSON.", "The browser could not parse it" + (e && e.message ? " (" + shortDetail(e.message) + ")" : "") + ".");
      return;
    }
    var built;
    try {
      built = buildFromImportedJson(parsed);
    } catch (e) {
      showImportError("That JSON does not look like CmdProof scan output.", shortDetail(e && e.message ? e.message : String(e)) || "The structure is unexpected.");
      return;
    }
    if (!built.ok) {
      showImportError(built.title, built.message);
      return;
    }

    var toolVersions = uniqueStrings(built.entries.map(function (entry) { return entry.scan.tool_version ? String(entry.scan.tool_version) : ""; }));
    var policies = uniqueStrings(built.entries.map(function (entry) { return entry.scan.policy ? String(entry.scan.policy) : ""; }));
    if (!toolVersions.length) toolVersions = ["unknown"];
    var inputs = built.entries.map(function (entry) { return { filename: entry.filename, size: 0, kind: "imported" }; });
    var meta = {
      mode: "imported",
      inputMode: "imported",
      scanEntries: built.entries,
      inputs: inputs,
      skippedInputs: built.skippedInputs,
      toolVersions: toolVersions,
      policies: policies.length ? policies : ["unknown"],
      filesScanned: built.scannedFiles || built.occurrenceFiles.length,
      occurrenceFiles: built.occurrenceFiles,
      pyodideVersion: "",
      pythonVersion: "",
      engineVersion: "",
      wheelVersion: config.wheelVersion,
      importedReport: built.importedReport
    };
    var analysis = buildAnalysis(built.entries.map(function (entry) { return entry.scan; }), meta);
    var report = { analysis: analysis, meta: meta };
    state.report = report;
    clearProgress();
    renderReport(report);
  }

  /* ------------------------------------------------------------------ *
   * Aggregation                                                         *
   * ------------------------------------------------------------------ */

  function normalizeStatus(value) {
    if (value === "VALID" || value === "INVALID" || value === "UNVERIFIED") return value;
    return null;
  }

  function normalizeEvidence(ev) {
    ev = isPlainObject(ev) ? ev : {};
    var docs = [];
    if (Array.isArray(ev.docs)) {
      ev.docs.forEach(function (d) {
        var u = safeHttpUrl(d);
        if (u && docs.indexOf(u) < 0) docs.push(u);
      });
    }
    return {
      source: ev.source ? String(ev.source) : "",
      reference: ev.reference ? String(ev.reference) : "",
      docs: docs,
      specName: ev.spec_name ? String(ev.spec_name) : "",
      specVersion: ev.spec_version ? String(ev.spec_version) : "",
      explanation: ev.explanation ? String(ev.explanation) : ""
    };
  }

  function normalizeFinding(f) {
    f = isPlainObject(f) ? f : {};
    return {
      code: f.code ? String(f.code) : "FINDING",
      severity: f.severity ? String(f.severity) : "",
      message: f.message ? String(f.message) : "",
      token: f.token !== undefined && f.token !== null ? String(f.token) : "",
      option: f.option !== undefined && f.option !== null ? String(f.option) : "",
      suggestion: f.suggestion !== undefined && f.suggestion !== null && String(f.suggestion) !== "" ? String(f.suggestion) : "",
      suggestionConfidence: f.suggestion_confidence ? String(f.suggestion_confidence) : "",
      confidence: f.confidence ? String(f.confidence) : "",
      cliVersion: f.cli_version ? String(f.cli_version) : "",
      definitive: f.definitive === true,
      docRef: safeHttpUrl(f.doc_ref),
      evidence: normalizeEvidence(f.evidence)
    };
  }

  function cliFamily(command) {
    var s = String(command || "").trim();
    if (!s) return "(empty)";
    var guard = 0;
    while (guard < 8 && /^[A-Za-z_][A-Za-z0-9_]*=/.test(s)) {
      s = s.replace(/^\S+\s*/, "");
      guard++;
    }
    var token = (s.split(/\s+/)[0] || "").replace(/^["']+|["']+$/g, "");
    var base = token.replace(/\\/g, "/").split("/").pop() || token;
    return (base || "(unknown)").toLowerCase();
  }

  function buildAnalysis(scans, meta) {
    var occurrences = [];
    scans.forEach(function (scan) {
      var rootFallback = typeof scan.root === "string" && scan.root ? scan.root : "scan";
      var list = Array.isArray(scan.occurrences) ? scan.occurrences : [];
      list.forEach(function (raw) {
        var rawStatus = raw.status;
        var status = normalizeStatus(rawStatus);
        var skippedReason = raw.skipped_reason ? String(raw.skipped_reason) : null;
        if (!status && rawStatus === "UNSUPPORTED") skippedReason = skippedReason || "unsupported-syntax";
        var findings = Array.isArray(raw.findings) ? raw.findings.map(normalizeFinding) : [];
        occurrences.push({
          file: typeof raw.file === "string" && raw.file ? raw.file : rootFallback,
          line: typeof raw.line === "number" && isFinite(raw.line) ? Math.max(0, Math.floor(raw.line)) : 0,
          source: raw.source ? String(raw.source) : "",
          command: String(raw.command || ""),
          status: status,
          skippedReason: status ? null : skippedReason,
          findings: findings
        });
      });
    });

    var counts = {
      discovered: occurrences.length,
      valid: 0,
      invalid: 0,
      unverified: 0,
      skippedUnsupported: 0,
      skippedPlaceholder: 0,
      skippedBuiltinInList: 0,
      skippedFileTooLarge: 0,
      skippedEmpty: 0,
      skippedOther: 0,
      specChecked: 0,
      findings: 0
    };
    var byCliMap = {};
    var fileMap = {};
    var fileOrder = [];

    occurrences.forEach(function (occ) {
      if (occ.status === "VALID") { counts.valid++; counts.specChecked++; }
      else if (occ.status === "INVALID") { counts.invalid++; counts.specChecked++; }
      else if (occ.status === "UNVERIFIED") { counts.unverified++; }
      else {
        var r = occ.skippedReason || "";
        if (r === "unsupported-syntax") counts.skippedUnsupported++;
        else if (r === "placeholder-template") counts.skippedPlaceholder++;
        else if (r === "shell-builtin-or-utility") counts.skippedBuiltinInList++;
        else if (r === "file-too-large") counts.skippedFileTooLarge++;
        else if (r === "empty") counts.skippedEmpty++;
        else counts.skippedOther++;
      }
      counts.findings += occ.findings.length;

      var family = cliFamily(occ.command);
      var row = byCliMap[family];
      if (!row) {
        row = { family: family, discovered: 0, valid: 0, invalid: 0, unverified: 0, skipped: 0 };
        byCliMap[family] = row;
      }
      row.discovered++;
      if (occ.status === "VALID") row.valid++;
      else if (occ.status === "INVALID") row.invalid++;
      else if (occ.status === "UNVERIFIED") row.unverified++;
      else row.skipped++;

      var fileRow = fileMap[occ.file];
      if (!fileRow) {
        fileRow = { file: occ.file, discovered: 0, valid: 0, invalid: 0, unverified: 0, skipped: 0 };
        fileMap[occ.file] = fileRow;
        fileOrder.push(occ.file);
      }
      fileRow.discovered++;
      if (occ.status === "VALID") fileRow.valid++;
      else if (occ.status === "INVALID") fileRow.invalid++;
      else if (occ.status === "UNVERIFIED") fileRow.unverified++;
      else fileRow.skipped++;
    });

    counts.validated = counts.valid + counts.invalid + counts.unverified;
    counts.skippedTotal = counts.discovered - counts.validated;

    var extraBuiltin = 0;
    scans.forEach(function (scan) {
      var c = isPlainObject(scan.counts) ? scan.counts : {};
      if (typeof c.skipped_builtin === "number" && isFinite(c.skipped_builtin)) {
        extraBuiltin += Math.max(0, Math.floor(c.skipped_builtin));
      }
    });
    counts.extraBuiltinSkipped = extraBuiltin;
    counts.builtinSkipped = extraBuiltin + counts.skippedBuiltinInList;
    counts.otherSkipped = counts.skippedOther + counts.skippedFileTooLarge + counts.skippedEmpty;

    if (meta && meta.mode === "browser" && Array.isArray(meta.inputs)) {
      meta.inputs.forEach(function (input) {
        if (input && input.filename && !fileMap[input.filename]) {
          var zero = { file: input.filename, discovered: 0, valid: 0, invalid: 0, unverified: 0, skipped: 0 };
          fileMap[input.filename] = zero;
          fileOrder.push(input.filename);
        }
      });
    }

    var byCli = Object.keys(byCliMap).map(function (k) { return byCliMap[k]; });
    byCli.sort(function (a, b) {
      return (b.discovered - a.discovered) || (b.invalid - a.invalid) || (b.skipped - a.skipped) || a.family.localeCompare(b.family);
    });
    var files = fileOrder.map(function (name) { return fileMap[name]; });

    var findingsList = occurrences.filter(function (o) { return o.status === "INVALID" || o.status === "UNVERIFIED"; });
    var validList = occurrences.filter(function (o) { return o.status === "VALID"; });
    var skippedList = occurrences.filter(function (o) { return !o.status; });

    return {
      occurrences: occurrences,
      counts: counts,
      byCli: byCli,
      files: files,
      findingsList: findingsList,
      validList: validList,
      skippedList: skippedList
    };
  }

  /* ------------------------------------------------------------------ *
   * Shared report labels                                                *
   * ------------------------------------------------------------------ */

  function versionLabel(meta) {
    return meta.toolVersions && meta.toolVersions.length ? meta.toolVersions.join(", ") : "unknown";
  }

  function policyLabel(meta) {
    return meta.policies && meta.policies.length ? meta.policies.join(", ") : "unknown";
  }

  function filesAnalyzed(report) {
    var meta = report.meta;
    if (meta.mode === "browser") return meta.scanEntries.length;
    if (meta.filesScanned) return meta.filesScanned;
    return report.analysis.files.length || meta.scanEntries.length;
  }

  function sourceLabel(meta) {
    if (meta.mode === "browser") {
      return "Browser engine · CmdProof " + versionLabel(meta) + (meta.pyodideVersion ? " · Pyodide " + meta.pyodideVersion : "");
    }
    return "Imported scan JSON (not re-validated) · tool version " + versionLabel(meta);
  }

  function skipReasonLabel(reason) {
    switch (reason) {
      case "unsupported-syntax": return "unsupported shell syntax — compound command, pipeline or redirection; not validated";
      case "placeholder-template": return "template placeholder — not validated";
      case "shell-builtin-or-utility": return "shell builtin or common utility — not a CLI with a spec";
      case "file-too-large": return "file too large for the scanner";
      case "empty": return "empty command";
      default: return reason ? String(reason) : "skipped";
    }
  }

  function correctedCommand(command, finding) {
    if (!finding || !finding.suggestion || !finding.token) return null;
    var token = String(finding.token);
    if (!token) return null;
    var idx = -1;
    var from = 0;
    while (true) {
      var at = command.indexOf(token, from);
      if (at < 0) break;
      var before = at === 0 ? "" : command.charAt(at - 1);
      var after = command.charAt(at + token.length);
      var boundaryBefore = at === 0 || /[\s"'=]/.test(before);
      var boundaryAfter = after === "" || /[\s"'=]/.test(after);
      if (boundaryBefore && boundaryAfter) { idx = at; break; }
      from = at + 1;
    }
    if (idx < 0) idx = command.indexOf(token);
    if (idx < 0) return null;
    return command.slice(0, idx) + finding.suggestion + command.slice(idx + token.length);
  }

  /* ------------------------------------------------------------------ *
   * Report rendering                                                    *
   * ------------------------------------------------------------------ */

  function renderReport(report) {
    var analysis = report.analysis;
    var meta = report.meta;
    clearResults();
    clearProgress();
    var article = el("article", "rc-report");

    /* Header */
    var head = el("header", "rc-report-head");
    var eyebrow = el("p", "rc-report-eyebrow");
    eyebrow.appendChild(el("span", null, "Command reliability report card"));
    var stamp = el("span", "rc-stamp", "Local · static check");
    eyebrow.appendChild(stamp);
    head.appendChild(eyebrow);
    var title = el("h3", "rc-report-title", "Command reliability report");
    title.id = "rc-report-title";
    head.appendChild(title);
    var metaLine = el("p", "rc-report-meta", sourceLabel(meta) + " · policy " + policyLabel(meta) + " · generated " + new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC");
    head.appendChild(metaLine);
    article.appendChild(head);

    /* Score */
    article.appendChild(buildScoreSection(report));

    /* Voluntary feedback link (no input prefill, no tracking) */
    article.appendChild(buildFeedbackSection());

    /* Skipped breakdown */
    article.appendChild(buildSkipBreakdown(analysis));

    /* CLI family table */
    article.appendChild(buildFamilySection(analysis));

    /* Findings */
    article.appendChild(buildFindingsSection(analysis));

    /* Valid + skipped lists */
    article.appendChild(buildListsSection(analysis));

    /* Per-file table */
    article.appendChild(buildFilesSection(analysis));

    /* Method + limitations */
    article.appendChild(buildMethodSection(report));

    /* Exports */
    article.appendChild(buildExportSection(report));

    resultsEl.appendChild(article);
    setBusy(false);

    var c = analysis.counts;
    announce("Report ready. " + plural(c.discovered, "command") + " discovered, " + c.validated + " validated (" + pctText(c.validated, c.discovered) + " coverage), " + c.invalid + " invalid, " + c.unverified + " unverified.");
    try { resultsEl.focus(); } catch (e) { /* ignore */ }
  }

  function buildFeedbackSection() {
    var section = el("section", "rc-feedback");
    section.setAttribute("aria-label", "Feedback");
    var link = linkEl(FEEDBACK_URL, "What did you check, and what happened?");
    link.className = "rc-btn rc-btn-ghost rc-btn-small";
    link.setAttribute("target", "_blank");
    section.appendChild(link);
    section.appendChild(el("p", "rc-hint",
      "Optional feedback on GitHub. GitHub issues are public — don't include secrets, private commands or paths. Nothing from your input is attached or prefilled."));
    return section;
  }

  function buildScoreSection(report) {
    var counts = report.analysis.counts;
    var section = el("section", "rc-score");
    section.setAttribute("aria-label", "Coverage summary");

    var main = el("div", "rc-score-main");
    main.appendChild(el("p", "rc-score-kicker", "Coverage"));
    var figure = el("p", "rc-score-figure");
    if (counts.discovered) {
      figure.appendChild(el("span", "rc-score-pct", pctText(counts.validated, counts.discovered)));
    } else {
      figure.appendChild(el("span", "rc-score-pct rc-score-pct-empty", "—"));
    }
    main.appendChild(figure);
    main.appendChild(el("p", "rc-score-cap", counts.discovered ? "of discovered commands validated" : "no commands discovered"));
    var fraction = el("p", "rc-score-fraction");
    fraction.appendChild(el("strong", null, counts.validated + " of " + counts.discovered));
    fraction.appendChild(document.createTextNode(" discovered occurrences validated (VALID + INVALID + UNVERIFIED). "));
    fraction.appendChild(el("span", "rc-muted", counts.specChecked + " matched a built-in spec (VALID or INVALID); " + counts.unverified + (counts.unverified === 1 ? " was" : " were") + " UNVERIFIED."));
    main.appendChild(fraction);
    var formula = el("p", "rc-score-formula", "Coverage = validated ÷ discovered = " + counts.validated + " ÷ " + counts.discovered + (counts.discovered ? " = " + pctText(counts.validated, counts.discovered) : "") + ". Skipped occurrences stay in the denominator.");
    main.appendChild(formula);
    section.appendChild(main);

    var side = el("div", "rc-score-side");
    var bar = el("div", "rc-bar");
    bar.setAttribute("aria-hidden", "true");
    if (counts.discovered) {
      [["valid", counts.valid], ["invalid", counts.invalid], ["unverified", counts.unverified], ["skipped", counts.skippedTotal]].forEach(function (pair) {
        if (!pair[1]) return;
        var seg = el("span", "rc-bar-seg " + pair[0]);
        seg.style.width = pctValue(pair[1], counts.discovered).toFixed(3) + "%";
        bar.appendChild(seg);
      });
    } else {
      bar.className = "rc-bar rc-bar-empty";
    }
    side.appendChild(bar);

    var stats = el("dl", "rc-stats");
    [
      ["valid", "VALID", counts.valid, "Matches the verified spec — not execution approval"],
      ["invalid", "INVALID", counts.invalid, "At least one error-level finding"],
      ["unverified", "UNVERIFIED", counts.unverified, "No verified rule covers it — not a pass"],
      ["skipped", "SKIPPED", counts.skippedTotal, "Extracted but not validated"]
    ].forEach(function (item) {
      var wrap = el("div", "rc-stat rc-stat-" + item[0]);
      wrap.appendChild(el("dt", null, item[1]));
      var dd = el("dd");
      dd.appendChild(el("span", "rc-stat-num", String(item[2])));
      dd.appendChild(el("span", "rc-stat-sub", (counts.discovered ? pctText(item[2], counts.discovered) + " of discovered" : "—") + " · " + item[3]));
      wrap.appendChild(dd);
      stats.appendChild(wrap);
    });
    side.appendChild(stats);
    section.appendChild(side);
    return section;
  }

  function buildSkipBreakdown(analysis) {
    var c = analysis.counts;
    var wrap = el("section", "rc-skipwrap");
    wrap.setAttribute("aria-label", "Skipped breakdown");
    var list = el("ul", "rc-skipgrid");
    [
      ["Unsupported shell syntax", c.skippedUnsupported, "Compound commands (pipelines, &&, ||, redirections, substitutions) are skipped as occurrences, not validated."],
      ["Template placeholders", c.skippedPlaceholder, "Commands containing template variables are skipped as occurrences, not validated."],
      ["Shell builtins & utilities skipped", c.builtinSkipped, "Counted by the scanner before reporting (cd, echo, ls, pip, curl…); not included in discovered occurrences."],
      ["Other skipped", c.otherSkipped, "Empty, oversized or otherwise skipped occurrences."]
    ].forEach(function (row) {
      var li = el("li", "rc-skipitem");
      li.appendChild(el("span", "rc-skipnum", String(row[1])));
      var text = el("span", "rc-skiptext");
      text.appendChild(el("strong", null, row[0]));
      text.appendChild(el("span", null, row[2]));
      li.appendChild(text);
      list.appendChild(li);
    });
    wrap.appendChild(list);
    return wrap;
  }

  function buildFamilySection(analysis) {
    var section = el("section", "rc-block");
    section.setAttribute("aria-labelledby", "rc-report-cli-title");
    var head = el("div", "rc-block-head");
    var h = el("h4", "rc-block-title", "Findings by CLI family");
    h.id = "rc-report-cli-title";
    head.appendChild(h);
    head.appendChild(el("p", "rc-block-note", "Family = first token of each extracted command. Skipped occurrences are included so every discovered command is accounted for."));
    section.appendChild(head);

    if (!analysis.byCli.length) {
      section.appendChild(el("p", "rc-none", "No command occurrences were discovered in this input."));
      return section;
    }

    var maxRows = 25;
    var rows = analysis.byCli.slice(0, maxRows);
    var wrap = el("div", "rc-table-wrap");
    wrap.setAttribute("tabindex", "0");
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", "Counts per CLI family table");
    var table = el("table", "rc-table");
    var caption = el("caption", "rc-sr", "Counts per CLI family");
    table.appendChild(caption);
    var thead = el("thead");
    var tr = el("tr");
    ["CLI family", "Discovered", "Valid", "Invalid", "Unverified", "Skipped"].forEach(function (label, i) {
      var th = el("th", null, label);
      th.scope = "col";
      if (i > 0) th.className = "rc-num";
      tr.appendChild(th);
    });
    thead.appendChild(tr);
    table.appendChild(thead);
    var tbody = el("tbody");
    rows.forEach(function (row) {
      var r = el("tr");
      var th = el("th", null, row.family);
      th.scope = "row";
      th.className = "rc-family";
      r.appendChild(th);
      [
        [row.discovered, "rc-num"],
        [row.valid, "rc-num rc-col-valid"],
        [row.invalid, "rc-num rc-col-invalid"],
        [row.unverified, "rc-num rc-col-unverified"],
        [row.skipped, "rc-num rc-col-skipped"]
      ].forEach(function (cell) {
        var td = el("td", cell[1] + (cell[0] ? "" : " rc-zero"), String(cell[0]));
        r.appendChild(td);
      });
      tbody.appendChild(r);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
    section.appendChild(wrap);
    if (analysis.byCli.length > maxRows) {
      section.appendChild(el("p", "rc-hint", "Showing the first " + maxRows + " of " + analysis.byCli.length + " CLI families. Download the JSON report for every family."));
    }
    return section;
  }

  function renderFindingCard(occ, index) {
    var card = el("article", "rc-finding rc-finding--" + (occ.status === "INVALID" ? "invalid" : "unverified"));
    var head = el("header", "rc-finding-head");
    head.appendChild(el("span", "rc-badge " + (occ.status === "INVALID" ? "invalid" : "unverified"), occ.status));
    var loc = el("span", "rc-finding-loc", occ.file + (occ.line ? ":" + occ.line : ""));
    head.appendChild(loc);
    if (occ.source) head.appendChild(el("span", "rc-finding-source", occ.source));
    card.appendChild(head);

    var cmd = el("p", "rc-cmdline");
    var code = el("code", "rc-cmd", occ.command);
    cmd.appendChild(code);
    card.appendChild(cmd);

    if (!occ.findings.length) {
      card.appendChild(el("p", "rc-none", "No finding details were recorded for this occurrence."));
      return card;
    }

    var list = el("ul", "rc-finding-items");
    occ.findings.forEach(function (finding) {
      var li = el("li", "rc-finding-item");
      var meta = el("div", "rc-finding-meta");
      meta.appendChild(el("span", "rc-code-chip", finding.code));
      if (finding.severity) meta.appendChild(el("span", "rc-sev rc-sev-" + finding.severity, finding.severity));
      if (finding.confidence) meta.appendChild(el("span", "rc-conf", finding.confidence + " confidence"));
      if (finding.cliVersion) meta.appendChild(el("span", "rc-conf", "spec v" + finding.cliVersion));
      li.appendChild(meta);
      if (finding.message) li.appendChild(el("p", "rc-message", finding.message));

      var corrected = correctedCommand(occ.command, finding);
      var highConfidence = finding.suggestionConfidence === "high";
      if (finding.suggestion && highConfidence && corrected !== null) {
        var box = el("div", "rc-suggestion");
        box.appendChild(el("p", "rc-suggestion-label", "Suggested correction — high confidence (preview only; never applied automatically)"));
        var diff = el("div", "rc-diff");
        var row1 = el("div", "rc-diff-row");
        row1.appendChild(el("span", "rc-diff-tag", "original"));
        row1.appendChild(el("code", null, occ.command));
        diff.appendChild(row1);
        var row2 = el("div", "rc-diff-row rc-diff-fix");
        row2.appendChild(el("span", "rc-diff-tag", "suggested"));
        row2.appendChild(el("code", null, corrected));
        diff.appendChild(row2);
        box.appendChild(diff);
        var copyBtn = el("button", "rc-btn rc-btn-small rc-btn-ghost", "Copy corrected command");
        copyBtn.type = "button";
        copyBtn.setAttribute("aria-label", "Copy corrected command for " + truncate(occ.command, 60));
        copyBtn.addEventListener("click", function () { copyText(corrected, copyBtn, "Copied"); });
        box.appendChild(copyBtn);
        box.appendChild(el("p", "rc-hint", "Replace " + finding.token + " with " + finding.suggestion + " only after checking the evidence."));
        li.appendChild(box);
      } else if (finding.suggestion) {
        var note = el("p", "rc-suggestion-note");
        note.appendChild(document.createTextNode("Suggestion" + (finding.suggestionConfidence ? " (" + finding.suggestionConfidence + " confidence)" : "") + ": replace "));
        note.appendChild(el("code", null, finding.token || "the flagged token"));
        note.appendChild(document.createTextNode(" with "));
        note.appendChild(el("code", null, finding.suggestion));
        note.appendChild(document.createTextNode(". Review the evidence before changing the command."));
        li.appendChild(note);
      }

      /* Evidence */
      var evidence = finding.evidence || normalizeEvidence(null);
      var docs = evidence.docs.slice();
      if (finding.docRef && docs.indexOf(finding.docRef) < 0) docs.unshift(finding.docRef);
      var hasEvidence = docs.length || evidence.source || evidence.reference || evidence.specName || evidence.explanation;
      if (!hasEvidence) {
        li.appendChild(el("p", "rc-evidence-none", "No external evidence link was recorded for this finding."));
      } else {
        var details = el("details", "rc-evidence");
        var specLabel = evidence.specName ? evidence.specName + (evidence.specVersion ? " " + evidence.specVersion : "") : "";
        details.appendChild(el("summary", null, "Evidence" + (specLabel ? " · " + specLabel : (evidence.source ? " · " + evidence.source : ""))));
        var dl = el("dl", "rc-evidence-list");
        function addRow(label, value) {
          if (!value) return;
          var row = el("div");
          row.appendChild(el("dt", null, label));
          row.appendChild(el("dd", null, value));
          dl.appendChild(row);
        }
        addRow("Source", evidence.source);
        addRow("Reference", evidence.reference);
        addRow("Specification", specLabel);
        addRow("CLI version", finding.cliVersion);
        if (evidence.explanation) addRow("Explanation", evidence.explanation);
        details.appendChild(dl);
        if (docs.length) {
          var docList = el("ul", "rc-evidence-docs");
          docs.forEach(function (url) {
            var item = el("li");
            item.appendChild(linkEl(url));
            docList.appendChild(item);
          });
          details.appendChild(docList);
        }
        li.appendChild(details);
      }
      list.appendChild(li);
    });
    card.appendChild(list);
    return card;
  }

  function buildFindingsSection(analysis) {
    var section = el("section", "rc-block");
    section.setAttribute("aria-labelledby", "rc-report-findings-title");
    var head = el("div", "rc-block-head");
    var h = el("h4", "rc-block-title");
    h.id = "rc-report-findings-title";
    h.appendChild(document.createTextNode("Findings "));
    h.appendChild(el("span", "rc-count-pill", String(analysis.findingsList.length)));
    head.appendChild(h);
    head.appendChild(el("p", "rc-block-note", "Occurrences with status INVALID or UNVERIFIED, in scan order. Suggestions are previews only."));
    section.appendChild(head);

    if (!analysis.findingsList.length) {
      var none = el("p", "rc-callout rc-callout-good", "No INVALID or UNVERIFIED commands were found in this scan. Commands that were skipped (compound shell, template placeholders, shell builtins) were not validated, and VALID is not execution approval.");
      section.appendChild(none);
      return section;
    }

    var filter = { value: "ALL" };
    var filterBar = el("div", "rc-filter");
    filterBar.setAttribute("role", "group");
    filterBar.setAttribute("aria-label", "Filter findings by status");
    var listWrap = el("div", "rc-findings-list");

    function paint() {
      clear(listWrap);
      var shown = analysis.findingsList.filter(function (o) { return filter.value === "ALL" || o.status === filter.value; });
      if (!shown.length) {
        listWrap.appendChild(el("p", "rc-none", "No " + filter.value + " findings in this report."));
        return;
      }
      shown.forEach(function (occ, idx) { listWrap.appendChild(renderFindingCard(occ, idx)); });
    }

    [
      ["ALL", "All", analysis.findingsList.length],
      ["INVALID", "Invalid", analysis.counts.invalid],
      ["UNVERIFIED", "Unverified", analysis.counts.unverified]
    ].forEach(function (spec) {
      var btn = el("button", "rc-filter-btn", spec[1] + " (" + spec[2] + ")");
      btn.type = "button";
      btn.setAttribute("aria-pressed", spec[0] === filter.value ? "true" : "false");
      btn.addEventListener("click", function () {
        filter.value = spec[0];
        Array.prototype.forEach.call(filterBar.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", "false"); });
        btn.setAttribute("aria-pressed", "true");
        paint();
        announce("Showing " + spec[1] + " findings (" + spec[2] + ").");
      });
      filterBar.appendChild(btn);
    });
    section.appendChild(filterBar);
    section.appendChild(listWrap);
    paint();
    return section;
  }

  function buildListsSection(analysis) {
    var section = el("section", "rc-block rc-collapsibles");
    var cap = 200;

    var validDetails = el("details", "rc-collapsible");
    var validSummary = el("summary");
    validSummary.appendChild(document.createTextNode("Valid commands "));
    validSummary.appendChild(el("span", "rc-count-pill", String(analysis.validList.length)));
    validDetails.appendChild(validSummary);
    if (!analysis.validList.length) {
      validDetails.appendChild(el("p", "rc-none", "No VALID occurrences in this scan."));
    } else {
      if (analysis.validList.length > cap) {
        validDetails.appendChild(el("p", "rc-hint", "Showing the first " + cap + " of " + analysis.validList.length + " VALID occurrences. Download the JSON report for the full list."));
      }
      var validUl = el("ul", "rc-plain-list");
      analysis.validList.slice(0, cap).forEach(function (occ) {
        var li = el("li");
        li.appendChild(el("span", "rc-plain-loc", occ.file + (occ.line ? ":" + occ.line : "")));
        li.appendChild(el("code", "rc-plain-cmd", occ.command));
        validUl.appendChild(li);
      });
      validDetails.appendChild(validUl);
    }
    section.appendChild(validDetails);

    var skipDetails = el("details", "rc-collapsible");
    var skipSummary = el("summary");
    skipSummary.appendChild(document.createTextNode("Skipped occurrences (not validated) "));
    skipSummary.appendChild(el("span", "rc-count-pill", String(analysis.skippedList.length)));
    skipDetails.appendChild(skipSummary);
    skipDetails.appendChild(el("p", "rc-hint", "These occurrences were extracted but not validated. They stay in the discovered denominator."));
    if (!analysis.skippedList.length) {
      skipDetails.appendChild(el("p", "rc-none", "No skipped occurrences in this scan."));
    } else {
      if (analysis.skippedList.length > cap) {
        skipDetails.appendChild(el("p", "rc-hint", "Showing the first " + cap + " of " + analysis.skippedList.length + " skipped occurrences. Download the JSON report for the full list."));
      }
      var skipUl = el("ul", "rc-plain-list");
      analysis.skippedList.slice(0, cap).forEach(function (occ) {
        var li = el("li");
        li.appendChild(el("span", "rc-plain-loc", occ.file + (occ.line ? ":" + occ.line : "")));
        li.appendChild(el("code", "rc-plain-cmd", occ.command));
        li.appendChild(el("span", "rc-plain-reason", skipReasonLabel(occ.skippedReason)));
        skipUl.appendChild(li);
      });
      skipDetails.appendChild(skipUl);
    }
    section.appendChild(skipDetails);
    return section;
  }

  function buildFilesSection(analysis) {
    var section = el("section", "rc-block");
    section.setAttribute("aria-labelledby", "rc-report-files-title");
    var head = el("div", "rc-block-head");
    var h = el("h4", "rc-block-title", "Per-file breakdown");
    h.id = "rc-report-files-title";
    head.appendChild(h);
    head.appendChild(el("p", "rc-block-note", "Files with no extracted commands show zeros; files that were skipped before scanning are listed under the report method."));
    section.appendChild(head);
    if (!analysis.files.length) {
      section.appendChild(el("p", "rc-none", "No files in this report."));
      return section;
    }
    var maxRows = 100;
    var wrap = el("div", "rc-table-wrap");
    wrap.setAttribute("tabindex", "0");
    wrap.setAttribute("role", "region");
    wrap.setAttribute("aria-label", "Per-file counts table");
    var table = el("table", "rc-table");
    table.appendChild(el("caption", "rc-sr", "Per-file counts"));
    var thead = el("thead");
    var tr = el("tr");
    ["File", "Discovered", "Valid", "Invalid", "Unverified", "Skipped"].forEach(function (label, i) {
      var th = el("th", null, label);
      th.scope = "col";
      if (i > 0) th.className = "rc-num";
      tr.appendChild(th);
    });
    thead.appendChild(tr);
    table.appendChild(thead);
    var tbody = el("tbody");
    analysis.files.slice(0, maxRows).forEach(function (row) {
      var r = el("tr");
      var th = el("th", null, row.file);
      th.scope = "row";
      th.className = "rc-file-cell";
      r.appendChild(th);
      [
        [row.discovered, "rc-num"],
        [row.valid, "rc-num rc-col-valid"],
        [row.invalid, "rc-num rc-col-invalid"],
        [row.unverified, "rc-num rc-col-unverified"],
        [row.skipped, "rc-num rc-col-skipped"]
      ].forEach(function (cell) { r.appendChild(el("td", cell[1] + (cell[0] ? "" : " rc-zero"), String(cell[0]))); });
      tbody.appendChild(r);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
    section.appendChild(wrap);
    if (analysis.files.length > maxRows) {
      section.appendChild(el("p", "rc-hint", "Showing the first " + maxRows + " of " + analysis.files.length + " files. Download the JSON report for all files."));
    }
    return section;
  }

  function buildMethodSection(report) {
    var analysis = report.analysis;
    var meta = report.meta;
    var section = el("section", "rc-block rc-methodbox");
    section.setAttribute("aria-labelledby", "rc-report-method-title");
    var head = el("div", "rc-block-head");
    var h = el("h4", "rc-block-title", "Limitations & method");
    h.id = "rc-report-method-title";
    head.appendChild(h);
    head.appendChild(el("p", "rc-block-note", "How this report was produced and what it does not claim."));
    section.appendChild(head);

    var dl = el("dl", "rc-method-grid");
    function addRow(label, value) {
      var row = el("div");
      row.appendChild(el("dt", null, label));
      row.appendChild(el("dd", null, value));
      dl.appendChild(row);
    }
    if (meta.mode === "browser") {
      addRow("Validation mode", "Real CmdProof " + versionLabel(meta) + " engine run in this browser via Pyodide " + (meta.pyodideVersion || "unknown") + (meta.pythonVersion ? " (Python " + meta.pythonVersion + ")" : "") + ". API: cmdproof.scan_text(text, filename=…, policy=\"warn\").");
    } else {
      addRow("Validation mode", "Rendered from imported CmdProof scan JSON (tool version " + versionLabel(meta) + "). Validation was not re-run in this browser.");
    }
    addRow("Policy", policyLabel(meta) + " (report-only)");
    addRow("Target version override", "None — each CLI spec uses the version bundled with CmdProof " + versionLabel(meta));
    addRow("Files analyzed", String(filesAnalyzed(report)) + (analysis.counts.discovered ? " · " + plural(analysis.counts.discovered, "discovered occurrence") : ""));
    var inputNames = (meta.inputs || []).map(function (i) { return i.filename; }).slice(0, 20);
    if (inputNames.length) addRow("Inputs", inputNames.join(", ") + ((meta.inputs || []).length > 20 ? " … (+" + ((meta.inputs || []).length - 20) + " more)" : ""));
    if (meta.skippedInputs && meta.skippedInputs.length) {
      var skippedNames = meta.skippedInputs.slice(0, 20).map(function (n) { return n.name + " (" + noticeText(n) + ")"; });
      addRow("Inputs skipped before scanning", skippedNames.join("; ") + (meta.skippedInputs.length > 20 ? " … (+" + (meta.skippedInputs.length - 20) + " more)" : ""));
    }
    addRow("Commands executed", "None. Validation is static and never executes commands; the engine reports original_commands_executed: false.");
    section.appendChild(dl);

    var defs = el("div", "rc-method-cols");
    var col1 = el("div");
    col1.appendChild(el("h5", null, "What the numbers mean"));
    var ul1 = el("ul", "rc-method-list");
    [
      "Discovered = command occurrences extracted from your input (the occurrences list). Skipped builtins/utilities that the scanner drops before listing are reported separately and are not part of discovered.",
      "Validated = occurrences CmdProof compared against its specs: VALID + INVALID + UNVERIFIED. Coverage = validated ÷ discovered, shown with its numerator and denominator.",
      "Matched a built-in spec = VALID + INVALID. UNVERIFIED means no verified specification, version or rule covers the command; CmdProof does not guess and UNVERIFIED is not a pass.",
      "Skipped = occurrences extracted but not validated: unsupported shell syntax, template placeholders, and other skipped entries. They remain in the discovered denominator.",
      "Findings by CLI family and per-file tables count every discovered occurrence, including skipped ones."
    ].forEach(function (t) { ul1.appendChild(el("li", null, t)); });
    col1.appendChild(ul1);
    var col2 = el("div");
    col2.appendChild(el("h5", null, "Limits — not a certification"));
    var ul2 = el("ul", "rc-method-list");
    LIMITATION_NOTES.forEach(function (t) { ul2.appendChild(el("li", null, t)); });
    col2.appendChild(ul2);
    var linkP = el("p", "rc-links");
    linkP.appendChild(linkEl(config.root + "/limitations/", "Limitations"));
    linkP.appendChild(linkEl(config.root + "/supported-commands/", "Supported commands and spec versions"));
    linkP.appendChild(linkEl(config.root + "/playground/", "Command playground"));
    col2.appendChild(linkP);
    defs.appendChild(col1);
    defs.appendChild(col2);
    section.appendChild(defs);
    return section;
  }

  /* ------------------------------------------------------------------ *
   * Export snippets                                                     *
   * ------------------------------------------------------------------ */

  function buildWorkflowYaml(actionRef, paths, includeComment) {
    var lines = [];
    lines.push("name: CmdProof");
    lines.push("");
    lines.push("on:");
    lines.push("  pull_request:");
    lines.push("");
    lines.push("permissions:");
    lines.push("  contents: read");
    if (includeComment) lines.push("  pull-requests: write   # only needed when comment: true");
    lines.push("");
    lines.push("jobs:");
    lines.push("  cmdproof:");
    lines.push("    runs-on: ubuntu-latest");
    lines.push("    steps:");
    lines.push("      - uses: actions/checkout@v7");
    lines.push("      - uses: " + actionRef);
    lines.push("        with:");
    if (paths.length === 1) {
      lines.push("          paths: " + paths[0]);
    } else {
      lines.push("          paths: |");
      paths.forEach(function (p) { lines.push("            " + p); });
    }
    lines.push("          policy: warn");
    lines.push("          changed-only: true");
    if (includeComment) lines.push("          comment: true");
    return lines.join("\n") + "\n";
  }

  function deriveWorkflowPaths(report) {
    var meta = report.meta;
    var files = [];
    if (meta.mode === "browser" && meta.inputMode === "files") {
      files = (meta.inputs || []).map(function (i) { return i.filename; });
    } else if (meta.mode === "imported") {
      var seen = {};
      report.analysis.occurrences.forEach(function (o) {
        if (o.file && !seen[o.file]) { seen[o.file] = true; files.push(o.file); }
      });
      if (!files.length && Array.isArray(meta.occurrenceFiles)) files = meta.occurrenceFiles.slice();
    } else {
      return { paths: ["."], note: "Uses the repository root (`paths: .`) because pasted text has no folder structure." };
    }
    if (!files.length) {
      return { paths: ["."], note: "Uses the repository root (`paths: .`) because the input has no file paths." };
    }
    var unsafe = false;
    var dirs = [];
    files.forEach(function (file) {
      var s = String(file || "").replace(/\\/g, "/").replace(/^\.?\//, "");
      var idx = s.lastIndexOf("/");
      var dir = idx >= 0 ? s.slice(0, idx) : "";
      if (!dir) { dirs.push("."); return; }
      if (/\s/.test(dir) || !/^[A-Za-z0-9._\/-]+$/.test(dir) || dir.charAt(0) === "-") { unsafe = true; return; }
      dirs.push(dir);
    });
    if (unsafe) {
      return { paths: ["."], note: "Uses the repository root (`paths: .`) because a path contains characters that the Action's whitespace-separated `paths` input does not support." };
    }
    if (!dirs.length || dirs.indexOf(".") >= 0) {
      return { paths: ["."], note: "Uses the repository root (`paths: .`) because the selection includes a root-level file (or has no folder structure)." };
    }
    dirs.sort();
    var kept = [];
    dirs.forEach(function (d) {
      if (kept.indexOf(d) >= 0) return;
      var nested = kept.some(function (k) { return d.indexOf(k + "/") === 0; });
      if (!nested) kept.push(d);
    });
    if (!kept.length) return { paths: ["."], note: "Uses the repository root (`paths: .`)." };
    if (kept.length > 12) {
      return { paths: ["."], note: "Uses the repository root (`paths: .`) because the report spans more than 12 distinct folders." };
    }
    return { paths: kept, note: "Derived from the folders of the files in this report: " + kept.join(", ") + ". The Action scans these paths recursively." };
  }

  function buildExportSection(report) {
    var meta = report.meta;
    var section = el("section", "rc-block rc-export");
    section.setAttribute("aria-labelledby", "rc-report-export-title");
    var head = el("div", "rc-block-head");
    var h = el("h4", "rc-block-title", "Share & export");
    h.id = "rc-report-export-title";
    head.appendChild(h);
    head.appendChild(el("p", "rc-block-note", "Everything here is generated locally in this tab. Downloading writes a file to your device; nothing is uploaded."));
    section.appendChild(head);

    var grid = el("div", "rc-export-grid");

    /* Markdown + JSON + PNG cards */
    var mdCard = el("article", "rc-export-card");
    mdCard.appendChild(el("h5", null, "Markdown report"));
    mdCard.appendChild(el("p", null, "Summary tables, findings by CLI family, suggestions, evidence and method notes — ready to attach to an issue or pull request."));
    var mdBtn = el("button", "rc-btn rc-btn-primary", "Download Markdown (.md)");
    mdBtn.type = "button";
    mdBtn.addEventListener("click", function () {
      downloadText("cmdproof-report-card.md", buildMarkdownReport(report), "text/markdown;charset=utf-8");
      announce("Markdown report downloaded to your device.");
    });
    mdCard.appendChild(mdBtn);
    grid.appendChild(mdCard);

    var jsonCard = el("article", "rc-export-card");
    jsonCard.appendChild(el("h5", null, "JSON report"));
    jsonCard.appendChild(el("p", null, "Totals, per-CLI aggregates, method metadata and the full scan result for every input. This page can import its own exported JSON again."));
    var jsonBtn = el("button", "rc-btn rc-btn-primary", "Download JSON (.json)");
    jsonBtn.type = "button";
    jsonBtn.addEventListener("click", function () {
      downloadText("cmdproof-report-card.json", JSON.stringify(buildJsonReport(report), null, 2) + "\n", "application/json;charset=utf-8");
      announce("JSON report downloaded to your device.");
    });
    jsonCard.appendChild(jsonBtn);
    grid.appendChild(jsonCard);

    var pngCard = el("article", "rc-export-card rc-export-wide rc-export-png");
    var pngInner = el("div", "rc-export-png-inner");
    var pngInfo = el("div", "rc-export-png-info");
    pngInfo.appendChild(el("h5", null, "Visual report card (PNG)"));
    pngInfo.appendChild(el("p", null, "A 1200-px wide “Command Reliability Report Card” drawn on a canvas from these exact numbers: coverage, counts, top findings and CLI families. No logos or rankings are fetched."));
    var pngRow = el("div", "rc-btn-row");
    var pngBtn = el("button", "rc-btn rc-btn-primary", "Download PNG");
    pngBtn.type = "button";
    var previewBtn = el("button", "rc-btn rc-btn-ghost", "Preview card");
    previewBtn.type = "button";
    var previewWrap = el("div", "rc-png-preview");
    previewWrap.hidden = true;
    pngBtn.addEventListener("click", function () {
      var canvas = generateReportCardCanvas(report);
      if (!canvas) {
        announce("Canvas is not available in this browser, so the PNG could not be generated.");
        return;
      }
      canvas.toBlob(function (blob) {
        if (!blob) { announce("The PNG could not be generated in this browser."); return; }
        downloadBlob("cmdproof-report-card.png", blob);
        announce("PNG report card downloaded to your device.");
      }, "image/png");
    });
    previewBtn.addEventListener("click", function () {
      if (!previewWrap.hidden) {
        previewWrap.hidden = true;
        pngCard.classList.remove("rc-export-png-open");
        previewBtn.textContent = "Preview card";
        previewBtn.setAttribute("aria-expanded", "false");
        return;
      }
      var canvas = generateReportCardCanvas(report);
      if (!canvas) { announce("Canvas is not available in this browser."); return; }
      clear(previewWrap);
      var img = document.createElement("img");
      img.className = "rc-png-img";
      img.alt = "Preview of the generated Command Reliability Report Card (same numbers as this report)";
      img.src = canvas.toDataURL("image/png");
      previewWrap.appendChild(img);
      previewWrap.hidden = false;
      pngCard.classList.add("rc-export-png-open");
      previewBtn.textContent = "Hide preview";
      previewBtn.setAttribute("aria-expanded", "true");
    });
    previewBtn.setAttribute("aria-expanded", "false");
    pngRow.appendChild(pngBtn);
    pngRow.appendChild(previewBtn);
    pngInfo.appendChild(pngRow);
    pngInner.appendChild(pngInfo);
    pngInner.appendChild(previewWrap);
    pngCard.appendChild(pngInner);
    grid.appendChild(pngCard);

    /* Report-only Action snippet */
    var actionCard = el("article", "rc-export-card rc-export-wide");
    actionCard.appendChild(el("h5", null, "Report-only GitHub Action"));
    actionCard.appendChild(el("p", null, "A pull-request workflow using the default safe onboarding policy (warn, report-only) and changed-only scanning. Uses the same CmdProof version as this page."));
    var actionPre = el("pre", "rc-snippet");
    actionPre.setAttribute("tabindex", "0");
    actionPre.setAttribute("role", "region");
    actionPre.setAttribute("aria-label", "Report-only GitHub Action workflow YAML");
    var actionCode = el("code");
    actionPre.appendChild(actionCode);
    var actionControls = el("div", "rc-snippet-controls");
    var actionComment = checkboxControl("rc-action-comment", "Include opt-in PR comment (adds pull-requests: write and comment: true)");
    actionControls.appendChild(actionComment.label);
    var actionButtons = el("div", "rc-btn-row");
    var copyActionBtn = el("button", "rc-btn rc-btn-primary rc-btn-small", "Copy workflow YAML");
    copyActionBtn.type = "button";
    var dlActionBtn = el("button", "rc-btn rc-btn-ghost rc-btn-small", "Download cmdproof-action.yml");
    dlActionBtn.type = "button";
    actionButtons.appendChild(copyActionBtn);
    actionButtons.appendChild(dlActionBtn);
    actionControls.appendChild(actionButtons);
    actionCard.appendChild(actionControls);
    actionCard.appendChild(actionPre);
    var actionLinks = el("p", "rc-links");
    actionLinks.appendChild(linkEl(config.root + "/github-actions/", "GitHub Actions guide"));
    actionLinks.appendChild(linkEl(config.root + "/adoption/", "Safe adoption guide"));
    actionCard.appendChild(actionLinks);

    function currentActionYaml() {
      return buildWorkflowYaml(config.actionRef, ["."], actionComment.input.checked);
    }
    function refreshActionSnippet() {
      actionCode.textContent = currentActionYaml();
    }
    actionComment.input.addEventListener("change", refreshActionSnippet);
    refreshActionSnippet();
    copyActionBtn.addEventListener("click", function () { copyText(currentActionYaml(), copyActionBtn, "Copied"); });
    dlActionBtn.addEventListener("click", function () {
      downloadText("cmdproof-action.yml", currentActionYaml(), "text/yaml;charset=utf-8");
      announce("Workflow YAML downloaded. Save it under .github/workflows/ in your repository.");
    });
    grid.appendChild(actionCard);

    /* Repository-specific workflow */
    var derived = deriveWorkflowPaths(report);
    var repoCard = el("article", "rc-export-card rc-export-wide");
    repoCard.appendChild(el("h5", null, "Repository workflow with paths from this report"));
    var repoNote = el("p", "rc-repo-note");
    repoNote.appendChild(el("strong", null, "paths: " + derived.paths.join(", ") + ". "));
    repoNote.appendChild(document.createTextNode(derived.note + " Save the file as .github/workflows/cmdproof.yml."));
    repoCard.appendChild(repoNote);
    var repoComment = checkboxControl("rc-repo-comment", "Include opt-in PR comment (adds pull-requests: write and comment: true)");
    var repoPre = el("pre", "rc-snippet");
    repoPre.setAttribute("tabindex", "0");
    repoPre.setAttribute("role", "region");
    repoPre.setAttribute("aria-label", "Repository workflow YAML");
    var repoCode = el("code");
    repoPre.appendChild(repoCode);
    var repoButtons = el("div", "rc-btn-row");
    var copyRepoBtn = el("button", "rc-btn rc-btn-primary rc-btn-small", "Copy workflow YAML");
    copyRepoBtn.type = "button";
    var dlRepoBtn = el("button", "rc-btn rc-btn-ghost rc-btn-small", "Download cmdproof.yml");
    dlRepoBtn.type = "button";
    repoButtons.appendChild(copyRepoBtn);
    repoButtons.appendChild(dlRepoBtn);
    repoCard.appendChild(repoComment.label);
    repoCard.appendChild(repoButtons);
    repoCard.appendChild(repoPre);
    repoCard.appendChild(el("p", "rc-hint", "CmdProof has no separate config file: every supported option is an Action input declared in action.yml (paths, policy, format, target-version, exclude, changed-only, severity-threshold, annotations, summary, comment). This workflow starts report-only with policy: warn; switch to block-invalid only after reviewing real findings — see the adoption guide."));

    function currentRepoYaml() {
      return buildWorkflowYaml(config.actionRef, derived.paths, repoComment.input.checked);
    }
    function refreshRepoSnippet() { repoCode.textContent = currentRepoYaml(); }
    repoComment.input.addEventListener("change", refreshRepoSnippet);
    refreshRepoSnippet();
    copyRepoBtn.addEventListener("click", function () { copyText(currentRepoYaml(), copyRepoBtn, "Copied"); });
    dlRepoBtn.addEventListener("click", function () {
      downloadText("cmdproof.yml", currentRepoYaml(), "text/yaml;charset=utf-8");
      announce("cmdproof.yml downloaded. Place it at .github/workflows/cmdproof.yml in your repository.");
    });
    grid.appendChild(repoCard);

    /* Badge honesty note */
    var badgeCard = el("article", "rc-export-card rc-export-wide rc-badge-note");
    badgeCard.appendChild(el("h5", null, "About badges and certification"));
    badgeCard.appendChild(el("p", null, "CmdProof does not issue certifications or hosted badges, and this page will not generate a badge image from a browser-side result. If you want a badge, have your repository's own CI run CmdProof (for example the workflow above) and link the badge to that workflow — it then reflects your repository's own CI results, not this report. Never describe it as a certification. CmdProof is not a certification body, and VALID is not execution approval."));
    var badgeLinks = el("p", "rc-links");
    badgeLinks.appendChild(linkEl(config.root + "/github-actions/", "GitHub Actions guide"));
    badgeLinks.appendChild(linkEl(config.root + "/adoption/", "Safe adoption guide"));
    badgeCard.appendChild(badgeLinks);
    grid.appendChild(badgeCard);

    section.appendChild(grid);
    return section;
  }

  function checkboxControl(id, labelText) {
    var label = el("label", "rc-check");
    var input = document.createElement("input");
    input.type = "checkbox";
    input.id = id;
    label.appendChild(input);
    label.appendChild(el("span", null, labelText));
    return { label: label, input: input };
  }

  /* ------------------------------------------------------------------ *
   * Markdown report                                                     *
   * ------------------------------------------------------------------ */

  function mdInline(text) {
    var s = String(text === undefined || text === null ? "" : text).replace(/\r?\n/g, " ");
    if (!s) return "``";
    if (s.indexOf("`") < 0) return "`" + s + "`";
    var ticks = "``";
    while (s.indexOf(ticks) >= 0) ticks += "`";
    return ticks + " " + s + " " + ticks;
  }

  function mdCell(text) {
    return String(text === undefined || text === null ? "" : text).replace(/\r?\n/g, " ").replace(/\|/g, "\\|");
  }

  function mdFence(text) {
    var s = String(text === undefined || text === null ? "" : text);
    var longest = 0;
    var m;
    var re = /`+/g;
    while ((m = re.exec(s))) { if (m[0].length > longest) longest = m[0].length; }
    var fence = "";
    for (var i = 0; i < Math.max(3, longest + 1); i++) fence += "`";
    return fence + "text\n" + s + "\n" + fence;
  }

  function buildMarkdownReport(report) {
    var analysis = report.analysis;
    var meta = report.meta;
    var c = analysis.counts;
    var lines = [];
    var generated = new Date().toISOString();

    lines.push("# Command Reliability Report Card");
    lines.push("");
    lines.push("- Generated: " + generated + " by the CmdProof Report Card (client-side, in the browser)");
    lines.push("- Source: " + sourceLabel(meta));
    lines.push("- Policy: " + policyLabel(meta));
    lines.push("- Files analyzed: " + filesAnalyzed(report));
    lines.push("- Commands executed: none — static validation only");
    lines.push("");

    lines.push("## Summary");
    lines.push("");
    lines.push("| Metric | Value |");
    lines.push("| --- | --- |");
    lines.push("| Commands discovered | " + c.discovered + " |");
    lines.push("| Validated (VALID + INVALID + UNVERIFIED) | " + c.validated + " |");
    lines.push("| Coverage (validated / discovered) | " + pctText(c.validated, c.discovered) + " (" + c.validated + " / " + c.discovered + ") |");
    lines.push("| VALID | " + c.valid + " |");
    lines.push("| INVALID | " + c.invalid + " |");
    lines.push("| UNVERIFIED | " + c.unverified + " |");
    lines.push("| Skipped occurrences (not validated) | " + c.skippedTotal + " |");
    lines.push("| — Unsupported shell syntax | " + c.skippedUnsupported + " |");
    lines.push("| — Template placeholders | " + c.skippedPlaceholder + " |");
    lines.push("| — Other skipped occurrences | " + c.otherSkipped + " |");
    lines.push("| Shell builtins/utilities skipped by scanner (not occurrences) | " + c.builtinSkipped + " |");
    lines.push("| Matched a built-in spec (VALID + INVALID) | " + c.specChecked + " |");
    lines.push("| Findings recorded | " + c.findings + " |");
    lines.push("");
    lines.push("Definitions: **Discovered** = command occurrences extracted from the input. **Validated** = occurrences compared against CmdProof specs. **Coverage** = validated ÷ discovered. **VALID** matches the verified spec (not execution approval). **UNVERIFIED** means no verified rule covers the command (not a pass). Skipped occurrences stay in the discovered denominator.");
    lines.push("");

    if (analysis.byCli.length) {
      lines.push("## Findings by CLI family");
      lines.push("");
      lines.push("| CLI family | Discovered | Valid | Invalid | Unverified | Skipped |");
      lines.push("| --- | ---: | ---: | ---: | ---: | ---: |");
      analysis.byCli.forEach(function (row) {
        lines.push("| " + mdCell(row.family) + " | " + row.discovered + " | " + row.valid + " | " + row.invalid + " | " + row.unverified + " | " + row.skipped + " |");
      });
      lines.push("");
    }

    lines.push("## Findings");
    lines.push("");
    if (!analysis.findingsList.length) {
      lines.push("No INVALID or UNVERIFIED commands were found in this scan. Skipped occurrences were not validated, and VALID is not execution approval.");
      lines.push("");
    } else {
      analysis.findingsList.forEach(function (occ, idx) {
        lines.push("### " + (idx + 1) + ". " + occ.status + " — " + mdInline(occ.command));
        lines.push("");
        lines.push("- Location: " + mdInline(occ.file + (occ.line ? ":" + occ.line : "")) + (occ.source ? " (source: " + mdCell(occ.source) + ")" : ""));
        lines.push("- Status: **" + occ.status + "**");
        lines.push("");
        lines.push(mdFence(occ.command));
        lines.push("");
        if (!occ.findings.length) {
          lines.push("- No finding details were recorded for this occurrence.");
        } else {
          occ.findings.forEach(function (finding) {
            var head = "- " + mdInline(finding.code) + (finding.severity ? " (" + finding.severity + ")" : "") + ": " + mdCell(finding.message || "No message recorded.");
            lines.push(head);
            if (finding.suggestion) {
              var corrected = correctedCommand(occ.command, finding);
              var conf = finding.suggestionConfidence ? " (" + finding.suggestionConfidence + " confidence)" : "";
              lines.push("  - Suggested correction" + conf + ": " + mdInline(finding.token || "token") + " → " + mdInline(finding.suggestion) + " — preview only, never applied automatically.");
              if (finding.suggestionConfidence === "high" && corrected !== null) {
                lines.push("  - Corrected command preview: " + mdInline(corrected));
              }
            }
            var evidence = finding.evidence || {};
            var evParts = [];
            if (evidence.source) evParts.push("source: " + mdCell(evidence.source));
            if (evidence.reference) evParts.push("reference: " + mdCell(evidence.reference));
            if (evidence.specName) evParts.push("spec: " + mdCell(evidence.specName + (evidence.specVersion ? " " + evidence.specVersion : "")));
            var docs = (evidence.docs || []).slice();
            if (finding.docRef && docs.indexOf(finding.docRef) < 0) docs.unshift(finding.docRef);
            if (evParts.length) lines.push("  - Evidence: " + evParts.join(" · "));
            docs.forEach(function (url) { lines.push("    - " + url); });
          });
        }
        lines.push("");
      });
    }

    lines.push("## Valid commands");
    lines.push("");
    if (!analysis.validList.length) {
      lines.push("None.");
    } else {
      analysis.validList.forEach(function (occ) {
        lines.push("- " + mdInline(occ.file + (occ.line ? ":" + occ.line : "")) + " — " + mdInline(occ.command));
      });
    }
    lines.push("");

    lines.push("## Skipped occurrences (not validated)");
    lines.push("");
    if (!analysis.skippedList.length) {
      lines.push("None." + (c.builtinSkipped ? " The scanner also skipped " + plural(c.builtinSkipped, "shell builtin or utility") + " before reporting." : ""));
    } else {
      analysis.skippedList.forEach(function (occ) {
        lines.push("- " + mdInline(occ.file + (occ.line ? ":" + occ.line : "")) + " — " + mdInline(occ.command) + " — " + skipReasonLabel(occ.skippedReason));
      });
      if (c.builtinSkipped) lines.push("");
      if (c.builtinSkipped) lines.push("The scanner also skipped " + plural(c.builtinSkipped, "shell builtin or utility") + " before reporting; these are not part of the discovered occurrences.");
    }
    lines.push("");

    lines.push("## Per-file breakdown");
    lines.push("");
    lines.push("| File | Discovered | Valid | Invalid | Unverified | Skipped |");
    lines.push("| --- | ---: | ---: | ---: | ---: | ---: |");
    analysis.files.forEach(function (row) {
      lines.push("| " + mdCell(row.file) + " | " + row.discovered + " | " + row.valid + " | " + row.invalid + " | " + row.unverified + " | " + row.skipped + " |");
    });
    lines.push("");

    lines.push("## Limitations and method");
    lines.push("");
    lines.push("- Validation mode: " + (meta.mode === "browser"
      ? "real CmdProof " + versionLabel(meta) + " engine run in the browser via Pyodide " + (meta.pyodideVersion || "unknown") + (meta.pythonVersion ? " (Python " + meta.pythonVersion + ")" : "") + "; API: cmdproof.scan_text(text, filename=…, policy=\"warn\")."
      : "rendered from imported CmdProof scan JSON (tool version " + versionLabel(meta) + "); validation was not re-run."));
    lines.push("- Policy: " + policyLabel(meta) + " (report-only). Target version override: none.");
    lines.push("- Files analyzed: " + filesAnalyzed(report) + ".");
    if (meta.skippedInputs && meta.skippedInputs.length) {
      lines.push("- Inputs skipped before scanning: " + meta.skippedInputs.map(function (n) { return mdCell(n.name) + " (" + noticeText(n) + ")"; }).join("; ") + ".");
    }
    LIMITATION_NOTES.forEach(function (note) { lines.push("- " + note); });
    lines.push("");
    lines.push("This file was generated locally in your browser. The commands above appear in it only because you chose to download this report.");
    lines.push("");
    return lines.join("\n");
  }

  /* ------------------------------------------------------------------ *
   * JSON report                                                         *
   * ------------------------------------------------------------------ */

  function buildJsonReport(report) {
    var analysis = report.analysis;
    var meta = report.meta;
    var c = analysis.counts;
    return {
      kind: "cmdproof-report-card",
      report_schema_version: "1",
      generated_at: new Date().toISOString(),
      generator: {
        name: "CmdProof Report Card",
        mode: "client-side browser",
        wheel_version: config.wheelVersion
      },
      method: {
        validation: meta.mode === "browser" ? "cmdproof.scan_text (real CmdProof engine in the browser via Pyodide)" : "imported CmdProof scan JSON (not re-validated)",
        policy: policyLabel(meta),
        target_version: null,
        executed: false,
        pyodide_version: meta.pyodideVersion || null,
        python_version: meta.pythonVersion || null,
        cmdproof_version: meta.toolVersions && meta.toolVersions.length ? meta.toolVersions.join(", ") : null,
        files_analyzed: filesAnalyzed(report),
        notes: LIMITATION_NOTES.slice()
      },
      tool_versions: meta.toolVersions.slice(),
      totals: {
        files_analyzed: filesAnalyzed(report),
        discovered: c.discovered,
        validated: c.validated,
        valid: c.valid,
        invalid: c.invalid,
        unverified: c.unverified,
        skipped_total: c.skippedTotal,
        skipped_unsupported_syntax: c.skippedUnsupported,
        skipped_placeholder: c.skippedPlaceholder,
        skipped_other: c.otherSkipped,
        skipped_builtin: c.builtinSkipped,
        matched_builtin_spec: c.specChecked,
        findings: c.findings,
        coverage: {
          numerator: c.validated,
          denominator: c.discovered,
          fraction: c.validated + "/" + c.discovered,
          percent: c.discovered ? Math.round((c.validated / c.discovered) * 1000) / 10 : null
        }
      },
      by_cli: analysis.byCli,
      files: meta.scanEntries.map(function (entry) {
        return { filename: entry.filename, scan: entry.scan };
      }),
      skipped_inputs: (meta.skippedInputs || []).map(function (n) {
        return { filename: n.name, code: n.code || "skipped", detail: n.detail || "", message: noticeText(n) };
      })
    };
  }

  /* ------------------------------------------------------------------ *
   * Canvas PNG report card                                              *
   * ------------------------------------------------------------------ */

  function pickTopFindings(analysis) {
    var list = [];
    analysis.findingsList.forEach(function (o) { if (o.status === "INVALID" && list.length < 4) list.push(o); });
    analysis.findingsList.forEach(function (o) { if (o.status === "UNVERIFIED" && list.length < 4) list.push(o); });
    return list;
  }

  function generateReportCardCanvas(report) {
    var analysis = report.analysis;
    var meta = report.meta;
    var c = analysis.counts;
    var W = 1200;
    var pad = 72;
    var contentW = W - pad * 2;
    var cliRows = analysis.byCli.slice(0, 6);
    var findings = pickTopFindings(analysis);
    var cliPanelTop = 1302;
    var cliPanelH = cliRows.length ? 56 + cliRows.length * 36 : 92;
    var footerRule = Math.max(1620, cliPanelTop + cliPanelH + 40);
    var H = footerRule + 100;

    var canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    var ctx = canvas.getContext("2d");
    if (!ctx) return null;

    var C = {
      bg: "#0d1117", panel: "#161b22", panel2: "#1c2129", border: "#30363d",
      text: "#e6edf3", muted: "#9aa4b2", accent: "#58a6ff",
      green: "#3fb950", red: "#ff7b72", amber: "#d29922", purple: "#bc8cff", track: "#21262d"
    };
    var RGB = {
      green: "63,185,80", red: "255,123,114", amber: "210,153,34", purple: "188,140,255", accent: "88,166,255"
    };
    var sans = '"Segoe UI", system-ui, -apple-system, Roboto, Helvetica, Arial, sans-serif';
    var mono = 'ui-monospace, "Cascadia Mono", Consolas, "Liberation Mono", Menlo, monospace';

    function font(weight, size, family) {
      ctx.font = weight + " " + size + "px " + (family || sans);
    }
    function rr(x, y, w, h, r) {
      r = Math.min(r, w / 2, h / 2);
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }
    function panel(x, y, w, h, r, fill, stroke) {
      rr(x, y, w, h, r);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1.5; ctx.stroke(); }
    }
    function fit(text, maxW) {
      var s = String(text === undefined || text === null ? "" : text);
      if (ctx.measureText(s).width <= maxW) return s;
      var ell = "…";
      while (s.length > 1 && ctx.measureText(s + ell).width > maxW) s = s.slice(0, -1);
      return s.replace(/\s+$/, "") + ell;
    }
    function text(str, x, y, color, align) {
      ctx.fillStyle = color || C.text;
      ctx.textAlign = align || "left";
      ctx.fillText(str, x, y);
      ctx.textAlign = "left";
    }
    function pill(label, x, y, rgb, color) {
      font(700, 15, mono);
      var tw = ctx.measureText(label).width;
      var w = Math.max(112, tw + 28);
      var h = 30;
      panel(x, y, w, h, 15, "rgba(" + rgb + ",0.16)", "rgba(" + rgb + ",0.7)");
      ctx.fillStyle = color;
      ctx.textAlign = "center";
      ctx.fillText(label, x + w / 2, y + 21);
      ctx.textAlign = "left";
      return w;
    }

    /* Background and frame */
    ctx.fillStyle = C.bg;
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = C.accent;
    ctx.fillRect(0, 0, W, 8);

    /* Header */
    font(700, 20, mono);
    text("CMDPROOF · REPORT CARD", pad, 78, C.accent);
    font(500, 18);
    text("Generated locally in your browser", W - pad, 78, C.muted, "right");
    font(800, 54);
    text("Command Reliability Report Card", pad, 150, C.text);
    font(500, 21);
    var subtitle = (meta.mode === "imported" ? "Imported scan JSON · not re-validated · " : "") +
      "CmdProof " + versionLabel(meta) + " · policy " + policyLabel(meta) + " · " + plural(filesAnalyzed(report), "file") + " analyzed · " + plural(c.discovered, "discovered occurrence");
    text(fit(subtitle, contentW), pad, 192, C.muted);

    /* Hero panel */
    panel(pad, 226, contentW, 320, 20, C.panel, C.border);

    font(800, 132);
    var pctStr = c.discovered ? pctText(c.validated, c.discovered) : "—";
    text(pctStr, pad + 44, 386, C.accent);
    font(600, 28);
    text(c.discovered ? "of discovered commands validated" : "no commands discovered", pad + 46, 442, C.text);
    font(500, 21);
    text(fit(c.validated + " of " + c.discovered + " discovered occurrences validated (VALID + INVALID + UNVERIFIED)", contentW - 420), pad + 46, 480, C.muted);

    /* Coverage ring */
    var cx = W - pad - 190;
    var cy = 386;
    var r = 92;
    var lw = 22;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.strokeStyle = C.track;
    ctx.lineWidth = lw;
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();
    if (c.discovered && c.validated > 0) {
      var frac = Math.min(1, c.validated / c.discovered);
      ctx.beginPath();
      ctx.strokeStyle = frac >= 1 ? C.green : C.accent;
      ctx.lineWidth = lw;
      ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac);
      ctx.stroke();
    }
    ctx.lineCap = "butt";
    font(700, 26);
    text(c.discovered ? c.validated + "/" + c.discovered : "0/0", cx, cy + 4, C.text, "center");
    font(500, 17);
    text("validated", cx, cy + 30, C.muted, "center");

    /* Stat tiles */
    var tiles = [
      ["VALID", c.valid, C.green, RGB.green],
      ["INVALID", c.invalid, C.red, RGB.red],
      ["UNVERIFIED", c.unverified, C.amber, RGB.amber],
      ["SKIPPED", c.skippedTotal, C.purple, RGB.purple]
    ];
    var gap = 18;
    var tileW = (contentW - gap * 3) / 4;
    var tileY = 568;
    var tileH = 142;
    tiles.forEach(function (t, i) {
      var x = pad + i * (tileW + gap);
      panel(x, tileY, tileW, tileH, 16, C.panel, C.border);
      panel(x + 14, tileY + 16, 6, tileH - 32, 3, t[2], null);
      font(700, 17);
      text(t[0], x + 34, tileY + 38, t[2]);
      font(800, 52);
      text(String(t[1]), x + 34, tileY + 98, C.text);
      font(500, 16);
      text(c.discovered ? pctText(t[1], c.discovered) + " of discovered" : "—", x + 34, tileY + 124, C.muted);
    });

    /* Meta line */
    font(500, 20);
    var metaStr = "Matched a built-in spec: " + c.specChecked + " of " + c.discovered + "  ·  Findings: " + c.findings + "  ·  Shell builtins/utilities skipped by scanner: " + c.builtinSkipped;
    text(fit(metaStr, contentW), pad, tileY + tileH + 34, C.muted);

    /* Top findings */
    var fHeadY = 806;
    font(700, 30);
    text("Top findings", pad, fHeadY, C.text);
    font(500, 18);
    text("INVALID first, then UNVERIFIED", W - pad, fHeadY, C.muted, "right");
    var fPanelTop = 824;
    var fPanelH = 410;
    panel(pad, fPanelTop, contentW, fPanelH, 18, C.panel, C.border);
    if (!findings.length) {
      font(600, 26);
      text("No INVALID or UNVERIFIED commands found in this scan.", pad + 32, fPanelTop + 170, C.text);
      font(500, 20);
      text(fit("Skipped occurrences (compound shell, template placeholders, shell builtins) were not validated.", contentW - 64), pad + 32, fPanelTop + 210, C.muted);
      font(500, 20);
      text("VALID is not execution approval.", pad + 32, fPanelTop + 244, C.muted);
    } else {
      var rowH = 92;
      findings.forEach(function (occ, i) {
        var ry = fPanelTop + 18 + i * rowH;
        var isInvalid = occ.status === "INVALID";
        var pw = pill(occ.status, pad + 24, ry + 6, isInvalid ? RGB.red : RGB.amber, isInvalid ? C.red : C.amber);
        font(600, 22, mono);
        var cmdMaxW = contentW - pw - 66;
        text(fit(occ.command || "(empty command)", cmdMaxW), pad + 24 + pw + 18, ry + 30, C.text);
        font(500, 18);
        var finding = occ.findings[0] || null;
        var msg = finding ? (finding.message || finding.code) : "no finding details recorded";
        var metaLine = (occ.file + (occ.line ? ":" + occ.line : "")) + "  ·  " + msg;
        text(fit(metaLine, contentW - 190), pad + 24 + pw + 18, ry + 62, C.muted);
        if (i < findings.length - 1) {
          ctx.strokeStyle = C.border;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(pad + 24, ry + rowH - 6);
          ctx.lineTo(W - pad - 24, ry + rowH - 6);
          ctx.stroke();
        }
      });
    }

    /* CLI family table */
    font(700, 30);
    text("Commands by CLI family", pad, cliPanelTop - 20, C.text);
    font(500, 18);
    text(analysis.byCli.length > 6 ? "top 6 of " + analysis.byCli.length + " families" : "all families", W - pad, cliPanelTop - 20, C.muted, "right");
    panel(pad, cliPanelTop, contentW, cliPanelH, 16, C.panel, C.border);
    var colDisc = pad + 500;
    var colValid = pad + 612;
    var colInvalid = pad + 724;
    var colUnv = pad + 848;
    var colSkip = W - pad - 24;
    if (!cliRows.length) {
      font(500, 21);
      text("No command occurrences were discovered.", pad + 24, cliPanelTop + 56, C.muted);
    } else {
      font(700, 15);
      text("FAMILY", pad + 24, cliPanelTop + 32, C.muted);
      text("DISC.", colDisc, cliPanelTop + 32, C.muted, "right");
      text("VALID", colValid, cliPanelTop + 32, C.muted, "right");
      text("INVALID", colInvalid, cliPanelTop + 32, C.muted, "right");
      text("UNVERIFIED", colUnv, cliPanelTop + 32, C.muted, "right");
      text("SKIPPED", colSkip, cliPanelTop + 32, C.muted, "right");
      ctx.strokeStyle = C.border;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad + 24, cliPanelTop + 44);
      ctx.lineTo(W - pad - 24, cliPanelTop + 44);
      ctx.stroke();
      cliRows.forEach(function (row, i) {
        var by = cliPanelTop + 44 + 28 + i * 36;
        font(600, 20, mono);
        text(fit(row.family, 360), pad + 24, by, C.text);
        font(500, 20);
        text(String(row.discovered), colDisc, by, C.text, "right");
        text(String(row.valid), colValid, by, row.valid ? C.green : C.muted, "right");
        text(String(row.invalid), colInvalid, by, row.invalid ? C.red : C.muted, "right");
        text(String(row.unverified), colUnv, by, row.unverified ? C.amber : C.muted, "right");
        text(String(row.skipped), colSkip, by, row.skipped ? C.purple : C.muted, "right");
      });
    }

    /* Footer */
    ctx.strokeStyle = C.border;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad, footerRule);
    ctx.lineTo(W - pad, footerRule);
    ctx.stroke();
    font(600, 19);
    text(fit("Static validation — commands were never executed. VALID is not execution approval. Not a certification.", contentW), pad, footerRule + 34, C.muted);
    font(500, 18);
    var dateStr = new Date().toISOString().slice(0, 10);
    text(fit("Generated locally in your browser · CmdProof " + versionLabel(meta) + " · policy " + policyLabel(meta) + " · " + dateStr, contentW), pad, footerRule + 64, C.muted);

    return canvas;
  }

  /* ------------------------------------------------------------------ *
   * Actions                                                             *
   * ------------------------------------------------------------------ */

  function runActive() {
    if (state.running) return;
    if (state.activeTab === "paste") runPaste();
    else if (state.activeTab === "files") runFiles();
    else runImportJson();
  }

  runBtn.addEventListener("click", runActive);
  exampleBtn.addEventListener("click", loadExampleAndRun);
  clearBtn.addEventListener("click", clearAll);

  pasteText.addEventListener("input", function () {
    if (exampleNote) exampleNote.hidden = true;
  });
  pasteFilename.addEventListener("input", function () {
    if (exampleNote) exampleNote.hidden = true;
  });

  fileInput.addEventListener("change", function () {
    var picked = Array.prototype.slice.call(fileInput.files || []);
    fileInput.value = "";
    handlePickedFiles(picked, false);
  });
  folderInput.addEventListener("change", function () {
    var picked = Array.prototype.slice.call(folderInput.files || []);
    folderInput.value = "";
    handlePickedFiles(picked, true);
  });

  jsonFileInput.addEventListener("change", function () {
    var file = jsonFileInput.files && jsonFileInput.files[0];
    jsonFileInput.value = "";
    if (!file) return;
    if (file.size > MAX_JSON_CHARS) {
      renderError({
        title: "That JSON file is too large for the browser report card.",
        message: "The limit is 2 MB of JSON text. Nothing was uploaded or stored."
      });
      return;
    }
    var reader = new FileReader();
    reader.onload = function () {
      jsonText.value = String(reader.result || "");
      announce("Loaded " + file.name + " into the JSON box. Nothing was uploaded.");
    };
    reader.onerror = function () {
      announce("The JSON file could not be read.");
    };
    reader.readAsText(file);
  });

  /* ------------------------------------------------------------------ *
   * Init                                                                *
   * ------------------------------------------------------------------ */

  showEngineBanner();
  refreshActionBar();
  renderFileList();
})();
