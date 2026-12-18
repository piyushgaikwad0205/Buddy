import type { JSONValue } from "../../types/appSpec";
import type { StateConflict, StatePatch, StateSnapshot, StateSyncResult } from "../api/canvasApi";

export interface LocalOccOutcome {
  nextValues: Record<string, JSONValue>;
  nextFieldVersions: Record<string, number>;
  nextStateVersion: number;
  appliedPaths: string[];
  conflicts: StateConflict[];
}

/**
 * Applies a batch of StatePatches using strict per-field optimistic concurrency control.
 * Non-conflicting fields are applied; stale fields are rejected with explicit conflict details
 * and never silently overwritten or auto-retried.
 */
export function applyStateBatchWithOCC(
  currentValues: Record<string, JSONValue>,
  currentFieldVersions: Record<string, number>,
  currentStateVersion: number,
  patches: StatePatch[]
): LocalOccOutcome {
  const seen = new Set<string>();
  for (const patch of patches) {
    if (seen.has(patch.path)) {
      throw new Error(`Duplicate state path in batch: ${patch.path}`);
    }
    seen.add(patch.path);
  }

  const nextValues = { ...currentValues };
  const nextFieldVersions = { ...currentFieldVersions };
  const appliedPaths: string[] = [];
  const conflicts: StateConflict[] = [];
  let nextStateVersion = currentStateVersion;

  for (const patch of patches) {
    const expected = currentFieldVersions[patch.path] ?? 0;
    if (patch.base_version !== expected) {
      conflicts.push({
        path: patch.path,
        expected_version: patch.base_version,
        current_version: expected,
      });
      continue;
    }
    nextValues[patch.path] = patch.value;
    nextFieldVersions[patch.path] = expected + 1;
    appliedPaths.push(patch.path);
  }

  if (appliedPaths.length > 0) {
    nextStateVersion += 1;
  }

  return {
    nextValues,
    nextFieldVersions,
    nextStateVersion,
    appliedPaths,
    conflicts,
  };
}

export function mergeRemoteStateSnapshot(
  currentValues: Record<string, JSONValue>,
  currentFieldVersions: Record<string, number>,
  remote: StateSnapshot | StateSyncResult
): { values: Record<string, JSONValue>; fieldVersions: Record<string, number>; version: number } {
  const snap = "snapshot" in remote ? remote.snapshot : remote;
  return {
    values: { ...currentValues, ...snap.values },
    fieldVersions: { ...currentFieldVersions, ...snap.field_versions },
    version: snap.version,
  };
}
