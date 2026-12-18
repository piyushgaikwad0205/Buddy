const invoke = window.__TAURI__?.core?.invoke;

const SOURCE_BADGES = {
  doc: { bg: "#EAF2FF", fg: "#2563EB", svg: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>` },
  link: { bg: "#F3E8FF", fg: "#7C3AED", svg: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>` },
  pdf: { bg: "#FFE4E6", fg: "#E11D48", svg: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="2" width="16" height="20" rx="2"/><line x1="8" y1="8" x2="16" y2="8"/><line x1="8" y1="12" x2="16" y2="12"/></svg>` },
  globe: { bg: "#E0F2FE", fg: "#0284C7", svg: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/></svg>` },
};

const CARD_ICONS = {
  bot: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="8" width="16" height="11" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3" r="1"/><circle cx="9" cy="13.5" r="1" fill="currentColor"/><circle cx="15" cy="13.5" r="1" fill="currentColor"/></svg>`,
  laptop: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v10H4V6z"/><path d="M2 18h20l-1.5 2H3.5L2 18z"/></svg>`,
  link: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
  vr: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="7" width="20" height="10" rx="4"/><circle cx="8" cy="12" r="2"/><circle cx="16" cy="12" r="2"/></svg>`,
  landscape: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M4 17l5-5 4 4 3-3 4 4"/><circle cx="16" cy="9" r="1.5" fill="currentColor"/></svg>`,
};

const THEMES = ["lavender", "sky", "coral", "lime", "honey"];
const ICONS_BY_THEME = { lavender: "bot", sky: "laptop", coral: "link", lime: "vr", honey: "landscape" };

const appState = {
  notebooks: [],
  activeNav: "notebooks",
  searchQuery: "",
  sortMode: "recent",
  viewMode: "grid",
  activeNotebookId: null,
  agentMode: "compiler",
  backendUrl: "http://127.0.0.1:8000",
  backendOnline: false,
  busy: false,
  canvasBusy: false,
  voiceEnabled: false,
  listening: false,
  activeAudio: null,
  recorder: null,
};

function $(id) {
  return document.getElementById(id);
}

function stripMarkdownForSpeech(rawText) {
  return String(rawText || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\[(\d+)\]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function stopSpeaking() {
  if (appState.activeAudio) {
    appState.activeAudio.pause();
    appState.activeAudio = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

async function speakText(rawText) {
  const clean = stripMarkdownForSpeech(rawText);
  if (!clean) return;
  stopSpeaking();

  if (invoke && appState.backendOnline) {
    try {
      const res = await invoke("synthesize_speech", {
        baseUrl: appState.backendUrl,
        text: clean,
      });
      if (res?.audio_base64) {
        const binary = atob(res.audio_base64);
        const bytes = new Uint8Array(binary.length);
        for (let i = 0; i < binary.length; i += 1) {
          bytes[i] = binary.charCodeAt(i);
        }
        const blob = new Blob([bytes], { type: res.content_type || "audio/mpeg" });
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        appState.activeAudio = audio;
        const cleanup = () => {
          URL.revokeObjectURL(url);
          if (appState.activeAudio === audio) appState.activeAudio = null;
        };
        audio.onended = cleanup;
        audio.onerror = cleanup;
        await audio.play();
        return;
      }
    } catch (err) {
      $("chat-error").textContent = `Voice playback error: ${err}`;
      $("chat-error").classList.remove("hidden");
    }
  }

  if ("speechSynthesis" in window) {
    const utterance = new SpeechSynthesisUtterance(clean);
    utterance.rate = 1.05;
    window.speechSynthesis.speak(utterance);
  }
}

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/`([^`]+)`/g, '<code class="md-inline-code">$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/\[(\d+)\]/g, '<span class="cite-pill">[$1]</span>');
}

function renderMarkdown(rawText) {
  const text = String(rawText || "").replace(/\r\n/g, "\n");
  const codeBlocks = [];
  const withPlaceholders = text.replace(/```[\w-]*\n?([\s\S]*?)```/g, (_, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<pre class="md-code-block"><code>${escapeHtml(code.trimEnd())}</code></pre>`);
    return `\n@@CODEBLOCK_${idx}@@\n`;
  });

  const lines = withPlaceholders.split("\n");
  const out = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      out.push("</ul>");
      inUl = false;
    }
    if (inOl) {
      out.push("</ol>");
      inOl = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trim();
    const codeMatch = line.match(/^@@CODEBLOCK_(\d+)@@$/);
    if (codeMatch) {
      closeLists();
      out.push(codeBlocks[Number(codeMatch[1])]);
      continue;
    }
    if (!line) {
      closeLists();
      continue;
    }
    const headingMatch = line.match(/^#{1,4}\s+(.+)$/);
    if (headingMatch) {
      closeLists();
      out.push(`<h4 class="md-h">${formatInlineMarkdown(escapeHtml(headingMatch[1]))}</h4>`);
      continue;
    }
    const ulMatch = line.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      if (inOl) {
        out.push("</ol>");
        inOl = false;
      }
      if (!inUl) {
        out.push('<ul class="chat-bullets">');
        inUl = true;
      }
      out.push(`<li>${formatInlineMarkdown(escapeHtml(ulMatch[1]))}</li>`);
      continue;
    }
    const olMatch = line.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inUl) {
        out.push("</ul>");
        inUl = false;
      }
      if (!inOl) {
        out.push('<ol class="md-ol">');
        inOl = true;
      }
      out.push(`<li>${formatInlineMarkdown(escapeHtml(olMatch[1]))}</li>`);
      continue;
    }
    closeLists();
    out.push(`<p class="md-p">${formatInlineMarkdown(escapeHtml(line))}</p>`);
  }
  closeLists();
  return `<div class="md-body">${out.join("")}</div>`;
}

function shouldCompileToCanvas(prompt) {
  return /\b(create|build|make|design|generate|compile|render|draw|form|quiz|flashcards?|mind\s*map|report|slide\s*deck|infographic|dashboard|tracker|calculator|todo|checklist|app|ui|canvas|screen|page)\b/i.test(
    prompt
  );
}

function extractAppSpec(payload) {
  if (!payload || typeof payload !== "object") return null;
  if (Array.isArray(payload.components) && Array.isArray(payload.layout)) return payload;
  if (payload.app_spec && Array.isArray(payload.app_spec.components)) return payload.app_spec;
  if (payload.result && Array.isArray(payload.result.components)) return payload.result;
  return null;
}

function initNotebookRuntimeState(nb, spec) {
  const next = {};
  const versions = {};
  for (const field of spec?.state?.fields || []) {
    if (field.initial_value !== undefined && field.initial_value !== null) {
      next[field.path] = structuredClone(field.initial_value);
    } else if (field.value_type === "array") {
      next[field.path] = [];
    } else if (field.value_type === "boolean") {
      next[field.path] = false;
    } else if (field.value_type === "number") {
      next[field.path] = 0;
    } else if (field.value_type === "object") {
      next[field.path] = {};
    } else {
      next[field.path] = "";
    }
    versions[field.path] = 0;
  }
  nb.appSpec = spec;
  nb.runtimeState = next;
  nb.fieldVersions = versions;
  nb.hiddenComponents = [];
}

async function syncStateToBackend(nb, changedPaths) {
  if (!invoke || !nb.appId || !appState.backendOnline || !changedPaths.length) return;
  const changes = changedPaths.map((path) => ({
    path,
    base_version: nb.fieldVersions[path] ?? 0,
    value: nb.runtimeState[path] ?? null,
  }));
  try {
    const res = await invoke("sync_app_state", {
      baseUrl: appState.backendUrl,
      appId: nb.appId,
      changes: {
        app_id: nb.appId,
        source: "dom",
        changes,
      },
    });
    if (res?.snapshot) {
      nb.runtimeState = res.snapshot.values || nb.runtimeState;
      nb.fieldVersions = res.snapshot.field_versions || nb.fieldVersions;
    }
  } catch (err) {
    console.warn("State sync warning:", err);
  }
}

function resolveActionValue(nb, action, eventValue) {
  if (action.value !== undefined && action.value !== null) {
    if (typeof action.value === "string" && action.value.startsWith("$state.")) {
      return nb.runtimeState[action.value.slice("$state.".length)];
    }
    return action.value;
  }
  return eventValue;
}

function runSpecActions(nb, componentId, eventType, eventValue) {
  const spec = nb.appSpec;
  if (!spec) return;
  const actions = (spec.actions || []).filter(
    (a) => a.component_id === componentId && a.event === eventType
  );
  if (!actions.length) return;

  const changed = new Set();
  for (const action of actions) {
    const path = action.state_path;
    switch (action.operation) {
      case "set_state":
        if (path) {
          nb.runtimeState[path] = resolveActionValue(nb, action, eventValue);
          changed.add(path);
        }
        break;
      case "toggle_state":
        if (path) {
          nb.runtimeState[path] = !Boolean(nb.runtimeState[path]);
          changed.add(path);
        }
        break;
      case "append_item":
        if (path) {
          const list = Array.isArray(nb.runtimeState[path]) ? nb.runtimeState[path] : [];
          const val = resolveActionValue(nb, action, eventValue);
          if (val !== undefined && val !== "") {
            list.push(val);
            nb.runtimeState[path] = list;
            changed.add(path);
          }
        }
        break;
      case "remove_item":
        if (path && Array.isArray(nb.runtimeState[path])) {
          const val = resolveActionValue(nb, action, eventValue);
          if (typeof val === "number") {
            nb.runtimeState[path].splice(val, 1);
          } else {
            nb.runtimeState[path] = nb.runtimeState[path].filter((item) => item !== val);
          }
          changed.add(path);
        }
        break;
      case "show":
        if (action.target_component_id) {
          nb.hiddenComponents = nb.hiddenComponents.filter((id) => id !== action.target_component_id);
        }
        break;
      case "hide":
        if (action.target_component_id && !nb.hiddenComponents.includes(action.target_component_id)) {
          nb.hiddenComponents.push(action.target_component_id);
        }
        break;
      default:
        break;
    }
  }

  renderCanvas(nb);
  syncStateToBackend(nb, [...changed]);
}

function renderSpecNode(nb, compMap, childrenByParent, node) {
  if (nb.hiddenComponents.includes(node.component_id)) return null;
  const comp = compMap.get(node.component_id);
  if (!comp) return null;

  const props = comp.properties || {};
  const childNodes = childrenByParent.get(comp.id) || [];

  switch (comp.type) {
    case "container":
    case "form": {
      const el = document.createElement(comp.type === "form" ? "form" : "div");
      el.className = `spec-container ${node.direction === "row" ? "spec-row" : "spec-column"}`;
      if (comp.type === "form") {
        el.addEventListener("submit", (e) => {
          e.preventDefault();
          runSpecActions(nb, comp.id, "submit");
        });
      }
      for (const child of childNodes) {
        const childEl = renderSpecNode(nb, compMap, childrenByParent, child);
        if (childEl) el.appendChild(childEl);
      }
      if (!el.children.length && comp.name) {
        const fallback = document.createElement("span");
        fallback.className = "spec-text";
        fallback.textContent = comp.name;
        el.appendChild(fallback);
      }
      return el;
    }
    case "heading": {
      const el = document.createElement("h3");
      el.className = "spec-heading";
      el.textContent = props.text || props.label || comp.name;
      return el;
    }
    case "text": {
      const el = document.createElement("p");
      el.className = "spec-text";
      const boundPath = props.state_path || props.bind;
      el.textContent =
        boundPath && nb.runtimeState[boundPath] !== undefined
          ? String(nb.runtimeState[boundPath])
          : props.text || props.label || comp.name;
      return el;
    }
    case "input":
    case "textarea": {
      const el = document.createElement(comp.type === "textarea" ? "textarea" : "input");
      el.className = comp.type === "textarea" ? "spec-textarea" : "spec-input";
      if (comp.type === "input") el.type = props.input_type || "text";
      el.placeholder = props.placeholder || props.label || comp.name;
      const boundPath = props.state_path || props.bind;
      if (boundPath && nb.runtimeState[boundPath] !== undefined) {
        el.value = String(nb.runtimeState[boundPath]);
      }
      el.addEventListener("input", (e) => {
        if (boundPath) nb.runtimeState[boundPath] = e.target.value;
        runSpecActions(nb, comp.id, "input", e.target.value);
      });
      return el;
    }
    case "checkbox": {
      const label = document.createElement("label");
      label.className = "spec-checkbox-label";
      const input = document.createElement("input");
      input.type = "checkbox";
      const boundPath = props.state_path || props.bind;
      if (boundPath) input.checked = Boolean(nb.runtimeState[boundPath]);
      else if (typeof props.checked === "boolean") input.checked = props.checked;
      input.addEventListener("change", (e) => {
        if (boundPath) {
          nb.runtimeState[boundPath] = e.target.checked;
          syncStateToBackend(nb, [boundPath]);
        }
        runSpecActions(nb, comp.id, "toggle", e.target.checked);
      });
      const text = document.createElement("span");
      text.textContent = props.label || props.text || comp.name;
      label.append(input, text);
      return label;
    }
    case "select": {
      const select = document.createElement("select");
      select.className = "spec-select";
      const options = Array.isArray(props.options) ? props.options : ["Option 1", "Option 2"];
      for (const opt of options) {
        const optEl = document.createElement("option");
        optEl.value = String(opt);
        optEl.textContent = String(opt);
        select.appendChild(optEl);
      }
      const boundPath = props.state_path || props.bind;
      if (boundPath && nb.runtimeState[boundPath] !== undefined) {
        select.value = String(nb.runtimeState[boundPath]);
      }
      select.addEventListener("change", (e) => {
        if (boundPath) {
          nb.runtimeState[boundPath] = e.target.value;
          syncStateToBackend(nb, [boundPath]);
        }
        runSpecActions(nb, comp.id, "change", e.target.value);
      });
      return select;
    }
    case "button": {
      const btn = document.createElement("button");
      btn.type = props.submit ? "submit" : "button";
      btn.className = "spec-button";
      btn.textContent = props.label || props.text || comp.name;
      btn.addEventListener("click", () => runSpecActions(nb, comp.id, "click"));
      return btn;
    }
    case "list": {
      const ul = document.createElement("ul");
      ul.className = "spec-list";
      const boundPath = props.state_path || props.items_path || props.bind;
      if (boundPath && Array.isArray(nb.runtimeState[boundPath])) {
        for (const item of nb.runtimeState[boundPath]) {
          const li = document.createElement("li");
          li.className = "spec-list-item";
          li.textContent = typeof item === "object" ? JSON.stringify(item) : String(item);
          ul.appendChild(li);
        }
      }
      for (const child of childNodes) {
        const childEl = renderSpecNode(nb, compMap, childrenByParent, child);
        if (childEl) ul.appendChild(childEl);
      }
      return ul;
    }
    default: {
      const div = document.createElement("div");
      div.className = "spec-text";
      div.textContent = props.text || props.label || comp.name;
      return div;
    }
  }
}

function renderCanvas(nb) {
  const surface = $("canvas-surface");
  surface.innerHTML = "";

  if (appState.canvasBusy) {
    surface.innerHTML = `
      <div class="canvas-empty">
        <span class="buddy-spinner" aria-hidden="true"></span>
        <span>Generating in Canvas...</span>
      </div>`;
    return;
  }

  if (nb.appSpec) {
    const rootWrap = document.createElement("div");
    rootWrap.className = "canvas-spec-root";
    if (nb.appSpec.title) {
      const titleEl = document.createElement("div");
      titleEl.style.fontWeight = "800";
      titleEl.style.fontSize = "0.9rem";
      titleEl.style.color = "var(--color-forest)";
      titleEl.textContent = nb.appSpec.title;
      rootWrap.appendChild(titleEl);
    }

    const compMap = new Map((nb.appSpec.components || []).map((c) => [c.id, c]));
    const childrenByParent = new Map();
    const roots = [];

    for (const node of nb.appSpec.layout || []) {
      if (!node.parent_id) roots.push(node);
      else {
        const list = childrenByParent.get(node.parent_id) || [];
        list.push(node);
        childrenByParent.set(node.parent_id, list);
      }
    }

    for (const root of roots) {
      const el = renderSpecNode(nb, compMap, childrenByParent, root);
      if (el) rootWrap.appendChild(el);
    }
    surface.appendChild(rootWrap);
    return;
  }

  if (nb.canvasHtml) {
    surface.innerHTML = nb.canvasHtml;
    return;
  }

  surface.innerHTML = `<div class="canvas-empty">Ask Buddy to create a UI, quiz, or form—or click a Studio tool—to render interactive components here.</div>`;
}

function getFilteredNotebooks() {
  let list = [...appState.notebooks];
  const q = appState.searchQuery.trim().toLowerCase();

  if (q) {
    list = list.filter((nb) => nb.title.toLowerCase().includes(q));
  }

  if (appState.sortMode === "name") {
    list.sort((a, b) => a.title.localeCompare(b.title));
  } else if (appState.sortMode === "sources") {
    list.sort((a, b) => b.sourcesCount - a.sourcesCount);
  }

  return list;
}

function renderNotebooks() {
  const grid = $("notebook-grid");
  const filtered = getFilteredNotebooks();

  $("notebook-count-pill").textContent = String(filtered.length);
  grid.classList.toggle("list-view", appState.viewMode === "list");
  grid.innerHTML = "";

  if (!filtered.length) {
    const empty = document.createElement("div");
    empty.style.gridColumn = "1 / -1";
    empty.style.padding = "36px 24px";
    empty.style.borderRadius = "16px";
    empty.style.border = "1px dashed var(--color-border-strong)";
    empty.style.backgroundColor = "var(--color-white)";
    empty.style.textAlign = "center";
    empty.innerHTML = `
      <p style="font-weight:800;font-size:1.05rem;color:var(--color-ink);margin-bottom:6px;">
        ${appState.backendOnline ? "No notebooks in database yet" : "Backend offline or no notebooks"}
      </p>
      <p style="font-size:0.88rem;color:var(--color-ink-muted);font-weight:600;">
        Click <strong>+ NEW NOTEBOOK</strong> to create your first notebook in the backend.
      </p>`;
    grid.appendChild(empty);
    return;
  }

  for (const nb of filtered) {
    const card = document.createElement("div");
    card.className = "notebook-card";
    card.setAttribute("role", "button");
    card.setAttribute("tabindex", "0");
    card.setAttribute("aria-label", `Open ${nb.title}`);

    card.innerHTML = `
      <div class="card-banner theme-${nb.theme}">
        <div class="card-icon-box">${CARD_ICONS[nb.icon] || CARD_ICONS.bot}</div>
        <svg class="card-rings" viewBox="0 0 120 120" fill="none" aria-hidden="true">
          <circle cx="72" cy="52" r="46" stroke="currentColor" stroke-width="2" />
          <circle cx="72" cy="52" r="31" stroke="currentColor" stroke-width="1.5" />
          <circle cx="34" cy="86" r="6" stroke="currentColor" stroke-width="2" />
        </svg>
        <button type="button" class="card-more-btn" aria-label="More options">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <circle cx="5" cy="12" r="2" /><circle cx="12" cy="12" r="2" /><circle cx="19" cy="12" r="2" />
          </svg>
        </button>
      </div>
      <div class="card-body">
        <div class="card-title"></div>
        <div class="card-meta">${nb.date} &middot; ${nb.sourcesCount} ${nb.sourcesCount === 1 ? "source" : "sources"}</div>
      </div>
    `;

    card.querySelector(".card-title").textContent = nb.title;
    card.style.position = "relative";

    card.querySelector(".card-more-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      document.querySelectorAll(".card-menu").forEach((m) => m.remove());

      const menu = document.createElement("div");
      menu.className = "card-menu";
      menu.innerHTML = `
        <button type="button" class="card-menu-item" data-act="open">Open notebook</button>
        <button type="button" class="card-menu-item card-menu-danger" data-act="delete">Delete notebook</button>
      `;
      menu.addEventListener("click", (ev) => ev.stopPropagation());
      menu.querySelector('[data-act="open"]').addEventListener("click", () => {
        menu.remove();
        openNotebook(nb.id);
      });
      menu.querySelector('[data-act="delete"]').addEventListener("click", async () => {
        menu.remove();
        if (!confirm(`Delete "${nb.title}" and all its sources and chat history?`)) return;
        if (invoke && nb.notebookId && appState.backendOnline) {
          try {
            await invoke("delete_notebook_backend", {
              baseUrl: appState.backendUrl,
              notebookId: nb.notebookId,
            });
          } catch (err) {
            alert(`Could not delete notebook: ${err}`);
            return;
          }
        }
        appState.notebooks = appState.notebooks.filter((item) => item.id !== nb.id);
        renderNotebooks();
      });

      card.appendChild(menu);
    });
    card.addEventListener("click", () => openNotebook(nb.id));
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openNotebook(nb.id);
      }
    });

    grid.appendChild(card);
  }
}

function showScreen(screenId) {
  document.querySelectorAll(".screen").forEach((el) => {
    el.classList.toggle("active", el.id === screenId);
  });
}

async function openNotebook(notebookId) {
  const nb = appState.notebooks.find((item) => item.id === notebookId);
  if (!nb) return;
  appState.activeNotebookId = nb.id;
  $("workspace-title").textContent = nb.title;

  if (invoke && appState.backendOnline) {
    if (nb.notebookId) {
      try {
        const sources = await invoke("list_local_sources", {
          baseUrl: appState.backendUrl,
          notebookId: nb.notebookId,
        });
        if (Array.isArray(sources)) {
          nb.sources = sources.map((s) => ({
            id: s.source_id,
            title: s.name,
            kind: s.source_type === "web" ? "link" : s.source_type === "pdf" ? "pdf" : "doc",
            checked: true,
          }));
          nb.sourcesCount = nb.sources.length;
        }
      } catch (err) {
        console.warn("Could not list local sources:", err);
      }

      try {
        const msgs = await invoke("list_notebook_messages", {
          baseUrl: appState.backendUrl,
          notebookId: nb.notebookId,
        });
        if (Array.isArray(msgs)) {
          nb.messages = msgs.map((m) => ({
            role: m.role,
            text: m.content,
          }));
        }
      } catch (err) {
        console.warn("Could not load chat history:", err);
      }
    }

    if (nb.appId) {
      try {
        const snap = await invoke("get_app_state", {
          baseUrl: appState.backendUrl,
          appId: nb.appId,
        });
        if (snap?.values) nb.runtimeState = snap.values;
        if (snap?.field_versions) nb.fieldVersions = snap.field_versions;
      } catch (err) {
        console.warn("Could not refresh backend app state:", err);
      }
    }
  }

  renderWorkspace(nb);
  showScreen("screen-workspace");
}

function updateSourceCounts(nb) {
  const checkedCount = nb.sources.filter((s) => s.checked).length;
  $("sources-count-badge").textContent = String(nb.sources.length);
  $("composer-sources-pill").textContent = `${checkedCount} ${checkedCount === 1 ? "source" : "sources"}`;
  $("select-all-checkbox").checked = nb.sources.length > 0 && checkedCount === nb.sources.length;
}

function createAssistantActions(nb, msgText) {
  const row = document.createElement("div");
  row.className = "chat-action-row";

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "save-note-pill";
  saveBtn.textContent = "Save to note";
  saveBtn.addEventListener("click", () => {
    nb.appSpec = null;
    nb.canvasHtml = `<strong>Saved Note</strong>${renderMarkdown(msgText)}`;
    renderCanvas(nb);
  });

  const speakBtn = document.createElement("button");
  speakBtn.type = "button";
  speakBtn.className = "save-note-pill";
  speakBtn.textContent = "Speak";
  speakBtn.addEventListener("click", async () => {
    if (appState.activeAudio || ("speechSynthesis" in window && window.speechSynthesis.speaking)) {
      stopSpeaking();
      speakBtn.textContent = "Speak";
    } else {
      speakBtn.textContent = "Loading audio...";
      speakBtn.disabled = true;
      await speakText(msgText);
      speakBtn.disabled = false;
      speakBtn.textContent = appState.activeAudio ? "Stop" : "Speak";
      if (appState.activeAudio) {
        appState.activeAudio.addEventListener("ended", () => {
          speakBtn.textContent = "Speak";
        });
      }
    }
  });

  row.append(saveBtn, speakBtn);
  return row;
}

function renderWorkspace(nb) {
  updateSourceCounts(nb);

  const sourcesList = $("sources-list");
  sourcesList.innerHTML = "";

  if (!nb.sources.length) {
    const emptyLi = document.createElement("li");
    emptyLi.style.fontSize = "0.78rem";
    emptyLi.style.color = "var(--color-ink-muted)";
    emptyLi.style.fontWeight = "600";
    emptyLi.style.padding = "12px 4px";
    emptyLi.textContent = "No sources attached yet.";
    sourcesList.appendChild(emptyLi);
  } else {
    nb.sources.forEach((src) => {
      const li = document.createElement("li");
      li.className = "ws-source-item";
      const badge = SOURCE_BADGES[src.kind] || SOURCE_BADGES.doc;

      const iconWrap = document.createElement("span");
      iconWrap.className = "src-badge";
      iconWrap.style.backgroundColor = badge.bg;
      iconWrap.style.color = badge.fg;
      iconWrap.innerHTML = badge.svg;

      const title = document.createElement("span");
      title.className = "src-title";
      title.textContent = src.title;

      const check = document.createElement("input");
      check.type = "checkbox";
      check.className = "source-check";
      check.checked = src.checked;
      check.setAttribute("aria-label", `Select ${src.title}`);
      check.addEventListener("change", () => {
        src.checked = check.checked;
        updateSourceCounts(nb);
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "src-delete-btn";
      delBtn.textContent = "×";
      delBtn.setAttribute("aria-label", `Remove ${src.title}`);
      delBtn.addEventListener("click", async (e) => {
        e.stopPropagation();
        if (invoke && nb.notebookId && src.id && appState.backendOnline) {
          try {
            await invoke("delete_local_source", {
              baseUrl: appState.backendUrl,
              notebookId: nb.notebookId,
              sourceId: src.id,
            });
          } catch (err) {
            console.warn("Could not delete source:", err);
          }
        }
        nb.sources = nb.sources.filter((item) => item !== src);
        nb.sourcesCount = nb.sources.length;
        renderWorkspace(nb);
        renderNotebooks();
      });

      li.append(iconWrap, title, check, delBtn);
      li.addEventListener("click", (e) => {
        if (e.target !== check) {
          check.checked = !check.checked;
          src.checked = check.checked;
          updateSourceCounts(nb);
        }
      });
      sourcesList.appendChild(li);
    });
  }

  const stream = $("chat-messages");
  stream.innerHTML = "";

  if (!nb.messages.length) {
    const intro = document.createElement("p");
    intro.className = "chat-lead";
    intro.textContent = `Ask a question for a text reply, or ask Buddy to create/build something to render it in Canvas.`;
    stream.appendChild(intro);
  }

  for (let i = 0; i < nb.messages.length; i += 1) {
    const msg = nb.messages[i];
    const div = document.createElement("div");
    div.className = msg.role === "user" ? "user-bubble" : "assistant-block";
    if (msg.role === "assistant") {
      if (msg.animateTyping) {
        msg.animateTyping = false;
        if (appState.voiceEnabled) {
          speakText(msg.text);
        }
        typeMarkdownInto(div, msg.text, stream, () => {
          div.appendChild(createAssistantActions(nb, msg.text));
        });
      } else {
        div.innerHTML = renderMarkdown(msg.text);
        div.appendChild(createAssistantActions(nb, msg.text));
      }
    } else {
      div.textContent = msg.text;
    }
    stream.appendChild(div);
  }

  if (appState.busy) {
    const loading = document.createElement("div");
    loading.className = "chat-loading-bubble";
    loading.innerHTML = `
      <span class="typing-dots" aria-hidden="true"><span></span><span></span><span></span></span>
      <span>Buddy is thinking...</span>
    `;
    stream.appendChild(loading);
  }

  renderCanvas(nb);
  stream.scrollTop = stream.scrollHeight;
}

function typeMarkdownInto(container, fullText, scrollEl, onDone) {
  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  if (reducedMotion || !fullText) {
    container.innerHTML = renderMarkdown(fullText);
    if (onDone) onDone();
    return;
  }

  let pos = 0;
  const stepSize = Math.max(12, Math.ceil(fullText.length / 45));

  const tick = () => {
    pos = Math.min(fullText.length, pos + stepSize);
    const slice = fullText.slice(0, pos);
    container.innerHTML = renderMarkdown(slice) + (pos < fullText.length ? '<span class="typing-cursor" aria-hidden="true"></span>' : "");
    scrollEl.scrollTop = scrollEl.scrollHeight;
    if (pos < fullText.length) {
      setTimeout(tick, 16);
    } else if (onDone) {
      onDone();
    }
  };
  tick();
}

async function loadBackendData() {
  if (!invoke || !appState.backendOnline) return;
  const loaded = [];

  try {
    const notebooks = await invoke("list_notebooks", { baseUrl: appState.backendUrl });
    if (Array.isArray(notebooks)) {
      for (const item of notebooks) {
        const idx = loaded.length % THEMES.length;
        const theme = THEMES[idx];
        let srcCount = 0;
        try {
          const sources = await invoke("list_local_sources", {
            baseUrl: appState.backendUrl,
            notebookId: item.notebook_id,
          });
          if (Array.isArray(sources)) srcCount = sources.length;
        } catch {
          srcCount = 0;
        }
        loaded.push({
          id: `nb-${item.notebook_id}`,
          notebookId: item.notebook_id,
          appId: null,
          title: item.title,
          date: item.updated_at ? new Date(item.updated_at).toLocaleDateString() : "Today",
          sourcesCount: srcCount,
          theme,
          icon: ICONS_BY_THEME[theme],
          sources: [],
          messages: [],
          appSpec: null,
          runtimeState: {},
          fieldVersions: {},
          hiddenComponents: [],
          canvasHtml: "",
        });
      }
    }
  } catch (err) {
    console.warn("Could not list notebooks:", err);
  }

  try {
    const apps = await invoke("list_apps", { baseUrl: appState.backendUrl });
    if (Array.isArray(apps)) {
      for (const snap of apps) {
        if (!snap?.app_id || !snap?.app_spec) continue;
        const idx = loaded.length % THEMES.length;
        const theme = THEMES[idx];
        const headingComp = (snap.app_spec.components || []).find((c) => c.type === "heading");
        const title =
          headingComp?.properties?.text ||
          headingComp?.name ||
          `Compiled App ${snap.app_id.slice(0, 6)}`;

        const nb = {
          id: `app-${snap.app_id}`,
          notebookId: null,
          appId: snap.app_id,
          title,
          date: "App",
          sourcesCount: 0,
          theme,
          icon: ICONS_BY_THEME[theme],
          sources: [],
          messages: [],
          appSpec: null,
          runtimeState: {},
          fieldVersions: {},
          hiddenComponents: [],
          canvasHtml: "",
        };
        initNotebookRuntimeState(nb, snap.app_spec);
        loaded.push(nb);
      }
    }
  } catch (err) {
    console.warn("Could not list apps:", err);
  }

  appState.notebooks = loaded;
  renderNotebooks();
}

async function checkBackend() {
  const pill = $("settings-status-pill");
  if (!pill) return;
  pill.classList.remove("online", "offline");
  pill.querySelector(".status-text").textContent = "Checking...";

  if (!invoke) {
    appState.backendOnline = false;
    pill.classList.add("offline");
    pill.querySelector(".status-text").textContent = "Offline";
    $("settings-model-info").textContent = "Tauri IPC unavailable.";
    return;
  }

  try {
    const res = await invoke("check_backend_health", { baseUrl: appState.backendUrl });
    appState.backendOnline = Boolean(res.healthy);
    pill.classList.add(res.healthy ? "online" : "offline");
    pill.querySelector(".status-text").textContent = res.healthy
      ? res.ready
        ? "Online & Ready"
        : "Online"
      : "Offline";
    $("settings-model-info").textContent = res.bedrock_model_id
      ? `${res.inference_provider || "Bedrock"} · ${res.bedrock_model_id} (${res.aws_region || ""})`
      : "Connected to FastAPI backend.";
    if (res.healthy) {
      await loadBackendData();
    }
  } catch (err) {
    appState.backendOnline = false;
    pill.classList.add("offline");
    pill.querySelector(".status-text").textContent = "Offline";
    $("settings-model-info").textContent = String(err);
    renderNotebooks();
  }
}

async function runAgentIntoNotebook(nb, rawPrompt, forceCanvas = false) {
  const selectedSources = nb.sources.filter((s) => s.checked).map((s) => s.title).slice(0, 4);
  const fullPrompt = selectedSources.length
    ? `${rawPrompt} (Context: ${selectedSources.join("; ")})`
    : rawPrompt;

  if (forceCanvas || shouldCompileToCanvas(rawPrompt)) {
    appState.canvasBusy = true;
    renderCanvas(nb);
    const cmd = appState.agentMode === "orchestrator" ? "execute_orchestrator" : "generate_app_spec";
    try {
      const result = await invoke(cmd, { baseUrl: appState.backendUrl, prompt: fullPrompt });
      const spec = extractAppSpec(result);

      if (spec) {
        initNotebookRuntimeState(nb, spec);
        nb.messages.push({
          role: "assistant",
          text: `Created "${spec.title || rawPrompt}" in Canvas (${(spec.components || []).length} components).`,
          animateTyping: true,
        });
      } else {
        nb.appSpec = null;
        nb.canvasHtml = `<pre style="font-size:12px;white-space:pre-wrap;word-break:break-word;">${JSON.stringify(result, null, 2)}</pre>`;
        nb.messages.push({
          role: "assistant",
          text: result?.summary || result?.message || "Rendered output in Canvas.",
          animateTyping: true,
        });
      }
    } finally {
      appState.canvasBusy = false;
    }
  } else if (nb.notebookId) {
    const sourceIds = nb.sources.filter((s) => s.checked && s.id).map((s) => s.id);
    const res = await invoke("local_notebook_chat", {
      baseUrl: appState.backendUrl,
      notebookId: nb.notebookId,
      question: rawPrompt,
      sourceIds,
    });
    const answerText = res?.answer || "No reply returned.";
    const usedCitations = Array.isArray(res?.citations)
      ? res.citations.filter((c) => answerText.includes(`[${c.index}]`))
      : [];
    const cites = usedCitations.length
      ? `\n\nSources: ${usedCitations.map((c) => `[${c.index}] ${c.source_name}`).join(" · ")}`
      : "";
    nb.messages.push({
      role: "assistant",
      text: `${answerText}${cites}`,
      animateTyping: true,
    });
  } else {
    const res = await invoke("chat_with_agent", {
      baseUrl: appState.backendUrl,
      prompt: fullPrompt,
    });
    nb.messages.push({
      role: "assistant",
      text: res?.reply || "No reply returned.",
      animateTyping: true,
    });
  }
}

async function handleChatSubmit(e) {
  e.preventDefault();
  if (appState.busy) return;
  const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
  const input = $("chat-input");
  const prompt = input.value.trim();
  if (!nb || !prompt) return;

  nb.messages.push({ role: "user", text: prompt });
  input.value = "";
  $("chat-error").classList.add("hidden");

  if (!invoke || !appState.backendOnline) {
    renderWorkspace(nb);
    $("chat-error").textContent = "Backend is offline. Start FastAPI (8000) and A2A (8001) and check Settings.";
    $("chat-error").classList.remove("hidden");
    return;
  }

  appState.busy = true;
  $("chat-send-btn").disabled = true;
  renderWorkspace(nb);

  try {
    await runAgentIntoNotebook(nb, prompt, false);
    appState.busy = false;
    renderWorkspace(nb);
  } catch (err) {
    appState.busy = false;
    renderWorkspace(nb);
    $("chat-error").textContent = String(err);
    $("chat-error").classList.remove("hidden");
  } finally {
    appState.busy = false;
    $("chat-send-btn").disabled = false;
  }
}

window.addEventListener("DOMContentLoaded", () => {
  document.addEventListener("click", () => {
    document.querySelectorAll(".card-menu").forEach((m) => m.remove());
  });
  renderNotebooks();
  checkBackend();

  document.querySelectorAll(".nav-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      appState.activeNav = pill.dataset.nav;
      document.querySelectorAll(".nav-pill").forEach((p) => {
        const active = p === pill;
        p.classList.toggle("active", active);
        if (active) p.setAttribute("aria-current", "page");
        else p.removeAttribute("aria-current");
      });
      const titles = {
        all: "All notebooks",
        notebooks: "All notebooks",
        discover: "Discover notebooks",
        collections: "Collections",
      };
      $("section-heading").textContent = titles[appState.activeNav] || "All notebooks";
      renderNotebooks();
    });
  });

  $("home-search").addEventListener("input", (e) => {
    appState.searchQuery = e.target.value;
    renderNotebooks();
  });

  $("sort-btn").addEventListener("click", () => {
    const order = ["recent", "name", "sources"];
    const next = order[(order.indexOf(appState.sortMode) + 1) % order.length];
    appState.sortMode = next;
    $("sort-label").textContent =
      next === "recent" ? "Sort by" : next === "name" ? "Sort: Name" : "Sort: Sources";
    renderNotebooks();
  });

  $("view-grid-btn").addEventListener("click", () => {
    appState.viewMode = "grid";
    $("view-grid-btn").classList.add("active");
    $("view-list-btn").classList.remove("active");
    renderNotebooks();
  });

  $("view-list-btn").addEventListener("click", () => {
    appState.viewMode = "list";
    $("view-list-btn").classList.add("active");
    $("view-grid-btn").classList.remove("active");
    renderNotebooks();
  });

  const openNewNotebookModal = () => {
    $("new-notebook-modal").classList.remove("hidden");
    $("new-nb-name").focus();
  };

  $("new-notebook-btn").addEventListener("click", openNewNotebookModal);
  $("ws-create-notebook-btn").addEventListener("click", openNewNotebookModal);

  const openSettings = () => {
    $("settings-modal").classList.remove("hidden");
    checkBackend();
  };
  $("settings-btn").addEventListener("click", openSettings);
  $("ws-settings-btn").addEventListener("click", openSettings);

  document.querySelectorAll(".close-modal-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      $(btn.dataset.close).classList.add("hidden");
    });
  });

  $("new-notebook-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = $("new-nb-name").value.trim();
    const theme = $("new-nb-theme").value;
    if (!title) return;

    if (!invoke || !appState.backendOnline) {
      alert("Backend is offline. Start FastAPI (8000) to create a notebook in the database.");
      return;
    }

    const submitBtn = $("new-notebook-form").querySelector('button[type="submit"]');
    const origText = submitBtn.textContent;
    submitBtn.disabled = true;
    submitBtn.textContent = "Creating...";

    try {
      const created = await invoke("create_notebook_backend", {
        baseUrl: appState.backendUrl,
        title,
      });

      const nb = {
        id: `nb-${created.notebook_id}`,
        notebookId: created.notebook_id,
        appId: null,
        title: created.title,
        date: "Today",
        sourcesCount: 0,
        theme,
        icon: ICONS_BY_THEME[theme] || "bot",
        sources: [],
        messages: [],
        appSpec: null,
        runtimeState: {},
        fieldVersions: {},
        hiddenComponents: [],
        canvasHtml: "",
      };

      appState.notebooks.unshift(nb);
      $("new-nb-name").value = "";
      $("new-notebook-modal").classList.add("hidden");
      renderNotebooks();
      openNotebook(nb.id);
    } catch (err) {
      alert(`Could not create notebook: ${err}`);
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = origText;
    }
  });

  $("backend-url-input").addEventListener("change", (e) => {
    appState.backendUrl = e.target.value.trim() || "http://127.0.0.1:8000";
  });

  $("check-backend-btn").addEventListener("click", checkBackend);
  $("back-home-btn").addEventListener("click", () => showScreen("screen-home"));
  $("ws-exit-btn").addEventListener("click", () => showScreen("screen-home"));

  $("select-all-checkbox").addEventListener("change", (e) => {
    const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
    if (!nb) return;
    nb.sources.forEach((s) => {
      s.checked = e.target.checked;
    });
    renderWorkspace(nb);
  });

  $("create-note-btn").addEventListener("click", () => {
    const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
    if (!nb) return;
    nb.appSpec = null;
    nb.canvasHtml = `<strong>Note</strong><p style="margin-top:6px;color:#5c6659;">Created in ${nb.title}.</p>`;
    renderCanvas(nb);
  });

  document.querySelectorAll(".studio-tile").forEach((tile) => {
    tile.addEventListener("click", async () => {
      const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
      if (!nb) return;
      const tool = tile.dataset.tool;

      if (!invoke || !appState.backendOnline) {
        $("chat-error").textContent = "Backend is offline. Start FastAPI (8000) and A2A (8001) to generate Studio outputs.";
        $("chat-error").classList.remove("hidden");
        return;
      }

      if (appState.busy) return;
      appState.busy = true;
      $("chat-send-btn").disabled = true;
      $("chat-error").classList.add("hidden");
      renderWorkspace(nb);

      try {
        await runAgentIntoNotebook(nb, `Create a compact interactive ${tool} for "${nb.title}".`, true);
        appState.busy = false;
        renderWorkspace(nb);
      } catch (err) {
        appState.busy = false;
        renderWorkspace(nb);
        $("chat-error").textContent = String(err);
        $("chat-error").classList.remove("hidden");
      } finally {
        appState.busy = false;
        $("chat-send-btn").disabled = false;
      }
    });
  });

  $("chat-form").addEventListener("submit", handleChatSubmit);

  $("voice-toggle-btn").addEventListener("click", () => {
    appState.voiceEnabled = !appState.voiceEnabled;
    $("voice-toggle-btn").classList.toggle("active", appState.voiceEnabled);
    $("voice-toggle-btn").setAttribute("aria-pressed", String(appState.voiceEnabled));
    $("voice-toggle-label").textContent = appState.voiceEnabled ? "Voice: On" : "Voice: Off";
    if (!appState.voiceEnabled) {
      stopSpeaking();
    }
  });

  const encodeWavBase64 = (samples, sampleRate) => {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const writeStr = (offset, str) => {
      for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, samples.length * 2, true);
    let offset = 44;
    for (let i = 0; i < samples.length; i += 1) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
    const bytes = new Uint8Array(buffer);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 1) binary += String.fromCharCode(bytes[i]);
    return btoa(binary);
  };

  $("mic-btn").addEventListener("click", async () => {
    if (appState.busy) return;
    const micBtn = $("mic-btn");
    const input = $("chat-input");
    const origPlaceholder = "Ask a question or create something";
    $("chat-error").classList.add("hidden");
    stopSpeaking();

    // Second click: stop recording & transcribe
    if (appState.listening && appState.recorder) {
      const { stream, ctx, processor, source, chunks, sampleRate } = appState.recorder;
      appState.recorder = null;
      appState.listening = false;
      micBtn.classList.remove("listening");
      micBtn.disabled = true;
      input.placeholder = "Transcribing speech...";

      try {
        processor.disconnect();
        source.disconnect();
        stream.getTracks().forEach((t) => t.stop());
        await ctx.close();

        const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
        const merged = new Float32Array(totalLen);
        let pos = 0;
        for (const chunk of chunks) {
          merged.set(chunk, pos);
          pos += chunk.length;
        }
        const audioBase64 = encodeWavBase64(merged, sampleRate);
        let text = "";
        if (appState.backendOnline) {
          const res = await invoke("transcribe_audio_aws", {
            baseUrl: appState.backendUrl,
            audioBase64,
          });
          text = res?.text || "";
        } else {
          text = await invoke("transcribe_wav", { audioBase64 });
        }
        if (text) {
          input.value = text;
          $("chat-form").requestSubmit();
        }
      } catch (err) {
        $("chat-error").textContent = String(err);
        $("chat-error").classList.remove("hidden");
      } finally {
        micBtn.disabled = false;
        input.placeholder = origPlaceholder;
      }
      return;
    }

    if (!invoke) {
      $("chat-error").textContent = "Microphone requires Tauri desktop runtime.";
      $("chat-error").classList.remove("hidden");
      return;
    }

    // First click: start recording until user clicks mic again
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx({ sampleRate: 16000 });
      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      const chunks = [];
      processor.onaudioprocess = (e) => {
        chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      };
      source.connect(processor);
      processor.connect(ctx.destination);

      appState.recorder = { stream, ctx, processor, source, chunks, sampleRate: ctx.sampleRate };
      appState.listening = true;
      micBtn.classList.add("listening");
      input.placeholder = "Recording... click mic again to send";
    } catch (err) {
      $("chat-error").textContent = `Microphone permission/device error: ${err}`;
      $("chat-error").classList.remove("hidden");
    }
  });

  // ==================== ADD SOURCES MODAL (NOTEBOOKLM STYLE) ====================
  const switchSourceTab = (tabName) => {
    document.querySelectorAll(".source-tab").forEach((t) => {
      const active = t.dataset.srcTab === tabName;
      t.classList.toggle("active", active);
      t.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".src-pane").forEach((p) => {
      p.classList.toggle("active", p.id === `src-pane-${tabName}`);
    });
    $("add-source-error").classList.add("hidden");
  };

  const openAddSourcesModal = (defaultTab = "file") => {
    const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
    if (!nb) return;
    switchSourceTab(defaultTab);
    $("add-sources-modal").classList.remove("hidden");
  };

  $("add-source-btn").addEventListener("click", () => openAddSourcesModal("file"));
  $("web-research-go").addEventListener("click", () => openAddSourcesModal("url"));

  document.querySelectorAll(".source-tab").forEach((tab) => {
    tab.addEventListener("click", () => switchSourceTab(tab.dataset.srcTab));
  });

  const pushSourceToNotebook = (nb, srcObj) => {
    nb.sources.push({
      id: srcObj.source_id,
      title: srcObj.name,
      kind: srcObj.source_type === "web" ? "link" : srcObj.source_type === "pdf" ? "pdf" : "doc",
      checked: true,
    });
    nb.sourcesCount = nb.sources.length;
    renderWorkspace(nb);
    renderNotebooks();
  };

  const ensureOnlineNotebook = async (nb) => {
    if (!invoke || !appState.backendOnline) {
      throw new Error("Backend is offline. Start FastAPI (8000) first.");
    }
    if (!nb.notebookId) {
      const created = await invoke("create_notebook_backend", {
        baseUrl: appState.backendUrl,
        title: nb.title,
      });
      nb.notebookId = created.notebook_id;
    }
  };

  const handleFilesUpload = async (fileList) => {
    const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
    if (!nb || !fileList?.length) return;
    $("add-source-error").classList.add("hidden");
    const dropTitle = $("file-dropzone").querySelector(".dropzone-title");
    const origTitle = dropTitle.textContent;
    dropTitle.textContent = "Uploading & indexing into AWS Knowledge Base...";
    try {
      await ensureOnlineNotebook(nb);
      for (const file of fileList) {
        const buffer = await file.arrayBuffer();
        const bytes = new Uint8Array(buffer);
        let binary = "";
        for (let i = 0; i < bytes.length; i += 1) {
          binary += String.fromCharCode(bytes[i]);
        }
        const contentBase64 = btoa(binary);
        const created = await invoke("add_local_file_source", {
          baseUrl: appState.backendUrl,
          notebookId: nb.notebookId,
          filename: file.name,
          contentBase64,
        });
        pushSourceToNotebook(nb, created);
      }
      $("add-sources-modal").classList.add("hidden");
    } catch (err) {
      $("add-source-error").textContent = String(err);
      $("add-source-error").classList.remove("hidden");
    } finally {
      dropTitle.textContent = origTitle;
    }
  };

  $("source-file-input").addEventListener("change", (e) => {
    handleFilesUpload(e.target.files);
    e.target.value = "";
  });

  const dropzone = $("file-dropzone");
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    handleFilesUpload(e.dataTransfer?.files);
  });

  $("src-pane-url").addEventListener("submit", async (e) => {
    e.preventDefault();
    const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
    if (!nb) return;
    const url = $("source-url-input").value.trim();
    const title = $("source-url-title").value.trim() || null;
    if (!url) return;
    $("add-source-error").classList.add("hidden");
    const btn = $("src-pane-url").querySelector('button[type="submit"]');
    const origText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Fetching & indexing...";
    try {
      await ensureOnlineNotebook(nb);
      const created = await invoke("add_local_url_source", {
        baseUrl: appState.backendUrl,
        notebookId: nb.notebookId,
        url,
        title,
      });
      pushSourceToNotebook(nb, created);
      $("source-url-input").value = "";
      $("source-url-title").value = "";
      $("add-sources-modal").classList.add("hidden");
    } catch (err) {
      $("add-source-error").textContent = String(err);
      $("add-source-error").classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  });

  $("src-pane-text").addEventListener("submit", async (e) => {
    e.preventDefault();
    const nb = appState.notebooks.find((item) => item.id === appState.activeNotebookId);
    if (!nb) return;
    const title = $("source-text-title").value.trim();
    const content = $("source-text-content").value.trim();
    if (!title || !content) return;
    $("add-source-error").classList.add("hidden");
    const btn = $("src-pane-text").querySelector('button[type="submit"]');
    const origText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Indexing...";
    try {
      await ensureOnlineNotebook(nb);
      const created = await invoke("add_local_text_source", {
        baseUrl: appState.backendUrl,
        notebookId: nb.notebookId,
        title,
        content,
      });
      pushSourceToNotebook(nb, created);
      $("source-text-title").value = "";
      $("source-text-content").value = "";
      $("add-sources-modal").classList.add("hidden");
    } catch (err) {
      $("add-source-error").textContent = String(err);
      $("add-source-error").classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  });
});
