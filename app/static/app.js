// Snippet Sensei frontend — vanilla JS + fetch (AJAX) against the Flask REST API.
(() => {
  "use strict";

  const MAX_CHARS = 10000;
  const $ = (id) => document.getElementById(id);

  const state = { current: null, list: [] };

  const SAMPLE = `def find_index(items, target, seen=[]):
    lo, hi = 0, len(items)
    while lo <= hi:
        mid = (lo + hi) // 2
        seen.append(mid)
        if items[mid] == target:
            return mid
        elif items[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1

print(find_index([1, 3, 5, 7, 9], 9))`;

  // ---------- API helper ----------
  async function api(method, url, body) {
    const opts = { method, headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(url, opts);
    } catch {
      throw new Error("Network error — is the server running?");
    }
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.field = data.field;
      throw err;
    }
    return data;
  }

  // ---------- UI helpers ----------
  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  // Render `inline code` from AI text safely.
  function fmt(s) {
    return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
  }
  function toast(msg, type = "ok") {
    const el = document.createElement("div");
    el.className = `toast ${type === "error" ? "error" : ""}`;
    el.textContent = msg;
    $("toasts").appendChild(el);
    setTimeout(() => el.remove(), type === "error" ? 5000 : 2500);
  }
  function setLoading(on, text = "Analyzing your code…") {
    $("loading-text").textContent = text;
    $("loading").classList.toggle("hidden", !on);
    $("explain-btn").disabled = on;
    $("re-btn").disabled = on;
  }
  function timeAgo(iso) {
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return "just now";
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    return new Date(iso).toLocaleDateString();
  }
  function debounce(fn, ms) {
    let t;
    return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
  }

  // ---------- History ----------
  async function loadHistory() {
    const params = new URLSearchParams();
    const q = $("search").value.trim();
    if (q) params.set("q", q);
    if ($("lang-filter").value) params.set("language", $("lang-filter").value);
    if ($("fav-filter").checked) params.set("favorite", "1");
    try {
      state.list = await api("GET", `/api/snippets?${params}`);
      renderHistory();
    } catch (e) {
      $("history").innerHTML = `<li class="empty">${esc(e.message)}</li>`;
    }
  }

  async function loadLanguages() {
    try {
      const langs = await api("GET", "/api/snippets/languages");
      const sel = $("lang-filter");
      const cur = sel.value;
      sel.innerHTML = `<option value="">All languages</option>` + langs.map((l) => `<option ${l === cur ? "selected" : ""}>${esc(l)}</option>`).join("");
    } catch { /* non-critical */ }
  }

  function renderHistory() {
    const ul = $("history");
    if (!state.list.length) {
      const filtered = $("search").value || $("lang-filter").value || $("fav-filter").checked;
      ul.innerHTML = `<li class="empty">${filtered ? "No snippets match your filters." : "No snippets yet.<br>Paste some code to get started."}</li>`;
      return;
    }
    ul.innerHTML = state.list.map((s) => `
      <li data-id="${s.id}" class="${state.current && state.current.id === s.id ? "active" : ""}" tabindex="0">
        <div class="h-title">${s.favorite ? "★" : ""}<span>${esc(s.title)}</span></div>
        <div class="h-meta">${esc(s.language)} · ${esc(s.level)} · ${timeAgo(s.created_at)}</div>
      </li>`).join("");
  }

  // ---------- Views ----------
  function showForm() {
    state.current = null;
    $("detail-view").classList.add("hidden");
    $("form-view").classList.remove("hidden");
    renderHistory();
    $("f-code").focus();
  }

  async function openSnippet(id) {
    try {
      const s = await api("GET", `/api/snippets/${id}`);
      showDetail(s);
    } catch (e) {
      toast(e.message, "error");
      loadHistory();
    }
  }

  function showDetail(s) {
    state.current = s;
    $("form-view").classList.add("hidden");
    $("detail-view").classList.remove("hidden");
    renderHeader();
    renderCode();
    renderTab(document.querySelector(".tab.active").dataset.tab);
    $("d-notes").value = s.notes || "";
    $("notes-status").textContent = "";
    renderHistory();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function renderHeader() {
    const s = state.current;
    $("d-title").textContent = s.title;
    $("fav-btn").textContent = s.favorite ? "★" : "☆";
    $("re-level").value = s.level;
    const issues = s.explanation.issues || [];
    $("d-meta").innerHTML = [
      `Language: <b>${esc(s.language)}</b>`,
      `Level: <b>${esc(s.level)}</b>`,
      `${(s.code.match(/\n/g) || []).length + 1} lines`,
      `Model: ${esc(s.model)}`,
      `${(s.latency_ms / 1000).toFixed(1)}s`,
      `Updated ${timeAgo(s.updated_at)}`,
    ].join(" · ");
    $("d-tags").innerHTML = (s.tags || []).map((t) => `<span class="tag">#${esc(t)}<button data-tag="${esc(t)}" aria-label="Remove tag ${esc(t)}">×</button></span>`).join("");
    const badge = $("issue-count");
    badge.textContent = issues.length;
    badge.classList.toggle("has", issues.some((i) => i.severity === "high"));
  }

  function renderCode() {
    const s = state.current;
    const code = s.code;
    const lineCount = code.split("\n").length;
    const issues = s.explanation.issues || [];
    const sevRank = { low: 1, medium: 2, high: 3 };
    const worst = {}; // line -> worst severity
    issues.forEach((i) => {
      if (!worst[i.line] || sevRank[i.severity] > sevRank[worst[i.line]]) worst[i.line] = i.severity;
    });

    $("gutter").innerHTML = Array.from({ length: lineCount }, (_, i) => {
      const n = i + 1;
      return `<div class="${worst[n] ? "g-" + worst[n] : ""}">${n}</div>`;
    }).join("");
    $("markers").innerHTML = Object.entries(worst).map(([line, sev]) =>
      `<div class="marker m-${sev}" data-line="${line}" style="top: calc(${line - 1} * var(--line-h))"></div>`).join("");

    const block = $("code-block");
    block.className = "";
    block.removeAttribute("data-highlighted");
    block.textContent = code;
    if (window.hljs) {
      const lang = hljs.getLanguage(s.language) ? s.language : null;
      if (lang) block.classList.add(`language-${lang}`);
      hljs.highlightElement(block);
    }
  }

  function jumpToLine(line) {
    const view = $("code-view");
    const lineH = 20;
    view.scrollTo({ top: Math.max(0, (line - 4) * lineH), behavior: "smooth" });
    let m = $("markers").querySelector(`[data-line="${line}"]`);
    if (!m) {
      m = document.createElement("div");
      m.className = "marker";
      m.dataset.line = line;
      m.style.top = `calc(${line - 1} * var(--line-h))`;
      $("markers").appendChild(m);
    }
    m.classList.remove("flash");
    void m.offsetWidth; // restart animation
    m.classList.add("flash");
  }

  function renderTab(name) {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
    const e = state.current.explanation;
    const body = $("tab-body");
    switch (name) {
      case "summary":
        body.innerHTML = `<p>${fmt(e.summary)}</p>`;
        break;
      case "steps":
        body.innerHTML = e.steps.length ? `<ol>${e.steps.map((s) => `<li>${fmt(s)}</li>`).join("")}</ol>` : `<p class="empty-state">No steps returned.</p>`;
        break;
      case "issues": {
        const order = { high: 0, medium: 1, low: 2 };
        const issues = [...(e.issues || [])].sort((a, b) => order[a.severity] - order[b.severity] || a.line - b.line);
        body.innerHTML = issues.length
          ? issues.map((i) => `
            <button class="issue ${i.severity}" data-line="${i.line}">
              <span class="sev ${i.severity}">${i.severity}</span>
              <span class="line-ref">L${i.line}</span>
              <span>${fmt(i.message)}</span>
            </button>`).join("")
          : `<p class="empty-state">✅ No issues found. Nice code!</p>`;
        break;
      }
      case "todos":
        body.innerHTML = e.todos.length ? `<ul>${e.todos.map((t) => `<li>${fmt(t)}</li>`).join("")}</ul>` : `<p class="empty-state">Nothing to add.</p>`;
        break;
      case "complexity":
        body.innerHTML = `
          <div class="complexity-grid">
            <div class="stat"><div class="k">Time</div><div class="v">${esc(e.complexity.time)}</div></div>
            <div class="stat"><div class="k">Space</div><div class="v">${esc(e.complexity.space)}</div></div>
          </div>
          <p>${fmt(e.complexity.note)}</p>`;
        break;
    }
  }

  // ---------- Actions ----------
  function validateForm() {
    const code = $("f-code").value;
    $("f-code").classList.remove("invalid");
    $("form-error").textContent = "";
    if (!code.trim()) return "Paste some code to explain.";
    if (code.length > MAX_CHARS) return `Snippet is too long (${code.length} chars). Max is ${MAX_CHARS}.`;
    return null;
  }

  async function submitExplain(ev) {
    ev.preventDefault();
    const err = validateForm();
    if (err) {
      $("form-error").textContent = err;
      $("f-code").classList.add("invalid");
      $("f-code").focus();
      return;
    }
    setLoading(true);
    try {
      const s = await api("POST", "/api/snippets", {
        title: $("f-title").value,
        language: $("f-language").value,
        level: document.querySelector("input[name=level]:checked").value,
        code: $("f-code").value,
      });
      $("explain-form").reset();
      updateCharCount();
      toast("Explained and saved ✓");
      showDetail(s);
      loadHistory();
      loadLanguages();
    } catch (e) {
      $("form-error").textContent = e.message;
      if (e.field) $(`f-${e.field}`)?.classList.add("invalid");
      toast(e.message, "error");
    } finally {
      setLoading(false);
    }
  }

  async function patchCurrent(fields, okMsg) {
    try {
      const s = await api("PATCH", `/api/snippets/${state.current.id}`, fields);
      state.current = { ...state.current, ...s };
      renderHeader();
      loadHistory();
      if (okMsg) toast(okMsg);
      return true;
    } catch (e) {
      toast(e.message, "error");
      return false;
    }
  }

  function startTitleEdit() {
    const input = $("d-title-input");
    input.value = state.current.title;
    $("d-title").classList.add("hidden");
    input.classList.remove("hidden");
    input.focus();
    input.select();
  }
  async function finishTitleEdit(save) {
    const input = $("d-title-input");
    if (input.classList.contains("hidden")) return;
    const val = input.value.trim();
    input.classList.add("hidden");
    $("d-title").classList.remove("hidden");
    if (save && val && val !== state.current.title) await patchCurrent({ title: val }, "Title updated");
    else if (save && !val) toast("Title cannot be empty", "error");
  }

  async function reexplain() {
    const level = $("re-level").value;
    setLoading(true, `Re-explaining for ${level} level…`);
    try {
      const s = await api("POST", `/api/snippets/${state.current.id}/explain`, { level });
      toast(`Re-explained for ${level} ✓`);
      showDetail(s);
      loadHistory();
    } catch (e) {
      toast(e.message, "error");
    } finally {
      setLoading(false);
    }
  }

  async function deleteCurrent() {
    if (!confirm(`Delete "${state.current.title}"? This cannot be undone.`)) return;
    try {
      await api("DELETE", `/api/snippets/${state.current.id}`);
      toast("Snippet deleted");
      showForm();
      loadHistory();
      loadLanguages();
    } catch (e) {
      toast(e.message, "error");
    }
  }

  function updateCharCount() {
    const n = $("f-code").value.length;
    const el = $("char-count");
    el.textContent = `${n} / ${MAX_CHARS}`;
    el.style.color = n > MAX_CHARS ? "var(--danger)" : "";
  }

  async function checkHealth() {
    const pill = $("ai-mode");
    try {
      const h = await api("GET", "/api/health");
      pill.textContent = h.ai_mode === "live" ? "● Claude live" : "● Mock mode";
      pill.className = `pill ${h.ai_mode}`;
      pill.title = h.ai_mode === "live" ? "Using the Claude API" : "No ANTHROPIC_API_KEY set — returning sample explanations";
    } catch {
      pill.textContent = "● Database offline";
      pill.className = "pill";
    }
  }

  // ---------- Wire up ----------
  $("explain-form").addEventListener("submit", submitExplain);
  $("f-code").addEventListener("input", () => { updateCharCount(); $("f-code").classList.remove("invalid"); $("form-error").textContent = ""; });
  $("f-code").addEventListener("keydown", (e) => {
    if (e.key === "Tab") { // allow tab indentation in the textarea
      e.preventDefault();
      const t = e.target, s = t.selectionStart;
      t.setRangeText("    ", s, t.selectionEnd, "end");
      updateCharCount();
    } else if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      $("explain-form").requestSubmit();
    }
  });
  $("sample-btn").addEventListener("click", () => {
    $("f-code").value = SAMPLE;
    $("f-language").value = "python";
    $("f-title").value = "";
    updateCharCount();
  });
  $("new-btn").addEventListener("click", showForm);

  $("history").addEventListener("click", (e) => {
    const li = e.target.closest("li[data-id]");
    if (li) openSnippet(li.dataset.id);
  });
  $("history").addEventListener("keydown", (e) => {
    const li = e.target.closest("li[data-id]");
    if (li && e.key === "Enter") openSnippet(li.dataset.id);
  });
  $("search").addEventListener("input", debounce(loadHistory, 250));
  $("lang-filter").addEventListener("change", loadHistory);
  $("fav-filter").addEventListener("change", loadHistory);

  document.querySelector(".tabs").addEventListener("click", (e) => {
    const t = e.target.closest(".tab");
    if (t) renderTab(t.dataset.tab);
  });
  $("tab-body").addEventListener("click", (e) => {
    const issue = e.target.closest(".issue");
    if (issue) jumpToLine(Number(issue.dataset.line));
  });

  $("fav-btn").addEventListener("click", () =>
    patchCurrent({ favorite: !state.current.favorite }, state.current.favorite ? "Removed from favorites" : "Added to favorites ★"));
  $("d-title").addEventListener("click", startTitleEdit);
  $("d-title").addEventListener("keydown", (e) => { if (e.key === "Enter") startTitleEdit(); });
  $("d-title-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") finishTitleEdit(true);
    if (e.key === "Escape") finishTitleEdit(false);
  });
  $("d-title-input").addEventListener("blur", () => finishTitleEdit(true));

  $("tag-input").addEventListener("keydown", async (e) => {
    if (e.key !== "Enter") return;
    const tag = e.target.value.trim().toLowerCase().replace(/^#/, "");
    if (!tag) return;
    if ((state.current.tags || []).includes(tag)) { toast("Tag already added", "error"); return; }
    if (await patchCurrent({ tags: [...(state.current.tags || []), tag] }, `Tag #${tag} added`)) e.target.value = "";
  });
  $("d-tags").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-tag]");
    if (btn) patchCurrent({ tags: state.current.tags.filter((t) => t !== btn.dataset.tag) }, "Tag removed");
  });

  $("notes-btn").addEventListener("click", async () => {
    $("notes-status").textContent = "Saving…";
    const ok = await patchCurrent({ notes: $("d-notes").value });
    $("notes-status").textContent = ok ? "Saved ✓" : "Save failed";
  });
  $("re-btn").addEventListener("click", reexplain);
  $("delete-btn").addEventListener("click", deleteCurrent);

  // Initial load: skeletons while history loads.
  $("history").innerHTML = '<li class="skeleton"></li>'.repeat(3);
  checkHealth();
  loadLanguages();
  loadHistory();
})();
