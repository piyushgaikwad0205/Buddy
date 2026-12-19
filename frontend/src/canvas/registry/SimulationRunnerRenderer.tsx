import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, RotateCcw, SkipForward } from "lucide-react";
import { AnimationController, type AnimationStateSnapshot } from "../animation/AnimationController";
import type { ComponentDefinition } from "../../types/appSpec";

type InvokeFn = <T = unknown>(cmd: string, args?: Record<string, unknown>) => Promise<T>;
type Lifecycle = "idle" | "validating" | "running" | "completed" | "failed";

function getInvoke(): InvokeFn | null {
  if (typeof window === "undefined") return null;
  const g = window as unknown as {
    __TAURI__?: { core?: { invoke?: InvokeFn } };
    __TAURI_INTERNALS__?: { invoke?: InvokeFn };
  };
  return g.__TAURI__?.core?.invoke ?? g.__TAURI_INTERNALS__?.invoke ?? null;
}

interface InputFieldSpec {
  key: string;
  label: string;
  type: "number" | "text" | "array";
  default: number | string;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
}

interface SimEvent {
  step: number;
  event_type: string;
  sim_time: number;
  message: string;
  data: Record<string, unknown>;
}

interface SimResult {
  operation: string;
  status: string;
  summary: string;
  metrics: Record<string, unknown>;
  units: Record<string, string>;
  series: Record<string, Record<string, number>[]>;
  events: SimEvent[];
  assumptions: string[];
  warnings: string[];
  error?: string | null;
}

function SeriesChart({
  title,
  data,
  xKey,
  yKey,
  color = "#58cc02",
  progress = 1,
  area = false,
}: {
  title: string;
  data: Record<string, number>[];
  xKey: string;
  yKey: string;
  color?: string;
  progress?: number;
  area?: boolean;
}) {
  if (!data || data.length < 2) return null;
  const xs = data.map((d) => Number(d[xKey] ?? 0));
  const ys = data.map((d) => Number(d[yKey] ?? 0));
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs) || xMin + 1;
  let yMin = Math.min(...ys, area ? 0 : Infinity);
  let yMax = Math.max(...ys, area ? 0 : -Infinity);
  if (Math.abs(yMax - yMin) < 1e-6) {
    yMin -= 1;
    yMax += 1;
  }
  const W = 520;
  const H = 160;
  const P = 30;
  const mx = (x: number) => P + ((x - xMin) / (xMax - xMin || 1)) * (W - P * 1.4);
  const my = (y: number) => H - P - ((y - yMin) / (yMax - yMin || 1)) * (H - P * 1.4);

  const visibleCount = Math.max(2, Math.round(data.length * Math.max(0.05, Math.min(1, progress))));
  const slice = data.slice(0, visibleCount);
  const pts = slice.map((d) => `${mx(Number(d[xKey])).toFixed(1)},${my(Number(d[yKey])).toFixed(1)}`).join(" ");
  const last = slice[slice.length - 1];
  const zeroY = my(0);
  const areaD =
    area && slice.length >= 2
      ? `M ${mx(Number(slice[0][xKey])).toFixed(1)} ${zeroY.toFixed(1)} ` +
        slice.map((d) => `L ${mx(Number(d[xKey])).toFixed(1)} ${my(Number(d[yKey])).toFixed(1)}`).join(" ") +
        ` L ${mx(Number(last[xKey])).toFixed(1)} ${zeroY.toFixed(1)} Z`
      : "";

  return (
    <div className="rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-2.5">
      <div className="mb-1 text-[11px] font-extrabold text-[#20271e]">{title}</div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        {zeroY >= P && zeroY <= H - P && (
          <line x1={P} y1={zeroY} x2={W - 14} y2={zeroY} stroke="#9aa596" strokeDasharray="3 3" strokeWidth="1" />
        )}
        {areaD && <path d={areaD} fill={color} fillOpacity="0.2" />}
        <polyline fill="none" stroke={color} strokeWidth="2.5" points={pts} />
        {last && (
          <circle cx={mx(Number(last[xKey]))} cy={my(Number(last[yKey]))} r="4.5" fill={color} stroke="#fff" strokeWidth="1.5" />
        )}
        <text x={P - 4} y={P + 4} textAnchor="end" fontSize="8.5" fill="#7a8576">
          {yMax.toFixed(1)}
        </text>
        <text x={P - 4} y={H - P + 3} textAnchor="end" fontSize="8.5" fill="#7a8576">
          {yMin.toFixed(1)}
        </text>
        <text x={W - 14} y={H - 8} textAnchor="end" fontSize="8.5" fill="#5c6659">
          {xKey} ({xMin.toFixed(1)}–{xMax.toFixed(1)})
        </text>
      </svg>
    </div>
  );
}

export function SimulationRunnerRenderer({ def }: { def: ComponentDefinition }) {
  const props = def.properties || {};
  const operation = String(props.operation || "");
  const title = String(props.title || def.name || operation);
  const inputSpecs: InputFieldSpec[] = useMemo(
    () => (Array.isArray(props.inputs) ? (props.inputs as unknown as InputFieldSpec[]) : []),
    [props.inputs]
  );

  const [values, setValues] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const f of inputSpecs) init[f.key] = String(f.default ?? "");
    return init;
  });
  const [lifecycle, setLifecycle] = useState<Lifecycle>("idle");
  const [result, setResult] = useState<SimResult | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const controllerRef = useRef<AnimationController | null>(null);
  if (!controllerRef.current) {
    controllerRef.current = new AnimationController({ duration: 4, speed: 1, totalSteps: 1 });
  }
  const [anim, setAnim] = useState<AnimationStateSnapshot>(() => controllerRef.current!.getSnapshot());

  useEffect(() => {
    const ctrl = controllerRef.current!;
    const unsub = ctrl.subscribe(setAnim);
    return () => {
      unsub();
      ctrl.dispose();
    };
  }, []);

  const execute = async () => {
    if (lifecycle === "running" || lifecycle === "validating") return;
    setLifecycle("validating");
    setErrorMsg(null);
    const parsedInputs: Record<string, unknown> = {};
    for (const f of inputSpecs) {
      const raw = values[f.key];
      if (f.type === "number") {
        const num = Number(raw);
        if (!Number.isFinite(num)) {
          setLifecycle("failed");
          setErrorMsg(`Invalid numeric value for '${f.label}'.`);
          return;
        }
        parsedInputs[f.key] = num;
      } else {
        parsedInputs[f.key] = raw;
      }
    }

    setLifecycle("running");
    try {
      const invoke = getInvoke();
      if (!invoke) {
        throw new Error("Simulation backend requires the Buddy desktop app (port 8000).");
      }
      const res = await invoke<SimResult>("execute_simulation", {
        baseUrl: "http://127.0.0.1:8000",
        operation,
        inputs: parsedInputs,
      });
      setResult(res);
      setLifecycle("completed");
      controllerRef.current?.configure({
        duration: Math.max(2.5, res.events.length * 0.7),
        totalSteps: Math.max(1, res.events.length),
      });
      controllerRef.current?.reset();
      if (res.events.length > 1) controllerRef.current?.play();
    } catch (err) {
      setLifecycle("failed");
      setErrorMsg(String(err));
    }
  };

  useEffect(() => {
    if (props.auto_run && lifecycle === "idle" && getInvoke()) {
      void execute();
    }
  }, []);

  const activeEvent = result?.events[Math.min(anim.stepIndex, Math.max(0, (result?.events.length ?? 1) - 1))];
  const arrayData =
    (activeEvent?.data?.values as (number | string)[] | undefined) ||
    (result?.metrics?.array as (number | string)[] | undefined) ||
    (result?.metrics?.sorted as (number | string)[] | undefined);
  const pointers = (activeEvent?.data?.pointers as Record<string, number> | undefined) || {};
  const foundIdx = typeof activeEvent?.data?.found === "number" ? activeEvent.data.found : -1;

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-[#e3e8e1] bg-white p-4 shadow-xs">
      {/* Header + Status Badge */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-extrabold text-[#20271e]">{title}</h3>
          <span className="font-mono text-[10px] font-bold text-[#5c6659]">op: {operation}</span>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase ${
            lifecycle === "completed"
              ? "bg-[#d7ffb8] text-[#2c6305]"
              : lifecycle === "failed"
                ? "bg-[#ffd8db] text-[#a22f39]"
                : lifecycle === "running" || lifecycle === "validating"
                  ? "bg-[#ddf4ff] text-[#175d91]"
                  : "bg-[#f2f6f0] text-[#5c6659]"
          }`}
        >
          {lifecycle}
        </span>
      </div>

      {/* Inputs */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        {inputSpecs.map((f) => (
          <label key={f.key} className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
            <span>
              {f.label} {f.unit ? `(${f.unit})` : ""}
            </span>
            <input
              type={f.type === "number" ? "number" : "text"}
              value={values[f.key] ?? ""}
              min={f.min}
              max={f.max}
              step={f.step}
              onChange={(e) => setValues((prev) => ({ ...prev, [f.key]: e.target.value }))}
              className="rounded-lg border border-[#cdd6ca] bg-[#fafcf9] px-2.5 py-1.5 font-mono text-xs font-bold outline-none focus:border-[#58cc02]"
            />
            {f.type === "number" && f.min !== undefined && f.max !== undefined && (
              <input
                type="range"
                min={f.min}
                max={f.max}
                step={f.step ?? 1}
                value={Number(values[f.key] ?? f.default)}
                onChange={(e) => setValues((prev) => ({ ...prev, [f.key]: e.target.value }))}
                className="cursor-pointer accent-[#58cc02]"
              />
            )}
          </label>
        ))}
      </div>

      {/* Execute Button */}
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => void execute()}
          disabled={lifecycle === "running" || lifecycle === "validating"}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#58cc02] px-4 py-2 text-xs font-extrabold text-white hover:bg-[#4cb302] disabled:opacity-50 cursor-pointer"
        >
          <Play className="h-3.5 w-3.5" />
          {lifecycle === "running" ? "Running..." : "Simulate"}
        </button>
        {result && result.events.length > 1 && (
          <div className="flex flex-1 flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() =>
                anim.status === "playing"
                  ? controllerRef.current?.pause()
                  : controllerRef.current?.play()
              }
              className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
              aria-label={anim.status === "playing" ? "Pause animation" : "Play animation"}
            >
              {anim.status === "playing" ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => controllerRef.current?.stepForward()}
              className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
              aria-label="Step forward"
            >
              <SkipForward className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => controllerRef.current?.reset()}
              className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#5c6659] hover:bg-[#f2f6f0] cursor-pointer"
              aria-label="Reset animation"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
            <label className="ml-auto flex items-center gap-1.5 text-[10px] font-extrabold text-[#5c6659]">
              <span>Speed {anim.speed.toFixed(1)}×</span>
              <input
                type="range"
                min={0.25}
                max={4}
                step={0.25}
                value={anim.speed}
                onChange={(e) => controllerRef.current?.setSpeed(Number(e.target.value))}
                className="w-20 cursor-pointer accent-[#58cc02]"
              />
            </label>
          </div>
        )}
      </div>

      {errorMsg && (
        <div role="alert" className="rounded-xl bg-[#ffd8db] px-3 py-2 text-xs font-bold text-[#a22f39]">
          {errorMsg}
        </div>
      )}

      {/* Results Layer */}
      {result && (
        <div className="space-y-2.5">
          <div className="rounded-xl border border-[#9be06c] bg-[#d7ffb8]/55 px-3.5 py-2.5 text-xs font-extrabold text-[#20271e]">
            {result.summary}
          </div>

          {arrayData && (
            <div className="flex flex-wrap items-end justify-center gap-2 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-3">
              {arrayData.map((v, idx) => {
                const labels = Object.entries(pointers)
                  .filter(([, pIdx]) => pIdx === idx)
                  .map(([n]) => n);
                const isFound = foundIdx === idx;
                return (
                  <div key={`${idx}-${v}`} className="flex flex-col items-center gap-1">
                    <span className="min-h-[14px] text-[9px] font-extrabold uppercase text-[#d97706]">
                      {labels.join(",")}
                    </span>
                    <div
                      className={`flex h-10 min-w-[40px] items-center justify-center rounded-lg border-2 px-2 text-xs font-extrabold ${
                        isFound
                          ? "border-[#2c6305] bg-[#58cc02] text-white"
                          : labels.length
                            ? "border-[#f59e0b] bg-[#fef3c7] text-[#451a03]"
                            : "border-[#cdd6ca] bg-white text-[#20271e]"
                      }`}
                    >
                      {String(v)}
                    </div>
                    <span className="font-mono text-[9px] text-[#7a8576]">[{idx}]</span>
                  </div>
                );
              })}
            </div>
          )}

          {/* Domain Charts */}
          {result.series.trajectory && (
            <SeriesChart title="Trajectory (y vs x)" data={result.series.trajectory} xKey="x" yKey="y" color="#58cc02" progress={anim.progress || 1} />
          )}
          {result.series.voltage && (
            <SeriesChart title="Capacitor Voltage Vc(t) [V]" data={result.series.voltage} xKey="t" yKey="voltage" color="#38bdf8" progress={anim.progress || 1} area />
          )}
          {result.series.current && (
            <SeriesChart title="Circuit Current I(t) [mA]" data={result.series.current} xKey="t" yKey="current_ma" color="#f59e0b" progress={anim.progress || 1} />
          )}
          {result.series.shear && (
            <SeriesChart title="Shear Force Diagram V(x) [kN]" data={result.series.shear} xKey="x" yKey="shear_kn" color="#a855f7" area />
          )}
          {result.series.moment && (
            <SeriesChart title="Bending Moment Diagram M(x) [kN·m]" data={result.series.moment} xKey="x" yKey="moment_knm" color="#58cc02" area />
          )}
          {result.series.angle && (
            <SeriesChart title="Pendulum Angle θ(t) [deg]" data={result.series.angle} xKey="t" yKey="angle_deg" color="#2c6305" progress={anim.progress || 1} />
          )}
          {result.series.population && (
            <SeriesChart title="Logistic Population P(t)" data={result.series.population} xKey="t" yKey="population" color="#58cc02" progress={anim.progress || 1} area />
          )}

          {/* Step Event Narration */}
          {activeEvent && (
            <div className="rounded-lg bg-[#f2f6f0] px-3 py-1.5 font-mono text-[11px] font-bold text-[#2c6305]">
              Step {anim.stepIndex + 1}/{result.events.length}: {activeEvent.message}
            </div>
          )}

          {/* Assumptions & Warnings */}
          {(result.assumptions.length > 0 || result.warnings.length > 0) && (
            <div className="space-y-1 text-[10px] font-semibold text-[#5c6659]">
              {result.assumptions.map((a, i) => (
                <div key={`a-${i}`}>• {a}</div>
              ))}
              {result.warnings.map((w, i) => (
                <div key={`w-${i}`} className="font-bold text-[#a22f39]">
                  ⚠ {w}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
