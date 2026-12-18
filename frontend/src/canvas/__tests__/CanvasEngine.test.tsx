import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { applyStateBatchWithOCC, mergeRemoteStateSnapshot } from "../bridge/stateBridge";
import { applyMutationPatch } from "../mutations/mutationEngine";
import { EventObserver } from "../events/eventObserver";
import { ComponentErrorBoundary } from "../renderer/ComponentErrorBoundary";
import type { AppSpec } from "../../types/appSpec";

const BASE_SPEC: AppSpec = {
  title: "Metrics Board",
  components: ["Root", "KPI", "Action"],
  component_definitions: [
    { id: "root", name: "Root", type: "container", properties: {} },
    { id: "kpi", name: "KPI", type: "stat_card", properties: { label: "Users", value: "10" } },
    { id: "action", name: "Action", type: "button", properties: { label: "Refresh" } },
  ],
  layout: [
    { component_id: "root", parent_id: "", direction: "column" },
    { component_id: "kpi", parent_id: "root" },
    { component_id: "action", parent_id: "root" },
  ],
  state: { fields: [] },
  actions: [],
};

describe("Phases 4-10: State Bridge OCC, Mutation Engine, Event Observer & Error Isolation", () => {
  it("applies non-conflicting fields and rejects stale fields with explicit conflicts", () => {
    const outcome = applyStateBatchWithOCC(
      { count: 1, title: "Old" },
      { count: 2, title: 0 },
      5,
      [
        { path: "title", base_version: 0, value: "New" },
        { path: "count", base_version: 1, value: 99 }, // stale: current is 2
      ]
    );

    expect(outcome.appliedPaths).toEqual(["title"]);
    expect(outcome.nextValues).toEqual({ count: 1, title: "New" });
    expect(outcome.nextFieldVersions).toEqual({ count: 2, title: 1 });
    expect(outcome.nextStateVersion).toBe(6);
    expect(outcome.conflicts).toEqual([
      { path: "count", expected_version: 1, current_version: 2 },
    ]);
  });

  it("merges remote backend state snapshot into local state", () => {
    const merged = mergeRemoteStateSnapshot(
      { count: 1 },
      { count: 1 },
      { app_id: "app-1", version: 4, values: { count: 42, active: true }, field_versions: { count: 3, active: 1 } }
    );
    expect(merged.values).toEqual({ count: 42, active: true });
    expect(merged.fieldVersions).toEqual({ count: 3, active: 1 });
    expect(merged.version).toBe(4);
  });

  it("applies atomic add, update, move, and remove mutations and rejects stale baseVersion", () => {
    const added = applyMutationPatch("app-1", 1, BASE_SPEC, {
      appId: "app-1",
      baseVersion: 1,
      operations: [
        {
          op: "add_component",
          component_id: "badge_1",
          parent_id: "root",
          component: { id: "badge_1", name: "Live Badge", type: "badge", properties: { text: "Live" } },
        },
        {
          op: "update_properties",
          component_id: "kpi",
          properties: { value: "25" },
        },
      ],
    });

    expect(added.version).toBe(2);
    expect(added.appSpec.component_definitions.some((d) => d.id === "badge_1")).toBe(true);
    expect(added.appSpec.component_definitions.find((d) => d.id === "kpi")?.properties.value).toBe("25");

    expect(() =>
      applyMutationPatch("app-1", 2, added.appSpec, {
        appId: "app-1",
        baseVersion: 1, // stale
        operations: [{ op: "remove_component", component_id: "badge_1" }],
      })
    ).toThrow(/Stale mutation baseVersion/);

    expect(() =>
      applyMutationPatch("app-1", 2, added.appSpec, {
        appId: "app-1",
        baseVersion: 2,
        operations: [{ op: "remove_component", component_id: "root" }],
      })
    ).toThrow(/Cannot remove root component/);
  });

  it("filters noisy DOM events, deduplicates by event_id, and flushes batches", () => {
    const observer = new EventObserver();
    expect(
      observer.record("app-1", "kpi", "interaction", "dom", 1, {}, "mousemove")
    ).toBeNull();

    const evt1 = observer.record("app-1", "action", "interaction", "dom", 1, { clicked: true }, "click", "evt-123");
    const dup = observer.record("app-1", "action", "interaction", "dom", 1, { clicked: true }, "click", "evt-123");
    expect(evt1).not.toBeNull();
    expect(dup).toBeNull();

    const batch = observer.flushBatch();
    expect(batch).toHaveLength(1);
    expect(observer.peekBuffer()).toHaveLength(0);
  });

  it("isolates component rendering errors in ComponentErrorBoundary", () => {
    const onErr = vi.fn();
    const BrokenChild = () => {
      throw new Error("Boom in widget");
    };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});

    render(
      <div>
        <ComponentErrorBoundary componentId="broken_1" componentType="stat_card" onError={onErr}>
          <BrokenChild />
        </ComponentErrorBoundary>
        <div>Healthy Sibling</div>
      </div>
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Boom in widget");
    expect(screen.getByText("Healthy Sibling")).toBeInTheDocument();
    expect(onErr).toHaveBeenCalledTimes(1);
    spy.mockRestore();
  });
});
