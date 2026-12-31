/* CmdProof Challenge — static, local-only client for /challenge/, /challenge/daily/ and /challenge/agent/.
 * No external libraries, no storage, no cookies, no network requests except the same-origin question bank.
 */
(function () {
  "use strict";

  var root = document.querySelector("[data-challenge-root]");
  if (!root) return;

  var PAGE = root.getAttribute("data-page") || "timed";
  var ROOT = root.getAttribute("data-root") || ".";
  var QUESTIONS_URL = root.getAttribute("data-questions-url") || (ROOT + "/assets/challenge/questions.json");
  var workspace = root.querySelector("#ch-workspace");
  if (!workspace) return;

  var AGENT_SCHEMA = "cmdproof-challenge-agent-v1";
  var AGENT_ID = "cmdproof-agent-10-v1";
  var AGENT_SET_IDS = ["q01", "q05", "q09", "q11", "q13", "q17", "q18", "q07", "q22", "q24"];
  var TIMED_SECONDS = 60;
  var TIMED_TOTAL = 10;
  var SITE_BLOB = "https://github.com/MajidAsghariTabrizi/cmdproof/blob/main/";
  var FEEDBACK_URL = "https://github.com/MajidAsghariTabrizi/cmdproof/issues/22";

  var TYPE_LABELS = {
    spot_broken: "Spot the broken command",
    hallucinated_flag: "Hallucinated flag",
    fix_invalid: "Fix the command"
  };
  var TYPE_SHORT = {
    spot_broken: "Spot",
    hallucinated_flag: "Flag",
    fix_invalid: "Fix"
  };
  var TYPE_ORDER = ["spot_broken", "hallucinated_flag", "fix_invalid"];
  var DIFF_LABELS = { easy: "Easy", medium: "Medium", hard: "Hard" };
  var MODE_LABELS = {
    "closed-book": "Closed-book (no tools)",
    "tool-assisted": "Tool-assisted (terminal / AI / other tools)",
    "unspecified": "Mode not specified"
  };

  var app = { questions: [], byId: {} };
  var liveRegion = document.createElement("div");
  liveRegion.className = "ch-sr";
  liveRegion.setAttribute("role", "status");
  liveRegion.setAttribute("aria-live", "polite");
  root.appendChild(liveRegion);

  /* ------------------------------------------------------------------ DOM helpers */

  function appendChildren(node, children) {
    if (children === null || children === undefined || children === false) return;
    if (Array.isArray(children)) {
      for (var i = 0; i < children.length; i++) appendChildren(node, children[i]);
      return;
    }
    if (typeof children === "string" || typeof children === "number") {
      node.appendChild(document.createTextNode(String(children)));
      return;
    }
    if (typeof children === "object" && children.nodeType) {
      node.appendChild(children);
    }
  }

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) {
        var value = attrs[key];
        if (value === null || value === undefined || value === false) return;
        if (key === "class") { node.className = value; return; }
        if (key === "text") { node.textContent = String(value); return; }
        if (key === "on") {
          Object.keys(value).forEach(function (evt) { node.addEventListener(evt, value[evt]); });
          return;
        }
        if (value === true) { node.setAttribute(key, ""); return; }
        node.setAttribute(key, String(value));
      });
    }
    appendChildren(node, children);
    return node;
  }

  function clear(node) {
    if (!node) return;
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function setStatus(node, message, isError) {
    if (!node) return;
    node.textContent = message;
    if (isError) node.classList.add("is-error");
    else node.classList.remove("is-error");
  }

  function announce(message) {
    if (!liveRegion) return;
    liveRegion.textContent = message;
  }

  function focusElement(node) {
    if (!node || typeof node.focus !== "function") return;
    try { node.focus({ preventScroll: false }); }
    catch (e) { try { node.focus(); } catch (e2) { /* ignore */ } }
  }

  /* ------------------------------------------------------------------ Small utilities */

  function utcToday() {
    return new Date().toISOString().slice(0, 10);
  }

  function fmtSeconds(seconds) {
    var n = Number(seconds);
    if (!isFinite(n) || n < 0) n = 0;
    return n.toFixed(1) + "s";
  }

  function fmtPercent(correct, total) {
    if (!total) return "0%";
    return Math.round((correct / total) * 100) + "%";
  }

  function hash32(str) {
    var h = 2166136261;
    for (var i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function seededRandom(seed) {
    var state = seed >>> 0;
    return function () {
      state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
      return state / 4294967296;
    };
  }

  function shuffleWithSeed(list, seed) {
    var arr = list.slice();
    var rnd = seededRandom(seed);
    for (var i = arr.length - 1; i > 0; i--) {
      var j = Math.floor(rnd() * (i + 1));
      var tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
    return arr;
  }

  function rotatePick(list, count, seed) {
    if (!list || !list.length) return [];
    var out = [];
    var start = seed % list.length;
    for (var i = 0; i < count && i < list.length; i++) {
      out.push(list[(start + i) % list.length]);
    }
    return out;
  }

  function groupByType(questions) {
    var groups = { spot_broken: [], hallucinated_flag: [], fix_invalid: [] };
    questions.forEach(function (q) {
      if (groups[q.type]) groups[q.type].push(q);
    });
    return groups;
  }

  function buildTimedSet(bankQuestions, dateStr) {
    var groups = groupByType(bankQuestions);
    var picks = [];
    picks = picks.concat(rotatePick(groups.spot_broken, 4, hash32("timed|" + dateStr + "|spot")));
    picks = picks.concat(rotatePick(groups.hallucinated_flag, 3, hash32("timed|" + dateStr + "|flag")));
    picks = picks.concat(rotatePick(groups.fix_invalid, 3, hash32("timed|" + dateStr + "|fix")));
    return shuffleWithSeed(picks, hash32("timed-order|" + dateStr));
  }

  function buildDailySet(bankQuestions, dateStr) {
    var groups = groupByType(bankQuestions);
    var picks = [];
    picks = picks.concat(rotatePick(groups.spot_broken, 2, hash32("daily|" + dateStr + "|spot")));
    picks = picks.concat(rotatePick(groups.hallucinated_flag, 2, hash32("daily|" + dateStr + "|flag")));
    picks = picks.concat(rotatePick(groups.fix_invalid, 1, hash32("daily|" + dateStr + "|fix")));
    return shuffleWithSeed(picks, hash32("daily-order|" + dateStr));
  }

  function siteLink(path) {
    var base = ROOT === "." ? "./" : ROOT.replace(/\/+$/, "") + "/";
    return base + path;
  }

  function shareUrl() {
    try {
      if (window.location.protocol === "http:" || window.location.protocol === "https:") {
        return window.location.origin + window.location.pathname;
      }
      return window.location.pathname || "";
    } catch (e) {
      return "";
    }
  }

  function optionText(q, choiceId) {
    var opts = q.options || [];
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].id === choiceId) return opts[i].text;
    }
    return "";
  }

  function isOptionId(q, choiceId) {
    var opts = q.options || [];
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].id === choiceId) return true;
    }
    return false;
  }

  /* ------------------------------------------------------------------ Copy / download */

  function copyText(text, statusNode, okMessage) {
    function done() { setStatus(statusNode, okMessage, false); }
    function fallback() { fallbackCopyText(text, statusNode, okMessage); }
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        navigator.clipboard.writeText(text).then(done, fallback);
        return;
      }
    } catch (e) { /* fall through */ }
    fallback();
  }

  function fallbackCopyText(text, statusNode, okMessage) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    ta.style.top = "0";
    document.body.appendChild(ta);
    var ok = false;
    try {
      ta.select();
      ok = document.execCommand("copy");
    } catch (e) { ok = false; }
    document.body.removeChild(ta);
    if (ok) setStatus(statusNode, okMessage, false);
    else setStatus(statusNode, "Copy is not available in this browser. Select the text and copy it manually.", true);
  }

  function downloadBlob(blob, filename, statusNode, okMessage) {
    try {
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () {
        try { URL.revokeObjectURL(url); } catch (e) { /* ignore */ }
      }, 1000);
      if (statusNode) setStatus(statusNode, okMessage, false);
    } catch (e) {
      if (statusNode) setStatus(statusNode, "Download failed in this browser.", true);
    }
  }

  function downloadText(text, filename, mime, statusNode, okMessage) {
    try {
      var blob = new Blob([text], { type: mime || "text/plain;charset=utf-8" });
      downloadBlob(blob, filename, statusNode, okMessage);
    } catch (e) {
      if (statusNode) setStatus(statusNode, "Download failed in this browser.", true);
    }
  }

  function downloadCanvas(canvas, filename, statusNode) {
    try {
      if (typeof canvas.toBlob === "function") {
        canvas.toBlob(function (blob) {
          if (!blob) {
            setStatus(statusNode, "Could not encode the PNG in this browser.", true);
            return;
          }
          downloadBlob(blob, filename, statusNode, "Score card downloaded as " + filename + ".");
        }, "image/png");
        return;
      }
      var a = document.createElement("a");
      a.href = canvas.toDataURL("image/png");
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setStatus(statusNode, "Score card downloaded as " + filename + ".", false);
    } catch (e) {
      setStatus(statusNode, "Download failed in this browser.", true);
    }
  }

  /* ------------------------------------------------------------------ Question rendering */

  function evidenceNode(q) {
    var ev = q.evidence || {};
    var specPath = typeof ev.spec_path === "string" ? ev.spec_path : "";
    var specHref = "";
    if (specPath && /^specs\/[a-z0-9_-]+\/spec\.json$/i.test(specPath)) {
      specHref = SITE_BLOB + specPath.split("/").map(encodeURIComponent).join("/");
    }
    var link = null;
    if (typeof ev.reference === "string" && /^https:\/\//.test(ev.reference)) {
      link = el("a", { href: ev.reference, target: "_blank", rel: "noopener noreferrer", text: "Reference docs ↗" });
    }
    return el("div", { class: "ch-evidence" }, [
      el("span", { class: "ch-evidence-label", text: "Evidence" }),
      el("code", { text: specPath || "spec" }),
      el("span", { text: "verified against " + (q.tool || "") + " " + (q.tool_version || "") }),
      link,
      specHref ? el("a", { href: specHref, target: "_blank", rel: "noopener noreferrer", text: "Spec on GitHub ↗" }) : null
    ]);
  }

  function createQuestionCard(q, index, total) {
    var promptId = "ch-q-title";
    var meta = [
      el("span", { class: "ch-badge ch-badge-type", text: TYPE_LABELS[q.type] || q.type || "Question" }),
      el("span", { class: "ch-badge ch-badge-tool", text: (q.tool || "") + " " + (q.tool_version || "") })
    ];
    if (q.difficulty) {
      meta.push(el("span", { class: "ch-badge ch-badge-" + q.difficulty, text: DIFF_LABELS[q.difficulty] || q.difficulty }));
    }
    var head = el("div", { class: "ch-q-head" }, [
      el("div", { class: "ch-q-meta" }, meta),
      el("p", { class: "ch-q-count", text: "Question " + (index + 1) + " of " + total })
    ]);
    var prompt = el("h2", { class: "ch-q-prompt", id: promptId, tabindex: "-1", text: q.prompt || "" });
    var base = null;
    if (q.base_command) {
      base = el("div", { class: "ch-base" }, [
        el("span", { class: "ch-base-label", text: "Given command (invalid)" }),
        el("code", { class: "ch-cmd", text: q.base_command })
      ]);
    }
    var optionsEl = el("div", { class: "ch-options", role: "radiogroup", "aria-labelledby": promptId });
    (q.options || []).forEach(function (opt) {
      var inputId = "ch-opt-" + (q.id || index) + "-" + opt.id;
      var input = el("input", {
        type: "radio",
        class: "ch-radio",
        name: "ch-answer",
        value: opt.id,
        id: inputId
      });
      var label = el("label", { class: "ch-option", "data-option": opt.id, for: inputId }, [
        input,
        el("span", { class: "ch-option-id", "aria-hidden": "true", text: opt.id }),
        el("code", { class: "ch-option-text", text: opt.text })
      ]);
      optionsEl.appendChild(label);
    });
    var feedback = el("div", { class: "ch-feedback", "aria-live": "polite", hidden: true });
    var actions = el("div", { class: "ch-q-actions" });
    var card = el("article", { class: "ch-card ch-question-card", "data-qid": q.id || "" }, [
      head, prompt, base, optionsEl, feedback, actions
    ]);
    return { card: card, prompt: prompt, optionsEl: optionsEl, feedback: feedback, actions: actions };
  }

  function markOptions(optionsEl, selected, correctAnswer, reveal) {
    var labels = optionsEl.querySelectorAll(".ch-option");
    for (var i = 0; i < labels.length; i++) {
      var label = labels[i];
      var oid = label.getAttribute("data-option");
      var input = label.querySelector("input");
      label.classList.remove("is-selected", "is-correct", "is-wrong", "is-dimmed");
      if (input) input.checked = oid === selected;
      if (reveal) {
        if (oid === correctAnswer) label.classList.add("is-correct");
        else if (oid === selected) label.classList.add("is-wrong");
        else label.classList.add("is-dimmed");
        if (input) input.disabled = true;
      } else if (selected) {
        if (oid === selected) label.classList.add("is-selected");
        else label.classList.add("is-dimmed");
        if (input) input.disabled = true;
      }
    }
    if (selected || reveal) optionsEl.classList.add("is-locked");
  }

  function revealAnswer(view, q, selected) {
    markOptions(view.optionsEl, selected, q.answer, true);
    var fb = view.feedback;
    clear(fb);
    var correct = selected === q.answer;
    fb.hidden = false;
    fb.className = "ch-feedback " + (correct ? "is-correct" : "is-wrong");
    fb.appendChild(el("p", {
      class: "ch-feedback-title",
      text: correct ? "Correct — " + q.answer + " is right." : "Not quite — the correct answer is " + q.answer + "."
    }));
    fb.appendChild(el("p", { class: "ch-explanation", text: q.explanation || "" }));
    fb.appendChild(evidenceNode(q));
  }

  function buildProgressBar(index, total) {
    var pct = total ? Math.round(((index + 1) / total) * 100) : 0;
    var fill = el("div", { class: "ch-progress-fill" });
    fill.style.width = pct + "%";
    return el("div", {
      class: "ch-progress",
      role: "progressbar",
      "aria-valuemin": "0",
      "aria-valuemax": String(total),
      "aria-valuenow": String(index + 1),
      "aria-label": "Question progress"
    }, [fill]);
  }

  function progressText(index, total) {
    return "Question " + (index + 1) + " of " + total;
  }

  /* ------------------------------------------------------------------ Standard results */

  function buildStandardResult(opts) {
    var questions = opts.questions;
    var answers = opts.answers || {};
    var stats = {};
    TYPE_ORDER.forEach(function (t) {
      stats[t] = { type: t, label: TYPE_LABELS[t], short: TYPE_SHORT[t], total: 0, correct: 0 };
    });
    var items = [];
    var correctCount = 0;
    var answered = 0;
    var unanswered = 0;
    questions.forEach(function (q, idx) {
      var raw = Object.prototype.hasOwnProperty.call(answers, q.id) ? answers[q.id] : null;
      var choice = (typeof raw === "string" && /^[A-D]$/.test(raw)) ? raw : null;
      if (choice && !isOptionId(q, choice)) choice = null;
      var isCorrect = choice === q.answer;
      if (isCorrect) correctCount++;
      if (choice) answered++;
      else unanswered++;
      if (stats[q.type]) {
        stats[q.type].total++;
        if (isCorrect) stats[q.type].correct++;
      }
      items.push({ q: q, index: idx + 1, choice: choice, correct: isCorrect });
    });
    var typeStats = TYPE_ORDER.map(function (t) { return stats[t]; }).filter(function (s) { return s.total > 0; });
    var elapsed = opts.elapsedSeconds;
    var summary;
    if (opts.pageKind === "timed") {
      if (opts.timedOut) {
        summary = "Time ran out at " + TIMED_SECONDS.toFixed(1) + "s — you caught " + correctCount + " of " + questions.length + " mistakes" +
          (unanswered > 0 ? ", with " + unanswered + " unanswered." : ".");
      } else {
        summary = "You caught " + correctCount + " of " + questions.length + " mistakes in " + fmtSeconds(elapsed) +
          (unanswered > 0 ? ", with " + unanswered + " unanswered." : ".");
      }
    } else if (opts.pageKind === "daily") {
      summary = "Daily challenge — " + opts.dateStr + " (UTC): you caught " + correctCount + " of " + questions.length + " mistakes" +
        (unanswered > 0 ? ", with " + unanswered + " unanswered." : ".");
    } else {
      summary = "You caught " + correctCount + " of " + questions.length + " mistakes in untimed practice" +
        (unanswered > 0 ? ", with " + unanswered + " unanswered." : ".");
    }
    return {
      pageKind: opts.pageKind,
      title: opts.title,
      kicker: opts.kicker,
      modeLabel: opts.modeLabel,
      shareMode: opts.shareMode || opts.pageKind,
      dateStr: opts.dateStr,
      setLabel: opts.setLabel || "",
      elapsedSeconds: elapsed,
      timedOut: !!opts.timedOut,
      total: questions.length,
      correct: correctCount,
      answered: answered,
      unanswered: unanswered,
      typeStats: typeStats,
      items: items,
      summary: summary,
      cardTitle: opts.cardTitle || "Can you beat CmdProof?",
      cardEyebrow: opts.cardEyebrow || "CMDPROOF CHALLENGE",
      cardMeta: opts.cardMeta || ""
    };
  }

  function buildReviewItem(item) {
    var q = item.q;
    var yourVal = item.choice
      ? el("code", { text: item.choice + " — " + optionText(q, item.choice) })
      : el("span", { text: "Unanswered" });
    var outcomeBadge = item.correct
      ? el("span", { class: "ch-badge ch-badge-ok", text: "Correct" })
      : (item.choice
        ? el("span", { class: "ch-badge ch-badge-bad", text: "Incorrect" })
        : el("span", { class: "ch-badge ch-badge-warn", text: "Unanswered" }));
    return el("li", { class: "ch-review-item" }, [
      el("div", { class: "ch-review-head" }, [
        el("span", { class: "ch-badge", text: "Q" + item.index }),
        el("span", { class: "ch-badge ch-badge-type", text: TYPE_LABELS[q.type] || q.type }),
        el("span", { class: "ch-badge ch-badge-tool", text: (q.tool || "") + " " + (q.tool_version || "") }),
        outcomeBadge
      ]),
      el("h4", { class: "ch-review-q", text: q.prompt || "" }),
      q.base_command
        ? el("div", { class: "ch-base ch-review-base" }, [
            el("span", { class: "ch-base-label", text: "Given command (invalid)" }),
            el("code", { class: "ch-cmd", text: q.base_command })
          ])
        : null,
      el("div", { class: "ch-answer-rows" }, [
        el("div", { class: "ch-answer-row" }, [
          el("span", { class: "ch-answer-label", text: "Your answer" }),
          el("span", { class: "ch-answer-val" }, [yourVal])
        ]),
        el("div", { class: "ch-answer-row" }, [
          el("span", { class: "ch-answer-label", text: "Correct answer" }),
          el("span", { class: "ch-answer-val" }, [
            el("code", { text: q.answer + " — " + optionText(q, q.answer) })
          ])
        ])
      ]),
      el("p", { class: "ch-review-explanation", text: q.explanation || "" }),
      evidenceNode(q)
    ]);
  }

  function nextCardLink(href, kicker, title, desc, external) {
    var attrs = { class: "ch-next-card", href: href };
    if (external) {
      attrs.target = "_blank";
      attrs.rel = "noopener noreferrer";
    }
    return el("a", attrs, [
      el("span", { class: "ch-next-kicker", text: kicker }),
      el("strong", { text: title }),
      el("span", { text: desc })
    ]);
  }

  function buildNextGrid() {
    return el("div", { class: "ch-next-grid" }, [
      nextCardLink(siteLink("playground/"), "Try the real validator", "Playground", "Validate commands statically in your browser — no execution."),
      nextCardLink(siteLink("report-card/"), "See what CmdProof catches", "Report card", "A quick tour of CmdProof findings and corrections."),
      nextCardLink(siteLink("quickstart/"), "Install in seconds", "Quick start", "pip install cmdproof — check commands before they run."),
      nextCardLink("https://pypi.org/project/cmdproof/", "PyPI package", "cmdproof on PyPI", "Install the CLI, GitHub Action, MCP server or Python API.", true)
    ]);
  }

  function buildStandardResultText(r) {
    var lines = [
      "CmdProof Challenge — " + r.modeLabel,
      "Score: " + r.correct + "/" + r.total + " (" + fmtPercent(r.correct, r.total) + ")",
      r.summary
    ];
    if (r.typeStats.length) {
      lines.push(r.typeStats.map(function (s) { return s.label + ": " + s.correct + "/" + s.total; }).join(" · "));
    }
    if (r.pageKind === "timed") {
      lines.push("Time: " + fmtSeconds(r.elapsedSeconds) + (r.timedOut ? " (60s time limit reached)" : " of 60s"));
    }
    lines.push("Set: " + (r.setLabel || r.shareMode) + " · " + r.dateStr + " (UTC)");
    lines.push("Play: " + shareUrl());
    return lines.join("\n");
  }

  function buildStandardFriendText(r) {
    var url = shareUrl();
    if (r.pageKind === "timed") {
      return "I scored " + r.correct + "/" + r.total + " on the CmdProof 60-second challenge" +
        (r.timedOut ? " (time ran out)" : " in " + fmtSeconds(r.elapsedSeconds)) +
        ". Can you beat that? " + url;
    }
    if (r.pageKind === "daily") {
      return "CmdProof daily challenge — " + r.dateStr + " (UTC): I scored " + r.correct + "/" + r.total +
        ". Same 5 questions for everyone today (UTC): " + url;
    }
    return "I scored " + r.correct + "/" + r.total + " on the CmdProof challenge in untimed practice. Can you beat that? " + url;
  }

  function buildFeedbackCard() {
    var link = el("a", {
      class: "ch-btn",
      href: FEEDBACK_URL,
      target: "_blank",
      rel: "noopener noreferrer",
      text: "What did you check, and what happened?"
    });
    return el("section", { class: "ch-card ch-feedback-card", "aria-label": "Feedback" }, [
      el("h3", { class: "ch-h3", text: "Tell us about your result" }),
      el("p", { class: "ch-help", text: "Optional feedback on GitHub. GitHub issues are public — don't include secrets, private commands or paths. Nothing from your answers is attached or prefilled." }),
      el("div", { class: "ch-inline-actions" }, [link])
    ]);
  }

  function buildStandardShareSection(result) {
    var status = el("p", { class: "ch-status", role: "status", "aria-live": "polite" });
    var canvas = el("canvas", {
      class: "ch-canvas",
      width: "1200",
      height: "630",
      role: "img",
      "aria-label": "Shareable score card: " + result.correct + " of " + result.total + " in " + result.modeLabel
    });
    var dl = el("button", { type: "button", class: "ch-btn primary", text: "Download score card (PNG)" });
    var copy = el("button", { type: "button", class: "ch-btn", text: "Copy result" });
    var friend = el("button", { type: "button", class: "ch-btn", text: "Challenge a friend" });
    dl.addEventListener("click", function () {
      downloadCanvas(canvas, "cmdproof-" + result.shareMode + "-" + result.dateStr + ".png", status);
    });
    copy.addEventListener("click", function () {
      copyText(buildStandardResultText(result), status, "Result summary copied.");
    });
    friend.addEventListener("click", function () {
      copyText(buildStandardFriendText(result), status, "Friendly challenge message copied — no answers included.");
    });
    var section = el("section", { class: "ch-card ch-share-card", "aria-labelledby": "ch-share-title" }, [
      el("h3", { class: "ch-h3", id: "ch-share-title", text: "Share your result" }),
      el("p", { class: "ch-share-intro", text: "This score card is drawn locally in your browser from your actual result. Nothing is uploaded, and the copied messages contain only your score, mode and a link to the challenge — never your answers." }),
      el("div", { class: "ch-canvas-wrap" }, [canvas]),
      el("div", { class: "ch-share-actions" }, [dl, copy, friend]),
      status
    ]);
    drawStandardScoreCard(canvas, result);
    return section;
  }

  function renderStandardResults(result, opts) {
    opts = opts || {};
    clear(workspace);
    var wrap = el("div", { class: "ch-results" });

    var stats = [];
    stats.push(statBlock("Score", result.correct + "/" + result.total));
    if (result.pageKind === "timed") {
      stats.push(statBlock("Time", fmtSeconds(result.elapsedSeconds) + (result.timedOut ? " (limit 60.0s)" : " of 60.0s")));
    } else {
      stats.push(statBlock("Mode", result.modeLabel));
    }
    stats.push(statBlock("Unanswered", String(result.unanswered)));
    stats.push(statBlock("Date (UTC)", result.dateStr));
    if (result.setLabel) stats.push(statBlock("Set", result.setLabel));

    var scoreBig = el("div", { class: "ch-score-big" }, [
      el("span", { class: "ch-score-num", text: String(result.correct) }),
      el("span", { class: "ch-score-den", text: "/" + result.total })
    ]);
    var badges = el("div", { class: "ch-result-badges" }, [
      el("span", { class: "ch-badge ch-badge-type", text: result.modeLabel }),
      result.timedOut ? el("span", { class: "ch-badge ch-badge-warn", text: "Time expired" }) : null,
      el("span", { class: "ch-badge", text: "Self-checked · local only" })
    ]);
    var scoreLine = el("div", { class: "ch-score-line" }, [
      scoreBig,
      el("div", { class: "ch-score-side" }, [
        el("p", { class: "ch-summary", text: result.summary }),
        badges
      ])
    ]);
    var hero = el("section", {
      class: "ch-card ch-result-hero" + (result.timedOut ? " is-timeout" : ""),
      "aria-labelledby": "ch-results-title"
    }, [
      el("p", { class: "ch-result-kicker", text: result.kicker }),
      el("h2", { class: "ch-h2", id: "ch-results-title", tabindex: "-1", text: result.title }),
      scoreLine,
      el("div", { class: "ch-stats" }, stats),
      el("ul", { class: "ch-type-breakdown", "aria-label": "Score by question type" }, result.typeStats.map(function (s) {
        var pct = s.total ? Math.round((s.correct / s.total) * 100) : 0;
        var fill = el("div", { class: "ch-mini-fill" });
        fill.style.width = pct + "%";
        return el("li", { class: "ch-type-item" }, [
          el("div", { class: "ch-type-top" }, [
            el("span", { class: "ch-type-name", text: s.label }),
            el("span", { class: "ch-type-score", text: s.correct + "/" + s.total })
          ]),
          el("div", { class: "ch-mini-bar" }, [fill])
        ]);
      }))
    ]);
    wrap.appendChild(hero);

    wrap.appendChild(buildStandardShareSection(result));

    var review = el("section", { class: "ch-card", "aria-labelledby": "ch-review-title" }, [
      el("h3", { class: "ch-h3", id: "ch-review-title", text: "Review every question" }),
      el("ol", { class: "ch-review-list" }, result.items.map(buildReviewItem))
    ]);
    wrap.appendChild(review);

    var actions = el("div", { class: "ch-inline-actions" }, opts.actions || []);
    if (opts.extraLinks && opts.extraLinks.length) {
      opts.extraLinks.forEach(function (link) { actions.appendChild(link); });
    }
    var next = el("section", { class: "ch-card", "aria-labelledby": "ch-next-results-title" }, [
      el("h3", { class: "ch-h3", id: "ch-next-results-title", text: "Next steps" }),
      actions.childNodes.length ? actions : null,
      buildNextGrid()
    ]);
    wrap.appendChild(next);
    wrap.appendChild(buildFeedbackCard());

    workspace.appendChild(wrap);
    var heading = document.getElementById("ch-results-title");
    focusElement(heading);
  }

  function statBlock(label, value) {
    return el("div", { class: "ch-stat" }, [
      el("span", { class: "ch-stat-label", text: label }),
      el("span", { class: "ch-stat-value", text: value })
    ]);
  }

  /* ------------------------------------------------------------------ Canvas score cards */

  var FONT_SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
  var FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';

  function roundRectPath(ctx, x, y, w, h, r) {
    var radius = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.lineTo(x + w - radius, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
    ctx.lineTo(x + w, y + h - radius);
    ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
    ctx.lineTo(x + radius, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
    ctx.lineTo(x, y + radius);
    ctx.quadraticCurveTo(x, y, x + radius, y);
    ctx.closePath();
  }

  function fitCanvasText(ctx, text, maxWidth) {
    text = String(text === null || text === undefined ? "" : text);
    if (ctx.measureText(text).width <= maxWidth) return text;
    var t = text;
    while (t.length > 1 && ctx.measureText(t + "…").width > maxWidth) t = t.slice(0, -1);
    return t + "…";
  }

  function drawBackdrop(ctx, W, H) {
    ctx.fillStyle = "#0d1117";
    ctx.fillRect(0, 0, W, H);
    var g1 = ctx.createRadialGradient(110, 30, 10, 110, 30, 560);
    g1.addColorStop(0, "rgba(88,166,255,0.22)");
    g1.addColorStop(1, "rgba(88,166,255,0)");
    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, W, H);
    var g2 = ctx.createRadialGradient(1120, 10, 10, 1120, 10, 520);
    g2.addColorStop(0, "rgba(63,185,80,0.15)");
    g2.addColorStop(1, "rgba(63,185,80,0)");
    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "rgba(255,255,255,0.035)";
    ctx.lineWidth = 1;
    for (var x = 0; x <= W; x += 30) {
      ctx.beginPath();
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, H);
      ctx.stroke();
    }
    for (var y = 0; y <= H; y += 30) {
      ctx.beginPath();
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(W, y + 0.5);
      ctx.stroke();
    }
    var bar = ctx.createLinearGradient(0, 0, 0, H);
    bar.addColorStop(0, "#58a6ff");
    bar.addColorStop(1, "#3fb950");
    ctx.fillStyle = bar;
    ctx.fillRect(0, 0, 10, H);
    ctx.strokeStyle = "#30363d";
    ctx.lineWidth = 2;
    ctx.strokeRect(1, 1, W - 2, H - 2);
  }

  function drawBrand(ctx, W) {
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = "#e6edf3";
    ctx.font = "800 34px " + FONT_SANS;
    ctx.fillText("CmdProof", 64, 76);
    ctx.textAlign = "right";
    ctx.fillStyle = "#9aa4b2";
    ctx.font = "600 15px " + FONT_MONO;
    ctx.fillText("STATIC CLI COMMAND VALIDATION", W - 64, 76);
    ctx.strokeStyle = "#30363d";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(64, 100);
    ctx.lineTo(W - 64, 100);
    ctx.stroke();
    ctx.textAlign = "left";
  }

  function drawStandardScoreCard(canvas, r) {
    var W = 1200;
    var H = 630;
    canvas.width = W;
    canvas.height = H;
    var ctx = null;
    try { ctx = canvas.getContext("2d"); } catch (e) { ctx = null; }
    if (!ctx) return;
    drawBackdrop(ctx, W, H);
    drawBrand(ctx, W);

    ctx.textAlign = "left";
    ctx.fillStyle = "#79c0ff";
    ctx.font = "700 21px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, r.cardEyebrow, 1072), 64, 158);
    ctx.fillStyle = "#ffffff";
    ctx.font = "800 58px " + FONT_SANS;
    ctx.fillText(fitCanvasText(ctx, r.cardTitle, 1072), 64, 232);

    ctx.fillStyle = r.timedOut ? "#ff7b72" : "#8ee79b";
    ctx.font = "800 148px " + FONT_SANS;
    var numText = String(r.correct);
    ctx.fillText(numText, 64, 420);
    var numW = ctx.measureText(numText).width;
    ctx.fillStyle = "#9aa4b2";
    ctx.font = "800 54px " + FONT_SANS;
    var denText = "/" + r.total;
    ctx.fillText(denText, 64 + numW + 8, 420);
    var denW = ctx.measureText(denText).width;
    var x = 64 + numW + 8 + denW + 44;
    var maxW = W - 64 - x;

    ctx.fillStyle = "#e6edf3";
    ctx.font = "750 32px " + FONT_SANS;
    ctx.fillText(fitCanvasText(ctx, "Caught " + r.correct + " of " + r.total + " mistakes", maxW), x, 318);
    ctx.fillStyle = "#d5dde6";
    ctx.font = "600 21px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, r.modeLabel, maxW), x, 360);
    var timeLine;
    if (r.pageKind === "timed") {
      timeLine = r.timedOut ? "Time: 60.0s — time ran out" : "Time: " + fmtSeconds(r.elapsedSeconds) + " of 60.0s";
    } else if (r.pageKind === "daily") {
      timeLine = "Untimed daily set — 5 questions";
    } else {
      timeLine = "Untimed practice — 10 questions";
    }
    ctx.fillStyle = "#9aa4b2";
    ctx.font = "600 20px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, timeLine, maxW), x, 398);

    var breakdown = r.typeStats.map(function (s) {
      return (TYPE_SHORT[s.type] || s.type) + " " + s.correct + "/" + s.total;
    }).join(" · ");
    ctx.fillStyle = "#c7d1dc";
    ctx.font = "600 21px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, breakdown, 1072), 64, 486);

    ctx.strokeStyle = "#30363d";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(64, 536);
    ctx.lineTo(W - 64, 536);
    ctx.stroke();
    ctx.fillStyle = "#9aa4b2";
    ctx.font = "600 21px " + FONT_SANS;
    ctx.fillText("cmdproof — static CLI command validation", 64, 582);
    ctx.textAlign = "right";
    ctx.fillStyle = "#79c0ff";
    ctx.font = "600 17px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, r.cardMeta, 520), W - 64, 582);
    ctx.textAlign = "left";
  }

  function drawAgentScoreCard(canvas, r) {
    var W = 1200;
    var H = 630;
    canvas.width = W;
    canvas.height = H;
    var ctx = null;
    try { ctx = canvas.getContext("2d"); } catch (e) { ctx = null; }
    if (!ctx) return;
    drawBackdrop(ctx, W, H);
    drawBrand(ctx, W);

    ctx.textAlign = "left";
    ctx.fillStyle = "#79c0ff";
    ctx.font = "700 21px " + FONT_MONO;
    ctx.fillText("CMDPROOF CHALLENGE · BRING YOUR OWN AGENT", 64, 152);
    ctx.fillStyle = "#ffffff";
    ctx.font = "800 56px " + FONT_SANS;
    ctx.fillText("You vs your agent", 64, 220);

    var boxes = [
      { label: "YOU CAUGHT", value: r.youCaught + "/10", color: "#79c0ff" },
      { label: "AGENT CAUGHT · SELF-REPORTED", value: r.agentCaught + "/10", color: "#8ee79b" },
      { label: "DISAGREED ON", value: r.disagreeCount + (r.disagreeCount === 1 ? " command" : " commands"), color: "#f2cc60" }
    ];
    var gap = 20;
    var boxW = (W - 128 - gap * 2) / 3;
    var boxY = 250;
    var boxH = 144;
    for (var i = 0; i < boxes.length; i++) {
      var bx = 64 + i * (boxW + gap);
      roundRectPath(ctx, bx, boxY, boxW, boxH, 16);
      ctx.fillStyle = "#131a23";
      ctx.fill();
      ctx.strokeStyle = "#30363d";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillStyle = "#9aa4b2";
      ctx.font = "600 14px " + FONT_MONO;
      ctx.fillText(fitCanvasText(ctx, boxes[i].label, boxW - 36), bx + 20, boxY + 38);
      ctx.fillStyle = boxes[i].color;
      ctx.font = "800 " + (i === 2 ? 34 : 52) + "px " + FONT_SANS;
      ctx.fillText(fitCanvasText(ctx, boxes[i].value, boxW - 36), bx + 20, boxY + (i === 2 ? 96 : 108));
    }

    ctx.fillStyle = "#d5dde6";
    ctx.font = "600 21px " + FONT_SANS;
    ctx.fillText(fitCanvasText(ctx, "You: " + r.humanModeLabel + "  ·  Agent: " + r.agentModeLabel + " (self-reported)", 1072), 64, 446);
    ctx.fillStyle = r.bothClosed ? "#8ee79b" : "#f2cc60";
    ctx.font = "700 19px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, r.separateLine, 1072), 64, 482);
    ctx.fillStyle = "#9aa4b2";
    ctx.font = "600 16px " + FONT_SANS;
    ctx.fillText(fitCanvasText(ctx, "Agent answers are self-reported · local comparison only · not a secure or scientifically independent evaluation", 1072), 64, 514);

    ctx.strokeStyle = "#30363d";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(64, 542);
    ctx.lineTo(W - 64, 542);
    ctx.stroke();
    ctx.fillStyle = "#9aa4b2";
    ctx.font = "600 20px " + FONT_SANS;
    ctx.fillText("cmdproof — static CLI command validation", 64, 586);
    ctx.textAlign = "right";
    ctx.fillStyle = "#79c0ff";
    ctx.font = "600 16px " + FONT_MONO;
    ctx.fillText(fitCanvasText(ctx, "challenge: " + r.challengeId + " · " + r.dateStr + " (UTC)", 500), W - 64, 586);
    ctx.textAlign = "left";
  }

  /* ------------------------------------------------------------------ Timed page (/challenge/) */

  var timedState = {
    bound: false,
    mode: "timed",
    dateStr: "",
    set: [],
    index: 0,
    answers: {},
    locked: false,
    started: false,
    finished: false,
    startedAt: 0,
    deadline: 0,
    timerId: null,
    advanceId: null,
    timerEl: null,
    view: null,
    announced30: false,
    announced10: false
  };

  var practice = {
    active: false,
    pageKind: "untimed",
    questions: [],
    index: 0,
    answers: {},
    locked: false,
    dateStr: "",
    focusOnRender: false
  };

  function updateTimedModeToggle() {
    var btn = document.getElementById("ch-mode-toggle");
    if (!btn) return;
    var untimed = timedState.mode === "untimed";
    btn.textContent = untimed ? "Switch back to the 60-second timed run" : "Practice untimed — no timer";
    btn.setAttribute("aria-pressed", untimed ? "true" : "false");
  }

  function stopTimedTimers() {
    if (timedState.timerId) {
      clearInterval(timedState.timerId);
      timedState.timerId = null;
    }
    if (timedState.advanceId) {
      clearTimeout(timedState.advanceId);
      timedState.advanceId = null;
    }
  }

  function resetTimedState() {
    stopTimedTimers();
    timedState.index = 0;
    timedState.answers = {};
    timedState.locked = false;
    timedState.started = false;
    timedState.finished = false;
    timedState.startedAt = 0;
    timedState.deadline = 0;
    timedState.timerEl = null;
    timedState.view = null;
    timedState.announced30 = false;
    timedState.announced10 = false;
  }

  function remainingMs() {
    if (!timedState.started) return TIMED_SECONDS * 1000;
    return Math.max(0, timedState.deadline - Date.now());
  }

  function updateTimerText(timerEl, ms) {
    if (!timerEl) return;
    var secs = Math.max(0, Math.ceil(ms / 1000));
    timerEl.textContent = secs + "s";
    timerEl.setAttribute("aria-label", "Time remaining: " + secs + " seconds");
    if (ms <= 10000) timerEl.classList.add("is-low");
    else timerEl.classList.remove("is-low");
  }

  function setupTimedPage() {
    timedState.dateStr = utcToday();
    timedState.set = buildTimedSet(app.questions, timedState.dateStr);
    var modeFromUrl = null;
    try { modeFromUrl = new URLSearchParams(window.location.search).get("mode"); } catch (e) { modeFromUrl = null; }
    timedState.mode = modeFromUrl === "untimed" ? "untimed" : "timed";
    var toggleBtn = document.getElementById("ch-mode-toggle");
    if (toggleBtn && !timedState.bound) {
      timedState.bound = true;
      toggleBtn.addEventListener("click", switchTimedPageMode);
    }
    updateTimedModeToggle();
    if (timedState.mode === "untimed") {
      startPractice("untimed", timedState.set, timedState.dateStr, false);
    } else {
      resetTimedState();
      renderTimedQuestion(false);
    }
  }

  function switchTimedPageMode() {
    timedState.mode = timedState.mode === "timed" ? "untimed" : "timed";
    try {
      window.history.replaceState(null, "", window.location.pathname + (timedState.mode === "untimed" ? "?mode=untimed" : ""));
    } catch (e) { /* history may be unavailable on file:// */ }
    updateTimedModeToggle();
    if (timedState.mode === "untimed") {
      stopTimedTimers();
      timedState.finished = true;
      startPractice("untimed", timedState.set, timedState.dateStr, true);
    } else {
      practice.active = false;
      resetTimedState();
      renderTimedQuestion(true);
    }
  }

  function renderTimedQuestion(shouldFocus) {
    if (timedState.mode !== "timed" || timedState.finished) return;
    clear(workspace);
    var q = timedState.set[timedState.index];
    var total = timedState.set.length;
    var run = el("div", { class: "ch-run" });

    var timerEl = el("div", { class: "ch-timer", role: "timer", "aria-label": "Time remaining" });
    timedState.timerEl = timerEl;
    updateTimerText(timerEl, remainingMs());

    var right = el("div", { class: "ch-run-right" }, [timerEl]);
    if (!timedState.started) {
      var startBtn = el("button", { type: "button", class: "ch-btn primary", "data-action": "start", text: "Start the 60-second run" });
      startBtn.addEventListener("click", function () { startTimedRun(true); });
      right.appendChild(startBtn);
    }

    var bar = el("div", { class: "ch-runbar" }, [
      el("div", { class: "ch-runbar-left" }, [
        el("p", { class: "ch-progress-text", text: progressText(timedState.index, total) }),
        el("span", { class: "ch-badge", text: "Timed run · 60s" })
      ]),
      right
    ]);
    run.appendChild(bar);
    run.appendChild(buildProgressBar(timedState.index, total));

    var view = createQuestionCard(q, timedState.index, total);
    timedState.view = view;
    view.optionsEl.addEventListener("change", function (ev) {
      var target = ev.target;
      if (!target || target.type !== "radio" || !target.checked) return;
      onTimedAnswer(target.value);
    });
    run.appendChild(view.card);
    workspace.appendChild(run);

    if (timedState.started) updateTimerText(timerEl, remainingMs());
    if (shouldFocus) focusElement(view.prompt);
  }

  function startTimedRun(focusPrompt) {
    if (timedState.mode !== "timed" || timedState.finished || timedState.started) return;
    timedState.started = true;
    timedState.startedAt = Date.now();
    timedState.deadline = timedState.startedAt + TIMED_SECONDS * 1000;
    timedState.announced30 = false;
    timedState.announced10 = false;
    var btn = workspace.querySelector('[data-action="start"]');
    if (btn) {
      btn.disabled = true;
      btn.hidden = true;
    }
    stopTimedTimers();
    timedState.timerId = setInterval(tickTimed, 100);
    tickTimed();
    announce("Timer started. " + TIMED_SECONDS + " seconds.");
    if (focusPrompt && timedState.view) focusElement(timedState.view.prompt);
  }

  function tickTimed() {
    if (!timedState.started || timedState.finished || timedState.mode !== "timed") return;
    var ms = Math.max(0, timedState.deadline - Date.now());
    if (timedState.timerEl) updateTimerText(timedState.timerEl, ms);
    if (ms <= 30000 && !timedState.announced30 && ms > 0) {
      timedState.announced30 = true;
      announce("30 seconds remaining.");
    }
    if (ms <= 10000 && !timedState.announced10 && ms > 0) {
      timedState.announced10 = true;
      announce("10 seconds remaining.");
    }
    if (ms <= 0) finishTimed(true);
  }

  function onTimedAnswer(choice) {
    if (timedState.finished || timedState.locked) return;
    if (!timedState.started) startTimedRun(false);
    if (timedState.finished) return;
    timedState.locked = true;
    var q = timedState.set[timedState.index];
    timedState.answers[q.id] = choice;
    if (timedState.view) markOptions(timedState.view.optionsEl, choice, null, false);
    if (timedState.advanceId) clearTimeout(timedState.advanceId);
    timedState.advanceId = setTimeout(function () {
      timedState.advanceId = null;
      advanceTimed();
    }, 160);
  }

  function advanceTimed() {
    if (timedState.finished) return;
    if (timedState.index >= timedState.set.length - 1) {
      finishTimed(false);
      return;
    }
    timedState.index += 1;
    timedState.locked = false;
    renderTimedQuestion(true);
  }

  function finishTimed(timedOut) {
    if (timedState.finished) return;
    timedState.finished = true;
    stopTimedTimers();
    var elapsed = timedOut ? TIMED_SECONDS : Math.max(0, Math.min(TIMED_SECONDS, (Date.now() - timedState.startedAt) / 1000));
    if (timedOut) announce("Time is up.");
    else announce("Run complete.");
    var dateStr = timedState.dateStr;
    var result = buildStandardResult({
      pageKind: "timed",
      questions: timedState.set,
      answers: timedState.answers,
      timedOut: !!timedOut,
      elapsedSeconds: elapsed,
      dateStr: dateStr,
      setLabel: "timed-" + dateStr,
      title: timedOut ? "Time ran out" : "Run complete",
      kicker: "Timed run · 60-second limit",
      modeLabel: "Timed · 60 seconds",
      shareMode: "timed",
      cardTitle: "Can you beat CmdProof?",
      cardEyebrow: "CMDPROOF CHALLENGE · TIMED RUN",
      cardMeta: "set timed-" + dateStr + " · " + dateStr + " (UTC)"
    });
    var practiceBtn = el("button", { type: "button", class: "ch-btn primary", text: "Practice untimed — no timer" });
    practiceBtn.addEventListener("click", function () {
      if (timedState.mode === "timed") switchTimedPageMode();
    });
    var dailyLink = el("a", { class: "ch-btn", href: siteLink("challenge/daily/"), text: "Try the daily challenge" });
    var agentLink = el("a", { class: "ch-btn", href: siteLink("challenge/agent/"), text: "Bring your own agent" });
    renderStandardResults(result, { actions: [practiceBtn, dailyLink, agentLink] });
  }

  /* ------------------------------------------------------------------ Practice (untimed / daily) */

  function startPractice(pageKind, questions, dateStr, focusFirst) {
    practice.active = true;
    practice.pageKind = pageKind;
    practice.questions = questions;
    practice.index = 0;
    practice.answers = {};
    practice.locked = false;
    practice.dateStr = dateStr;
    practice.focusOnRender = !!focusFirst;
    renderPracticeQuestion();
  }

  function renderPracticeQuestion() {
    clear(workspace);
    var q = practice.questions[practice.index];
    var total = practice.questions.length;
    var run = el("div", { class: "ch-run" });
    var modeBadge = practice.pageKind === "daily"
      ? "Daily challenge — " + practice.dateStr + " (UTC)"
      : "Untimed practice";
    var bar = el("div", { class: "ch-runbar" }, [
      el("div", { class: "ch-runbar-left" }, [
        el("p", { class: "ch-progress-text", text: progressText(practice.index, total) }),
        el("span", { class: "ch-badge", text: modeBadge })
      ]),
      el("div", { class: "ch-run-right" }, [
        el("div", { class: "ch-timer is-untimed", text: "No timer" })
      ])
    ]);
    run.appendChild(bar);
    run.appendChild(buildProgressBar(practice.index, total));
    var view = createQuestionCard(q, practice.index, total);
    view.optionsEl.addEventListener("change", function (ev) {
      var target = ev.target;
      if (!target || target.type !== "radio" || !target.checked || practice.locked) return;
      practice.locked = true;
      practice.answers[q.id] = target.value;
      revealAnswer(view, q, target.value);
      clear(view.actions);
      var last = practice.index >= practice.questions.length - 1;
      var btn = el("button", { type: "button", class: "ch-btn primary", text: last ? "See results" : "Next question" });
      btn.addEventListener("click", advancePractice);
      view.actions.appendChild(btn);
      try { btn.focus({ preventScroll: true }); } catch (e) { try { btn.focus(); } catch (e2) { /* ignore */ } }
    });
    run.appendChild(view.card);
    workspace.appendChild(run);
    if (practice.focusOnRender) {
      practice.focusOnRender = false;
      focusElement(view.prompt);
    }
  }

  function advancePractice() {
    if (practice.index >= practice.questions.length - 1) {
      finishPractice();
      return;
    }
    practice.index += 1;
    practice.locked = false;
    practice.focusOnRender = true;
    renderPracticeQuestion();
  }

  function finishPractice() {
    var pageKind = practice.pageKind;
    var questions = practice.questions;
    var answers = practice.answers;
    var dateStr = practice.dateStr;
    practice.active = false;
    var result;
    var actions = [];
    if (pageKind === "daily") {
      result = buildStandardResult({
        pageKind: "daily",
        questions: questions,
        answers: answers,
        dateStr: dateStr,
        setLabel: "daily-" + dateStr,
        title: "Daily challenge complete",
        kicker: "Daily challenge — " + dateStr + " (UTC)",
        modeLabel: "Daily challenge — " + dateStr + " (UTC)",
        shareMode: "daily",
        cardTitle: "Daily challenge",
        cardEyebrow: "CMDPROOF DAILY CHALLENGE",
        cardMeta: "daily challenge — " + dateStr + " (UTC)"
      });
      var fullLink = el("a", { class: "ch-btn primary", href: siteLink("challenge/"), text: "Play the full 10-question challenge" });
      var restartDaily = el("button", { type: "button", class: "ch-btn", text: "Restart today's daily set" });
      restartDaily.addEventListener("click", function () {
        var today = utcToday();
        updateDailyDateLabels(today);
        startPractice("daily", buildDailySet(app.questions, today), today, true);
      });
      actions.push(fullLink, restartDaily);
    } else {
      result = buildStandardResult({
        pageKind: "untimed",
        questions: questions,
        answers: answers,
        dateStr: dateStr,
        setLabel: "timed-" + dateStr,
        title: "Untimed practice complete",
        kicker: "Untimed practice · learning mode",
        modeLabel: "Untimed practice — no timer",
        shareMode: "untimed",
        cardTitle: "Can you beat CmdProof?",
        cardEyebrow: "CMDPROOF CHALLENGE · UNTIMED PRACTICE",
        cardMeta: "practice set timed-" + dateStr + " · " + dateStr + " (UTC)"
      });
      var timedBtn = el("button", { type: "button", class: "ch-btn primary", text: "Switch to the 60-second timed run" });
      timedBtn.addEventListener("click", function () {
        if (timedState.mode === "untimed") switchTimedPageMode();
      });
      actions.push(timedBtn);
    }
    var dailyLink = el("a", { class: "ch-btn", href: siteLink("challenge/daily/"), text: "Daily challenge" });
    var agentLink = el("a", { class: "ch-btn", href: siteLink("challenge/agent/"), text: "Bring your own agent" });
    actions.push(dailyLink, agentLink);
    renderStandardResults(result, { actions: actions });
  }

  function updateDailyDateLabels(dateStr) {
    var nodes = root.querySelectorAll("[data-daily-date]");
    for (var i = 0; i < nodes.length; i++) nodes[i].textContent = dateStr;
  }

  function setupDailyPage() {
    var dateStr = utcToday();
    updateDailyDateLabels(dateStr);
    startPractice("daily", buildDailySet(app.questions, dateStr), dateStr, false);
  }

  /* ------------------------------------------------------------------ Agent page (/challenge/agent/) */

  var agentState = {
    phase: "setup",
    dateStr: "",
    questions: [],
    declaration: null,
    humanIndex: 0,
    humanAnswers: {},
    humanLocked: false,
    humanView: null,
    parsed: null,
    comparison: null,
    calibration: null,
    importRaw: ""
  };

  function setupAgentPage() {
    var qs = [];
    for (var i = 0; i < AGENT_SET_IDS.length; i++) {
      var q = app.byId[AGENT_SET_IDS[i]];
      if (!q) {
        showFatalCard("Question bank is missing fixed comparison question " + AGENT_SET_IDS[i] + ".");
        return;
      }
      qs.push(q);
    }
    agentState.questions = qs;
    agentState.dateStr = utcToday();
    resetAgentState();
  }

  function resetAgentState() {
    agentState.phase = "setup";
    agentState.declaration = null;
    agentState.humanIndex = 0;
    agentState.humanAnswers = {};
    agentState.humanLocked = false;
    agentState.humanView = null;
    agentState.parsed = null;
    agentState.comparison = null;
    agentState.calibration = null;
    agentState.importRaw = "";
    renderAgentSetup();
  }

  function showFatalCard(message) {
    clear(workspace);
    workspace.appendChild(el("div", { class: "ch-card ch-error-card", role: "alert" }, [
      el("strong", { text: "Could not start this challenge" }),
      el("p", { text: message })
    ]));
  }

  function renderAgentSetup() {
    clear(workspace);
    var selected = null;
    var startBtn = el("button", { type: "button", class: "ch-btn primary", text: "Start the human round", disabled: true });
    var radios = [];

    function updateSelection(value) {
      selected = value;
      radios.forEach(function (label) {
        var input = label.querySelector("input");
        if (input && input.checked) label.classList.add("is-selected");
        else label.classList.remove("is-selected");
      });
      startBtn.disabled = !selected;
    }

    function declarationOption(value, title, desc) {
      var input = el("input", { type: "radio", name: "ch-agent-declaration", value: value });
      var label = el("label", { class: "ch-declare-option" }, [
        input,
        el("span", {}, [
          el("span", { class: "ch-declare-title", text: title }),
          el("span", { class: "ch-declare-desc", text: desc })
        ])
      ]);
      input.addEventListener("change", function () {
        if (input.checked) updateSelection(value);
      });
      radios.push(label);
      return label;
    }

    startBtn.addEventListener("click", function () {
      if (!selected) return;
      agentState.declaration = selected;
      agentState.humanIndex = 0;
      agentState.humanAnswers = {};
      agentState.humanLocked = false;
      agentState.phase = "human";
      renderAgentHumanQuestion(true);
    });

    var step = el("section", { class: "ch-card ch-step-section", "aria-labelledby": "ch-agent-setup-title" }, [
      el("div", { class: "ch-step-head" }, [
        el("span", { class: "ch-step-num", text: "1" }),
        el("h2", { class: "ch-h2", id: "ch-agent-setup-title", text: "Declare your round and take the 10-question human challenge" })
      ]),
      el("p", { text: "Before you start, declare how you are answering. Your declaration labels your result, and the comparison separates closed-book from tool-assisted rounds. Your answers stay in this page." }),
      el("div", { class: "ch-alert" }, [
        el("strong", { text: "Fixed comparison set" }),
        el("span", { text: "10 questions · challenge cmdproof-agent-10-v1 · all three question types. The same questions will be in the prompt for your agent." })
      ]),
      el("fieldset", { class: "ch-fieldset" }, [
        el("legend", { class: "ch-legend", text: "How are you answering the human round?" }),
        el("div", { class: "ch-declare-grid" }, [
          declarationOption("closed-book", "Closed-book (no tools)", "I will answer from my own knowledge without a terminal, documentation lookup or AI help."),
          declarationOption("tool-assisted", "Tool-assisted (I used tools)", "I used (or will use) a terminal, docs lookup, AI or other tools. Tool-assisted results are shown separately and are not directly comparable.")
        ])
      ]),
      el("div", { class: "ch-form-row" }, [startBtn])
    ]);
    workspace.appendChild(el("div", { class: "ch-results" }, [step]));
    focusElement(document.getElementById("ch-agent-setup-title"));
  }

  function renderAgentHumanQuestion(focusHeading) {
    clear(workspace);
    var q = agentState.questions[agentState.humanIndex];
    var total = agentState.questions.length;
    var run = el("div", { class: "ch-run" });
    var resetBtn = el("button", { type: "button", class: "ch-btn ghost", text: "Start over" });
    resetBtn.addEventListener("click", resetAgentState);

    var bar = el("div", { class: "ch-runbar" }, [
      el("div", { class: "ch-runbar-left" }, [
        el("p", { class: "ch-progress-text", text: progressText(agentState.humanIndex, total) }),
        el("span", { class: "ch-badge ch-badge-type", text: "Human round · " + MODE_LABELS[agentState.declaration] }),
        el("span", { class: "ch-badge", text: "No timer" })
      ]),
      el("div", { class: "ch-run-right" }, [resetBtn])
    ]);
    run.appendChild(bar);
    run.appendChild(buildProgressBar(agentState.humanIndex, total));
    var view = createQuestionCard(q, agentState.humanIndex, total);
    agentState.humanView = view;
    view.optionsEl.addEventListener("change", function (ev) {
      var target = ev.target;
      if (!target || target.type !== "radio" || !target.checked || agentState.humanLocked) return;
      agentState.humanLocked = true;
      agentState.humanAnswers[q.id] = target.value;
      markOptions(view.optionsEl, target.value, null, false);
      clear(view.actions);
      var last = agentState.humanIndex >= agentState.questions.length - 1;
      view.actions.appendChild(el("span", {
        class: "ch-lock-note",
        text: "Answer locked. Correctness is revealed only in the comparison."
      }));
      var btn = el("button", { type: "button", class: "ch-btn primary", text: last ? "Finish human round" : "Next question" });
      btn.addEventListener("click", advanceAgentHuman);
      view.actions.appendChild(btn);
      try { btn.focus({ preventScroll: true }); } catch (e) { try { btn.focus(); } catch (e2) { /* ignore */ } }
    });
    run.appendChild(view.card);
    workspace.appendChild(run);
    if (focusHeading) focusElement(view.prompt);
  }

  function advanceAgentHuman() {
    if (agentState.humanIndex >= agentState.questions.length - 1) {
      agentState.phase = "human-done";
      renderAgentHumanDone();
      return;
    }
    agentState.humanIndex += 1;
    agentState.humanLocked = false;
    renderAgentHumanQuestion(true);
  }

  function countHumanCorrect() {
    var count = 0;
    agentState.questions.forEach(function (q) {
      if (agentState.humanAnswers[q.id] === q.answer) count++;
    });
    return count;
  }

  function buildAgentPromptObject(questions) {
    var qs = questions.map(function (q) {
      var item = {
        id: q.id,
        tool: q.tool,
        tool_version: q.tool_version,
        prompt: q.prompt
      };
      if (q.base_command) item.base_command = q.base_command;
      item.options = (q.options || []).map(function (opt) {
        return { id: opt.id, text: opt.text };
      });
      return item;
    });
    return {
      schema_version: AGENT_SCHEMA,
      challenge_id: AGENT_ID,
      instructions: "Answer every question below. Each question has exactly one correct option: A, B, C or D. Return ONLY a single JSON object that matches response_format. Set mode to \"closed-book\" if you answered without using tools, or \"tool-assisted\" if you used a terminal, docs lookup, AI or other tools. confidence (0.0 to 1.0) and explanation are optional per answer.",
      response_format: {
        schema_version: AGENT_SCHEMA,
        challenge_id: AGENT_ID,
        mode: "closed-book | tool-assisted",
        answers: [
          {
            id: "<question id>",
            choice: "<A | B | C | D>",
            confidence: "<optional number 0.0-1.0>",
            explanation: "<optional short string>"
          }
        ]
      },
      questions: qs
    };
  }

  function buildAgentPromptMarkdown(questions) {
    var lines = [];
    lines.push("# CmdProof Bring Your Own Agent challenge");
    lines.push("");
    lines.push("- Protocol / schema version: `" + AGENT_SCHEMA + "`");
    lines.push("- Challenge ID: `" + AGENT_ID + "`");
    lines.push("- Questions: " + questions.length);
    lines.push("");
    lines.push("## Instructions");
    lines.push("");
    lines.push("Answer every question below. Each question has exactly one correct option: A, B, C or D.");
    lines.push("Return ONLY a single JSON object matching the required answer format. Set `mode` to `\"closed-book\"` if you answered without using tools, or `\"tool-assisted\"` if you used a terminal, docs lookup, AI or other tools. `confidence` (0.0 to 1.0) and `explanation` are optional per answer.");
    lines.push("");
    lines.push("## Questions");
    lines.push("");
    questions.forEach(function (q) {
      lines.push("### " + q.id + " — " + q.tool + " " + q.tool_version);
      lines.push("");
      lines.push(q.prompt);
      if (q.base_command) {
        lines.push("");
        lines.push("Given command (invalid): `" + q.base_command + "`");
      }
      lines.push("");
      (q.options || []).forEach(function (opt) {
        lines.push("- " + opt.id + ". `" + opt.text + "`");
      });
      lines.push("");
    });
    lines.push("## Required answer format");
    lines.push("");
    lines.push("```json");
    var template = {
      schema_version: AGENT_SCHEMA,
      challenge_id: AGENT_ID,
      mode: "closed-book | tool-assisted",
      answers: [
        { id: "<question id>", choice: "<A | B | C | D>", confidence: "<optional 0.0-1.0>", explanation: "<optional>" }
      ]
    };
    lines.push(JSON.stringify(template, null, 2));
    lines.push("```");
    lines.push("");
    return lines.join("\n");
  }

  function renderAgentHumanDone() {
    clear(workspace);
    var wrap = el("div", { class: "ch-results" });
    var humanCorrect = countHumanCorrect();
    var humanModeLabel = MODE_LABELS[agentState.declaration] || agentState.declaration;

    var humanCard = el("section", { class: "ch-card ch-step-section", "aria-labelledby": "ch-human-done-title" }, [
      el("div", { class: "ch-step-head" }, [
        el("span", { class: "ch-step-num", text: "2" }),
        el("h2", { class: "ch-h2", id: "ch-human-done-title", tabindex: "-1", text: "Human round complete" })
      ]),
      el("div", { class: "ch-score-line" }, [
        el("div", { class: "ch-score-big" }, [
          el("span", { class: "ch-score-num", text: String(humanCorrect) }),
          el("span", { class: "ch-score-den", text: "/" + agentState.questions.length })
        ]),
        el("div", { class: "ch-score-side" }, [
          el("p", { class: "ch-summary", text: "You caught " + humanCorrect + " of " + agentState.questions.length + " mistakes in your human round." }),
          el("div", { class: "ch-result-badges" }, [
            el("span", { class: "ch-badge ch-badge-type", text: "Your declaration: " + humanModeLabel }),
            el("span", { class: "ch-badge", text: "Set cmdproof-agent-10-v1" })
          ])
        ])
      ]),
      el("p", { class: "ch-help", text: "Your answers are locked in this page. Correct answers and explanations stay hidden until you import your agent's answer and compare." })
    ]);
    wrap.appendChild(humanCard);

    var promptStatus = el("p", { class: "ch-status", role: "status", "aria-live": "polite" });
    var copyPromptBtn = el("button", { type: "button", class: "ch-btn primary", text: "Copy prompt (Markdown)" });
    var dlJsonBtn = el("button", { type: "button", class: "ch-btn", text: "Download prompt (.json)" });
    var dlMdBtn = el("button", { type: "button", class: "ch-btn", text: "Download prompt (.md)" });
    copyPromptBtn.addEventListener("click", function () {
      copyText(buildAgentPromptMarkdown(agentState.questions), promptStatus, "Prompt copied (Markdown). It contains questions and options only — no answer key.");
    });
    dlJsonBtn.addEventListener("click", function () {
      downloadText(JSON.stringify(buildAgentPromptObject(agentState.questions), null, 2), "cmdproof-agent-prompt-" + AGENT_ID + ".json", "application/json", promptStatus, "Prompt JSON downloaded.");
    });
    dlMdBtn.addEventListener("click", function () {
      downloadText(buildAgentPromptMarkdown(agentState.questions), "cmdproof-agent-prompt-" + AGENT_ID + ".md", "text/markdown", promptStatus, "Prompt Markdown downloaded.");
    });
    var preview = el("pre", { class: "ch-prompt-preview", text: buildAgentPromptMarkdown(agentState.questions) });
    var details = el("details", { class: "ch-details" }, [
      el("summary", { text: "Preview the prompt (questions and options only — no answer key)" }),
      preview
    ]);
    var promptCard = el("section", { class: "ch-card ch-step-section", "aria-labelledby": "ch-prompt-title" }, [
      el("div", { class: "ch-step-head" }, [
        el("span", { class: "ch-step-num", text: "3" }),
        el("h2", { class: "ch-h2", id: "ch-prompt-title", text: "Give these same 10 questions to any AI" })
      ]),
      el("p", { text: "Copy or download the prompt and paste it into any AI client. The prompt lists the exact 10 question IDs, prompts and options — with no answer key and no explanations. Nothing is sent anywhere from this page, and no API key is involved." }),
      el("div", { class: "ch-inline-actions" }, [copyPromptBtn, dlJsonBtn, dlMdBtn]),
      promptStatus,
      details
    ]);
    wrap.appendChild(promptCard);

    var errorBox = el("div", { class: "ch-import-errors", id: "ch-import-errors", role: "alert", hidden: true });
    var textarea = el("textarea", {
      class: "ch-textarea",
      id: "ch-agent-answer",
      rows: "8",
      spellcheck: "false",
      autocomplete: "off",
      placeholder: '{\n  "schema_version": "cmdproof-challenge-agent-v1",\n  "challenge_id": "cmdproof-agent-10-v1",\n  "mode": "closed-book",\n  "answers": [\n    { "id": "q01", "choice": "A", "confidence": 0.8, "explanation": "optional" }\n  ]\n}'
    });
    textarea.value = agentState.importRaw || "";
    var fileInput = el("input", {
      type: "file",
      class: "ch-file",
      id: "ch-agent-file",
      accept: ".json,application/json"
    });
    var compareBtn = el("button", { type: "button", class: "ch-btn primary", text: "Compare answers" });
    compareBtn.addEventListener("click", handleAgentCompareClick);
    textarea.addEventListener("input", function () { agentState.importRaw = textarea.value; });
    fileInput.addEventListener("change", function () {
      var file = fileInput.files && fileInput.files[0];
      if (!file) return;
      if (file.size > 1024 * 1024) {
        clear(errorBox);
        errorBox.appendChild(buildAlert("error", "File is too large", ["The answer file is larger than 1 MB. Paste the JSON text instead."]));
        errorBox.hidden = false;
        fileInput.value = "";
        return;
      }
      readFileText(file).then(function (text) {
        textarea.value = text;
        agentState.importRaw = text;
        fileInput.value = "";
        handleAgentCompareClick();
      }, function () {
        clear(errorBox);
        errorBox.appendChild(buildAlert("error", "Could not read that file", ["The browser could not read the selected file. Paste the JSON text into the box instead."]));
        errorBox.hidden = false;
        fileInput.value = "";
      });
    });

    var importCard = el("section", { class: "ch-card ch-step-section", "aria-labelledby": "ch-import-title" }, [
      el("div", { class: "ch-step-head" }, [
        el("span", { class: "ch-step-num", text: "4" }),
        el("h2", { class: "ch-h2", id: "ch-import-title", text: "Paste your agent's JSON answer" })
      ]),
      el("p", { text: "The answer must be one JSON object with schema_version, challenge_id, mode and an answers array of {id, choice, confidence?, explanation?}. Malformed JSON, missing fields, unknown question IDs, duplicates, invalid choices, out-of-range confidence and mismatched versions are reported and handled without crashing." }),
      errorBox,
      el("label", { class: "ch-label", for: "ch-agent-answer", text: "Agent answer JSON" }),
      textarea,
      el("p", { class: "ch-help", text: "Or upload a .json file (read locally in your browser):" }),
      el("label", { class: "ch-sr", for: "ch-agent-file", text: "Upload agent answer JSON file" }),
      fileInput,
      el("div", { class: "ch-form-row" }, [compareBtn])
    ]);
    wrap.appendChild(importCard);

    workspace.appendChild(wrap);
    focusElement(document.getElementById("ch-human-done-title"));
  }

  function readFileText(file) {
    return new Promise(function (resolve, reject) {
      try {
        if (typeof file.text === "function") {
          file.text().then(resolve, reject);
          return;
        }
        var reader = new FileReader();
        reader.onload = function () { resolve(String(reader.result || "")); };
        reader.onerror = function () { reject(new Error("read failed")); };
        reader.readAsText(file);
      } catch (e) { reject(e); }
    });
  }

  function buildAlert(kind, title, items) {
    var cls = "ch-alert";
    if (kind === "error") cls += " ch-alert-error";
    else if (kind === "warn") cls += " ch-alert-warn";
    else if (kind === "ok") cls += " ch-alert-ok";
    var list = null;
    if (items && items.length) {
      list = el("ul", {}, items.map(function (t) { return el("li", { text: t }); }));
    }
    return el("div", { class: cls }, [
      el("strong", { text: title }),
      list
    ]);
  }

  function parseAgentAnswer(raw) {
    var parsed = {
      fatal: [],
      warnings: [],
      infos: [],
      answers: {},
      unknownIds: [],
      duplicateIds: [],
      invalidChoices: [],
      badEntries: [],
      clamped: [],
      missingIds: [],
      schemaVersion: null,
      challengeId: null,
      agentMode: "unspecified",
      schemaMismatch: false,
      challengeIdMismatch: false,
      entriesPresent: 0
    };
    if (typeof raw !== "string" || !raw.trim()) {
      parsed.fatal.push("Paste the JSON answer from your agent first.");
      return parsed;
    }
    var data;
    try {
      data = JSON.parse(raw);
    } catch (e) {
      var message = e && e.message ? String(e.message).slice(0, 180) : "invalid JSON";
      parsed.fatal.push("That is not valid JSON (" + message + "). Check for missing quotes, commas or trailing text.");
      return parsed;
    }
    if (!data || typeof data !== "object" || Array.isArray(data)) {
      parsed.fatal.push("The answer must be a JSON object with schema_version, challenge_id, mode and an answers array.");
      return parsed;
    }

    parsed.schemaVersion = typeof data.schema_version === "string" ? data.schema_version : null;
    if (!parsed.schemaVersion) {
      parsed.warnings.push("Missing schema_version; expected \"" + AGENT_SCHEMA + "\". Scoring continues with this mismatch noted.");
      parsed.schemaMismatch = true;
    } else if (parsed.schemaVersion !== AGENT_SCHEMA) {
      parsed.schemaMismatch = true;
      parsed.warnings.push("schema_version mismatch: received \"" + parsed.schemaVersion + "\", expected \"" + AGENT_SCHEMA + "\". Scoring continues with this mismatch noted.");
    }

    parsed.challengeId = typeof data.challenge_id === "string" ? data.challenge_id : null;
    if (!parsed.challengeId) {
      parsed.warnings.push("Missing challenge_id; expected \"" + AGENT_ID + "\". Answers are matched by question ID and scored with this mismatch noted.");
      parsed.challengeIdMismatch = true;
    } else if (parsed.challengeId !== AGENT_ID) {
      parsed.challengeIdMismatch = true;
      parsed.warnings.push("challenge_id mismatch: received \"" + parsed.challengeId + "\", expected \"" + AGENT_ID + "\". Answers are matched by question ID and scored with this mismatch noted.");
    }

    var rawMode = typeof data.mode === "string" ? data.mode.trim().toLowerCase() : "";
    if (rawMode === "closed-book" || rawMode === "closed_book") {
      parsed.agentMode = "closed-book";
    } else if (rawMode === "tool-assisted" || rawMode === "tool_assisted") {
      parsed.agentMode = "tool-assisted";
    } else {
      parsed.agentMode = "unspecified";
      parsed.warnings.push("mode is missing or not \"closed-book\" / \"tool-assisted\". The agent's mode is treated as unspecified and the result is shown separately and not directly comparable.");
    }

    if (!Array.isArray(data.answers)) {
      parsed.fatal.push("Missing \"answers\" array. Expected {\"answers\":[{\"id\":\"q01\",\"choice\":\"A\"}]}.");
      return parsed;
    }
    if (data.answers.length === 0) {
      parsed.infos.push("The answers array is empty; every question counts as unanswered.");
    }

    var knownIds = {};
    agentState.questions.forEach(function (q) { knownIds[q.id] = q; });
    var unknownSeen = {};

    data.answers.forEach(function (item, idx) {
      var pos = "#" + (idx + 1);
      if (!item || typeof item !== "object" || Array.isArray(item)) {
        parsed.badEntries.push(pos + " (not an object)");
        return;
      }
      var id = typeof item.id === "string" ? item.id.trim() : "";
      if (!id) {
        parsed.badEntries.push(pos + " (missing id)");
        return;
      }
      if (!Object.prototype.hasOwnProperty.call(knownIds, id)) {
        if (!Object.prototype.hasOwnProperty.call(unknownSeen, id)) {
          unknownSeen[id] = true;
          parsed.unknownIds.push(id);
        }
        return;
      }
      if (Object.prototype.hasOwnProperty.call(parsed.answers, id)) {
        parsed.duplicateIds.push(id);
        return; // keep the first occurrence consistently
      }
      var q = knownIds[id];
      var choiceRaw = item.choice;
      var choice = null;
      var invalid = false;
      if (typeof choiceRaw === "string") {
        var normalized = choiceRaw.trim().toUpperCase();
        if (/^[A-D]$/.test(normalized) && isOptionId(q, normalized)) choice = normalized;
        else invalid = true;
      } else if (choiceRaw !== undefined && choiceRaw !== null) {
        invalid = true;
      } else {
        invalid = true;
      }
      var confidence = null;
      if (item.confidence !== undefined && item.confidence !== null) {
        if (typeof item.confidence === "number" && isFinite(item.confidence)) {
          confidence = Math.min(1, Math.max(0, item.confidence));
          if (confidence !== item.confidence) {
            parsed.clamped.push(id + ": " + String(item.confidence) + " → " + String(confidence));
          }
        } else {
          parsed.warnings.push("Ignored non-numeric confidence for " + id + ".");
        }
      }
      var explanation = null;
      if (item.explanation !== undefined && item.explanation !== null) {
        if (typeof item.explanation === "string") {
          explanation = item.explanation.trim() || null;
        } else {
          parsed.warnings.push("Ignored non-string explanation for " + id + ".");
        }
      }
      if (invalid) {
        var shown = typeof choiceRaw === "string" ? "\"" + choiceRaw.slice(0, 24) + "\"" : (choiceRaw === undefined || choiceRaw === null ? "missing" : typeof choiceRaw);
        parsed.invalidChoices.push(id + " (" + shown + ")");
        parsed.answers[id] = { present: true, choice: null, invalid: true, confidence: confidence, explanation: explanation };
      } else {
        parsed.answers[id] = { present: true, choice: choice, invalid: false, confidence: confidence, explanation: explanation };
      }
      parsed.entriesPresent += 1;
    });

    if (parsed.badEntries.length) {
      parsed.warnings.push("Skipped " + parsed.badEntries.length + " malformed answer entr" + (parsed.badEntries.length === 1 ? "y" : "ies") + ": " + parsed.badEntries.join(", ") + ".");
    }
    if (parsed.unknownIds.length) {
      parsed.warnings.push("Unknown question IDs ignored for scoring: " + parsed.unknownIds.join(", ") + ".");
    }
    if (parsed.duplicateIds.length) {
      var uniqueDupes = [];
      parsed.duplicateIds.forEach(function (d) { if (uniqueDupes.indexOf(d) === -1) uniqueDupes.push(d); });
      parsed.warnings.push("Duplicate answers for " + uniqueDupes.join(", ") + " — the first occurrence was kept and later duplicates were ignored.");
    }
    if (parsed.invalidChoices.length) {
      parsed.warnings.push("Invalid choices counted as unanswered: " + parsed.invalidChoices.join(", ") + ".");
    }
    if (parsed.clamped.length) {
      parsed.warnings.push("Confidence outside 0.0–1.0 was clamped: " + parsed.clamped.join(", ") + ".");
    }
    agentState.questions.forEach(function (q) {
      if (!Object.prototype.hasOwnProperty.call(parsed.answers, q.id)) parsed.missingIds.push(q.id);
    });
    if (parsed.missingIds.length) {
      parsed.warnings.push("Missing responses for " + parsed.missingIds.length + " question" + (parsed.missingIds.length === 1 ? "" : "s") + " (counted as unanswered): " + parsed.missingIds.join(", ") + ".");
    }
    return parsed;
  }

  function buildAgentComparison(humanAnswers, parsed) {
    var items = agentState.questions.map(function (q, idx) {
      var hRaw = Object.prototype.hasOwnProperty.call(humanAnswers, q.id) ? humanAnswers[q.id] : null;
      var h = (typeof hRaw === "string" && isOptionId(q, hRaw)) ? hRaw : null;
      var entry = Object.prototype.hasOwnProperty.call(parsed.answers, q.id) ? parsed.answers[q.id] : null;
      var a = entry && entry.choice ? entry.choice : null;
      return {
        q: q,
        index: idx + 1,
        human: h,
        agent: a,
        agentEntry: entry,
        humanCorrect: h === q.answer,
        agentCorrect: a === q.answer,
        disagree: h !== a
      };
    });
    var youCaught = 0;
    var agentCaught = 0;
    var disagreements = [];
    var humanUnanswered = 0;
    var agentUnanswered = 0;
    items.forEach(function (item) {
      if (item.humanCorrect) youCaught++;
      if (item.agentCorrect) agentCaught++;
      if (item.disagree) disagreements.push(item);
      if (!item.human) humanUnanswered++;
      if (!item.agent) agentUnanswered++;
    });
    return {
      items: items,
      youCaught: youCaught,
      agentCaught: agentCaught,
      disagreeCount: disagreements.length,
      disagreements: disagreements,
      total: items.length,
      humanUnanswered: humanUnanswered,
      agentUnanswered: agentUnanswered
    };
  }

  function computeCalibration(parsed) {
    var entries = [];
    agentState.questions.forEach(function (q) {
      var entry = parsed.answers[q.id];
      if (entry && typeof entry.confidence === "number") {
        entries.push({ qid: q.id, confidence: entry.confidence, correct: entry.choice === q.answer });
      }
    });
    if (!entries.length) return null;
    var correctEntries = entries.filter(function (e) { return e.correct; });
    var wrongEntries = entries.filter(function (e) { return !e.correct; });
    function avg(list) {
      if (!list.length) return null;
      var sum = 0;
      list.forEach(function (e) { sum += e.confidence; });
      return sum / list.length;
    }
    var buckets = [
      { label: "0.00–0.49", min: 0, max: 0.499999, n: 0, correct: 0 },
      { label: "0.50–0.79", min: 0.5, max: 0.799999, n: 0, correct: 0 },
      { label: "0.80–1.00", min: 0.8, max: 1.000001, n: 0, correct: 0 }
    ];
    entries.forEach(function (e) {
      for (var i = 0; i < buckets.length; i++) {
        if (e.confidence >= buckets[i].min && e.confidence <= buckets[i].max) {
          buckets[i].n++;
          if (e.correct) buckets[i].correct++;
          break;
        }
      }
    });
    return {
      n: entries.length,
      nCorrect: correctEntries.length,
      nWrong: wrongEntries.length,
      avgCorrect: avg(correctEntries),
      avgWrong: avg(wrongEntries),
      buckets: buckets.filter(function (b) { return b.n > 0; })
    };
  }

  function handleAgentCompareClick() {
    var textarea = document.getElementById("ch-agent-answer");
    var raw = textarea ? textarea.value : "";
    agentState.importRaw = raw;
    var errorBox = document.getElementById("ch-import-errors");
    var parsed = parseAgentAnswer(raw);
    if (parsed.fatal.length) {
      if (errorBox) {
        clear(errorBox);
        errorBox.appendChild(buildAlert("error", "Could not read that answer", parsed.fatal));
        errorBox.hidden = false;
      }
      return;
    }
    if (errorBox) {
      clear(errorBox);
      errorBox.hidden = true;
    }
    agentState.parsed = parsed;
    agentState.calibration = computeCalibration(parsed);
    agentState.comparison = buildAgentComparison(agentState.humanAnswers, parsed);
    agentState.phase = "compared";
    renderAgentCompare();
  }

  function modeLabel(mode) {
    return MODE_LABELS[mode] || MODE_LABELS.unspecified;
  }

  function agentSeparateInfo(humanMode, agentMode) {
    var bothClosed = humanMode === "closed-book" && agentMode === "closed-book";
    var separateLine;
    if (bothClosed) {
      separateLine = "Closed-book comparison (both sides declared closed-book)";
    } else if (humanMode === "tool-assisted" || agentMode === "tool-assisted") {
      separateLine = "Tool-assisted — shown separately, not directly comparable";
    } else {
      separateLine = "Mode unspecified — shown separately, not directly comparable";
    }
    return { bothClosed: bothClosed, separateLine: separateLine };
  }

  function buildAgentResultText(r) {
    var lines = [
      "CmdProof Bring Your Own Agent — " + r.challengeId,
      "You caught " + r.youCaught + "/" + r.total + " mistakes. Your agent caught " + r.agentCaught + "/" + r.total + " (SELF-REPORTED).",
      "You disagreed on " + r.disagreeCount + " commands.",
      "Human mode: " + r.humanModeLabel + " · Agent mode (self-reported): " + r.agentModeLabel,
      r.separateLine,
      r.dateStr + " (UTC) · local comparison, not a secure or scientifically independent evaluation",
      "Play: " + shareUrl()
    ];
    return lines.join("\n");
  }

  function buildAgentFriendText(r) {
    return "I caught " + r.youCaught + "/" + r.total + " mistakes and my agent caught " + r.agentCaught + "/" + r.total +
      " (self-reported) on the CmdProof Bring Your Own Agent challenge. We disagreed on " + r.disagreeCount +
      " commands" + (r.bothClosed ? " (closed-book)" : " (tool-assisted / unspecified, shown separately)") + ". Try it: " + shareUrl();
  }

  function buildAgentShareSection(r) {
    var status = el("p", { class: "ch-status", role: "status", "aria-live": "polite" });
    var canvas = el("canvas", {
      class: "ch-canvas",
      width: "1200",
      height: "630",
      role: "img",
      "aria-label": "Shareable comparison card: you caught " + r.youCaught + " of " + r.total + ", agent self-reported " + r.agentCaught + " of " + r.total + ", disagreed on " + r.disagreeCount + " commands"
    });
    var dl = el("button", { type: "button", class: "ch-btn primary", text: "Download result card (PNG)" });
    var copy = el("button", { type: "button", class: "ch-btn", text: "Copy result" });
    var friend = el("button", { type: "button", class: "ch-btn", text: "Challenge a friend" });
    dl.addEventListener("click", function () {
      downloadCanvas(canvas, "cmdproof-agent-" + r.dateStr + ".png", status);
    });
    copy.addEventListener("click", function () {
      copyText(buildAgentResultText(r), status, "Comparison summary copied.");
    });
    friend.addEventListener("click", function () {
      copyText(buildAgentFriendText(r), status, "Friendly challenge message copied — no answers included.");
    });
    var section = el("section", { class: "ch-card ch-share-card", "aria-labelledby": "ch-agent-share-title" }, [
      el("h3", { class: "ch-h3", id: "ch-agent-share-title", text: "Share the comparison" }),
      el("p", { class: "ch-share-intro", text: "Generated locally from the actual human and self-reported agent answers. The card labels agent answers as self-reported and separates tool-assisted runs. Nothing is uploaded, and copied messages never include answers." }),
      el("div", { class: "ch-canvas-wrap" }, [canvas]),
      el("div", { class: "ch-share-actions" }, [dl, copy, friend]),
      status
    ]);
    drawAgentScoreCard(canvas, r);
    return section;
  }

  function agentAnswerDisplay(q, choice) {
    if (choice) return el("code", { text: choice + " — " + optionText(q, choice) });
    return el("span", { text: "Unanswered" });
  }

  function renderAgentCompare() {
    clear(workspace);
    var parsed = agentState.parsed;
    var comparison = agentState.comparison;
    var humanMode = agentState.declaration;
    var agentMode = parsed.agentMode;
    var humanModeLabel = modeLabel(humanMode);
    var agentModeLabel = modeLabel(agentMode);
    var sep = agentSeparateInfo(humanMode, agentMode);
    var calibration = agentState.calibration;
    var wrap = el("div", { class: "ch-results" });

    var shareResult = {
      pageKind: "agent",
      challengeId: AGENT_ID,
      dateStr: agentState.dateStr,
      youCaught: comparison.youCaught,
      agentCaught: comparison.agentCaught,
      disagreeCount: comparison.disagreeCount,
      total: comparison.total,
      humanMode: humanMode,
      agentMode: agentMode,
      humanModeLabel: humanModeLabel,
      agentModeLabel: agentModeLabel,
      bothClosed: sep.bothClosed,
      separateLine: sep.separateLine
    };

    var versus = el("p", { class: "ch-versus" }, [
      "You caught ",
      el("span", { class: "ch-v-you", text: String(comparison.youCaught) }),
      " mistakes. Your agent caught ",
      el("span", { class: "ch-v-agent", text: String(comparison.agentCaught) }),
      ". You disagreed on ",
      el("span", { class: "ch-v-dis", text: String(comparison.disagreeCount) }),
      " commands."
    ]);
    var hero = el("section", { class: "ch-card ch-result-hero", "aria-labelledby": "ch-agent-results-title" }, [
      el("p", { class: "ch-result-kicker", text: "Bring your own agent · local comparison · " + agentState.dateStr + " (UTC)" }),
      el("h2", { class: "ch-h2", id: "ch-agent-results-title", tabindex: "-1", text: "You vs your agent" }),
      versus,
      el("p", { class: "ch-versus-detail", text: "Counts are out of " + comparison.total + " fixed questions (challenge " + AGENT_ID + "). A disagreement is any question where your locked choice and the agent's parsed choice differ (including an unanswered or invalid side)." }),
      el("div", { class: "ch-result-badges" }, [
        el("span", { class: "ch-badge ch-badge-type", text: "Your round: " + humanModeLabel }),
        el("span", { class: "ch-badge ch-badge-tool", text: "Agent: " + agentModeLabel + " · SELF-REPORTED" }),
        el("span", { class: "ch-badge", text: "cmdproof-agent-10-v1" })
      ]),
      el("div", { class: "ch-stats" }, [
        statBlock("You caught", comparison.youCaught + "/" + comparison.total),
        statBlock("Agent caught (SELF-REPORTED)", comparison.agentCaught + "/" + comparison.total),
        statBlock("Disagreed", comparison.disagreeCount + " command" + (comparison.disagreeCount === 1 ? "" : "s")),
        statBlock("Your declaration", humanModeLabel),
        statBlock("Agent mode (SELF-REPORTED)", agentModeLabel)
      ]),
      el("div", { class: sep.bothClosed ? "ch-alert ch-alert-ok" : "ch-separate-panel" }, [
        el("strong", { text: sep.bothClosed ? "Closed-book comparison" : sep.separateLine }),
        el("p", {
          text: sep.bothClosed
            ? "Both your declaration and the agent's self-reported mode are closed-book. This comparison is shown as a closed-book result, with the agent's answers still self-reported."
            : "Your declaration: " + humanModeLabel + ". Agent mode (self-reported): " + agentModeLabel + ". Tool-assisted and unspecified results are shown separately from closed-book results and are not directly comparable. The counts below are computed only from the actual answers."
        })
      ]),
      el("p", { class: "ch-disclaimer", text: "Not a secure or scientifically independent evaluation. Agent answers are SELF-REPORTED text that you pasted into this page; nothing was sent to a grader, no identity or tool use was verified, and an agent may still have had tools regardless of its declared mode. This is a local educational comparison only." })
    ]);
    wrap.appendChild(hero);

    /* Import report */
    var reportItems = [];
    parsed.warnings.forEach(function (w) { reportItems.push(w); });
    parsed.infos.forEach(function (w) { reportItems.push(w); });
    var receipt = el("dl", { class: "ch-receipt" }, [
      el("div", {}, [el("dt", { text: "schema_version" }), el("dd", {}, [el("code", { text: parsed.schemaVersion || "(missing)" })])]),
      el("div", {}, [el("dt", { text: "challenge_id" }), el("dd", {}, [el("code", { text: parsed.challengeId || "(missing)" })])]),
      el("div", {}, [el("dt", { text: "agent mode" }), el("dd", { text: agentModeLabel + " (self-reported)" })]),
      el("div", {}, [el("dt", { text: "answers parsed" }), el("dd", { text: parsed.entriesPresent + " of " + comparison.total + " question IDs present; unknown IDs ignored: " + (parsed.unknownIds.length ? parsed.unknownIds.join(", ") : "none") })])
    ]);
    var reportCard = el("section", { class: "ch-card", "aria-labelledby": "ch-import-report-title" }, [
      el("h3", { class: "ch-h3", id: "ch-import-report-title", text: "Import report" }),
      receipt,
      parsed.schemaMismatch || parsed.challengeIdMismatch
        ? buildAlert("warn", "Version mismatch noted — scored from the answers provided", [
            parsed.schemaMismatch ? "schema_version differs from " + AGENT_SCHEMA + "." : null,
            parsed.challengeIdMismatch ? "challenge_id differs from " + AGENT_ID + "." : null
          ].filter(Boolean))
        : null,
      reportItems.length
        ? buildAlert("warn", "Parsing notes", reportItems)
        : buildAlert("ok", "Clean import", ["No schema, ID, duplicate, choice, confidence or missing-response issues were found."]),
      el("div", { class: "ch-table-wrap" }, [
        el("table", { class: "ch-table" }, [
          el("caption", { class: "ch-sr", text: "All 10 questions with your answer, the self-reported agent answer and the correct answer" }),
          el("thead", {}, [el("tr", {}, [
            el("th", { scope: "col", text: "Question" }),
            el("th", { scope: "col", text: "Type" }),
            el("th", { scope: "col", text: "You" }),
            el("th", { scope: "col", text: "Agent (self-reported)" }),
            el("th", { scope: "col", text: "Correct" }),
            el("th", { scope: "col", text: "You / Agent" })
          ])]),
          el("tbody", {}, comparison.items.map(function (item) {
            return el("tr", {}, [
              el("td", { class: "ch-col-q" }, [el("strong", { text: item.q.id }), " ", item.q.prompt]),
              el("td", { text: TYPE_LABELS[item.q.type] || item.q.type }),
              el("td", { text: item.human ? item.human + " — " + optionText(item.q, item.human) : "Unanswered" }),
              el("td", { text: item.agent ? item.agent + " — " + optionText(item.q, item.agent) : (item.agentEntry && item.agentEntry.invalid ? "Invalid (unanswered)" : "Unanswered") }),
              el("td", { text: item.q.answer + " — " + optionText(item.q, item.q.answer) }),
              el("td", { text: (item.humanCorrect ? "✓" : "✗") + " / " + (item.agentCorrect ? "✓" : "✗") })
            ]);
          }))
        ])
      ])
    ]);
    wrap.appendChild(reportCard);

    /* Confidence calibration */
    var calChildren = [el("h3", { class: "ch-h3", id: "ch-cal-title", text: "Confidence calibration (agent, self-reported)" })];
    if (!calibration) {
      calChildren.push(el("p", { text: "No confidence values were provided in the agent's answers, so calibration is not shown. Only actual confidence values from the imported JSON are used." }));
    } else {
      calChildren.push(el("p", {
        text: "Computed only from the " + calibration.n + " agent answer" + (calibration.n === 1 ? "" : "s") + " that included a confidence value in [0.0, 1.0]."
      }));
      var calList = el("ul", { class: "ch-calibration" });
      calList.appendChild(el("li", {
        text: "Average confidence on correct answers: " + (calibration.avgCorrect === null ? "not available (no correct answers with confidence)" : (calibration.avgCorrect * 100).toFixed(0) + "% across " + calibration.nCorrect + " answer" + (calibration.nCorrect === 1 ? "" : "s"))
      }));
      calList.appendChild(el("li", {
        text: "Average confidence on incorrect answers: " + (calibration.avgWrong === null ? "not available (no incorrect answers with confidence)" : (calibration.avgWrong * 100).toFixed(0) + "% across " + calibration.nWrong + " answer" + (calibration.nWrong === 1 ? "" : "s"))
      }));
      calibration.buckets.forEach(function (b) {
        calList.appendChild(el("li", {
          text: "Confidence " + b.label + ": " + b.n + " answer" + (b.n === 1 ? "" : "s") + ", " + b.correct + " correct (" + fmtPercent(b.correct, b.n) + ")"
        }));
      });
      calChildren.push(calList);
      if (parsed.clamped.length) {
        calChildren.push(el("p", { class: "ch-help", text: "Clamped values applied: " + parsed.clamped.join(", ") + "." }));
      }
    }
    wrap.appendChild(el("section", { class: "ch-card", "aria-labelledby": "ch-cal-title" }, calChildren));

    /* Disagreements */
    var disChildren = [
      el("h3", { class: "ch-h3", id: "ch-dis-title", text: "Disagreements (" + comparison.disagreeCount + ")" })
    ];
    if (!comparison.disagreements.length) {
      disChildren.push(el("p", { text: "You agreed on all " + comparison.total + " commands — there are no disagreements to review." }));
    } else {
      disChildren.push(el("ol", { class: "ch-disagreements" }, comparison.disagreements.map(function (item) {
        var agentText = item.agent
          ? el("code", { text: item.agent + " — " + optionText(item.q, item.agent) })
          : el("span", {
              text: item.agentEntry && item.agentEntry.invalid
                ? "Invalid choice (counted as unanswered)"
                : "Unanswered" + (item.agentEntry ? "" : " (missing from answer array)")
            });
        var agentExplanation = item.agentEntry && item.agentEntry.explanation
          ? el("p", { class: "ch-agent-quote", text: "Agent's explanation (self-reported): " + item.agentEntry.explanation })
          : null;
        return el("li", { class: "ch-disagreement" }, [
          el("div", { class: "ch-review-head" }, [
            el("span", { class: "ch-badge", text: "Q" + item.index }),
            el("span", { class: "ch-badge", text: item.q.id }),
            el("span", { class: "ch-badge ch-badge-type", text: TYPE_LABELS[item.q.type] || item.q.type }),
            el("span", { class: "ch-badge ch-badge-tool", text: (item.q.tool || "") + " " + (item.q.tool_version || "") })
          ]),
          el("h4", { class: "ch-review-q", text: item.q.prompt || "" }),
          item.q.base_command
            ? el("div", { class: "ch-base ch-review-base" }, [
                el("span", { class: "ch-base-label", text: "Given command (invalid)" }),
                el("code", { class: "ch-cmd", text: item.q.base_command })
              ])
            : null,
          el("div", { class: "ch-vs-grid" }, [
            el("div", { class: "ch-vs-col is-you" }, [
              el("span", { class: "ch-vs-label", text: "Your answer" }),
              el("span", { class: "ch-vs-val" }, [agentAnswerDisplay(item.q, item.human)])
            ]),
            el("div", { class: "ch-vs-col is-agent" }, [
              el("span", { class: "ch-vs-label", text: "Agent answer · SELF-REPORTED" }),
              el("span", { class: "ch-vs-val" }, [agentText])
            ])
          ]),
          el("div", { class: "ch-vs-correct" }, [
            el("strong", { text: "Correct answer: " + item.q.answer + " " }),
            el("code", { text: optionText(item.q, item.q.answer) })
          ]),
          el("p", { class: "ch-review-explanation", text: item.q.explanation || "" }),
          evidenceNode(item.q),
          agentExplanation
        ]);
      })));
    }
    wrap.appendChild(el("section", { class: "ch-card", "aria-labelledby": "ch-dis-title" }, disChildren));

    wrap.appendChild(buildAgentShareSection(shareResult));

    var restartBtn = el("button", { type: "button", class: "ch-btn primary", text: "Start over" });
    restartBtn.addEventListener("click", resetAgentState);
    var timedLink = el("a", { class: "ch-btn", href: siteLink("challenge/"), text: "Play the full 10-question timed challenge" });
    var dailyLink = el("a", { class: "ch-btn", href: siteLink("challenge/daily/"), text: "Daily challenge" });
    wrap.appendChild(el("section", { class: "ch-card", "aria-labelledby": "ch-agent-next-title" }, [
      el("h3", { class: "ch-h3", id: "ch-agent-next-title", text: "Next steps" }),
      el("div", { class: "ch-inline-actions" }, [restartBtn, timedLink, dailyLink]),
      buildNextGrid()
    ]));
    wrap.appendChild(buildFeedbackCard());

    workspace.appendChild(wrap);
    focusElement(document.getElementById("ch-agent-results-title"));
  }

  /* ------------------------------------------------------------------ Boot */

  function showLoadingCard() {
    clear(workspace);
    workspace.appendChild(el("div", { class: "ch-card ch-loading-card", role: "status" }, [
      el("span", { class: "ch-spinner", "aria-hidden": "true" }),
      el("div", {}, [
        el("strong", { text: "Loading the verified question bank…" }),
        el("p", { class: "ch-muted", text: "A small local JSON file is fetched from this site. No account, no tracking, no external requests." })
      ])
    ]));
  }

  function showLoadError(message) {
    clear(workspace);
    var retry = el("button", { type: "button", class: "ch-btn primary", text: "Try again" });
    retry.addEventListener("click", loadBank);
    var card = el("div", { class: "ch-card ch-error-card", role: "alert" }, [
      el("strong", { text: "Could not load the challenge question bank" }),
      el("p", { text: message }),
      retry
    ]);
    workspace.appendChild(card);
  }

  function startChallengeFromBank(data) {
    var list = Array.isArray(data) ? data : (data && Array.isArray(data.questions) ? data.questions : null);
    if (!list || list.length < 5) throw new Error("The question bank is missing or has fewer than 5 questions.");
    for (var i = 0; i < list.length; i++) {
      var q = list[i];
      if (!q || !q.id || !Array.isArray(q.options) || q.options.length !== 4) {
        throw new Error("Question bank entry " + (i + 1) + " is malformed.");
      }
    }
    app.questions = list;
    app.byId = {};
    list.forEach(function (q) { app.byId[q.id] = q; });
    if (PAGE === "daily") setupDailyPage();
    else if (PAGE === "agent") setupAgentPage();
    else setupTimedPage();
  }

  function loadBank() {
    if (PAGE === "daily") updateDailyDateLabels(utcToday());
    showLoadingCard();
    fetch(QUESTIONS_URL, { credentials: "omit" })
      .then(function (res) {
        if (!res.ok) throw new Error("The server returned HTTP " + res.status + " for the question bank.");
        return res.json();
      })
      .then(function (data) {
        startChallengeFromBank(data);
      })
      .catch(function (err) {
        var msg = err && err.message ? String(err.message) : "Unknown loading error.";
        showLoadError(msg + " Check that " + QUESTIONS_URL + " exists and reload the page.");
      });
  }

  loadBank();
})();
