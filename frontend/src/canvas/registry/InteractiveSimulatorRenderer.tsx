import { useMemo } from "react";
import { RotateCcw } from "lucide-react";
import type { ComponentDefinition } from "../../types/appSpec";
import { useCanvasStore } from "../../store/canvasStore";
import { compileMathExpression } from "../math/safeMath";

interface SimInputDef {
  name: string;
  label: string;
  min: number;
  max: number;
  step: number;
  default_val: number;
  unit?: string;
  min_label?: string;
  max_label?: string;
}

interface SimKpiDef {
  label: string;
  expr: string;
  unit?: string;
  sub_expr?: string;
  sub_unit?: string;
  precision?: number;
  highlight?: boolean;
}

interface SimMetricDef {
  label: string;
  expr: string;
  unit?: string;
  precision?: number;
}

interface SimStatusRule {
  condition_expr: string;
  tone?: "warning" | "success" | "danger" | "info";
  badge: string;
  message: string;
}

interface SimDiagramDef {
  kind?: "inclined_plane" | "circular_curve" | "wave" | "vector_force" | "none";
  angle_var?: string;
  speed_var?: string;
  radius_var?: string;
}

function evalNum(expr: string | undefined, vars: Record<string, number>, fallback = 0): number {
  if (!expr) return fallback;
  const fn = compileMathExpression(expr);
  if (!fn) return fallback;
  const out = fn(vars);
  return Number.isFinite(out) ? out : fallback;
}

function formatNum(value: number, precision = 2): string {
  if (!Number.isFinite(value)) return "—";
  const fixed = Number(value.toFixed(precision));
  return String(fixed);
}

function PhysicsSchematic({
  diagram,
  vars,
}: {
  diagram: SimDiagramDef;
  vars: Record<string, number>;
}) {
  const kind = diagram.kind || "none";
  if (kind === "none") return null;

  if (kind === "inclined_plane") {
    const angleKey =
      diagram.angle_var ||
      Object.keys(vars).find((k) => /angle|theta|bank|incline/.test(k.toLowerCase())) ||
      "angle";
    const speedKey =
      diagram.speed_var ||
      Object.keys(vars).find((k) => /speed|vel|^v$/.test(k.toLowerCase())) ||
      "speed";
    const rawAngle = vars[angleKey] ?? 22;
    const clampedDeg = Math.max(2, Math.min(55, rawAngle));
    const rad = (clampedDeg * Math.PI) / 180;
    const speedVal = vars[speedKey] ?? 20;

    // Right-aligned banked ramp geometry
    const x0 = 40;
    const y0 = 148;
    const rampLen = 220;
    const x1 = x0 + Math.cos(rad) * rampLen;
    const y1 = y0 - Math.sin(rad) * rampLen;
    const xm = (x0 + x1) / 2;
    const ym = (y0 + y1) / 2;
    // Normal vector pointing up-left perpendicular to ramp
    const nx = -Math.sin(rad);
    const ny = -Math.cos(rad);
    const boxCx = xm + nx * 13;
    const boxCy = ym + ny * 13;

    return (
      <div className="rounded-xl border border-[#e3e8e1] bg-[#f8fbf7] p-3">
        <div className="mb-1 flex items-center justify-between text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
          <span>Live Force & Geometry Schematic</span>
          <span className="font-mono text-[#2c6305]">θ = {formatNum(rawAngle, 1)}°</span>
        </div>
        <svg viewBox="0 0 320 175" className="h-44 w-full select-none">
          <defs>
            <marker id="simArrowGreen" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
              <path d="M0,0 L6,3 L0,6 Z" fill="#2c6305" />
            </marker>
            <marker id="simArrowBlue" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
              <path d="M0,0 L6,3 L0,6 Z" fill="#175d91" />
            </marker>
            <marker id="simArrowAmber" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
              <path d="M0,0 L6,3 L0,6 Z" fill="#b45309" />
            </marker>
          </defs>
          {/* Ground horizontal */}
          <line x1={x0} y1={y0} x2={290} y2={y0} stroke="#9aa696" strokeWidth="2" strokeDasharray="5 4" />
          {/* Ramp triangle fill */}
          <polygon points={`${x0},${y0} ${x1},${y1} ${x1},${y0}`} fill="#e8f5e1" stroke="#58cc02" strokeWidth="2.5" />
          {/* Angle arc */}
          <path
            d={`M ${x0 + 44} ${y0} A 44 44 0 0 0 ${x0 + 44 * Math.cos(rad)} ${y0 - 44 * Math.sin(rad)}`}
            fill="none"
            stroke="#2c6305"
            strokeWidth="2"
          />
          <text x={x0 + 52} y={y0 - 8} fontSize="11" fontWeight="700" fill="#2c6305">
            {formatNum(rawAngle, 1)}°
          </text>
          {/* Vehicle / Body on inclined surface */}
          <g transform={`translate(${boxCx}, ${boxCy}) rotate(${-clampedDeg})`}>
            <rect x="-18" y="-11" width="36" height="22" rx="5" fill="#58cc02" stroke="#2c6305" strokeWidth="2" />
            <circle cx="-10" cy="11" r="4" fill="#20271e" />
            <circle cx="10" cy="11" r="4" fill="#20271e" />
          </g>
          {/* Normal Force N */}
          <line
            x1={boxCx}
            y1={boxCy}
            x2={boxCx + nx * 46}
            y2={boxCy + ny * 46}
            stroke="#2c6305"
            strokeWidth="2.2"
            markerEnd="url(#simArrowGreen)"
          />
          <text x={boxCx + nx * 52 - 6} y={boxCy + ny * 52} fontSize="11" fontWeight="800" fill="#2c6305">
            N
          </text>
          {/* Weight mg */}
          <line
            x1={boxCx}
            y1={boxCy}
            x2={boxCx}
            y2={Math.min(166, boxCy + 42)}
            stroke="#b45309"
            strokeWidth="2.2"
            markerEnd="url(#simArrowAmber)"
          />
          <text x={boxCx + 6} y={Math.min(166, boxCy + 42)} fontSize="11" fontWeight="800" fill="#b45309">
            mg
          </text>
          {/* Horizontal Centripetal N sin(theta) */}
          <line
            x1={boxCx}
            y1={boxCy}
            x2={Math.max(20, boxCx - 44)}
            y2={boxCy}
            stroke="#175d91"
            strokeWidth="2"
            strokeDasharray="3 2"
            markerEnd="url(#simArrowBlue)"
          />
          <text x={Math.max(8, boxCx - 74)} y={boxCy - 4} fontSize="10" fontWeight="700" fill="#175d91">
            Fc (v={formatNum(speedVal, 1)})
          </text>
        </svg>
      </div>
    );
  }

  // Generic radial/wave schematic for other physics domains
  const amp = vars.amplitude ?? vars.speed ?? vars.voltage ?? 1;
  const freq = vars.frequency ?? 1.5;
  const pts = Array.from({ length: 40 }, (_, i) => {
    const x = 16 + (i / 39) * 288;
    const phase = (i / 39) * Math.PI * 2 * Math.max(0.5, Math.min(5, freq));
    const y = 70 - Math.sin(phase) * Math.min(48, Math.max(12, amp * 1.4));
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");

  return (
    <div className="rounded-xl border border-[#e3e8e1] bg-[#f8fbf7] p-3">
      <svg viewBox="0 0 320 140" className="h-32 w-full">
        <line x1="16" y1="70" x2="304" y2="70" stroke="#cdd6ca" strokeDasharray="4 4" />
        <polyline fill="none" stroke="#58cc02" strokeWidth="3" points={pts} />
      </svg>
    </div>
  );
}

export function InteractiveSimulatorRenderer({ def }: { def: ComponentDefinition }) {
  const { runtimeState, setStateValue } = useCanvasStore();
  const props = def.properties || {};

  const title = String(props.title || def.name || "Interactive Simulator");
  const subtitle = String(props.subtitle || "");
  const inputs = Array.isArray(props.inputs) ? (props.inputs as unknown as SimInputDef[]) : [];
  const kpis = Array.isArray(props.kpis) ? (props.kpis as unknown as SimKpiDef[]) : [];
  const primary = (props.primary_result || {}) as unknown as SimMetricDef & { subtitle?: string };
  const secondary = Array.isArray(props.secondary_results)
    ? (props.secondary_results as unknown as SimMetricDef[])
    : [];
  const statusRules = Array.isArray(props.status_rules)
    ? (props.status_rules as unknown as SimStatusRule[])
    : [];
  const diagram = (props.diagram || { kind: "none" }) as unknown as SimDiagramDef;
  const formulaNote = String(props.formula_note || "");

  const vars = useMemo(() => {
    const out: Record<string, number> = {};
    for (const inp of inputs) {
      const live = runtimeState[inp.name];
      out[inp.name] =
        typeof live === "number" && Number.isFinite(live) ? live : Number(inp.default_val ?? 0);
    }
    for (const [k, v] of Object.entries(runtimeState)) {
      if (typeof v === "number" && Number.isFinite(v) && !(k in out)) {
        out[k] = v;
      }
    }
    return out;
  }, [inputs, runtimeState]);

  const activeStatus = useMemo(() => {
    for (const rule of statusRules) {
      if (evalNum(rule.condition_expr, vars, 0) > 0) {
        return rule;
      }
    }
    return null;
  }, [statusRules, vars]);

  const primaryVal = primary.expr ? evalNum(primary.expr, vars, Number.NaN) : Number.NaN;

  const toneClasses: Record<string, string> = {
    warning: "bg-[#ffeca6] text-[#7a4a00] border-[#f6d365]",
    success: "bg-[#d7ffb8] text-[#2c6305] border-[#9be06c]",
    danger: "bg-[#ffd8db] text-[#a22f39] border-[#f5c2c7]",
    info: "bg-[#ddf4ff] text-[#175d91] border-[#9dd7f7]",
  };

  return (
    <div
      data-component-id={def.id}
      className="space-y-4 rounded-2xl border border-[#e3e8e1] bg-white p-4 shadow-xs"
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-extrabold text-[#20271e]">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs font-semibold text-[#5c6659]">{subtitle}</p>}
        </div>
        <button
          type="button"
          onClick={() => {
            for (const inp of inputs) {
              setStateValue(inp.name, Number(inp.default_val ?? 0));
            }
          }}
          className="inline-flex items-center gap-1 rounded-lg border border-[#cdd6ca] bg-[#f8fbf7] px-2.5 py-1 text-[11px] font-bold text-[#20271e] hover:bg-[#e8f5e1] cursor-pointer"
        >
          <RotateCcw className="h-3 w-3" />
          Reset
        </button>
      </div>

      {/* KPI Summary Grid */}
      {kpis.length > 0 && (
        <div>
          <div className="mb-2 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
            Current Conditions
          </div>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-2">
            {kpis.map((kpi, idx) => {
              const val = evalNum(kpi.expr, vars, Number.NaN);
              const subVal = kpi.sub_expr ? evalNum(kpi.sub_expr, vars, Number.NaN) : null;
              return (
                <div
                  key={`${kpi.label}-${idx}`}
                  className="rounded-xl border border-[#e3e8e1] bg-[#f8fbf7] px-3.5 py-2.5"
                >
                  <div className="text-[11px] font-bold text-[#5c6659]">{kpi.label}</div>
                  <div
                    className={`mt-0.5 text-xl font-extrabold ${
                      kpi.highlight ? "text-[#2c6305]" : "text-[#20271e]"
                    }`}
                  >
                    {formatNum(val, kpi.precision ?? 1)}
                    {kpi.unit ? (
                      <span className="ml-1 text-xs font-bold">{kpi.unit}</span>
                    ) : null}
                  </div>
                  {subVal !== null && Number.isFinite(subVal) && (
                    <div className="text-[11px] font-semibold text-[#5c6659]">
                      {formatNum(subVal, 1)} {kpi.sub_unit || ""}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Live Physics Schematic */}
      <PhysicsSchematic diagram={diagram} vars={vars} />

      {/* Parameter Sliders */}
      {inputs.length > 0 && (
        <div className="space-y-3 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-3.5">
          <div className="text-xs font-extrabold text-[#20271e]">Adjust the simulation</div>
          {inputs.map((inp) => {
            const cur = vars[inp.name] ?? Number(inp.default_val ?? 0);
            const pct = Math.max(
              0,
              Math.min(100, ((cur - inp.min) / Math.max(0.0001, inp.max - inp.min)) * 100)
            );
            return (
              <div key={inp.name} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-[#20271e]">{inp.label}</span>
                  <span className="rounded-md bg-[#eef3eb] px-2 py-0.5 font-mono font-extrabold text-[#2c6305]">
                    {formatNum(cur, inp.step < 1 ? 2 : 0)}
                    {inp.unit ? ` ${inp.unit}` : ""}
                  </span>
                </div>
                <input
                  type="range"
                  aria-label={inp.label}
                  min={inp.min}
                  max={inp.max}
                  step={inp.step}
                  value={cur}
                  onChange={(e) => setStateValue(inp.name, Number(e.target.value))}
                  style={{
                    background: `linear-gradient(to right, #58cc02 0%, #58cc02 ${pct}%, #e3e8e1 ${pct}%, #e3e8e1 100%)`,
                  }}
                  className="h-2 w-full cursor-pointer appearance-none rounded-lg accent-[#58cc02]"
                />
                <div className="flex justify-between text-[10px] font-semibold text-[#5c6659]">
                  <span>{inp.min_label || `${inp.min}${inp.unit || ""}`}</span>
                  <span>{inp.max_label || `${inp.max}${inp.unit || ""}`}</span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Simulation Result & Verdict */}
      {(primary.expr || secondary.length > 0 || activeStatus) && (
        <div className="space-y-2.5 rounded-xl border border-[#cdd6ca] bg-[#f8fbf7] p-3.5">
          <div className="text-xs font-extrabold text-[#20271e]">Simulation result</div>
          {activeStatus && (
            <span
              className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-extrabold ${
                toneClasses[activeStatus.tone || "info"]
              }`}
            >
              {activeStatus.badge}
            </span>
          )}
          {primary.expr && (
            <div>
              <div className="text-2xl font-extrabold text-[#2c6305]">
                {formatNum(primaryVal, primary.precision ?? 2)}
                {primary.unit ? <span className="ml-1 text-base">{primary.unit}</span> : null}
              </div>
              {(primary.subtitle || primary.label) && (
                <div className="text-xs font-semibold text-[#5c6659]">
                  {primary.subtitle || primary.label}
                </div>
              )}
            </div>
          )}
          {secondary.length > 0 && (
            <div className="divide-y divide-[#e3e8e1] border-t border-[#e3e8e1] pt-1">
              {secondary.map((m, idx) => {
                const mv = evalNum(m.expr, vars, Number.NaN);
                return (
                  <div
                    key={`${m.label}-${idx}`}
                    className="flex items-center justify-between py-1.5 text-xs"
                  >
                    <span className="font-semibold text-[#5c6659]">{m.label}</span>
                    <span className="font-mono font-extrabold text-[#20271e]">
                      {formatNum(mv, m.precision ?? 2)}
                      {m.unit ? ` ${m.unit}` : ""}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
          {activeStatus?.message && (
            <p className="border-t border-[#e3e8e1] pt-2 text-xs leading-relaxed font-medium text-[#3b4438]">
              {activeStatus.message}
            </p>
          )}
          {formulaNote && (
            <div className="rounded-lg bg-white px-2.5 py-1.5 font-mono text-[11px] font-semibold text-[#5c6659] border border-[#e3e8e1]">
              {formulaNote}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
