/* CmdProof Playground controller.
 *
 * Runs the real CmdProof Python package in a Web Worker via Pyodide, lazily
 * loading it on the first "Validate" click. The submitted command stays in
 * this tab: it is never written to storage, URLs or the network, and the page
 * installs no analytics. Results are rendered from the Python JSON response.
 */
(function () {
  "use strict";

  var app = document.querySelector(".pg-app");
  if (!app) return;

  var form = document.getElementById("pg-form");
  var input = document.getElementById("pg-command");
  var button = document.getElementById("pg-validate");
  var resultEl = document.getElementById("pg-result");
  var feedbackEl = document.getElementById("pg-feedback");
  var chips = Array.prototype.slice.call(document.querySelectorAll(".pg-chip"));

  function resolveUrl(value) {
    try { return new URL(value, document.baseURI).href; } catch (e) { return value; }
  }

  var config = {
    wheelUrl: resolveUrl(app.getAttribute("data-wheel-url") || ""),
    wheelAvailable: app.getAttribute("data-wheel-available") === "true",
    workerUrl: resolveUrl(app.getAttribute("data-worker-url") || ""),
    pyodideBase: app.getAttribute("data-pyodide-base") || "",
    pyodideVersion: app.getAttribute("data-pyodide-version") || "",
    wheelVersion: app.getAttribute("data-wheel-version") || ""
  };
  var releasesUrl = "https://github.com/MajidAsghariTabrizi/cmdproof/releases";

  var worker = null;
  var engineState = "idle"; // idle | loading | ready | failed
  var engineInfo = null;
  var pendingCommand = null;
  var requestSeq = 0;
  var activeRequest = 0;
  var focusResultAfterRender = false;

  var STATUS_NOTES = {
    VALID: "Matches the verified specification. VALID is not execution approval, and the command was not executed.",
    INVALID: "At least one error-level finding. Apply a suggested correction if one is offered, then validate again.",
    UNVERIFIED: "No verified specification covers this command or version, so CmdProof does not guess.",
    UNSUPPORTED: "CmdProof validates one simple POSIX command at a time; compound shell syntax is out of scope."
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function addMeta(list, label, value) {
    var wrap = el("div");
    wrap.appendChild(el("dt", null, label));
    wrap.appendChild(el("dd", null, value));
    list.appendChild(wrap);
  }

  function copyText(text, btn) {
    function done() {
      var old = btn.getAttribute("data-label") || btn.textContent;
      btn.textContent = "Copied";
      btn.classList.add("copied");
      window.setTimeout(function () {
        btn.textContent = old;
        btn.classList.remove("copied");
      }, 1500);
    }
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } catch (e) { /* ignore */ }
      document.body.removeChild(ta);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else {
      fallback();
    }
  }

  function setBusy(isBusy) {
    resultEl.setAttribute("aria-busy", isBusy ? "true" : "false");
  }

  function setLoading(message, showFirstRunHint) {
    clear(resultEl);
    if (feedbackEl) feedbackEl.hidden = true;
    setBusy(true);
    var box = el("div", "pg-loading");
    var spin = el("span", "pg-spinner");
    spin.setAttribute("aria-hidden", "true");
    box.appendChild(spin);
    var text = el("div");
    text.appendChild(el("strong", null, message));
    if (showFirstRunHint) {
      text.appendChild(el("p", "pg-hint",
        "First run downloads the Pyodide runtime and Python packages from jsDelivr (cdn.jsdelivr.net) and the CmdProof wheel from this site — about 10 MB, " +
        "which can take 20–60 seconds on a slow connection. Your command stays in this tab."));
    }
    box.appendChild(text);
    resultEl.appendChild(box);
  }

  function renderError(title, message, showRetryHint, links) {
    clear(resultEl);
    if (feedbackEl) feedbackEl.hidden = true;
    setBusy(false);
    var card = el("div", "pg-card pg-error");
    card.appendChild(el("strong", "pg-error-title", title));
    if (message) card.appendChild(el("p", null, message));
    if (links && links.length) {
      var p = el("p", "pg-links");
      links.forEach(function (item) {
        var a = el("a", null, item.label);
        a.href = item.href;
        a.rel = "noopener noreferrer";
        p.appendChild(a);
      });
      card.appendChild(p);
    }
    if (showRetryHint) {
      card.appendChild(el("p", "pg-hint",
        "Check your connection or content blocker (cdn.jsdelivr.net must be reachable for the Pyodide runtime), then press Validate to retry."));
    }
    resultEl.appendChild(card);
  }

  function correctedCommand(command, finding) {
    if (!finding || !finding.suggestion || !finding.token) return null;
    var token = String(finding.token);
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

  function renderFinding(finding, originalCommand) {
    var li = el("li", "pg-finding");
    var head = el("div", "pg-finding-head");
    head.appendChild(el("span", "pg-code", finding.code || "FINDING"));
    if (finding.severity) head.appendChild(el("span", null, "severity: " + finding.severity));
    if (finding.confidence) {
      head.appendChild(el("span", null, "confidence: " + finding.confidence + (finding.definitive ? " (definitive)" : "")));
    }
    li.appendChild(head);
    if (finding.message) li.appendChild(el("p", null, finding.message));

    var token = finding.token || finding.option;
    if (token) {
      var tokenP = el("p");
      var isFlag = String(token).charAt(0) === "-";
      tokenP.appendChild(document.createTextNode(isFlag ? "Offending flag: " : "Offending subcommand/token: "));
      tokenP.appendChild(el("code", null, token));
      li.appendChild(tokenP);
    }

    var suggestionP = el("p");
    if (finding.suggestion) {
      suggestionP.appendChild(document.createTextNode("Suggested correction: "));
      suggestionP.appendChild(el("code", null, finding.suggestion));
      suggestionP.appendChild(document.createTextNode(" (confidence: " + (finding.suggestion_confidence || "unknown") + ")"));
    } else {
      suggestionP.textContent = "Suggested correction: none — CmdProof does not guess when it has no confident correction.";
    }
    li.appendChild(suggestionP);

    var corrected = correctedCommand(originalCommand || "", finding);
    if (corrected && corrected !== originalCommand) {
      var apply = el("button", "pg-apply", "Apply correction: use " + finding.suggestion);
      apply.type = "button";
      apply.addEventListener("click", function () {
        focusResultAfterRender = true;
        input.value = corrected;
        validate(corrected);
      });
      li.appendChild(apply);
    }

    var ev = finding.evidence || {};
    var evParts = [];
    if (ev.source) evParts.push(ev.source);
    if (ev.reference) evParts.push(ev.reference);
    if (ev.spec_name || ev.spec_version) {
      evParts.push("spec " + [ev.spec_name, ev.spec_version].filter(Boolean).join(" "));
    }
    var evP = el("p", "pg-evidence");
    evP.appendChild(document.createTextNode("Evidence: " + (evParts.length ? evParts.join(" · ") : "not reported")));
    var docs = Array.isArray(ev.docs) ? ev.docs : [];
    var docUrl = docs.length ? docs[0] : (finding.doc_ref || "");
    if (docUrl && /^https?:\/\//i.test(docUrl)) {
      evP.appendChild(document.createTextNode(" · "));
      var a = el("a", null, "Documentation");
      a.href = docUrl;
      a.rel = "noopener noreferrer";
      a.target = "_blank";
      evP.appendChild(a);
    }
    if (ev.explanation) evP.appendChild(document.createTextNode(" — " + ev.explanation));
    li.appendChild(evP);
    return li;
  }


  function badgeFor(status) {
    var st = String(status || "UNKNOWN");
    return el("span", "pg-badge " + st.toLowerCase(), st);
  }

  function addCopyButton(pre, text, label) {
    var btn = el("button", "copy-btn", "Copy");
    btn.type = "button";
    btn.setAttribute("data-label", "Copy");
    btn.setAttribute("aria-label", label || "Copy text");
    btn.addEventListener("click", function () { copyText(text, btn); });
    pre.appendChild(btn);
  }

  function optionReason(option) {
    return option.reason || "";
  }

  function renderCorrection(correction, result) {
    if (!correction) return null;
    var options = Array.isArray(correction.options) ? correction.options : [];
    var steps = Array.isArray(correction.steps) ? correction.steps : [];
    if (!correction.changed && !options.length) return null;

    var section = el("section", "pg-correction");
    section.setAttribute("aria-label", "Correction plan");
    section.appendChild(el("h2", "pg-correction-title", "Correction plan"));

    if (!correction.changed) {
      section.appendChild(el("p", "pg-status-note",
        "No automatic correction was applied: CmdProof only auto-applies high-confidence single-token suggestions. Review the suggestion" +
        (options.length === 1 ? "" : "s") + " below and revalidate explicitly — nothing is executed."));
    } else {
      var meta = el("div", "pg-correction-meta");
      meta.appendChild(document.createTextNode("Revalidated result: "));
      meta.appendChild(badgeFor(correction.corrected_status));
      if (correction.confidence) meta.appendChild(document.createTextNode(" · overall confidence: " + correction.confidence));
      var spec = correction.spec || result.spec;
      if (spec && spec.name) {
        meta.appendChild(document.createTextNode(" · spec: " + spec.name + " " + (spec.version_tested || "?") + (spec.version_range ? " (" + spec.version_range + ")" : "")));
      }
      section.appendChild(meta);

      if (steps.length) {
        var changes = el("ul", "pg-correction-steps");
        steps.forEach(function (step) {
          var li = el("li");
          var change = el("div", "pg-diff");
          change.appendChild(document.createTextNode("Change: "));
          change.appendChild(el("del", "pg-diff-del", step.token));
          change.appendChild(document.createTextNode(" → "));
          change.appendChild(el("ins", "pg-diff-ins", step.replacement));
          change.appendChild(document.createTextNode(" (confidence: " + (step.confidence || "unknown") + ")"));
          li.appendChild(change);
          if (step.reason) li.appendChild(el("p", "pg-correction-reason", "Why: " + step.reason + "."));
          if (step.evidence_reference) li.appendChild(el("p", "pg-evidence", "Evidence: " + step.evidence_reference));
          li.appendChild(el("p", "pg-correction-step-status", "After this step: " + step.validation_status + " (" + step.remaining_issue_count + " error-level finding(s) remaining)"));
          changes.appendChild(li);
        });
        section.appendChild(changes);
      }

      var originalWrap = el("div", "pg-correction-block");
      originalWrap.appendChild(el("p", "pg-correction-label", "Original command (preserved)"));
      var originalPre = el("pre", "pg-correction-original");
      originalPre.appendChild(el("code", null, correction.original_command || result.original_command || ""));
      originalWrap.appendChild(originalPre);
      section.appendChild(originalWrap);

      var correctedWrap = el("div", "pg-correction-block");
      correctedWrap.appendChild(el("p", "pg-correction-label", "Corrected command — revalidated statically, never executed"));
      var correctedPre = el("pre", "pg-correction-corrected");
      correctedPre.appendChild(el("code", null, correction.corrected_command || ""));
      addCopyButton(correctedPre, correction.corrected_command || "", "Copy corrected command");
      correctedWrap.appendChild(correctedPre);
      section.appendChild(correctedWrap);

      var actions = el("div", "pg-correction-actions");
      var apply = el("button", "pg-apply pg-btn-primary", "Apply corrected command & revalidate");
      apply.type = "button";
      apply.addEventListener("click", function () {
        focusResultAfterRender = true;
        input.value = correction.corrected_command || "";
        validate(input.value);
      });
      actions.appendChild(apply);
      section.appendChild(actions);

      if (correction.requires_review || (correction.remaining_findings || 0) > 0) {
        section.appendChild(el("p", "pg-hint",
          "This correction does not resolve everything: " + (correction.remaining_findings || 0) +
          " error-level finding(s) remain. Review the findings below before using the command."));
      }
    }

    if (!correction.changed && options.length) {
      var optList = el("ul", "pg-correction-options");
      options.forEach(function (option) {
        var li = el("li");
        var head = el("div", "pg-diff");
        head.appendChild(el("span", "pg-code", option.finding_code || "FINDING"));
        head.appendChild(document.createTextNode(" "));
        head.appendChild(el("code", null, option.token || ""));
        if (option.replacement) {
          head.appendChild(document.createTextNode(" → "));
          head.appendChild(el("code", null, option.replacement));
        }
        if (option.confidence) head.appendChild(document.createTextNode(" (confidence: " + option.confidence + ", needs review)"));
        li.appendChild(head);
        if (option.reason) li.appendChild(el("p", "pg-correction-reason", option.reason));
        if (option.preview_command) {
          var previewPre = el("pre", "pg-correction-preview");
          previewPre.appendChild(el("code", null, option.preview_command));
          li.appendChild(previewPre);
          var optActions = el("div", "pg-correction-actions");
          var usePreview = el("button", "pg-apply", "Use preview & revalidate");
          usePreview.type = "button";
          usePreview.addEventListener("click", (function (cmd) {
            return function () {
              focusResultAfterRender = true;
              input.value = cmd;
              validate(cmd);
            };
          })(option.preview_command));
          optActions.appendChild(usePreview);
          var copyPreview = el("button", "pg-mini-btn", "Copy preview");
          copyPreview.type = "button";
          copyPreview.addEventListener("click", (function (cmd) { return function () { copyText(cmd, copyPreview); }; })(option.preview_command));
          optActions.appendChild(copyPreview);
          li.appendChild(optActions);
        }
        optList.appendChild(li);
      });
      section.appendChild(optList);
    }

    var rawCorr = JSON.stringify(correction, null, 2);
    var details = el("details", "pg-correction-raw");
    details.appendChild(el("summary", null, "Correction plan JSON (cmdproof.build_correction)"));
    var pre = el("pre");
    pre.appendChild(el("code", null, rawCorr));
    addCopyButton(pre, rawCorr, "Copy correction plan JSON");
    details.appendChild(pre);
    section.appendChild(details);
    return section;
  }

  function renderResult(result, correction) {
    clear(resultEl);
    setBusy(false);
    var status = String(result.status || "UNKNOWN");
    var statusClass = status.toLowerCase();
    var card = el("div", "pg-card pg-status-" + statusClass);

    var head = el("div", "pg-card-head");
    head.appendChild(el("span", "pg-badge " + statusClass, status));
    head.appendChild(el("span", "pg-summary", result.summary || ""));
    card.appendChild(head);

    var note = STATUS_NOTES[status];
    if (note) card.appendChild(el("p", "pg-status-note", note));

    var meta = el("dl", "pg-meta");
    var engineText = "CmdProof " + (result.tool_version || "?");
    if (engineInfo) {
      if (engineInfo.pythonVersion) engineText += " · Python " + engineInfo.pythonVersion;
      if (engineInfo.pyodideVersion || config.pyodideVersion) engineText += " · Pyodide " + (engineInfo.pyodideVersion || config.pyodideVersion);
    }
    engineText += " · ran locally in your browser";
    addMeta(meta, "Engine", engineText);

    var spec = result.spec;
    if (spec && spec.name) {
      var specText = spec.name + " " + (spec.version_tested || "?");
      if (spec.version_range) specText += " (range " + spec.version_range + ")";
      if (spec.source) specText += " · source: " + spec.source;
      if (spec.confidence) specText += " · confidence: " + spec.confidence;
      addMeta(meta, "Specification", specText);
    } else {
      addMeta(meta, "Specification", "None — no verified spec for '" + (result.executable || "this command") + "'");
    }
    addMeta(meta, "Command executed?",
      result.original_command_executed === false ? "No — static validation only (original_command_executed: false)" : String(result.original_command_executed));
    card.appendChild(meta);

    var correctionPanel = renderCorrection(correction, result);
    if (correctionPanel) card.appendChild(correctionPanel);

    var findings = Array.isArray(result.findings) ? result.findings : [];
    if (findings.length) {
      var list = el("ul", "pg-findings");
      findings.forEach(function (finding) {
        list.appendChild(renderFinding(finding, result.original_command || input.value));
      });
      card.appendChild(list);
    }

    var rawText = JSON.stringify(result, null, 2);
    var raw = el("details", "pg-raw");
    raw.appendChild(el("summary", null, "Raw result (JSON from cmdproof.validate_command)"));
    var pre = el("pre");
    pre.appendChild(el("code", null, rawText));
    var copyBtn = el("button", "copy-btn", "Copy");
    copyBtn.type = "button";
    copyBtn.setAttribute("data-label", "Copy");
    copyBtn.setAttribute("aria-label", "Copy raw result JSON");
    copyBtn.addEventListener("click", function () { copyText(rawText, copyBtn); });
    pre.appendChild(copyBtn);
    raw.appendChild(pre);
    card.appendChild(raw);

    resultEl.appendChild(card);
    if (feedbackEl) feedbackEl.hidden = false;
    if (focusResultAfterRender) {
      focusResultAfterRender = false;
      try { resultEl.focus(); } catch (e) { /* ignore */ }
    }
  }

  function shortDetail(message) {
    if (!message) return "";
    var s = String(message).replace(/\s+/g, " ").trim();
    if (s.length > 220) s = s.slice(0, 217) + "…";
    return s;
  }

  function initWorker() {
    if (worker) return worker;
    worker = new Worker(config.workerUrl, { type: "module" });
    worker.onmessage = function (event) {
      var msg = event.data || {};
      if (msg.type === "status") {
        if (engineState === "loading") setLoading(msg.message, true);
      } else if (msg.type === "ready") {
        engineState = "ready";
        engineInfo = msg;
        button.textContent = "Validate";
        if (pendingCommand !== null) {
          var command = pendingCommand;
          pendingCommand = null;
          sendValidate(command);
        }
      } else if (msg.type === "result") {
        if (msg.id !== activeRequest) return;
        button.textContent = "Validate";
        try {
          var correction = null;
          if (msg.correctionJson) {
            try { correction = JSON.parse(msg.correctionJson); } catch (corrParseErr) { correction = null; }
          }
          renderResult(JSON.parse(msg.json), correction);
        } catch (e) {
          renderError("The browser engine returned an unexpected response.", String(e && e.message || e), false, null);
        }
      } else if (msg.type === "error") {
        if (msg.stage === "init") {
          engineState = "failed";
          pendingCommand = null;
          button.textContent = "Validate";
          if (worker) { worker.terminate(); worker = null; }
          var detail = shortDetail(msg.message);
          renderError("The browser validation engine could not load.",
            "This usually means cdn.jsdelivr.net or the CmdProof wheel could not be downloaded (network or content blocker). Check your connection and press Validate to retry." + (detail ? " Technical detail: " + detail : ""),
            true,
            [{ href: "https://pypi.org/project/cmdproof/", label: "Install from PyPI" }, { href: releasesUrl, label: "GitHub Releases" }]);
        } else if (msg.id === undefined || msg.id === activeRequest) {
          button.textContent = "Validate";
          renderError("Validation failed inside the browser engine.", msg.message, false, null);
        }
      }
    };
    worker.onerror = function (event) {
      engineState = "failed";
      pendingCommand = null;
      button.textContent = "Validate";
      if (worker) { worker.terminate(); worker = null; }
      renderError("The browser validation engine could not load.",
        "The browser worker failed to start. Check your connection or content blocker, then press Validate to retry." + ((event && event.message) ? " Technical detail: " + shortDetail(event.message) : ""),
        true,
        [{ href: "https://pypi.org/project/cmdproof/", label: "Install from PyPI" }, { href: releasesUrl, label: "GitHub Releases" }]);
    };
    return worker;
  }

  function sendValidate(command) {
    activeRequest = ++requestSeq;
    button.textContent = "Validating…";
    setLoading("Validating locally in your browser…", false);
    worker.postMessage({ type: "validate", id: activeRequest, command: command });
  }

  function validate(command) {
    if (engineState === "ready" && worker) {
      sendValidate(command);
      return;
    }
    if (engineState === "loading" && worker) {
      pendingCommand = command;
      setLoading("Loading the validation engine in your browser…", true);
      return;
    }
    engineState = "loading";
    pendingCommand = command;
    button.textContent = "Loading engine…";
    setLoading("Loading the validation engine in your browser…", true);
    var w = initWorker();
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

  function submitCommand() {
    var command = input.value;
    if (!command || !command.trim()) {
      pendingCommand = null;
      renderError("Enter a command first.", "Type a simple CLI command such as pytest --verbsoe, or choose a preset below.", false, null);
      input.focus();
      return;
    }
    if (!config.wheelAvailable) {
      renderError(
        "The CmdProof engine bundle is missing from this build of the site.",
        "The browser cannot run the real validator without the cmdproof-" + config.wheelVersion + "-py3-none-any.whl wheel, and this playground never fakes a result. Install CmdProof or fetch the wheel from GitHub Releases instead.",
        false,
        [{ href: releasesUrl, label: "CmdProof releases on GitHub" }]
      );
      return;
    }
    validate(command);
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    submitCommand();
  });

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      var preset = chip.getAttribute("data-preset") || "";
      input.value = preset;
      if (!config.wheelAvailable) {
        submitCommand();
        return;
      }
      validate(preset);
    });
  });

  // Fixed, shareable preset links: ?try=<preset-id> (or #try=<preset-id>).
  // Only known preset IDs are accepted; user-entered command text is never
  // read from or written to the URL.
  function runPresetFromLocation() {
    var presetId = null;
    try {
      var params = new URLSearchParams(window.location.search || "");
      presetId = params.get("try");
      if (!presetId && window.location.hash && window.location.hash.indexOf("#try=") === 0) {
        presetId = window.location.hash.slice("#try=".length);
      }
    } catch (e) {
      presetId = null;
    }
    if (!presetId) return;
    for (var i = 0; i < chips.length; i++) {
      if (chips[i].getAttribute("data-preset-id") === presetId) {
        var preset = chips[i].getAttribute("data-preset") || "";
        input.value = preset;
        if (!config.wheelAvailable) {
          submitCommand();
        } else {
          validate(preset);
        }
        return;
      }
    }
  }

  runPresetFromLocation();
})();
