/* Renders embedded, build-time real CmdProof preflight output for fixed presets.
 * No network, no storage, no arbitrary command analysis: the page ships static data only. */
(function () {
  "use strict";
  var dataEl = document.getElementById("preflight-demo-data");
  var root = document.getElementById("preflight-demo");
  if (!dataEl || !root) return;
  var payload;
  try {
    payload = JSON.parse(dataEl.textContent || "");
  } catch (err) {
    return;
  }
  var output = document.getElementById("preflight-output");
  var raw = document.getElementById("preflight-raw");
  var presetButtons = Array.prototype.slice.call(root.querySelectorAll(".preflight-preset"));
  var harnessButtons = Array.prototype.slice.call(root.querySelectorAll(".preflight-harness-btn"));
  if (!output || !Array.isArray(payload.presets)) return;

  var byId = {};
  payload.presets.forEach(function (p) { byId[p.id] = p; });
  var state = { preset: payload.default_preset, harness: payload.default_harness };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function verdictText(status, profile) {
    if (status === "INVALID") {
      return "Command is invalid — fix it first. The execution profile is reported separately.";
    }
    if (status === "UNSUPPORTED") {
      return "Shell syntax unsupported — execution profile abstains as UNKNOWN.";
    }
    if (profile.recommended_mode === "UNKNOWN") {
      return "Command " + status.toLowerCase() + " — execution behavior is UNKNOWN (static evidence insufficient).";
    }
    if (profile.recommended_mode !== "FOREGROUND") {
      return "Command " + status.toLowerCase() + " — runs as " + profile.lifecycle + "; recommended mode " + profile.recommended_mode + ".";
    }
    if (status === "VALID") {
      if (profile.lifecycle === "BOUNDED" && profile.output === "BOUNDED") {
        return "Command valid and bounded — recommended mode FOREGROUND with " + profile.cleanup_requirement + " cleanup.";
      }
      return "Command valid — " + String(profile.lifecycle).toLowerCase().replace(/_/g, " ") + " / " +
        String(profile.output).toLowerCase().replace(/_/g, " ") + "; recommended mode FOREGROUND, allow time for completion.";
    }
    return "Command " + status.toLowerCase() + " — recommended mode FOREGROUND.";
  }

  function renderResult(shared, guidance) {
    output.textContent = "";
    var validity = shared.command_validity;
    var profile = shared.execution_profile;
    var status = String(validity.status);
    var wrap = el("div", "preflight-result-body");

    var vp = el("p", "preflight-validity");
    var badge = el("span", "validity-badge " + status.toLowerCase(), status);
    badge.setAttribute("data-field", "command_status");
    vp.appendChild(badge);
    vp.appendChild(document.createTextNode(" "));
    vp.appendChild(el("span", "preflight-verdict", verdictText(status, profile)));
    wrap.appendChild(vp);
    wrap.appendChild(el("p", "preflight-summary", validity.summary));

    if (shared.context) {
      var ctx = el("div", "preflight-context");
      var files = (shared.context.inspected_files || []).join(", ") || "none";
      var fp = el("p");
      fp.appendChild(el("strong", null, "Context inspected: "));
      fp.appendChild(el("code", null, files));
      ctx.appendChild(fp);
      if (shared.context.resolved_command) {
        var rp = el("p");
        rp.appendChild(el("strong", null, "Resolved command (static): "));
        rp.appendChild(el("code", null, shared.context.resolved_command));
        ctx.appendChild(rp);
      }
      if (shared.context.resolution_chain && shared.context.resolution_chain.length) {
        ctx.appendChild(el("p", null, "Resolution chain:"));
        var cul = el("ul", "preflight-chain");
        shared.context.resolution_chain.forEach(function (step) {
          var li = el("li");
          li.appendChild(el("code", null, step));
          cul.appendChild(li);
        });
        ctx.appendChild(cul);
      }
      if (shared.context.notes && shared.context.notes.length) {
        var nul = el("ul", "preflight-notes");
        shared.context.notes.forEach(function (note) { nul.appendChild(el("li", null, note)); });
        ctx.appendChild(nul);
      }
      wrap.appendChild(ctx);
    }

    wrap.appendChild(el("h4", null, "Execution profile"));
    var dims = el("dl", "preflight-dims");
    [
      ["Lifecycle", "lifecycle"],
      ["Interaction", "interaction"],
      ["Output", "output"],
      ["Recommended mode", "recommended_mode"],
      ["Completion", "completion_strategy"],
      ["Cleanup", "cleanup_requirement"],
      ["Confidence", "confidence"]
    ].forEach(function (pair) {
      var cell = el("div", "preflight-dim");
      cell.appendChild(el("dt", null, pair[0]));
      var dd = el("dd", null, profile[pair[1]]);
      dd.setAttribute("data-dim", pair[1]);
      cell.appendChild(dd);
      dims.appendChild(cell);
    });
    wrap.appendChild(dims);

    wrap.appendChild(el("h4", null, "Risk findings"));
    if (shared.risk_findings && shared.risk_findings.length) {
      var ul = el("ul", "preflight-risks");
      shared.risk_findings.forEach(function (risk) {
        var li = el("li", "preflight-risk severity-" + String(risk.severity).toLowerCase());
        li.appendChild(el("span", "risk-badge", risk.severity));
        li.appendChild(document.createTextNode(" "));
        li.appendChild(el("code", null, risk.code));
        li.appendChild(document.createTextNode(" — " + risk.message));
        ul.appendChild(li);
      });
      wrap.appendChild(ul);
    } else {
      wrap.appendChild(el("p", "preflight-none", "No static execution risk findings for this command."));
    }

    var h4g = el("h4", null, "Recommended harness behavior ");
    h4g.appendChild(el("span", "preflight-advisory", "(advisory guidance only — never enforcement)"));
    wrap.appendChild(h4g);

    var g = el("div", "preflight-guidance");
    var g1 = el("p");
    g1.appendChild(el("strong", null, "Harness profile: "));
    var g1span = el("span", null, guidance.display_name);
    g1span.setAttribute("data-field", "harness");
    g1.appendChild(g1span);
    g1.appendChild(document.createTextNode(" ("));
    g1.appendChild(el("code", null, guidance.harness));
    g1.appendChild(document.createTextNode(") · "));
    g1.appendChild(el("em", null, "enforcement: " + guidance.enforcement));
    g.appendChild(g1);

    var g2 = el("p");
    g2.appendChild(el("strong", null, "Run mode: "));
    g2.appendChild(el("code", null, guidance.run_mode));
    g2.appendChild(document.createTextNode(" · background required: "));
    g2.appendChild(el("code", null, String(guidance.background_required)));
    g2.appendChild(document.createTextNode(" · interactive terminal required: "));
    g2.appendChild(el("code", null, String(guidance.interactive_terminal_required)));
    g2.appendChild(document.createTextNode(" · timeout risk: "));
    g2.appendChild(el("code", null, guidance.timeout_risk));
    g.appendChild(g2);

    var dl = el("dl", "preflight-guidance-list");
    [["Action", "action"], ["Cancellation", "cancellation"], ["Output handling", "output_handling"], ["Cleanup", "cleanup"]].forEach(function (pair) {
      dl.appendChild(el("dt", null, pair[0]));
      var dd = el("dd", null, guidance[pair[1]]);
      dd.setAttribute("data-field", pair[1]);
      dl.appendChild(dd);
    });
    g.appendChild(dl);

    if (guidance.source_refs && guidance.source_refs.length) {
      var det = el("details", "preflight-sources");
      det.appendChild(el("summary", null, "Harness documentation sources"));
      var sul = el("ul");
      guidance.source_refs.forEach(function (ref) {
        var li = el("li");
        var a = el("a", null, ref);
        a.href = ref;
        a.rel = "noopener";
        li.appendChild(a);
        sul.appendChild(li);
      });
      det.appendChild(sul);
      g.appendChild(det);
    }
    wrap.appendChild(g);

    wrap.appendChild(el("h4", null, "Evidence"));
    var eul = el("ul", "preflight-evidence");
    (shared.evidence || []).forEach(function (item) {
      var li = el("li");
      li.appendChild(el("span", "evidence-source", item.source));
      li.appendChild(document.createTextNode(" "));
      li.appendChild(el("code", null, item.reference));
      li.appendChild(document.createTextNode(" — " + item.detail));
      eul.appendChild(li);
    });
    wrap.appendChild(eul);

    var auth = el("p", "preflight-auth");
    auth.appendChild(document.createTextNode("execution_authorization: "));
    auth.appendChild(el("code", null, shared.execution_authorization));
    auth.appendChild(document.createTextNode(" · original_command_executed: "));
    auth.appendChild(el("code", null, String(shared.original_command_executed)));
    auth.appendChild(document.createTextNode(" · contract: "));
    auth.appendChild(el("code", null, shared.contract));
    auth.appendChild(document.createTextNode(" v" + shared.schema_version + " · engine: CmdProof " + shared.tool_version));
    wrap.appendChild(auth);
    output.appendChild(wrap);

    if (raw) {
      raw.textContent = JSON.stringify({
        preset: state.preset,
        result: Object.assign({}, shared, {
          harness: guidance.harness === "generic" ? null : guidance.harness,
          recommended_harness_behavior: guidance
        })
      }, null, 2);
    }
  }

  function render() {
    var preset = byId[state.preset];
    if (!preset) return;
    var guidance = preset.guidance[state.harness];
    if (!guidance) return;
    presetButtons.forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-preset") === state.preset ? "true" : "false");
    });
    harnessButtons.forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-harness") === state.harness ? "true" : "false");
    });
    renderResult(preset.shared, guidance);
  }

  presetButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      state.preset = button.getAttribute("data-preset");
      render();
    });
  });
  harnessButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      state.harness = button.getAttribute("data-harness");
      render();
    });
  });
})();
