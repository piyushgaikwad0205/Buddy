import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { AppSpecRenderer } from "../renderer/AppSpecRenderer";
import { isSupportedComponentType } from "../registry/componentRegistry";
import { useCanvasStore } from "../../store/canvasStore";
import type { AppSpec } from "../../types/appSpec";

const INTERACTIVE_SPEC: AppSpec = {
  title: "Habit Tracker",
  components: ["Root", "Title", "Habit Input", "Add Button", "Habit List"],
  component_definitions: [
    { id: "root", name: "Root", type: "container", properties: {} },
    { id: "title", name: "Title", type: "heading", properties: { text: "Daily Habits" } },
    {
      id: "habit_input",
      name: "Habit Input",
      type: "input",
      properties: { label: "New Habit", state_path: "draft" },
    },
    { id: "add_btn", name: "Add Button", type: "button", properties: { label: "Add Habit" } },
    {
      id: "habit_list",
      name: "Habit List",
      type: "list",
      properties: { state_path: "habits" },
    },
  ],
  layout: [
    { component_id: "root", parent_id: "", direction: "column" },
    { component_id: "title", parent_id: "root" },
    { component_id: "habit_input", parent_id: "root" },
    { component_id: "add_btn", parent_id: "root" },
    { component_id: "habit_list", parent_id: "root" },
  ],
  state: {
    fields: [
      { path: "draft", value_type: "string", initial_value: "" },
      { path: "habits", value_type: "array", initial_value: ["Read 10 pages"] },
    ],
  },
  actions: [
    {
      id: "add_habit_act",
      event: "click",
      component_id: "add_btn",
      operation: "append_item",
      state_path: "habits",
      value: "$state.draft",
    },
  ],
};

const SCENE_3D_SPEC: AppSpec = {
  title: "3D Heart Simulation",
  components: ["Root", "Scene", "Heart Mesh"],
  component_definitions: [
    { id: "root", name: "Root", type: "container", properties: {} },
    { id: "scene", name: "Scene", type: "scene_3d", properties: { height: 320 } },
    {
      id: "heart_mesh",
      name: "Heart Mesh",
      type: "object_3d",
      properties: {
        geometry: "sphere",
        material: { color: "#e11d48" },
        animation: { property: "rotation", trigger: "on_load", axis: "y", speed: 1.5 },
      },
    },
  ],
  layout: [
    { component_id: "root", parent_id: "", direction: "column" },
    { component_id: "scene", parent_id: "root" },
    { component_id: "heart_mesh", parent_id: "scene" },
  ],
  state: { fields: [] },
  actions: [],
};

describe("Phase 2: AppSpecRenderer & 2D/3D Component Registry", () => {
  beforeEach(() => {
    useCanvasStore.getState().clearApp();
    useCanvasStore.getState().setMode("edit");
  });

  it("renders nested 2D components and executes state actions in preview mode", () => {
    useCanvasStore.getState().loadAppSpec("app-1", INTERACTIVE_SPEC, 1);
    useCanvasStore.getState().setMode("preview");
    render(<AppSpecRenderer spec={INTERACTIVE_SPEC} />);

    expect(screen.getByText("Daily Habits")).toBeInTheDocument();
    expect(screen.getByText("Read 10 pages")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("New Habit"), { target: { value: "Walk 5km" } });
    fireEvent.click(screen.getByRole("button", { name: "Add Habit" }));

    expect(screen.getByText("Walk 5km")).toBeInTheDocument();
  });

  it("selects components via data-component-id in edit mode", () => {
    useCanvasStore.getState().loadAppSpec("app-1", INTERACTIVE_SPEC, 1);
    useCanvasStore.getState().setMode("edit");
    const { container } = render(<AppSpecRenderer spec={INTERACTIVE_SPEC} />);

    const btnWrapper = container.querySelector('[data-component-id="add_btn"]');
    expect(btnWrapper).not.toBeNull();
    fireEvent.click(btnWrapper!);

    expect(useCanvasStore.getState().selectedComponentId).toBe("add_btn");
  });

  it("renders graceful fallback for unknown component types", () => {
    const unknownSpec: AppSpec = {
      ...INTERACTIVE_SPEC,
      component_definitions: [
        { id: "root", name: "Root", type: "container", properties: {} },
        { id: "bad", name: "Bad", type: "arbitrary_script_widget", properties: {} },
      ],
      layout: [
        { component_id: "root", parent_id: "" },
        { component_id: "bad", parent_id: "root" },
      ],
    };
    render(<AppSpecRenderer spec={unknownSpec} />);
    expect(screen.getByText(/Unsupported component type:/i)).toBeInTheDocument();
    expect(screen.getByText("arbitrary_script_widget")).toBeInTheDocument();
  });

  it("recognizes all 3D component types and handles WebGL unavailability gracefully in jsdom", () => {
    expect(isSupportedComponentType("scene_3d")).toBe(true);
    expect(isSupportedComponentType("object_3d")).toBe(true);
    expect(isSupportedComponentType("particles_3d")).toBe(true);

    useCanvasStore.getState().loadAppSpec("app-3d", SCENE_3D_SPEC, 1);
    render(<AppSpecRenderer spec={SCENE_3D_SPEC} />);
    expect(screen.getByText(/WebGL is unavailable in this environment/i)).toBeInTheDocument();
  });
});
