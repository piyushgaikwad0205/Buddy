import type { AppSpec, ComponentDefinition, LayoutNode } from "../../types/appSpec";
import type { MutationOperation } from "../api/canvasApi";

export interface MutationPatch {
  appId: string;
  baseVersion: number;
  operations: MutationOperation[];
}

export interface MutationApplyResult {
  appSpec: AppSpec;
  version: number;
  appliedCount: number;
  addedStateValues?: Record<string, unknown>;
}

/**
 * Applies validated structural mutations atomically to an AppSpec
 * while preserving unaffected component definitions and runtime state.
 */
export function applyMutationPatch(
  currentAppId: string | null,
  currentVersion: number,
  currentSpec: AppSpec,
  patch: MutationPatch
): MutationApplyResult {
  if (currentAppId && patch.appId !== currentAppId) {
    throw new Error(`App ID mismatch: expected ${currentAppId}, got ${patch.appId}`);
  }
  if (patch.baseVersion !== currentVersion) {
    throw new Error(
      `Stale mutation baseVersion ${patch.baseVersion}; current version is ${currentVersion}.`
    );
  }

  let defs: ComponentDefinition[] = structuredClone(currentSpec.component_definitions);
  let layout: LayoutNode[] = structuredClone(currentSpec.layout);
  let actions = structuredClone(currentSpec.actions);
  const stateFields = structuredClone(currentSpec.state?.fields || []);
  const addedStateValues: Record<string, unknown> = {};

  for (const op of patch.operations) {
    switch (op.op) {
      case "add_component": {
        if (!op.component) throw new Error("add_component requires component definition.");
        if (defs.some((d) => d.id === op.component!.id)) {
          throw new Error(`Duplicate component ID: ${op.component.id}`);
        }
        let parentId = op.parent_id ?? "";
        if (parentId && !defs.some((d) => d.id === parentId)) {
          throw new Error(`Unknown parent_id: ${parentId}`);
        }
        // Auto-wrap orphan 3D objects inside a valid three_scene + three_lighting
        const THREE_CHILD_TYPES = new Set([
          "three_object",
          "object_3d",
          "three_group",
          "group_3d",
          "three_model",
          "model_3d",
          "three_particles",
          "particles_3d",
          "three_text",
          "text_3d",
          "three_lighting",
          "light_3d",
          "three_environment",
          "environment_3d",
          "three_background",
          "background_3d",
          "three_camera",
          "camera_3d",
        ]);
        const SCENE_PARENT_TYPES = new Set(["three_scene", "scene_3d", "three_group", "group_3d"]);
        if (THREE_CHILD_TYPES.has(op.component.type)) {
          const parentDef = defs.find((d) => d.id === parentId);
          if (!parentDef || !SCENE_PARENT_TYPES.has(parentDef.type)) {
            const existingScene = defs.find(
              (d) => d.type === "three_scene" || d.type === "scene_3d"
            );
            if (existingScene) {
              parentId = existingScene.id;
            } else {
              const autoSceneId = `auto_scene_${defs.length}`;
              const rootContainer = layout.find((l) => l.parent_id === "")?.component_id ?? parentId;
              defs.push({
                id: autoSceneId,
                name: "3D Scene",
                type: "three_scene",
                properties: { height: 280, background: "#f4f7f3" },
              });
              layout.push({
                component_id: autoSceneId,
                parent_id: rootContainer,
                direction: "column",
              });
              const autoLightId = `auto_light_${defs.length}`;
              defs.push({
                id: autoLightId,
                name: "Key Light",
                type: "three_lighting",
                properties: { intensity: 1.4, color: "#ffffff", position: [4, 6, 4] },
              });
              layout.push({
                component_id: autoLightId,
                parent_id: autoSceneId,
                direction: "column",
              });
              parentId = autoSceneId;
            }
          }
        }
        defs.push(op.component);
        layout.push({
          component_id: op.component.id,
          parent_id: parentId,
          direction: op.direction ?? "column",
        });
        break;
      }
      case "remove_component": {
        const target = layout.find((l) => l.component_id === op.component_id);
        if (!target) throw new Error(`Unknown component_id: ${op.component_id}`);
        if (target.parent_id === "") {
          throw new Error("Cannot remove root component.");
        }
        const toRemove = new Set<string>([op.component_id]);
        let added = true;
        while (added) {
          added = false;
          for (const node of layout) {
            if (toRemove.has(node.parent_id) && !toRemove.has(node.component_id)) {
              toRemove.add(node.component_id);
              added = true;
            }
          }
        }
        defs = defs.filter((d) => !toRemove.has(d.id));
        layout = layout.filter((l) => !toRemove.has(l.component_id));
        actions = actions.filter((a) => !toRemove.has(a.component_id));
        break;
      }
      case "move_component": {
        const node = layout.find((l) => l.component_id === op.component_id);
        if (!node) throw new Error(`Unknown component_id: ${op.component_id}`);
        if (op.parent_id && !defs.some((d) => d.id === op.parent_id)) {
          throw new Error(`Unknown target parent_id: ${op.parent_id}`);
        }
        if (op.parent_id !== undefined) node.parent_id = op.parent_id;
        if (op.direction !== undefined) node.direction = op.direction;
        break;
      }
      case "update_properties": {
        const def = defs.find((d) => d.id === op.component_id);
        if (!def) throw new Error(`Unknown component_id: ${op.component_id}`);
        def.properties = { ...def.properties, ...(op.properties || {}) };
        break;
      }
      case "update_layout": {
        const node = layout.find((l) => l.component_id === op.component_id);
        if (!node) throw new Error(`Unknown component_id: ${op.component_id}`);
        if (op.direction) node.direction = op.direction;
        break;
      }
      case "update_state_field": {
        if (!op.state_field) throw new Error("update_state_field requires state_field.");
        const idx = stateFields.findIndex((f) => f.path === op.state_field!.path);
        if (idx >= 0) {
          stateFields[idx] = op.state_field;
        } else {
          stateFields.push(op.state_field);
        }
        addedStateValues[op.state_field.path] = op.state_field.initial_value;
        break;
      }
      case "update_action": {
        if (!op.action) throw new Error("update_action requires action.");
        const idx = actions.findIndex((a) => a.id === op.action!.id);
        if (idx >= 0) {
          actions[idx] = op.action;
        } else {
          actions.push(op.action);
        }
        break;
      }
      default:
        break;
    }
  }

  return {
    appSpec: {
      ...currentSpec,
      components: defs.map((d) => d.name),
      component_definitions: defs,
      layout,
      state: { fields: stateFields },
      actions,
    },
    version: currentVersion + 1,
    appliedCount: patch.operations.length,
    addedStateValues,
  };
}
