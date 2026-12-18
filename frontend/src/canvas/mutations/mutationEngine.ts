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

  for (const op of patch.operations) {
    switch (op.op) {
      case "add_component": {
        if (!op.component) throw new Error("add_component requires component definition.");
        if (defs.some((d) => d.id === op.component!.id)) {
          throw new Error(`Duplicate component ID: ${op.component.id}`);
        }
        const parentId = op.parent_id ?? "";
        if (parentId && !defs.some((d) => d.id === parentId)) {
          throw new Error(`Unknown parent_id: ${parentId}`);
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
      actions,
    },
    version: currentVersion + 1,
    appliedCount: patch.operations.length,
  };
}
