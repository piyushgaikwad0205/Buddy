import { render, screen, fireEvent } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CanvasWorkspace } from "../CanvasWorkspace";
import { useCanvasStore } from "../../../store/canvasStore";
import type { AppSpec } from "../../../types/appSpec";

const SAMPLE_SPEC: AppSpec = {
  title: "Task Tracker",
  components: ["Root Container", "App Heading", "Add Button"],
  component_definitions: [
    { id: "root", name: "Root Container", type: "container", properties: {} },
    { id: "title", name: "App Heading", type: "heading", properties: { text: "Tasks" } },
    { id: "add_btn", name: "Add Button", type: "button", properties: { label: "Add" } },
  ],
  layout: [
    { component_id: "root", parent_id: "", direction: "column" },
    { component_id: "title", parent_id: "root" },
    { component_id: "add_btn", parent_id: "root" },
  ],
  state: { fields: [] },
  actions: [{ id: "act_add", event: "click", component_id: "add_btn", operation: "set_state", state_path: null }],
};

describe("Phase 1: CanvasWorkspace UI Shell", () => {
  beforeEach(() => {
    useCanvasStore.getState().clearApp();
    useCanvasStore.getState().setMode("edit");
    useCanvasStore.getState().setViewport("desktop");
    useCanvasStore.getState().setZoom(100);
    useCanvasStore.getState().setLeftTab("tree");
    useCanvasStore.getState().setComponentSearch("");
  });

  it("renders toolbar controls, sidebars, and empty state when no AppSpec is loaded", () => {
    render(<CanvasWorkspace />);
    expect(screen.getByText("Untitled Micro-App")).toBeInTheDocument();
    expect(screen.getByTestId("save-status")).toHaveTextContent("Saved");
    expect(screen.getByTestId("version-indicator")).toHaveTextContent("v0");
    expect(screen.getByText("No Micro-App Loaded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Publish" })).toBeInTheDocument();
  });

  it("switches viewport sizes, editor mode, and zoom level", () => {
    render(<CanvasWorkspace />);
    fireEvent.click(screen.getByRole("button", { name: "Mobile viewport" }));
    expect(screen.getByText(/MOBILE \(390px\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(screen.getByText("INTERACTIVE PREVIEW")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(screen.getByTestId("zoom-level")).toHaveTextContent("110%");
  });

  it("renders AppSpec component hierarchy in the left sidebar and inspects selected component", () => {
    useCanvasStore.getState().loadAppSpec("app-1", SAMPLE_SPEC, 2);
    render(<CanvasWorkspace />);

    expect(screen.getByTestId("version-indicator")).toHaveTextContent("v2");
    expect(screen.getByText("App Heading")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Add Button"));
    expect(screen.getByText("#add_btn")).toBeInTheDocument();
    expect(screen.getByText(/click → set_state/)).toBeInTheDocument();
  });

  it("submits AI command from the right sidebar", () => {
    const onAiCommand = vi.fn();
    render(<CanvasWorkspace onAiCommand={onAiCommand} />);

    fireEvent.change(screen.getByLabelText("AI command input"), {
      target: { value: "Add a search field" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run Command" }));

    expect(onAiCommand).toHaveBeenCalledWith("Add a search field");
  });

  it("shows loading and error states in the center workspace", () => {
    useCanvasStore.getState().setLoading(true);
    const { rerender } = render(<CanvasWorkspace />);
    expect(screen.getByText("Executing backend agent...")).toBeInTheDocument();

    useCanvasStore.getState().setLoading(false);
    useCanvasStore.getState().setError("Validation failed");
    rerender(<CanvasWorkspace />);
    expect(screen.getByRole("alert")).toHaveTextContent("Validation failed");
  });
});
