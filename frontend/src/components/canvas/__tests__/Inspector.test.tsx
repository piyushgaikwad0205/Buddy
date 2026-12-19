import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CanvasWorkspace } from "../CanvasWorkspace";
import { useCanvasStore } from "../../../store/canvasStore";
import type { AppSpec } from "../../../types/appSpec";

const MIXED_SPEC: AppSpec = {
  title: "Heart 3D Explorer",
  components: ["Root", "Title", "Scene", "Heart"],
  component_definitions: [
    { id: "root", name: "Root", type: "container", properties: {} },
    { id: "title", name: "Title", type: "heading", properties: { text: "Human Heart" } },
    { id: "scene", name: "Scene", type: "scene_3d", properties: { height: 260 } },
    {
      id: "heart",
      name: "Heart",
      type: "object_3d",
      properties: {
        geometry: "sphere",
        material: { color: "#e11d48" },
        transform: { position: [0, 0, 0] },
        animation: { property: "rotation", trigger: "on_load" },
      },
    },
  ],
  layout: [
    { component_id: "root", parent_id: "", direction: "column" },
    { component_id: "title", parent_id: "root" },
    { component_id: "scene", parent_id: "root" },
    { component_id: "heart", parent_id: "scene" },
  ],
  state: { fields: [{ path: "bpm", value_type: "number", initial_value: 72 }] },
  actions: [],
};

describe("Canvas AI Chat & Live Mutation Engine", () => {
  beforeEach(() => {
    useCanvasStore.getState().clearApp();
    useCanvasStore.getState().loadAppSpec("app-3d", MIXED_SPEC, 1);
    useCanvasStore.getState().setMode("edit");
  });

  it("renders full-height Canvas AI Chat without Property Inspector or pre-command chips", () => {
    const onAiCommand = vi.fn();
    render(<CanvasWorkspace onAiCommand={onAiCommand} />);

    expect(screen.getByText("Canvas AI Chat")).toBeInTheDocument();
    expect(screen.queryByText("Property Inspector")).not.toBeInTheDocument();
    expect(screen.queryByText("Add a navigation bar.")).not.toBeInTheDocument();

    const input = screen.getByPlaceholderText("Describe a change to apply to this Canvas...");
    fireEvent.change(input, { target: { value: "Change heart color to blue" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Change" }));

    expect(onAiCommand).toHaveBeenCalledWith("Change heart color to blue");
    expect(useCanvasStore.getState().aiChatMessages).toHaveLength(1);
  });

  it("applies atomic AI mutations while preserving unaffected runtimeState and supports undo/redo", () => {
    render(<CanvasWorkspace />);
    act(() => {
      useCanvasStore.getState().setStateValue("bpm", 95);
      useCanvasStore.getState().applyAiMutationPatch(
        1,
        [
          {
            op: "update_properties",
            component_id: "title",
            properties: { text: "Cardiac Anatomy" },
          },
          {
            op: "update_properties",
            component_id: "heart",
            properties: { geometry: "torus" },
          },
        ],
        "Updated title and heart geometry"
      );
    });

    expect(screen.getByText("Cardiac Anatomy")).toBeInTheDocument();
    expect(useCanvasStore.getState().appVersion).toBe(2);
    expect(useCanvasStore.getState().runtimeState.bpm).toBe(95);
    const heartDef = useCanvasStore
      .getState()
      .appSpec?.component_definitions.find((c) => c.id === "heart");
    expect(heartDef?.properties.geometry).toBe("torus");

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(screen.getByText("Human Heart")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Redo" }));
    expect(screen.getByText("Cardiac Anatomy")).toBeInTheDocument();
  });
});
