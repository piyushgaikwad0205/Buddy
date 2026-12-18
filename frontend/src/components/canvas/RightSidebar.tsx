import { useState, type FormEvent } from "react";
import { ArrowUpRight, Send, Sliders, Sparkles, X } from "lucide-react";
import { useCanvasStore } from "../../store/canvasStore";
import type { Animation3DConfig, JSONValue, Material3DConfig, Transform3D } from "../../types/appSpec";

interface RightSidebarProps {
  onAiCommand?: (prompt: string) => void;
}

const EXAMPLE_COMMANDS = [
  "Add a navigation bar.",
  "Create a 3D rotating heart simulation.",
  "Add a search field.",
];

const GEOMETRIES = ["box", "sphere", "cylinder", "cone", "torus", "plane"];

export function RightSidebar({ onAiCommand }: RightSidebarProps) {
  const {
    appSpec,
    selectedComponentId,
    isLoading,
    selectComponent,
    updateComponentProperty,
  } = useCanvasStore();
  const [command, setCommand] = useState("");

  const selectedComponent = appSpec?.component_definitions.find(
    (c) => c.id === selectedComponentId
  );
  const selectedLayout = appSpec?.layout.find((l) => l.component_id === selectedComponentId);
  const childLayouts =
    appSpec?.layout.filter((l) => l.parent_id === selectedComponentId) ?? [];
  const componentActions =
    appSpec?.actions.filter((a) => a.component_id === selectedComponentId) ?? [];

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = command.trim();
    if (!trimmed || isLoading) return;
    onAiCommand?.(trimmed);
    setCommand("");
  };

  const is3D = Boolean(selectedComponent?.type.endsWith("_3d"));
  const props = selectedComponent?.properties || {};
  const material = (props.material || {}) as Material3DConfig;
  const transform = (props.transform || {}) as Transform3D;
  const animation = (props.animation || {}) as Partial<Animation3DConfig>;

  const updateVec3 = (field: "position" | "rotation" | "scale", idx: number, val: number) => {
    if (!selectedComponent) return;
    const fallback: [number, number, number] = field === "scale" ? [1, 1, 1] : [0, 0, 0];
    const current = Array.isArray(transform[field]) ? [...transform[field]!] : [...fallback];
    current[idx] = Number.isFinite(val) ? val : fallback[idx];
    updateComponentProperty(selectedComponent.id, "transform", {
      ...transform,
      [field]: current,
    } as unknown as JSONValue);
  };

  return (
    <aside
      className="flex w-80 shrink-0 flex-col border-l border-[#e3e8e1] bg-white"
      aria-label="Inspector and AI Panel"
    >
      {/* Top Half: Property Inspector */}
      <div className="flex-1 overflow-y-auto border-b border-[#e3e8e1] p-3.5">
        <div className="mb-3 flex items-center justify-between">
          <span className="inline-flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-[#20271e]">
            <Sliders className="h-3.5 w-3.5 text-[#2c6305]" />
            Property Inspector
          </span>
          {selectedComponent && (
            <button
              type="button"
              onClick={() => selectComponent(null)}
              aria-label="Deselect component"
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-bold text-[#5c6659] hover:bg-[#f2f6f0] cursor-pointer"
            >
              <X className="h-3 w-3" />
              Deselect
            </button>
          )}
        </div>

        {!selectedComponent ? (
          <p className="rounded-xl border border-dashed border-[#cdd6ca] bg-[#fafcf9] p-4 text-center text-xs font-semibold text-[#5c6659]">
            Select any component in the Canvas or Tree to inspect its properties, bindings, and
            actions.
          </p>
        ) : (
          <div className="space-y-3 text-xs">
            {/* Identity & Hierarchy */}
            <div className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-2.5">
              <div className="font-mono text-[11px] font-bold text-[#2c6305]">
                #{selectedComponent.id}
              </div>
              <div className="font-extrabold text-[#20271e]">{selectedComponent.name}</div>
              <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-[#5c6659]">
                <span>
                  Type: <span className="font-mono font-bold">{selectedComponent.type}</span>
                </span>
                {selectedLayout?.parent_id && (
                  <button
                    type="button"
                    onClick={() => selectComponent(selectedLayout.parent_id)}
                    className="inline-flex items-center gap-0.5 rounded bg-[#d7ffb8] px-1.5 py-0.5 font-mono text-[10px] font-bold text-[#2c6305] cursor-pointer"
                  >
                    ↑ {selectedLayout.parent_id}
                  </button>
                )}
              </div>
              {childLayouts.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {childLayouts.map((c) => (
                    <button
                      key={c.component_id}
                      type="button"
                      onClick={() => selectComponent(c.component_id)}
                      className="inline-flex items-center gap-0.5 rounded border border-[#e3e8e1] bg-white px-1.5 py-0.5 font-mono text-[10px] font-bold hover:border-[#2c6305] cursor-pointer"
                    >
                      {c.component_id}
                      <ArrowUpRight className="h-2.5 w-2.5" />
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* 2D Editable Properties */}
            {!is3D && (
              <div className="space-y-2">
                {(["text", "label", "placeholder", "state_path"] as const).map((field) => {
                  if (props[field] === undefined && field !== "label" && field !== "text") {
                    return null;
                  }
                  const val = props[field] !== undefined ? String(props[field]) : "";
                  return (
                    <label key={field} className="flex flex-col gap-1">
                      <span className="font-bold text-[#5c6659]">{field}</span>
                      <input
                        type="text"
                        aria-label={`Property ${field}`}
                        value={val}
                        onChange={(e) =>
                          updateComponentProperty(selectedComponent.id, field, e.target.value)
                        }
                        className="rounded-lg border border-[#cdd6ca] bg-[#fafcf9] px-2.5 py-1.5 text-xs font-semibold text-[#20271e]"
                      />
                    </label>
                  );
                })}
              </div>
            )}

            {/* 3D Object / Scene Controls */}
            {is3D && (
              <div className="space-y-2.5 rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-2.5">
                <div className="font-extrabold text-[#2c6305]">3D Properties &amp; Animation</div>

                {selectedComponent.type === "object_3d" && (
                  <label className="flex flex-col gap-1">
                    <span className="font-bold text-[#5c6659]">Geometry</span>
                    <select
                      aria-label="3D Geometry"
                      value={String(props.geometry || "box")}
                      onChange={(e) =>
                        updateComponentProperty(selectedComponent.id, "geometry", e.target.value)
                      }
                      className="rounded-lg border border-[#cdd6ca] bg-white px-2 py-1 font-mono text-xs"
                    >
                      {GEOMETRIES.map((g) => (
                        <option key={g} value={g}>
                          {g}
                        </option>
                      ))}
                    </select>
                  </label>
                )}

                <label className="flex items-center justify-between">
                  <span className="font-bold text-[#5c6659]">Material Color</span>
                  <input
                    type="color"
                    aria-label="Material Color"
                    value={String(material.color || props.color || "#58cc02")}
                    onChange={(e) =>
                      updateComponentProperty(selectedComponent.id, "material", {
                        ...material,
                        color: e.target.value,
                      } as unknown as JSONValue)
                    }
                    className="h-7 w-12 cursor-pointer rounded border border-[#cdd6ca]"
                  />
                </label>

                <div className="space-y-1">
                  <span className="font-bold text-[#5c6659]">Position (X, Y, Z)</span>
                  <div className="grid grid-cols-3 gap-1">
                    {[0, 1, 2].map((i) => (
                      <input
                        key={i}
                        type="number"
                        step="0.2"
                        aria-label={`Position ${["X", "Y", "Z"][i]}`}
                        value={
                          Array.isArray(transform.position) ? transform.position[i] ?? 0 : 0
                        }
                        onChange={(e) => updateVec3("position", i, parseFloat(e.target.value))}
                        className="rounded border border-[#cdd6ca] bg-white px-1.5 py-1 font-mono text-[11px]"
                      />
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-1.5">
                  <label className="flex flex-col gap-1">
                    <span className="font-bold text-[#5c6659]">Animation</span>
                    <select
                      aria-label="Animation Property"
                      value={animation.property || "rotation"}
                      onChange={(e) =>
                        updateComponentProperty(selectedComponent.id, "animation", {
                          ...animation,
                          property: e.target.value,
                          trigger: animation.trigger || "on_load",
                        } as unknown as JSONValue)
                      }
                      className="rounded border border-[#cdd6ca] bg-white px-1.5 py-1 text-[11px]"
                    >
                      <option value="rotation">rotation</option>
                      <option value="position">position</option>
                      <option value="scale">scale</option>
                    </select>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="font-bold text-[#5c6659]">Trigger</span>
                    <select
                      aria-label="Animation Trigger"
                      value={animation.trigger || "on_load"}
                      onChange={(e) =>
                        updateComponentProperty(selectedComponent.id, "animation", {
                          ...animation,
                          property: animation.property || "rotation",
                          trigger: e.target.value,
                        } as unknown as JSONValue)
                      }
                      className="rounded border border-[#cdd6ca] bg-white px-1.5 py-1 text-[11px]"
                    >
                      <option value="on_load">on_load</option>
                      <option value="on_hover">on_hover</option>
                      <option value="on_click">on_click</option>
                      <option value="on_state_change">on_state_change</option>
                    </select>
                  </label>
                </div>
              </div>
            )}

            {/* Bound Actions */}
            <div>
              <div className="mb-1 font-bold text-[#5c6659]">
                Actions ({componentActions.length})
              </div>
              {componentActions.length ? (
                <ul className="space-y-1">
                  {componentActions.map((act) => (
                    <li
                      key={act.id}
                      className="rounded-md border border-[#e3e8e1] bg-[#fafcf9] px-2 py-1 font-mono text-[11px]"
                    >
                      {act.event} → {act.operation}
                      {act.state_path ? ` (${act.state_path})` : ""}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[11px] text-[#5c6659]">No actions bound.</p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Bottom Half: AI Interaction Panel */}
      <div className="flex flex-col gap-2.5 p-3.5" aria-label="AI Interaction Panel">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#2c6305]">
            <Sparkles className="h-3.5 w-3.5" />
            AI Command Panel
          </span>
          <span className="rounded-full bg-[#d7ffb8] px-2 py-0.5 text-[10px] font-extrabold text-[#2c6305]">
            {isLoading ? "Running" : "Ready"}
          </span>
        </div>

        <div className="flex flex-wrap gap-1">
          {EXAMPLE_COMMANDS.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => setCommand(ex)}
              className="rounded-full border border-[#e3e8e1] bg-[#fafcf9] px-2 py-0.5 text-[11px] font-semibold text-[#5c6659] hover:border-[#2c6305] hover:text-[#20271e] cursor-pointer"
            >
              {ex}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-2">
          <textarea
            rows={3}
            value={command}
            onChange={(e) => setCommand(e.target.value)}
            placeholder="Describe a micro-app, 3D simulation, or UI edit..."
            aria-label="AI command input"
            className="w-full resize-none rounded-xl border border-[#cdd6ca] bg-[#fafcf9] p-2.5 text-xs font-semibold text-[#20271e] outline-none focus:border-[#2c6305]"
          />
          <button
            type="submit"
            disabled={isLoading || !command.trim()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border-b-2 border-[#46a302] bg-[#58cc02] py-2 text-xs font-extrabold text-[#20271e] hover:bg-[#62dc07] disabled:opacity-45 cursor-pointer disabled:cursor-not-allowed"
          >
            <Send className="h-3.5 w-3.5" />
            {isLoading ? "Executing..." : "Run Command"}
          </button>
        </form>
      </div>
    </aside>
  );
}
