import type { ReactNode } from "react";
import { motion } from "framer-motion";
import type { ComponentDefinition, JSONValue, LayoutNode } from "../../types/appSpec";
import { AlgorithmVisualizer } from "./AlgorithmVisualizer";
import { EquationSolverRenderer } from "./EquationSolverRenderer";
import { FlowGraphRenderer } from "./FlowGraphRenderer";
import { InteractiveSimulatorRenderer } from "./InteractiveSimulatorRenderer";
import { MathPlotRenderer } from "./MathPlotRenderer";
import { RunnableCodeBlock } from "./RunnableCodeBlock";
import { SimulationArtifactRenderer } from "./SimulationArtifactRenderer";
import { SimulationRunnerRenderer } from "./SimulationRunnerRenderer";
import { ThreeSceneRenderer } from "./ThreeSceneRenderer";

export interface RegistryRenderContext {
  def: ComponentDefinition;
  layoutNode: LayoutNode;
  children: ReactNode;
  childLayoutNodes: LayoutNode[];
  compMap: Map<string, ComponentDefinition>;
  childrenMap: Map<string, LayoutNode[]>;
  runtimeState: Record<string, JSONValue>;
  setStateValue: (path: string, value: JSONValue) => void;
  triggerAction: (componentId: string, event: string, eventValue?: JSONValue) => void;
}

export type RegisteredComponentRenderer = (ctx: RegistryRenderContext) => ReactNode;

function strProp(props: Record<string, JSONValue>, key: string, fallback = ""): string {
  const v = props[key];
  return typeof v === "string" ? v : v !== undefined && v !== null ? String(v) : fallback;
}

function numProp(props: Record<string, JSONValue>, key: string, fallback: number): number {
  const v = props[key];
  return typeof v === "number" && Number.isFinite(v) ? v : fallback;
}

function safeImageUrl(raw: string): string | null {
  try {
    const u = new URL(raw, window.location.origin);
    if (u.protocol === "https:" || u.protocol === "http:" || u.protocol === "data:") {
      return u.toString();
    }
  } catch {
    return null;
  }
  return null;
}

function boundStatePath(props: Record<string, JSONValue>): string | null {
  const path = props.state_path ?? props.bind ?? props.items_path;
  return typeof path === "string" && path.trim() ? path.trim() : null;
}

export const COMPONENT_REGISTRY: Record<string, RegisteredComponentRenderer> = {
  // ===== LAYOUT =====
  container: ({ layoutNode, children }) => (
    <div
      className={`flex gap-3 ${
        layoutNode.direction === "row" ? "flex-row flex-wrap items-center" : "flex-col"
      }`}
    >
      {children}
    </div>
  ),
  row: ({ children }) => <div className="flex flex-row flex-wrap items-center gap-3">{children}</div>,
  column: ({ children }) => <div className="flex flex-col gap-3">{children}</div>,
  grid: ({ def, children }) => {
    const cols = Math.min(4, Math.max(1, numProp(def.properties, "columns", 2)));
    return (
      <div
        style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
        className="grid gap-3"
      >
        {children}
      </div>
    );
  },
  card: ({ def, children }) => (
    <motion.div
      initial={{ opacity: 0.96, y: 2 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.16 }}
      className="rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-4 shadow-xs"
    >
      {strProp(def.properties, "title") && (
        <div className="mb-2 text-sm font-extrabold text-[#20271e]">
          {strProp(def.properties, "title")}
        </div>
      )}
      <div className="flex flex-col gap-2.5">{children}</div>
    </motion.div>
  ),
  section: ({ def, children }) => (
    <section className="rounded-xl border border-[#e3e8e1] bg-white p-4">
      {strProp(def.properties, "title") && (
        <h3 className="mb-2 text-xs font-extrabold uppercase tracking-wider text-[#2c6305]">
          {strProp(def.properties, "title")}
        </h3>
      )}
      <div className="flex flex-col gap-2.5">{children}</div>
    </section>
  ),
  form: ({ def, children, triggerAction }) => (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        triggerAction(def.id, "submit");
      }}
      className="flex flex-col gap-3 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-4"
    >
      {children}
    </form>
  ),

  // ===== INPUTS =====
  input: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties) || `__input_${def.id}`;
    const val = runtimeState[path] !== undefined ? String(runtimeState[path]) : "";
    return (
      <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
        <span>{strProp(def.properties, "label", def.name)}</span>
        <input
          type={strProp(def.properties, "input_type", "text")}
          value={val}
          placeholder={strProp(def.properties, "placeholder", def.name)}
          onChange={(e) => {
            setStateValue(path, e.target.value);
            triggerAction(def.id, "input", e.target.value);
          }}
          className="rounded-lg border border-[#cdd6ca] bg-white px-3 py-2 text-sm font-semibold text-[#20271e] outline-none focus:border-[#2c6305]"
        />
      </label>
    );
  },
  textarea: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties) || `__input_${def.id}`;
    const val = runtimeState[path] !== undefined ? String(runtimeState[path]) : "";
    return (
      <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
        <span>{strProp(def.properties, "label", def.name)}</span>
        <textarea
          rows={numProp(def.properties, "rows", 3)}
          value={val}
          placeholder={strProp(def.properties, "placeholder", def.name)}
          onChange={(e) => {
            setStateValue(path, e.target.value);
            triggerAction(def.id, "input", e.target.value);
          }}
          className="rounded-lg border border-[#cdd6ca] bg-white px-3 py-2 text-sm font-semibold text-[#20271e] outline-none focus:border-[#2c6305]"
        />
      </label>
    );
  },
  select: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties) || `__input_${def.id}`;
    const options = Array.isArray(def.properties.options)
      ? def.properties.options.map(String)
      : ["Option 1", "Option 2"];
    const val =
      runtimeState[path] !== undefined ? String(runtimeState[path]) : options[0] || "";
    return (
      <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
        <span>{strProp(def.properties, "label", def.name)}</span>
        <select
          value={val}
          onChange={(e) => {
            setStateValue(path, e.target.value);
            triggerAction(def.id, "change", e.target.value);
          }}
          className="rounded-lg border border-[#cdd6ca] bg-white px-3 py-2 text-sm font-semibold text-[#20271e]"
        >
          {options.map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
        </select>
      </label>
    );
  },
  checkbox: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties) || `__input_${def.id}`;
    const checked =
      runtimeState[path] !== undefined
        ? Boolean(runtimeState[path])
        : Boolean(def.properties.checked);
    return (
      <label className="inline-flex items-center gap-2 text-sm font-bold text-[#20271e] cursor-pointer">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => {
            setStateValue(path, e.target.checked);
            triggerAction(def.id, "toggle", e.target.checked);
          }}
          className="h-4 w-4 accent-[#58cc02]"
        />
        <span>{strProp(def.properties, "label", def.name)}</span>
      </label>
    );
  },
  slider: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties) || `__input_${def.id}`;
    const min = numProp(def.properties, "min", 0);
    const max = numProp(def.properties, "max", 100);
    const step = numProp(def.properties, "step", (max - min) / 100 || 0.1);
    const fallbackVal = numProp(def.properties, "value", (min + max) / 2);
    const val =
      runtimeState[path] !== undefined && !Number.isNaN(Number(runtimeState[path]))
        ? Number(runtimeState[path])
        : fallbackVal;
    const unit = strProp(def.properties, "unit", "");
    const pct = max > min ? Math.min(100, Math.max(0, ((val - min) / (max - min)) * 100)) : 0;
    return (
      <div className="flex flex-col gap-1.5 rounded-xl border border-[#e3e8e1] bg-white px-3.5 py-2.5 shadow-xs">
        <div className="flex items-center justify-between text-xs font-extrabold text-[#20271e]">
          <span>{strProp(def.properties, "label", def.name)}</span>
          <div className="flex items-center gap-1.5">
            <input
              type="number"
              min={min}
              max={max}
              step={step}
              value={val}
              onChange={(e) => {
                const next = Number(e.target.value);
                if (!Number.isNaN(next)) {
                  setStateValue(path, next);
                  triggerAction(def.id, "change", next);
                }
              }}
              className="w-16 rounded-md border border-[#cdd6ca] bg-[#fafcf9] px-1.5 py-0.5 text-right text-xs font-extrabold text-[#2c6305] outline-none focus:border-[#58cc02]"
            />
            {unit && <span className="text-[11px] font-bold text-[#5c6659]">{unit}</span>}
          </div>
        </div>
        <div className="relative flex h-5 items-center">
          <div className="h-2 w-full overflow-hidden rounded-full bg-[#e3e8e1]">
            <div
              className="h-full rounded-full bg-[#58cc02] transition-[width] duration-75"
              style={{ width: `${pct}%` }}
            />
          </div>
          <div
            className="pointer-events-none absolute h-4 w-4 -translate-x-1/2 rounded-full border-2 border-[#2c6305] bg-white shadow-sm"
            style={{ left: `${pct}%` }}
          />
          <input
            type="range"
            min={min}
            max={max}
            step={step}
            value={val}
            onChange={(e) => {
              const next = Number(e.target.value);
              setStateValue(path, next);
              triggerAction(def.id, "input", next);
            }}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </div>
        <div className="flex justify-between text-[10px] font-bold text-[#7a8576]">
          <span>
            {min}
            {unit}
          </span>
          <span>
            {max}
            {unit}
          </span>
        </div>
      </div>
    );
  },
  radio_group: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties);
    const options = Array.isArray(def.properties.options)
      ? def.properties.options.map(String)
      : ["Choice A", "Choice B"];
    const selected = path ? String(runtimeState[path] ?? "") : "";
    return (
      <fieldset className="flex flex-col gap-1.5">
        <legend className="text-xs font-bold text-[#20271e]">
          {strProp(def.properties, "label", def.name)}
        </legend>
        {options.map((opt) => (
          <label key={opt} className="inline-flex items-center gap-2 text-sm font-semibold cursor-pointer">
            <input
              type="radio"
              name={def.id}
              value={opt}
              checked={selected === opt}
              onChange={(e) => {
                if (path) setStateValue(path, e.target.value);
                triggerAction(def.id, "change", e.target.value);
              }}
              className="accent-[#58cc02]"
            />
            <span>{opt}</span>
          </label>
        ))}
      </fieldset>
    );
  },
  date_picker: ({ def, runtimeState, setStateValue, triggerAction }) => {
    const path = boundStatePath(def.properties);
    const val = path && runtimeState[path] !== undefined ? String(runtimeState[path]) : "";
    return (
      <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
        <span>{strProp(def.properties, "label", def.name)}</span>
        <input
          type="date"
          value={val}
          onChange={(e) => {
            if (path) setStateValue(path, e.target.value);
            triggerAction(def.id, "change", e.target.value);
          }}
          className="rounded-lg border border-[#cdd6ca] bg-white px-3 py-2 text-sm font-semibold"
        />
      </label>
    );
  },

  // ===== ACTIONS =====
  button: ({ def, triggerAction }) => (
    <button
      type="button"
      onClick={() => triggerAction(def.id, "click")}
      className="self-start rounded-xl border-b-2 border-[#46a302] bg-[#58cc02] px-4 py-2 text-xs font-extrabold text-[#20271e] hover:bg-[#62dc07] cursor-pointer"
    >
      {strProp(def.properties, "label", strProp(def.properties, "text", def.name))}
    </button>
  ),
  icon_button: ({ def, triggerAction }) => (
    <button
      type="button"
      onClick={() => triggerAction(def.id, "click")}
      aria-label={strProp(def.properties, "label", def.name)}
      className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#e3e8e1] bg-white text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
    >
      {strProp(def.properties, "icon", "•")}
    </button>
  ),
  dropdown_menu: ({ def, triggerAction }) => {
    const options = Array.isArray(def.properties.options)
      ? def.properties.options.map(String)
      : ["Action 1", "Action 2"];
    return (
      <select
        aria-label={strProp(def.properties, "label", def.name)}
        onChange={(e) => triggerAction(def.id, "change", e.target.value)}
        className="self-start rounded-lg border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-bold"
      >
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    );
  },

  // ===== DISPLAY =====
  heading: ({ def }) => (
    <h2 className="text-lg font-black tracking-tight text-[#20271e]">
      {strProp(def.properties, "text", strProp(def.properties, "label", def.name))}
    </h2>
  ),
  text: ({ def, runtimeState }) => {
    const path = boundStatePath(def.properties);
    const content =
      path && runtimeState[path] !== undefined
        ? String(runtimeState[path])
        : strProp(def.properties, "text", strProp(def.properties, "label", def.name));
    return <p className="text-sm font-medium text-[#5c6659]">{content}</p>;
  },
  badge: ({ def }) => (
    <span className="inline-flex self-start rounded-full bg-[#d7ffb8] px-2.5 py-0.5 text-xs font-extrabold text-[#2c6305]">
      {strProp(def.properties, "text", strProp(def.properties, "label", def.name))}
    </span>
  ),
  image: ({ def }) => {
    const url = safeImageUrl(strProp(def.properties, "src", ""));
    if (!url) {
      return (
        <div className="rounded-xl border border-dashed border-[#cdd6ca] bg-[#fafcf9] p-4 text-xs font-semibold text-[#5c6659]">
          Image placeholder ({def.name})
        </div>
      );
    }
    return (
      <img
        src={url}
        alt={strProp(def.properties, "alt", def.name)}
        className="max-h-56 rounded-xl border border-[#e3e8e1] object-cover"
      />
    );
  },
  avatar: ({ def }) => (
    <div className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-[#edd1ff] text-sm font-black text-[#72366e]">
      {strProp(def.properties, "initials", def.name.slice(0, 2).toUpperCase())}
    </div>
  ),
  divider: () => <hr className="border-t border-[#e3e8e1]" />,
  alert: ({ def }) => (
    <div className="rounded-xl border border-[#c9f2ad] bg-[#edfce3] p-3 text-xs font-bold text-[#2c6305]">
      {strProp(def.properties, "text", def.name)}
    </div>
  ),
  list: ({ def, runtimeState, children }) => {
    const path = boundStatePath(def.properties);
    const items = path && Array.isArray(runtimeState[path]) ? runtimeState[path] : [];
    return (
      <ul className="flex flex-col gap-1.5">
        {items.map((item, idx) => (
          <li
            key={idx}
            className="rounded-lg border border-[#e3e8e1] bg-white px-3 py-2 text-xs font-semibold text-[#20271e]"
          >
            {typeof item === "object" ? JSON.stringify(item) : String(item)}
          </li>
        ))}
        {children}
      </ul>
    );
  },
  list_item: ({ def }) => (
    <li className="rounded-lg border border-[#e3e8e1] bg-white px-3 py-2 text-xs font-semibold text-[#20271e]">
      {strProp(def.properties, "text", strProp(def.properties, "label", def.name))}
    </li>
  ),

  // ===== DATA VISUALIZATION =====
  stat_card: ({ def, runtimeState }) => {
    const path = boundStatePath(def.properties);
    const val =
      path && runtimeState[path] !== undefined
        ? String(runtimeState[path])
        : strProp(def.properties, "value", "0");
    return (
      <div className="rounded-xl border border-[#e3e8e1] bg-white p-3.5">
        <div className="text-[11px] font-extrabold uppercase text-[#5c6659]">
          {strProp(def.properties, "label", def.name)}
        </div>
        <div className="mt-1 text-2xl font-black text-[#20271e]">{val}</div>
      </div>
    );
  },
  progress: ({ def }) => {
    const value = Math.min(100, Math.max(0, numProp(def.properties, "value", 50)));
    return (
      <div className="flex flex-col gap-1">
        <div className="flex justify-between text-xs font-bold text-[#20271e]">
          <span>{strProp(def.properties, "label", def.name)}</span>
          <span>{value}%</span>
        </div>
        <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#e3e8e1]">
          <div className="h-full rounded-full bg-[#58cc02]" style={{ width: `${value}%` }} />
        </div>
      </div>
    );
  },
  table: ({ def, runtimeState }) => {
    const path = boundStatePath(def.properties);
    const rows =
      path && Array.isArray(runtimeState[path])
        ? runtimeState[path]
        : Array.isArray(def.properties.rows)
          ? def.properties.rows
          : [];
    const cols = Array.isArray(def.properties.columns)
      ? def.properties.columns.map(String)
      : ["Item", "Value"];
    return (
      <div className="overflow-x-auto rounded-xl border border-[#e3e8e1]">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#fafcf9] font-extrabold text-[#5c6659]">
            <tr>
              {cols.map((c) => (
                <th key={c} className="border-b border-[#e3e8e1] px-3 py-2">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length ? (
              rows.map((r, i) => (
                <tr key={i} className="border-b border-[#e3e8e1] last:border-0">
                  {Array.isArray(r) ? (
                    r.map((cell, j) => (
                      <td key={j} className="px-3 py-2 font-semibold">
                        {String(cell)}
                      </td>
                    ))
                  ) : (
                    <td colSpan={cols.length} className="px-3 py-2 font-semibold">
                      {typeof r === "object" ? JSON.stringify(r) : String(r)}
                    </td>
                  )}
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={cols.length} className="px-3 py-3 text-center text-[#5c6659]">
                  No rows
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    );
  },
  bar_chart: ({ def }) => {
    const data = Array.isArray(def.properties.data) ? def.properties.data : [];
    if (!data.length) {
      return (
        <div className="rounded-xl border border-[#e3e8e1] bg-white p-3 text-xs font-semibold text-[#5c6659]">
          {def.name}: No data provided.
        </div>
      );
    }
    const maxVal = Math.max(...data.map((v) => Math.abs(Number(v) || 0)), 1);
    return (
      <div className="rounded-xl border border-[#e3e8e1] bg-white p-3">
        <div className="mb-2 text-xs font-extrabold text-[#20271e]">{def.name}</div>
        <div className="flex h-24 items-end gap-2">
          {data.map((val, idx) => {
            const pct = Math.min(100, Math.max(4, (Math.max(0, Number(val) || 0) / maxVal) * 100));
            return (
              <div
                key={idx}
                className="flex-1 rounded-t-md bg-[#58cc02]"
                style={{ height: `${pct}%` }}
                title={String(val)}
              />
            );
          })}
        </div>
      </div>
    );
  },
  line_chart: ({ def }) => {
    const raw = Array.isArray(def.properties.data) ? def.properties.data.map(Number).filter(Number.isFinite) : [];
    if (raw.length < 2) {
      return (
        <div className="rounded-xl border border-[#e3e8e1] bg-white p-3 text-xs font-semibold text-[#5c6659]">
          {def.name}: No data provided.
        </div>
      );
    }
    const min = Math.min(...raw);
    const max = Math.max(...raw);
    const span = max - min || 1;
    const pts = raw
      .map((v, idx) => {
        const x = (idx / (raw.length - 1)) * 200;
        const y = 54 - ((v - min) / span) * 46;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
    return (
      <div className="rounded-xl border border-[#e3e8e1] bg-white p-3">
        <div className="mb-2 text-xs font-extrabold text-[#20271e]">{def.name}</div>
        <svg viewBox="0 0 200 60" className="h-20 w-full">
          <polyline fill="none" stroke="#2c6305" strokeWidth="3" points={pts} />
        </svg>
      </div>
    );
  },

  // ===== CODE BLOCK, DSA VISUALIZER & STATS =====
  code_block: ({ def }) => (
    <RunnableCodeBlock
      title={strProp(def.properties, "title", def.name)}
      language={strProp(def.properties, "language", "python")}
      code={strProp(def.properties, "code", "# No code provided")}
    />
  ),
  algorithm_viz: ({ def }) => <AlgorithmVisualizer def={def} />,
  math_plot: ({ def }) => <MathPlotRenderer def={def} />,
  equation_solver: ({ def }) => <EquationSolverRenderer def={def} />,
  flow_graph: ({ def }) => <FlowGraphRenderer def={def} />,
  simulation_runner: ({ def }) => <SimulationRunnerRenderer def={def} />,
  interactive_simulator: ({ def }) => <InteractiveSimulatorRenderer def={def} />,
  simulation_artifact: ({ def }) => <SimulationArtifactRenderer def={def} />,
  statistics_card: ({ def, runtimeState }) => {
    const path = boundStatePath(def.properties);
    const val =
      path && runtimeState[path] !== undefined
        ? String(runtimeState[path])
        : String(def.properties.value ?? "—");
    const unit = strProp(def.properties, "unit", "");
    return (
      <div className="rounded-xl border border-[#e3e8e1] bg-[#f8fbf7] px-3.5 py-2.5">
        <div className="text-[11px] font-bold uppercase tracking-wider text-[#5c6659]">
          {strProp(def.properties, "label", def.name)}
        </div>
        <div className="mt-0.5 text-lg font-extrabold text-[#20271e]">
          {val} {unit && <span className="text-xs font-semibold text-[#5c6659]">{unit}</span>}
        </div>
      </div>
    );
  },

  // ===== 3D WEB GRAPHICS =====
  scene_3d: ({ def, childLayoutNodes, compMap, childrenMap }) => (
    <ThreeSceneRenderer
      sceneDef={def}
      childLayoutNodes={childLayoutNodes}
      compMap={compMap}
      childrenMap={childrenMap}
    />
  ),
  three_scene: ({ def, childLayoutNodes, compMap, childrenMap }) => (
    <ThreeSceneRenderer
      sceneDef={def}
      childLayoutNodes={childLayoutNodes}
      compMap={compMap}
      childrenMap={childrenMap}
    />
  ),
};

export function isSupportedComponentType(type: string): boolean {
  return (
    type in COMPONENT_REGISTRY ||
    [
      "object_3d",
      "model_3d",
      "text_3d",
      "background_3d",
      "particles_3d",
      "environment_3d",
      "light_3d",
      "camera_3d",
      "group_3d",
      "three_object",
      "three_model",
      "three_text",
      "three_background",
      "three_particles",
      "three_environment",
      "three_lighting",
      "three_camera",
      "three_group",
    ].includes(type)
  );
}
