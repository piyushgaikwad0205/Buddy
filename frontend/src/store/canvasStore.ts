import { create } from "zustand";
import type { AppSpec, JSONValue } from "../types/appSpec";
import type { MutationOperation } from "../canvas/api/canvasApi";
import { applyMutationPatch } from "../canvas/mutations/mutationEngine";

export interface CanvasAiMessage {
  id: string;
  role: "user" | "assistant" | "error";
  text: string;
  summary?: string;
  opsCount?: number;
}

export interface PendingMutationProposal {
  id: string;
  instruction: string;
  baseVersion: number;
  summary: string;
  explanation: string;
  changes: string[];
  suggestions: string[];
  operations: MutationOperation[];
}

export type EditorMode = "edit" | "preview";
export type ViewportSize = "desktop" | "tablet" | "mobile";
export type SaveStatus = "saved" | "saving" | "unsaved" | "error";
export type LeftSidebarTab = "tree" | "components" | "pages";
export type AppView = "notebooks" | "canvas";

export interface CanvasState {
  activeView: AppView;
  appId: string | null;
  appName: string;
  appSpec: AppSpec | null;
  appVersion: number;
  stateVersion: number;
  runtimeState: Record<string, JSONValue>;
  fieldVersions: Record<string, number>;
  hiddenComponents: string[];
  saveStatus: SaveStatus;
  mode: EditorMode;
  viewport: ViewportSize;
  zoom: number;
  selectedComponentId: string | null;
  hoveredComponentId: string | null;
  leftTab: LeftSidebarTab;
  componentSearch: string;
  activePage: string;
  isLoading: boolean;
  error: string | null;
  canUndo: boolean;
  canRedo: boolean;
  pastSpecs: AppSpec[];
  futureSpecs: AppSpec[];

  setActiveView: (view: AppView) => void;
  setMode: (mode: EditorMode) => void;
  setViewport: (viewport: ViewportSize) => void;
  setZoom: (zoom: number) => void;
  selectComponent: (id: string | null) => void;
  hoverComponent: (id: string | null) => void;
  setLeftTab: (tab: LeftSidebarTab) => void;
  setComponentSearch: (query: string) => void;
  setActivePage: (page: string) => void;
  setSaveStatus: (status: SaveStatus) => void;
  setLoading: (loading: boolean) => void;
  setError: (error: string | null) => void;
  loadAppSpec: (appId: string | null, spec: AppSpec, version?: number) => void;
  setStateValue: (path: string, value: JSONValue) => void;
  triggerAction: (componentId: string, event: string, eventValue?: JSONValue) => void;
  updateComponentProperty: (componentId: string, key: string, value: JSONValue) => void;
  aiChatMessages: CanvasAiMessage[];
  pendingMutation: PendingMutationProposal | null;
  addAiChatMessage: (msg: Omit<CanvasAiMessage, "id">) => void;
  proposeAiMutation: (proposal: Omit<PendingMutationProposal, "id">) => void;
  approvePendingMutation: () => void;
  rejectPendingMutation: () => void;
  applyAiMutationPatch: (
    baseVersion: number,
    operations: MutationOperation[],
    summary: string
  ) => void;
  undo: () => void;
  redo: () => void;
  clearApp: () => void;
}

function initRuntimeValues(spec: AppSpec): Record<string, JSONValue> {
  const next: Record<string, JSONValue> = {};
  for (const field of spec.state?.fields || []) {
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
  return next;
}

export const useCanvasStore = create<CanvasState>((set, get) => ({
  activeView: "notebooks",
  appId: null,
  appName: "Untitled Micro-App",
  appSpec: null,
  appVersion: 0,
  stateVersion: 0,
  runtimeState: {},
  fieldVersions: {},
  hiddenComponents: [],
  saveStatus: "saved",
  mode: "preview",
  viewport: "desktop",
  zoom: 100,
  selectedComponentId: null,
  hoveredComponentId: null,
  leftTab: "tree",
  componentSearch: "",
  activePage: "main",
  isLoading: false,
  error: null,
  canUndo: false,
  canRedo: false,
  pastSpecs: [],
  aiChatMessages: [],
  pendingMutation: null,
  futureSpecs: [],

  setActiveView: (activeView) => set({ activeView }),
  setMode: (mode) => set({ mode }),
  setViewport: (viewport) => set({ viewport }),
  setZoom: (zoom) => set({ zoom: Math.min(150, Math.max(50, zoom)) }),
  selectComponent: (selectedComponentId) => set({ selectedComponentId }),
  hoverComponent: (hoveredComponentId) => set({ hoveredComponentId }),
  setLeftTab: (leftTab) => set({ leftTab }),
  setComponentSearch: (componentSearch) => set({ componentSearch }),
  setActivePage: (activePage) => set({ activePage }),
  setSaveStatus: (saveStatus) => set({ saveStatus }),
  setLoading: (isLoading) => set({ isLoading }),
  setError: (error) => set({ error }),

  loadAppSpec: (appId, appSpec, version = 1) =>
    set({
      appId,
      appSpec,
      appName: appSpec.title || "Compiled Micro-App",
      appVersion: version,
      runtimeState: initRuntimeValues(appSpec),
      fieldVersions: {},
      hiddenComponents: [],
      selectedComponentId: null,
      mode: "preview",
      error: null,
      saveStatus: "saved",
      pastSpecs: [],
      futureSpecs: [],
      canUndo: false,
      canRedo: false,
    }),

  setStateValue: (path, value) =>
    set((state) => ({
      runtimeState: { ...state.runtimeState, [path]: value },
      stateVersion: state.stateVersion + 1,
    })),

  triggerAction: (componentId, event, eventValue) => {
    const state = get();
    const spec = state.appSpec;
    if (!spec) return;

    const actions = (spec.actions || []).filter(
      (a) => a.component_id === componentId && a.event === event
    );
    if (!actions.length) return;

    const nextRuntime = { ...state.runtimeState };
    let nextHidden = [...state.hiddenComponents];

    for (const action of actions) {
      const path = action.state_path;
      const resolveVal = () => {
        if (action.value !== undefined && action.value !== null) {
          if (typeof action.value === "string" && action.value.startsWith("$state.")) {
            return nextRuntime[action.value.slice("$state.".length)] ?? null;
          }
          return action.value;
        }
        return eventValue ?? null;
      };

      switch (action.operation) {
        case "set_state":
          if (path) nextRuntime[path] = resolveVal();
          break;
        case "toggle_state":
          if (path) nextRuntime[path] = !Boolean(nextRuntime[path]);
          break;
        case "append_item":
          if (path) {
            const list = Array.isArray(nextRuntime[path]) ? [...nextRuntime[path]] : [];
            const val = resolveVal();
            if (val !== null && val !== "") {
              list.push(val);
              nextRuntime[path] = list;
            }
          }
          break;
        case "remove_item":
          if (path && Array.isArray(nextRuntime[path])) {
            const val = resolveVal();
            if (typeof val === "number") {
              const list = [...nextRuntime[path]];
              list.splice(val, 1);
              nextRuntime[path] = list;
            } else {
              nextRuntime[path] = nextRuntime[path].filter((item) => item !== val);
            }
          }
          break;
        case "show":
          if (action.target_component_id) {
            nextHidden = nextHidden.filter((id) => id !== action.target_component_id);
          }
          break;
        case "hide":
          if (action.target_component_id && !nextHidden.includes(action.target_component_id)) {
            nextHidden.push(action.target_component_id);
          }
          break;
        default:
          break;
      }
    }

    set({
      runtimeState: nextRuntime,
      hiddenComponents: nextHidden,
      stateVersion: state.stateVersion + 1,
    });
  },

  updateComponentProperty: (componentId, key, value) =>
    set((state) => {
      if (!state.appSpec) return state;
      const nextSpec: AppSpec = {
        ...state.appSpec,
        component_definitions: state.appSpec.component_definitions.map((def) =>
          def.id === componentId
            ? { ...def, properties: { ...def.properties, [key]: value } }
            : def
        ),
      };
      const past = [...state.pastSpecs, state.appSpec].slice(-25);
      return {
        appSpec: nextSpec,
        appVersion: state.appVersion + 1,
        pastSpecs: past,
        futureSpecs: [],
        canUndo: true,
        canRedo: false,
        saveStatus: "unsaved",
      };
    }),

  addAiChatMessage: (msg) =>
    set((state) => ({
      aiChatMessages: [
        ...state.aiChatMessages,
        { ...msg, id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}` },
      ],
    })),

  proposeAiMutation: (proposal) =>
    set({
      pendingMutation: {
        ...proposal,
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      },
    }),

  approvePendingMutation: () => {
    const pending = get().pendingMutation;
    if (!pending) return;
    set({ pendingMutation: null });
    get().applyAiMutationPatch(pending.baseVersion, pending.operations, pending.summary);
  },

  rejectPendingMutation: () =>
    set((state) => {
      if (!state.pendingMutation) return state;
      return {
        pendingMutation: null,
        aiChatMessages: [
          ...state.aiChatMessages,
          {
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            role: "assistant",
            text: `Cancelled proposed change: "${state.pendingMutation.summary}". No changes were applied.`,
          },
        ],
      };
    }),

  applyAiMutationPatch: (baseVersion, operations, summary) => {
    const state = get();
    if (!state.appSpec) {
      throw new Error("No active AppSpec to mutate.");
    }
    const result = applyMutationPatch(
      state.appId,
      baseVersion,
      state.appSpec,
      {
        appId: state.appId || "local",
        baseVersion,
        operations,
      }
    );
    const past = [...state.pastSpecs, state.appSpec].slice(-25);
    set({
      appSpec: result.appSpec,
      appVersion: result.version,
      runtimeState: {
        ...state.runtimeState,
        ...((result.addedStateValues || {}) as Record<string, JSONValue>),
      },
      pastSpecs: past,
      futureSpecs: [],
      canUndo: true,
      canRedo: false,
      saveStatus: "unsaved",
      aiChatMessages: [
        ...state.aiChatMessages,
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          role: "assistant",
          text: summary,
          summary,
          opsCount: result.appliedCount,
        },
      ],
    });
  },

  undo: () =>
    set((state) => {
      if (!state.pastSpecs.length || !state.appSpec) return state;
      const previous = state.pastSpecs[state.pastSpecs.length - 1];
      return {
        appSpec: previous,
        appVersion: Math.max(0, state.appVersion - 1),
        pastSpecs: state.pastSpecs.slice(0, -1),
        futureSpecs: [state.appSpec, ...state.futureSpecs],
        canUndo: state.pastSpecs.length - 1 > 0,
        canRedo: true,
        saveStatus: "unsaved",
      };
    }),

  redo: () =>
    set((state) => {
      if (!state.futureSpecs.length || !state.appSpec) return state;
      const next = state.futureSpecs[0];
      return {
        appSpec: next,
        appVersion: state.appVersion + 1,
        pastSpecs: [...state.pastSpecs, state.appSpec],
        futureSpecs: state.futureSpecs.slice(1),
        canUndo: true,
        canRedo: state.futureSpecs.length - 1 > 0,
        saveStatus: "unsaved",
      };
    }),

  clearApp: () =>
    set({
      appId: null,
      appName: "Untitled Micro-App",
      appSpec: null,
      appVersion: 0,
      stateVersion: 0,
      runtimeState: {},
      fieldVersions: {},
      hiddenComponents: [],
      selectedComponentId: null,
      hoveredComponentId: null,
      error: null,
      pastSpecs: [],
      futureSpecs: [],
      canUndo: false,
      canRedo: false,
    }),
}));
