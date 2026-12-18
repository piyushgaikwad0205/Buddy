const invoke = window.__TAURI__?.core?.invoke;

const state = {
  mode: "compiler",
  currentSpec: null,
  rawPayload: null,
  runtimeState: {},
  hiddenComponents: new Set(),
  history: [],
  busy: false,
};

const els = {};

function $(id) {
  return document.getElementById(id);
}

function setStatus(kind, label) {
  els.statusPill.className = `status-pill status-${kind}`;
  els.statusText.textContent = label;
}

function showError(message) {
  if (!message) {
    els.errorBanner.textContent = "";
    els.errorBanner.classList.add("hidden");
    return;
  }
  els.errorBanner.textContent = message;
  els.errorBanner.classList.remove("hidden");
}

function getBaseUrl() {
  return els.backendUrl.value.trim() || "http://127.0.0.1:8000";
}

async function checkHealth() {
  if (!invoke) {
    setStatus("offline", "Tauri IPC unavailable");
    showError("Tauri runtime was not detected. Launch via `npm --prefix frontend run tauri dev`.");
    return;
  }

  setStatus("unknown", "Checking...");
  try {
    const res = await invoke("check_backend_health", { baseUrl: getBaseUrl() });
    if (res.healthy) {
      setStatus("online", "Backend Online");
      els.metaProvider.textContent = res.inference_provider || "Amazon Bedrock";
      els.metaModel.textContent = res.bedrock_model_id || "—";
      els.metaRegion.textContent = res.aws_region || "—";
      showError("");
    }
  } catch (err) {
    setStatus("offline", "Backend Offline");
    els.metaProvider.textContent = "—";
    els.metaModel.textContent = "—";
    els.metaRegion.textContent = "—";
    showError(
      `${err}. Start the backend with:\n1) .\\.venv\\Scripts\\python.exe -m uvicorn backend.a2a.server:app --port 8001\n2) .\\.venv\\Scripts\\python.exe -m uvicorn backend.main:app --reload`
    );
  }
}

function extractAppSpec(payload) {
  if (!payload || typeof payload !== "object") return null;
  if (Array.isArray(payload.components) && Array.isArray(payload.layout)) {
    return payload;
  }
  if (payload.app_spec && Array.isArray(payload.app_spec.components)) {
    return payload.app_spec;
  }
  if (payload.result && Array.isArray(payload.result.components)) {
    return payload.result;
  }
  return null;
}

function initRuntimeState(spec) {
  const next = {};
  const fields = spec?.state?.fields || [];
  for (const field of fields) {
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
  }
  state.runtimeState = next;
  state.hiddenComponents = new Set();
  updateStateInspector();
}

function updateStateInspector() {
  els.stateJson.textContent = JSON.stringify(state.runtimeState, null, 2);
}

function resolveActionValue(action, eventValue) {
  if (action.value !== undefined && action.value !== null) {
    if (typeof action.value === "string" && action.value.startsWith("$state.")) {
      const refPath = action.value.slice("$state.".length);
      return state.runtimeState[refPath];
    }
    return action.value;
  }
  return eventValue;
}

function runActionsForComponent(spec, componentId, eventType, eventValue) {
  const actions = (spec.actions || []).filter(
    (a) => a.component_id === componentId && a.event === eventType
  );
  if (!actions.length) return;

  for (const action of actions) {
    const targetPath = action.state_path;
    switch (action.operation) {
      case "set_state":
        if (targetPath) {
          state.runtimeState[targetPath] = resolveActionValue(action, eventValue);
        }
        break;
      case "toggle_state":
        if (targetPath) {
          state.runtimeState[targetPath] = !Boolean(state.runtimeState[targetPath]);
        }
        break;
      case "append_item":
        if (targetPath) {
          const list = Array.isArray(state.runtimeState[targetPath])
            ? state.runtimeState[targetPath]
            : [];
          const val = resolveActionValue(action, eventValue);
          if (val !== undefined && val !== "") {
            list.push(val);
            state.runtimeState[targetPath] = list;
          }
        }
        break;
      case "remove_item":
        if (targetPath && Array.isArray(state.runtimeState[targetPath])) {
          const val = resolveActionValue(action, eventValue);
          if (typeof val === "number") {
            state.runtimeState[targetPath].splice(val, 1);
          } else {
            state.runtimeState[targetPath] = state.runtimeState[targetPath].filter(
              (item) => item !== val
            );
          }
        }
        break;
      case "show":
        if (action.target_component_id) {
          state.hiddenComponents.delete(action.target_component_id);
        }
        break;
      case "hide":
        if (action.target_component_id) {
          state.hiddenComponents.add(action.target_component_id);
        }
        break;
      default:
        break;
    }
  }

  updateStateInspector();
  renderPreview();
}

function renderComponentNode(spec, compMap, childrenByParent, node) {
  if (state.hiddenComponents.has(node.component_id)) {
    return null;
  }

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
          runActionsForComponent(spec, comp.id, "submit");
        });
      }
      for (const child of childNodes) {
        const childEl = renderComponentNode(spec, compMap, childrenByParent, child);
        if (childEl) el.appendChild(childEl);
      }
      return el;
    }
    case "heading": {
      const el = document.createElement("h2");
      el.className = "spec-heading";
      el.textContent = props.text || props.label || comp.name;
      return el;
    }
    case "text": {
      const el = document.createElement("p");
      el.className = "spec-text";
      const boundPath = props.state_path || props.bind;
      if (boundPath && state.runtimeState[boundPath] !== undefined) {
        el.textContent = String(state.runtimeState[boundPath]);
      } else {
        el.textContent = props.text || props.label || comp.name;
      }
      return el;
    }
    case "input":
    case "textarea": {
      const el = document.createElement(comp.type === "textarea" ? "textarea" : "input");
      el.className = comp.type === "textarea" ? "spec-textarea" : "spec-input";
      if (comp.type === "input") el.type = props.input_type || "text";
      el.placeholder = props.placeholder || comp.name;
      const boundPath = props.state_path || props.bind;
      if (boundPath && state.runtimeState[boundPath] !== undefined) {
        el.value = String(state.runtimeState[boundPath]);
      }
      el.addEventListener("input", (e) => {
        if (boundPath) {
          state.runtimeState[boundPath] = e.target.value;
          updateStateInspector();
        }
        runActionsForComponent(spec, comp.id, "input", e.target.value);
      });
      return el;
    }
    case "checkbox": {
      const label = document.createElement("label");
      label.className = "spec-checkbox-label";
      const input = document.createElement("input");
      input.type = "checkbox";
      const boundPath = props.state_path || props.bind;
      if (boundPath) input.checked = Boolean(state.runtimeState[boundPath]);
      input.addEventListener("change", (e) => {
        if (boundPath) {
          state.runtimeState[boundPath] = e.target.checked;
          updateStateInspector();
        }
        runActionsForComponent(spec, comp.id, "toggle", e.target.checked);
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
        const optionEl = document.createElement("option");
        optionEl.value = String(opt);
        optionEl.textContent = String(opt);
        select.appendChild(optionEl);
      }
      const boundPath = props.state_path || props.bind;
      if (boundPath && state.runtimeState[boundPath] !== undefined) {
        select.value = String(state.runtimeState[boundPath]);
      }
      select.addEventListener("change", (e) => {
        if (boundPath) {
          state.runtimeState[boundPath] = e.target.value;
          updateStateInspector();
        }
        runActionsForComponent(spec, comp.id, "change", e.target.value);
      });
      return select;
    }
    case "button": {
      const btn = document.createElement("button");
      btn.type = props.submit ? "submit" : "button";
      btn.className = "spec-button";
      btn.textContent = props.label || props.text || comp.name;
      btn.addEventListener("click", () => {
        runActionsForComponent(spec, comp.id, "click");
      });
      return btn;
    }
    case "list": {
      const ul = document.createElement("ul");
      ul.className = "spec-list";
      const boundPath = props.state_path || props.items_path || props.bind;
      if (boundPath && Array.isArray(state.runtimeState[boundPath])) {
        for (const item of state.runtimeState[boundPath]) {
          const li = document.createElement("li");
          li.className = "spec-list-item";
          li.textContent = typeof item === "object" ? JSON.stringify(item) : String(item);
          ul.appendChild(li);
        }
      }
      for (const child of childNodes) {
        const childEl = renderComponentNode(spec, compMap, childrenByParent, child);
        if (childEl) ul.appendChild(childEl);
      }
      return ul;
    }
    case "list_item": {
      const li = document.createElement("li");
      li.className = "spec-list-item";
      li.textContent = props.text || props.label || comp.name;
      return li;
    }
    default: {
      const div = document.createElement("div");
      div.className = "spec-text";
      div.textContent = `${comp.name} (${comp.type})`;
      return div;
    }
  }
}

function renderPreview() {
  const spec = state.currentSpec;
  els.previewStage.innerHTML = "";

  if (!spec) {
    els.specMetaBadge.textContent = "Idle";
    els.previewStage.innerHTML = `
      <div class="empty-state">
        <h3>No AppSpec to preview</h3>
        <p>The response did not contain a renderable AppSpec. Inspect the AppSpec JSON tab for details.</p>
      </div>`;
    return;
  }

  const compMap = new Map((spec.components || []).map((c) => [c.id, c]));
  const childrenByParent = new Map();
  const roots = [];

  for (const node of spec.layout || []) {
    if (!node.parent_id) {
      roots.push(node);
    } else {
      const list = childrenByParent.get(node.parent_id) || [];
      list.push(node);
      childrenByParent.set(node.parent_id, list);
    }
  }

  for (const root of roots) {
    const el = renderComponentNode(spec, compMap, childrenByParent, root);
    if (el) els.previewStage.appendChild(el);
  }

  els.specMetaBadge.textContent = `${spec.components?.length || 0} nodes`;
}

function applyPayload(payload) {
  state.rawPayload = payload;
  state.currentSpec = extractAppSpec(payload);
  els.rawJson.textContent = JSON.stringify(payload, null, 2);
  els.copyJsonBtn.disabled = false;
  els.resetStateBtn.disabled = !state.currentSpec;

  if (state.currentSpec) {
    initRuntimeState(state.currentSpec);
  } else {
    state.runtimeState = {};
    updateStateInspector();
  }
  renderPreview();
}

function renderHistory() {
  els.historyList.innerHTML = "";
  if (!state.history.length) {
    els.historyList.innerHTML = '<li class="history-empty">No runs yet.</li>';
    return;
  }

  for (const entry of state.history) {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "history-item";
    const title = document.createElement("span");
    title.textContent = entry.prompt.length > 62 ? `${entry.prompt.slice(0, 62)}...` : entry.prompt;
    const meta = document.createElement("span");
    meta.className = "history-item-meta";
    meta.textContent = `${entry.mode} · ${entry.time}`;
    btn.append(title, meta);
    btn.addEventListener("click", () => {
      els.promptInput.value = entry.prompt;
      applyPayload(entry.payload);
    });
    li.appendChild(btn);
    els.historyList.appendChild(li);
  }
}

async function handleGenerate(e) {
  e.preventDefault();
  if (state.busy) return;
  if (!invoke) {
    showError("Tauri IPC is unavailable.");
    return;
  }

  const prompt = els.promptInput.value.trim();
  if (!prompt) return;

  state.busy = true;
  els.generateBtn.disabled = true;
  els.generateBtnLabel.textContent = "Compiling...";
  showError("");

  try {
    const command = state.mode === "orchestrator" ? "execute_orchestrator" : "generate_app_spec";
    const payload = await invoke(command, {
      baseUrl: getBaseUrl(),
      prompt,
    });
    applyPayload(payload);
    state.history.unshift({
      prompt,
      mode: state.mode,
      time: new Date().toLocaleTimeString(),
      payload,
    });
    state.history = state.history.slice(0, 8);
    renderHistory();
  } catch (err) {
    showError(String(err));
  } finally {
    state.busy = false;
    els.generateBtn.disabled = false;
    els.generateBtnLabel.textContent =
      state.mode === "orchestrator" ? "Run Orchestrator" : "Compile AppSpec";
  }
}

window.addEventListener("DOMContentLoaded", () => {
  els.backendUrl = $("backend-url");
  els.checkHealthBtn = $("check-health-btn");
  els.statusPill = $("status-pill");
  els.statusText = $("status-text");
  els.promptForm = $("prompt-form");
  els.promptInput = $("prompt-input");
  els.generateBtn = $("generate-btn");
  els.generateBtnLabel = $("generate-btn-label");
  els.errorBanner = $("error-banner");
  els.metaProvider = $("meta-provider");
  els.metaModel = $("meta-model");
  els.metaRegion = $("meta-region");
  els.historyList = $("history-list");
  els.clearHistoryBtn = $("clear-history-btn");
  els.previewStage = $("preview-stage");
  els.stateJson = $("state-json");
  els.rawJson = $("raw-json");
  els.specMetaBadge = $("spec-meta-badge");
  els.resetStateBtn = $("reset-state-btn");
  els.copyJsonBtn = $("copy-json-btn");
  els.tabPreview = $("tab-preview");
  els.tabJson = $("tab-json");
  els.viewPreview = $("view-preview");
  els.viewJson = $("view-json");

  els.checkHealthBtn.addEventListener("click", checkHealth);
  els.promptForm.addEventListener("submit", handleGenerate);

  els.promptInput.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      els.promptForm.requestSubmit();
    }
  });

  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mode = btn.dataset.mode;
      document.querySelectorAll(".mode-btn").forEach((b) => {
        const active = b === btn;
        b.classList.toggle("active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      els.generateBtnLabel.textContent =
        state.mode === "orchestrator" ? "Run Orchestrator" : "Compile AppSpec";
    });
  });

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      els.promptInput.value = chip.dataset.prompt || "";
      els.promptInput.focus();
    });
  });

  els.clearHistoryBtn.addEventListener("click", () => {
    state.history = [];
    renderHistory();
  });

  els.resetStateBtn.addEventListener("click", () => {
    if (state.currentSpec) {
      initRuntimeState(state.currentSpec);
      renderPreview();
    }
  });

  els.copyJsonBtn.addEventListener("click", async () => {
    if (!state.rawPayload) return;
    await navigator.clipboard.writeText(JSON.stringify(state.rawPayload, null, 2));
    const original = els.copyJsonBtn.textContent;
    els.copyJsonBtn.textContent = "Copied";
    setTimeout(() => {
      els.copyJsonBtn.textContent = original;
    }, 1500);
  });

  const switchTab = (target) => {
    const isPreview = target === "preview";
    els.tabPreview.classList.toggle("active", isPreview);
    els.tabPreview.setAttribute("aria-selected", String(isPreview));
    els.viewPreview.classList.toggle("active", isPreview);

    els.tabJson.classList.toggle("active", !isPreview);
    els.tabJson.setAttribute("aria-selected", String(!isPreview));
    els.viewJson.classList.toggle("active", !isPreview);
  };

  els.tabPreview.addEventListener("click", () => switchTab("preview"));
  els.tabJson.addEventListener("click", () => switchTab("json"));

  checkHealth();
});
