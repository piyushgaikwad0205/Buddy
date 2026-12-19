import type {
  ActionDefinition,
  AppSpec,
  ComponentDefinition,
  JSONValue,
  MutationSnapshot,
  StateField,
} from "../../types/appSpec";

export interface StatePatch {
  path: string;
  base_version: number;
  value: JSONValue;
}

export interface StateConflict {
  path: string;
  expected_version: number;
  current_version: number;
}

export interface StateSnapshot {
  app_id: string;
  version: number;
  values: Record<string, JSONValue>;
  field_versions: Record<string, number>;
}

export interface StateSyncResult {
  snapshot: StateSnapshot;
  applied_paths: string[];
  conflicts?: StateConflict[];
}

export interface MutationOperation {
  op:
    | "add_component"
    | "remove_component"
    | "move_component"
    | "update_properties"
    | "update_layout"
    | "update_actions"
    | "update_bindings"
    | "update_state_field"
    | "update_action";
  component_id: string;
  parent_id?: string;
  component?: ComponentDefinition;
  properties?: Record<string, JSONValue>;
  direction?: "row" | "column";
  state_field?: StateField;
  action?: ActionDefinition;
}

type InvokeFn = <T = unknown>(cmd: string, args?: Record<string, unknown>) => Promise<T>;

function getInvoke(): InvokeFn | undefined {
  return (window as unknown as { __TAURI__?: { core?: { invoke?: InvokeFn } } }).__TAURI__?.core
    ?.invoke;
}

export class CanvasApiClient {
  constructor(private readonly baseUrl = "http://127.0.0.1:8000") {}

  async generateApp(prompt: string): Promise<AppSpec> {
    const invoke = getInvoke();
    if (!invoke) throw new Error("Tauri IPC is unavailable.");
    return invoke<AppSpec>("generate_app_spec", {
      baseUrl: this.baseUrl,
      prompt,
    });
  }

  async createRegisteredApp(prompt: string): Promise<MutationSnapshot> {
    const invoke = getInvoke();
    if (!invoke) throw new Error("Tauri IPC is unavailable.");
    return invoke<MutationSnapshot>("create_app", {
      baseUrl: this.baseUrl,
      prompt,
    });
  }

  async getAppState(appId: string): Promise<StateSnapshot> {
    const invoke = getInvoke();
    if (!invoke) throw new Error("Tauri IPC is unavailable.");
    return invoke<StateSnapshot>("get_app_state", {
      baseUrl: this.baseUrl,
      appId,
    });
  }

  async syncAppState(
    appId: string,
    changes: StatePatch[]
  ): Promise<StateSyncResult> {
    const invoke = getInvoke();
    if (!invoke) throw new Error("Tauri IPC is unavailable.");
    return invoke<StateSyncResult>("sync_app_state", {
      baseUrl: this.baseUrl,
      appId,
      changes: {
        app_id: appId,
        source: "dom",
        changes,
      },
    });
  }
}
