// Starlight Grid setup wizard page. Every node is built with createElement and textContent,
// never innerHTML, so nothing a user types can inject markup.
(function () {
  "use strict";

  // The token arrives in the URL fragment (never sent to the server in a request line). Keep it in memory only.
  var token = (location.hash.match(/token=([A-Za-z0-9_-]+)/) || [])[1] || "";
  history.replaceState(null, "", location.pathname);

  var state = null;       // last state from the server
  var viewId = null;      // step being viewed
  var form = {};          // unsaved form values for the step being viewed
  var touched = {};       // fields the user has edited (so defaults stop following the owner name)
  var openedFor = null;   // step we already ran onOpen for

  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "class") el.className = attrs[k];
      else if (k === "text") el.textContent = attrs[k];
      else if (k.indexOf("on") === 0) el.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] === true) el.setAttribute(k, "");
      else if (attrs[k] !== false && attrs[k] != null) el.setAttribute(k, attrs[k]);
    });
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c == null) continue;
      el.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    }
    return el;
  }

  // **bold** and `code` only.
  function inline(text) {
    var frag = document.createDocumentFragment();
    String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(function (part) {
      if (!part) return;
      if (part.slice(0, 2) === "**") frag.appendChild(h("strong", { text: part.slice(2, -2) }));
      else if (part[0] === "`") frag.appendChild(h("code", { text: part.slice(1, -1) }));
      else frag.appendChild(document.createTextNode(part));
    });
    return frag;
  }

  function api(method, path, body) {
    var opts = { method: method, headers: { "X-Wizard-Token": token } };
    if (method === "POST") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body || {});
    }
    return fetch(path, opts).then(function (r) {
      return r.json().then(function (j) { j._status = r.status; return j; });
    });
  }

  function load() {
    return api("GET", "/api/state").then(function (s) {
      if (s._status === 401) { fatal("This page does not have the right token. Use the address printed in the terminal window."); return null; }
      state = s;
      if (!viewId || !byId(viewId) || !byId(viewId).active) viewId = s.current || activeSteps()[activeSteps().length - 1].id;
      return s;
    }).catch(function () { fatal("The setup wizard stopped. If setup finished, you can close this tab."); return null; });
  }

  function fatal(msg) {
    document.getElementById("main").replaceChildren(h("div", { class: "banner", text: msg }));
  }

  function byId(id) { return (state.steps.filter(function (s) { return s.id === id; }))[0]; }
  function activeSteps() { return state.steps.filter(function (s) { return s.active; }); }
  function indexOf(id) { var a = activeSteps(); for (var i = 0; i < a.length; i++) if (a[i].id === id) return i; return -1; }
  function isOpen(step) { return state.current === null || indexOf(step.id) <= indexOf(state.current); }

  function mark(step) {
    if (step.status === "done") return h("span", { class: "mark done", "aria-label": "done", text: "✓" });
    if (step.status === "skipped") return h("span", { class: "mark skipped", "aria-label": "skipped", text: "–" });
    if (step.id === state.current) return h("span", { class: "mark", "aria-label": "current", text: "●" });
    return h("span", { class: "mark", "aria-label": "not started", text: "○" });
  }

  function renderNav() {
    var nav = document.getElementById("nav");
    var keepTop = nav.scrollTop;                       // rebuilding the list must not throw the scroll position away
    nav.replaceChildren();
    state.sections.forEach(function (sec) {
      var steps = state.steps.filter(function (s) { return s.section === sec.id; });
      if (!steps.length) return;
      var box = h("div", { class: "nav-section" }, h("h3", { text: sec.num + ". " + sec.title }));
      steps.forEach(function (s) {
        if (!s.active) {
          box.appendChild(h("button", { type: "button", class: "nav-item inactive", disabled: true, title: s.reason, "aria-label": "not used in your setup, " + s.num + " " + s.title + ". " + s.reason },
            h("span", { class: "mark", text: "" }), h("span", { class: "num", text: s.num }), h("span", { class: "struck", text: s.title })));
          return;
        }
        var open = isOpen(s);
        var b = h("button", { type: "button", class: "nav-item", disabled: !open, "aria-current": s.id === viewId ? "step" : null,
          onclick: function () { go(s.id); } }, mark(s), h("span", { class: "num", text: s.num }), h("span", { text: s.title }));
        box.appendChild(b);
      });
      nav.appendChild(box);
    });
    var here = nav.querySelector('[aria-current="step"]');
    nav.scrollTop = keepTop;
    if (here) {
      // Keep the current step near the top of the list (about a fifth of the way down), so the steps ahead are visible.
      var nr = nav.getBoundingClientRect(), hr = here.getBoundingClientRect();
      var top = nav.scrollTop + (hr.top - nr.top) - nav.clientHeight / 5;
      if (Math.abs(hr.top - nr.top - nav.clientHeight / 5) > 24) {
        var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (nav.scrollTo) nav.scrollTo({ top: Math.max(0, top), behavior: calm ? "auto" : "smooth" });
        else nav.scrollTop = Math.max(0, top);
      }
    }
    var act = activeSteps();
    var done = act.filter(function (s) { return s.status === "done" || s.status === "skipped"; }).length;
    var pct = act.length ? Math.round(100 * done / act.length) : 0;
    document.getElementById("progressText").textContent = done + " of " + act.length + " steps (" + pct + "%)";
    document.getElementById("barFill").style.width = pct + "%";
    document.getElementById("bar").setAttribute("aria-valuenow", String(pct));
    var topEl = document.querySelector(".top");
    if (topEl) document.documentElement.style.setProperty("--top-h", topEl.offsetHeight + "px");
  }

  function go(id) { viewId = id; form = {}; touched = {}; openedFor = null; render(); document.getElementById("main").focus(); }

  function nextId(id) { var a = activeSteps(), i = indexOf(id); return i >= 0 && i < a.length - 1 ? a[i + 1].id : id; }
  function prevId(id) { var a = activeSteps(), i = indexOf(id); return i > 0 ? a[i - 1].id : id; }

  function renderBlocks(step, into) {
    step.blocks.forEach(function (b) {
      var box = h("div", { class: "block" });
      if (b.type === "p") box.appendChild(h("p", null, inline(b.text)));
      else if (b.type === "note") { box.className = "block note"; box.appendChild(h("p", null, inline(b.text))); }
      else if (b.type === "list") {
        var ul = h("ul", { class: "legal" });
        b.items.forEach(function (i, idx) { ul.appendChild(h("li", null, h("span", { class: "num", text: (b.nums || [])[idx] || "" }), h("span", null, inline(i)))); });
        box.appendChild(ul);
      }
      else if (b.type === "links") { box.appendChild(linkList(b.items)); }
      else if (b.type === "reminder") {
        box.className = "block reminder";
        box.appendChild(h("div", { class: "copy-label", text: "Reminder for " + b.date + ": " + b.title }));
        var rstatus = h("div");
        var apple = h("button", { type: "button", class: "secondary small", text: "Add to Apple Calendar", onclick: function () {
          apple.disabled = true;
          api("POST", "/api/step/" + step.id + "/run", { which: "reminder" }).then(function (r) { apple.disabled = false; rstatus.replaceChildren(renderResult(r)); });
        } });
        var rrow = h("div", { class: "row" }, apple);
        if (typeof b.googleUrl === "string" && b.googleUrl.indexOf("https://calendar.google.com/") === 0) {
          rrow.appendChild(h("a", { href: b.googleUrl, target: "_blank", rel: "noopener noreferrer", class: "button secondary small", text: "Add to Google Calendar" }));
        }
        box.appendChild(rrow); box.appendChild(rstatus);
      }
      else if (b.type === "copy" || b.type === "data") {
        var val = b.value || "";
        var row = h("div", { class: "copy-row" }, h("div", { class: "copy-label", text: b.label }));
        if (!val) { row.appendChild(h("div", { class: "muted", text: "Loading…" })); }
        else {
          row.appendChild(h("div", { class: "copy-val", text: val }));
          var btn = h("button", { type: "button", class: "secondary small", text: "Copy" });
          btn.addEventListener("click", function () {
            navigator.clipboard.writeText(val).then(function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = "Copy"; }, 1500); });
          });
          row.appendChild(btn);
        }
        box.appendChild(row);
      }
      into.appendChild(box);
    });
  }

  // Links open in a new tab. Only https addresses from steps.json or the server's own checks are rendered.
  function linkList(items) {
    var ul = h("ul", { class: "links" });
    (items || []).forEach(function (l) {
      if (!l || !/^https:\/\//.test(l.url || "")) return;
      ul.appendChild(h("li", null, h("a", { href: l.url, target: "_blank", rel: "noopener noreferrer", text: l.label + " ↗" })));
    });
    return ul;
  }

  function renderResult(r) {
    if (!r) return null;
    var box = h("div", { class: "result " + (r.ok ? "ok" : "bad"), role: "status" },
      h("strong", { class: r.ok ? "ok" : "bad", text: (r.ok ? "✓ " : "! ") + r.message }));
    if (r.details && r.details.length) {
      var ul = h("ul");
      r.details.forEach(function (d) { ul.appendChild(h("li", null, inline(d))); });
      box.appendChild(ul);
    }
    if (r.links && r.links.length) box.appendChild(linkList(r.links));
    return box;
  }

  function slugOf() { return String(currentValue("owner_name") || "").toLowerCase(); }

  function currentValue(key) {
    if (key in form) return form[key];
    var step = byId(viewId);
    var f = step && step.fields.filter(function (x) { return x.key === key; })[0];
    if (f && f.value !== "" && f.value != null) return f.value;
    // a value saved in an earlier step
    return "";
  }

  function defaultFor(f) {
    var tpl = f.defaultTemplate || "";
    // the owner name may come from an earlier step, in which case the server has already filled it in
    if (tpl.indexOf("{slug}") >= 0 && ("owner_name" in form)) { var s = slugOf(); return s ? tpl.replace("{slug}", s) : ""; }
    return f.default || "";
  }

  function renderForm(step, main) {
    var inputs = {};
    var errs = {};
    var defaultNotes = {};
    var wrap = h("form", { novalidate: true });
    step.fields.forEach(function (f) {
      var id = "f-" + f.key;
      var box = h("div", { class: "field" });
      var label = h("label", { for: id }, h("span", { class: "num", text: f.num }), f.label);
      box.appendChild(label);
      var input;
      if (f.type === "select") {
        input = h("select", { id: id });
        f.options.forEach(function (o) { input.appendChild(h("option", { value: o.value, text: o.label })); });
        input.value = (f.key in form) ? form[f.key] : (f.value || f.default || f.options[0].value);
        form[f.key] = input.value;
        input.addEventListener("change", function () { form[f.key] = input.value; touched[f.key] = true; });
      } else if (f.type === "multiselect") {
        input = h("div", { class: "checks", role: "group", "aria-label": f.label });
        var chosen = (f.key in form) ? form[f.key] : (f.value || []);
        form[f.key] = chosen.slice();
        f.options.forEach(function (o) {
          var cb = h("input", { type: "checkbox", value: o.value });
          cb.checked = form[f.key].indexOf(o.value) >= 0;
          cb.addEventListener("change", function () {
            form[f.key] = form[f.key].filter(function (x) { return x !== o.value; });
            if (cb.checked) form[f.key].push(o.value);
          });
          input.appendChild(h("label", null, cb, o.label));
        });
        box.removeChild(label);
        box.appendChild(h("div", { class: "copy-label" }, h("span", { class: "num", text: f.num }), f.label));
      } else {
        var secret = f.type === "secret";
        input = h("input", { id: id, type: secret ? "password" : "text", autocomplete: "off", autocapitalize: "off", spellcheck: "false" });
        var existing = (f.key in form) ? form[f.key] : (f.value || "");
        if (f.private && f.isSet && !existing) input.placeholder = "Saved. Leave blank to keep it.";
        else if (defaultFor(f)) input.placeholder = defaultFor(f);
        input.value = existing;
        if (existing) touched[f.key] = true;
        input.addEventListener("input", function () {
          form[f.key] = input.value; touched[f.key] = input.value !== ""; setTimeout(function () { if (typeof updateDefaultNotes === "function") updateDefaultNotes(); }, 0);
          if (f.key === "owner_name") refreshDefaults();
        });
      }
      if (f.type !== "multiselect") box.appendChild(input);
      else box.appendChild(input);
      if (f.help) box.appendChild(h("div", { class: "help", text: f.help }));
      if (f.type !== "select" && f.type !== "multiselect" && !f.private) {
        var dn = h("div", { class: "default-note" });
        box.appendChild(dn);
        defaultNotes[f.key] = dn;
      }
      var err = h("div", { class: "err", role: "alert" });
      errs[f.key] = err; box.appendChild(err);
      inputs[f.key] = input;
      wrap.appendChild(box);
    });

    if (step.prefill) {
      var pfStatus = h("div");
      var pfBtn = h("button", { type: "button", class: "secondary", text: step.prefill.label, onclick: function () {
        pfBtn.disabled = true;
        api("POST", "/api/step/" + step.id + "/run", { which: "prefill" }).then(function (r) {
          pfBtn.disabled = false;
          pfStatus.replaceChildren(renderResult(r));
          if (r.ok && r.data) {
            Object.keys(step.prefill.map).forEach(function (src) {
              var key = step.prefill.map[src];
              if (r.data[src] !== undefined && inputs[key]) { inputs[key].value = r.data[src]; form[key] = r.data[src]; touched[key] = true; }
            });
          }
        });
      } });
      wrap.insertBefore(h("div", { class: "prefill" }, pfBtn, pfStatus), wrap.firstChild);
    }

    function refreshDefaults() {
      step.fields.forEach(function (f) {
        var inp = inputs[f.key];
        if (!inp || inp.tagName !== "INPUT" || f.private) return;
        var d = defaultFor(f);
        if (d) inp.placeholder = d;
      });
      updateDefaultNotes();
    }
    function updateDefaultNotes() {
      step.fields.forEach(function (f) {
        var note = defaultNotes[f.key], inp = inputs[f.key];
        if (!note || !inp) return;
        var d = defaultFor(f);
        note.textContent = d && inp.value.trim() === "" ? "Left empty, this is used: " + d : "";
      });
    }
    refreshDefaults();

    var status = h("div");
    var submit = h("button", { type: "submit", text: step.id === "answers" ? "Save and continue" : "Save and continue" });
    var row = h("div", { class: "row" }, submit);
    if (step.skippable) row.appendChild(h("button", { type: "button", class: "secondary", text: "Skip for now", onclick: function () { post("skip", {}); } }));
    wrap.appendChild(row);
    wrap.appendChild(status);
    wrap.addEventListener("submit", function (ev) {
      ev.preventDefault();
      sendForm(false);
    });
    function sendForm(ignoreCheck) {
      var values = {};
      step.fields.forEach(function (f) {
        var v = form[f.key];
        if (v === undefined && inputs[f.key] && inputs[f.key].tagName === "INPUT") v = inputs[f.key].value;
        values[f.key] = v === undefined ? "" : v;
      });
      submit.disabled = true;
      api("POST", "/api/step/" + step.id + "/submit", { values: values, ignoreCheck: ignoreCheck }).then(function (r) {
        Object.keys(errs).forEach(function (k) { errs[k].textContent = ""; });
        status.replaceChildren();
        if (r.ok) { form = {}; touched = {}; return load().then(function () { go(nextId(step.id)); }); }
        submit.disabled = false;
        if (r.errors) Object.keys(r.errors).forEach(function (k) { if (errs[k]) errs[k].textContent = r.errors[k]; });
        status.appendChild(renderResult({ ok: false, message: r.message || "That did not work.", details: r.details || [], links: r.links || [] }));
        if (r.canContinue) status.appendChild(h("div", { class: "row" }, h("button", { type: "button", class: "secondary", text: "Continue anyway", onclick: function () { sendForm(true); } })));
      });
    }
    main.appendChild(wrap);
  }

  function post(verb, body, then) {
    var id = viewId;
    return api("POST", "/api/step/" + id + "/" + verb, body).then(function (r) {
      if (!r.ok && verb !== "run") { alert_inline(r.message || "That did not work."); return r; }
      return load().then(function () { if (then) then(r); else go(nextId(id)); return r; });
    });
  }

  function alert_inline(msg) {
    var main = document.getElementById("main");
    var old = main.querySelector(".inline-err");
    if (old) old.remove();
    main.appendChild(h("div", { class: "result bad inline-err", role: "alert", text: msg }));
  }

  function renderManual(step, main) {
    var resultBox = h("div");
    if (step.result) resultBox.appendChild(renderResult(step.result));
    if (step.hasCheck) {
      var runBtn = h("button", { type: "button", class: "secondary", text: "Run the checks" });
      runBtn.addEventListener("click", function () {
        runBtn.disabled = true;
        api("POST", "/api/step/" + step.id + "/run", { which: "check" }).then(function (r) {
          runBtn.disabled = false;
          resultBox.replaceChildren(renderResult(r));
        });
      });
      main.appendChild(h("div", { class: "row" }, runBtn));
      main.appendChild(resultBox);
    }
    var cb = h("input", { type: "checkbox", id: "confirmBox" });
    var go_ = h("button", { type: "button", text: "Continue", disabled: true });
    cb.addEventListener("change", function () { go_.disabled = !cb.checked; });
    go_.addEventListener("click", function () { go_.disabled = true; post("confirm", { confirmed: true }); });
    var checks = h("div", { class: "checks field" }, h("label", { for: "confirmBox" }, cb, step.confirm));
    if (step.status === "done") { cb.checked = true; go_.disabled = false; }
    main.appendChild(checks);
    var row = h("div", { class: "row" }, go_);
    if (step.skippable && step.status !== "done") row.appendChild(h("button", { type: "button", class: "secondary", text: "Skip for now", onclick: function () { post("skip", {}); } }));
    main.appendChild(row);
  }

  function renderAction(step, main) {
    var resultBox = h("div");
    if (step.result) resultBox.appendChild(renderResult(step.result));
    var runBtn = h("button", { type: "button", text: step.status === "done" ? "Run again" : step.button });
    var row = h("div", { class: "row" }, runBtn);
    runBtn.addEventListener("click", function () {
      runBtn.disabled = true;
      runBtn.textContent = "Working…";
      api("POST", "/api/step/" + step.id + "/run", { which: "action" }).then(function (r) {
        resultBox.replaceChildren(renderResult(r));
        if (step.id === "finish" && r.ok) {
          main.replaceChildren(h("div", { class: "done-card" }, h("h1", { text: "Setup is complete" }), h("p", { class: "muted", text: r.message }), renderResult(r),
            h("p", { class: "muted", text: "You can close this tab. The wizard in the terminal has stopped." })));
          return;
        }
        return load().then(function () {
          var s = byId(step.id);
          runBtn.disabled = false;
          runBtn.textContent = s && s.status === "done" ? "Run again" : step.button;
          renderNav();
          if (r.ok && !row.querySelector(".next")) row.appendChild(h("button", { type: "button", class: "next", text: "Continue", onclick: function () { go(nextId(step.id)); } }));
        });
      }).catch(function () { fatal("The setup wizard stopped. If setup finished, you can close this tab."); });
    });
    if (step.status === "done") row.appendChild(h("button", { type: "button", class: "next", text: "Continue", onclick: function () { go(nextId(step.id)); } }));
    if (step.skippable && step.status !== "done") row.appendChild(h("button", { type: "button", class: "secondary", text: "Skip for now", onclick: function () { post("skip", {}); } }));
    main.appendChild(row);
    main.appendChild(resultBox);
  }

  function renderInfo(step, main) {
    main.appendChild(h("div", { class: "row" }, h("button", { type: "button", text: "Continue", onclick: function () { post("confirm", {}); } })));
  }

  function render() {
    var step = byId(viewId);
    renderNav();
    var main = document.getElementById("main");
    main.replaceChildren();
    if (!step) return;
    main.appendChild(h("h1", null, h("span", { class: "num", text: step.num }), step.title));
    if (step.summary) main.appendChild(h("p", { class: "summary", text: step.summary }));
    if (step.why) main.appendChild(h("div", { class: "why" }, h("strong", { text: "Why this is needed. " }), inline(step.why)));
    renderBlocks(step, main);
    if (!isOpen(step)) { main.appendChild(h("p", { class: "muted", text: "Finish the earlier steps first." })); return; }
    if (step.type === "form") renderForm(step, main);
    else if (step.type === "manual") renderManual(step, main);
    else if (step.type === "action") renderAction(step, main);
    else renderInfo(step, main);
    if (indexOf(step.id) > 0) {
      main.appendChild(h("div", { class: "row" }, h("button", { type: "button", class: "link", text: "← Back", onclick: function () { go(prevId(step.id)); } })));
    }
    if (step.hasOpen && openedFor !== step.id) {
      openedFor = step.id;
      api("POST", "/api/step/" + step.id + "/run", { which: "open" }).then(function () {
        return load();
      }).then(function () { if (viewId === step.id) { var keep = openedFor; render(); openedFor = keep; } });
    }
  }

  function dialog(title, text, okLabel, onOk) {
    var d = document.getElementById("dialog");
    document.getElementById("dialogTitle").textContent = title;
    document.getElementById("dialogText").textContent = text;
    document.getElementById("dialogOk").textContent = okLabel;
    d.hidden = false;
    document.getElementById("dialogCancel").focus();
    function close() { d.hidden = true; ok.removeEventListener("click", yes); cancel.removeEventListener("click", close); }
    var ok = document.getElementById("dialogOk"), cancel = document.getElementById("dialogCancel");
    function yes() { close(); onOk(); }
    ok.addEventListener("click", yes); cancel.addEventListener("click", close);
  }

  document.getElementById("resetBtn").addEventListener("click", function () {
    dialog("Reset progress?", "This clears your answers and ticks in this wizard so you can start again. It does not delete your folders, keys, or secrets file.", "Reset", function () {
      api("POST", "/api/reset", {}).then(function () { viewId = null; form = {}; touched = {}; openedFor = null; return load(); }).then(function () { if (state) go(activeSteps()[0].id); });
    });
  });
  document.getElementById("quitBtn").addEventListener("click", function () {
    dialog("Quit setup?", "Your progress is saved. Run the bootstrapper again to continue.", "Quit", function () {
      api("POST", "/api/quit", {}).then(function () { fatal("Setup stopped. Your progress is saved, and you can close this tab."); });
    });
  });

  load().then(function (s) { if (s) { viewId = s.current || activeSteps()[activeSteps().length - 1].id; render(); } });
})();
