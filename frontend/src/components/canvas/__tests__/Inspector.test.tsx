import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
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
  state: { fields: [] },
  actions: [],
};

describe("Phase 3: Component Selection & Property Inspector", () => {
  beforeEach(() => {
    useCanvasStore.getState().clearApp();
    useCanvasStore.getState().loadAppSpec("app-3d", MIXED_SPEC, 1);
    useCanvasStore.getState().setMode("edit");
  });

  it("edits 2D heading text live and supports undo/redo", () => {
    render(<CanvasWorkspace />);
    fireEvent.click(screen.getByText("Title"));

    const textInput = screen.getByLabelText("Property text");
    fireEvent.change(textInput, { target: { value: "Cardiac Anatomy" } });

    expect(screen.getByText("Cardiac Anatomy")).toBeInTheDocument();
    expect(useCanvasStore.getState().appVersion).toBe(2);

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(screen.getByText("Human Heart")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Redo" }));
    expect(screen.getByText("Cardiac Anatomy")).toBeInTheDocument();
  });

  it("edits 3D object geometry, position, and animation in the inspector", () => {
    render(<CanvasWorkspace />);
    fireEvent.click(screen.getByText("Heart"));

    fireEvent.change(screen.getByLabelText("3D Geometry"), { target: { value: "torus" } });
    fireEvent.change(screen.getByLabelText("Position X"), { target: { value: "1.5" } });
    fireEvent.change(screen.getByLabelText("Animation Trigger"), {
      target: { value: "on_hover" },
    });

    const heartDef = useCanvasStore
      .getState()
      .appSpec?.component_definitions.find((c) => c.id === "heart");
    expect(heartDef?.properties.geometry).toBe("torus");
    expect((heartDef?.properties.transform as { position: number[] }).position[0]).toBe(1.5);
    expect((heartDef?.properties.animation as { trigger: string }).trigger).toBe("on_hover");
  });

  it("supports parent-child navigation and deselecting", () => {
    render(<CanvasWorkspace />);
    fireEvent.click(screen.getByText("Heart"));
    expect(screen.getByText("#heart")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /↑ scene/i }));
    expect(screen.getByText("#scene")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Deselect component" }));
    expect(useCanvasStore.getState().selectedComponentId).toBeNull();
  });
});
