import { useEffect, useMemo, useState } from "react";
import type { ComponentDefinition } from "../../types/appSpec";
import { compileMathExpression } from "../math/safeMath";

type SolverMode = "equation" | "limit" | "derivative" | "integral";

interface SolveStep {
  title: string;
  math: string;
  detail: string;
}

function fmt(n: number): string {
  if (!Number.isFinite(n)) return "Undefined / Diverges";
  if (Math.abs(n) < 1e-10) return "0";
  if (Math.abs(n) >= 1e6 || (Math.abs(n) > 0 && Math.abs(n) < 1e-4)) {
    return n.toExponential(4);
  }
  return Number(n.toFixed(6)).toString();
}

export function EquationSolverRenderer({ def }: { def: ComponentDefinition }) {
  const props = def.properties || {};
  const initialMode = (
    ["equation", "limit", "derivative", "integral"].includes(String(props.mode || "").toLowerCase())
      ? String(props.mode).toLowerCase()
      : "equation"
  ) as SolverMode;

  const [mode, setMode] = useState<SolverMode>(initialMode);
  const [expr, setExpr] = useState(String(props.expr || "x^2 - 5*x + 6 = 0"));
  const [a, setA] = useState(typeof props.a === "number" ? props.a : 0);
  const [b, setB] = useState(typeof props.b === "number" ? props.b : 12);
  const [symbolicResult, setSymbolicResult] = useState<string>(
    typeof props.symbolic_result === "string" ? props.symbolic_result : ""
  );
  const [steps, setSteps] = useState<SolveStep[]>(
    Array.isArray(props.steps) ? (props.steps as unknown as SolveStep[]) : []
  );
  const [roots, setRoots] = useState<number[]>(
    Array.isArray(props.roots) ? (props.roots as unknown as number[]) : []
  );
  const [solvingSympy, setSolvingSympy] = useState(false);
  const title = String(props.title || def.name || "Interactive Math & Calculus Solver");

  useEffect(() => {
    const trimmed = expr.trim();
    if (!trimmed) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(async () => {
      setSolvingSympy(true);
      try {
        const resp = await fetch("http://127.0.0.1:8000/api/v1/canvas/solve-math", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode, expr: trimmed, a, b }),
          signal: ctrl.signal,
        });
        if (resp.ok) {
          const data = await resp.json();
          if (typeof data.symbolic_result === "string") setSymbolicResult(data.symbolic_result);
          if (Array.isArray(data.steps)) setSteps(data.steps);
          if (Array.isArray(data.roots)) setRoots(data.roots);
        }
      } catch {
        // Offline/test fallback: keep client numerical solver active
      } finally {
        setSolvingSympy(false);
      }
    }, 260);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [mode, expr, a, b]);

  const plotExpr = useMemo(() => {
    if (!expr.includes("=")) return expr;
    const [lhs, rhs] = expr.split("=", 2);
    return `(${lhs}) - (${rhs})`;
  }, [expr]);

  const compiled = useMemo(() => compileMathExpression(plotExpr), [plotExpr]);

  const computation = useMemo(() => {
    if (mode === "equation") {
      return {
        valid: Boolean(compiled),
        primaryLabel: "Roots / Solution",
        primaryValue: symbolicResult || (roots.length ? roots.map((r) => `x = ${fmt(r)}`).join(", ") : "Solving..."),
        detail: "Solved symbolically via SymPy with real-time graph of f(x) = LHS − RHS.",
      };
    }
    if (!compiled) {
      return { valid: false, primaryLabel: "Error", primaryValue: "Invalid expression", detail: "Use variables like x with +, -, *, /, ^, sin, cos, exp, sqrt, ln, pi." };
    }
    const evalAt = (x: number) => compiled({ x });

    if (mode === "limit") {
      const h = 1e-6;
      const left = evalAt(a - h);
      const right = evalAt(a + h);
      const bothOk = Number.isFinite(left) && Number.isFinite(right);
      const matches = bothOk && Math.abs(left - right) < 1e-3 * Math.max(1, Math.abs(left));
      return {
        valid: true,
        primaryLabel: `lim (x → ${a})`,
        primaryValue: matches ? fmt((left + right) / 2) : "Does Not Exist (DNE)",
        detail: `LHL (x=${fmt(a - h)}) = ${fmt(left)}  ·  RHL (x=${fmt(a + h)}) = ${fmt(right)}`,
      };
    }

    if (mode === "derivative") {
      const h = 1e-5;
      const fa = evalAt(a);
      const df = (evalAt(a + h) - evalAt(a - h)) / (2 * h);
      return {
        valid: true,
        primaryLabel: `f'(${a})`,
        primaryValue: fmt(df),
        detail: `f(${a}) = ${fmt(fa)}  ·  Tangent: y = ${fmt(df)}·(x - ${a}) + ${fmt(fa)}`,
        slope: df,
        fa,
      };
    }

    // Definite integral via composite Simpson's Rule (n = 200)
    const n = 200;
    const h = (b - a) / n;
    let sum = evalAt(a) + evalAt(b);
    for (let i = 1; i < n; i += 1) {
      const x = a + i * h;
      sum += (i % 2 === 0 ? 2 : 4) * evalAt(x);
    }
    const integralVal = (h / 3) * sum;
    return {
      valid: true,
      primaryLabel: `∫[${a} → ${b}] dx`,
      primaryValue: fmt(integralVal),
      detail: `Computed via composite Simpson's Rule (n=${n} subintervals) over [${a}, ${b}]`,
    };
  }, [compiled, mode, a, b, symbolicResult, roots]);

  // Real SVG plot synced to mode, expr, a, b, roots
  const plot = useMemo(() => {
    if (!compiled) return null;
    const minRoot = roots.length ? Math.min(...roots) : -3;
    const maxRoot = roots.length ? Math.max(...roots) : 3;
    const span =
      mode === "integral"
        ? Math.max(2, Math.abs(b - a))
        : mode === "equation"
          ? Math.max(6, Math.abs(maxRoot - minRoot) + 4)
          : 6;
    const xMin =
      mode === "integral"
        ? Math.min(a, b) - span * 0.2
        : mode === "equation"
          ? Math.min(-3, minRoot - 2)
          : a - span / 2;
    const xMax =
      mode === "integral"
        ? Math.max(a, b) + span * 0.2
        : mode === "equation"
          ? Math.max(3, maxRoot + 2)
          : a + span / 2;
    const samples = 140;
    const pts: [number, number][] = [];
    let yMin = Infinity;
    let yMax = -Infinity;
    for (let i = 0; i <= samples; i += 1) {
      const x = xMin + ((xMax - xMin) * i) / samples;
      const y = compiled({ x });
      if (Number.isFinite(y) && Math.abs(y) < 1e6) {
        pts.push([x, y]);
        if (y < yMin) yMin = y;
        if (y > yMax) yMax = y;
      }
    }
    if (!pts.length) return null;
    if (mode === "integral") {
      yMin = Math.min(yMin, 0);
      yMax = Math.max(yMax, 0);
    }
    if (Math.abs(yMax - yMin) < 1e-6) {
      yMin -= 1;
      yMax += 1;
    }
    const pad = (yMax - yMin) * 0.12;
    yMin -= pad;
    yMax += pad;

    const W = 540;
    const H = 190;
    const P = 34;
    const mx = (x: number) => P + ((x - xMin) / (xMax - xMin)) * (W - P * 1.5);
    const my = (y: number) => H - P - ((y - yMin) / (yMax - yMin)) * (H - P * 1.4);

    const curve = pts.map(([x, y]) => `${mx(x).toFixed(1)},${my(y).toFixed(1)}`).join(" ");
    const zeroY = my(0);

    // Shaded area for integral
    let areaPath = "";
    if (mode === "integral") {
      const lo = Math.min(a, b);
      const hi = Math.max(a, b);
      const inRange = pts.filter(([x]) => x >= lo && x <= hi);
      if (inRange.length >= 2) {
        const startX = mx(inRange[0][0]).toFixed(1);
        const endX = mx(inRange[inRange.length - 1][0]).toFixed(1);
        const base = Math.min(H - P, Math.max(P, zeroY)).toFixed(1);
        areaPath =
          `M ${startX} ${base} ` +
          inRange.map(([x, y]) => `L ${mx(x).toFixed(1)} ${my(y).toFixed(1)}`).join(" ") +
          ` L ${endX} ${base} Z`;
      }
    }

    return { W, H, P, xMin, xMax, yMin, yMax, mx, my, curve, zeroY, areaPath };
  }, [compiled, mode, a, b]);

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-[#e3e8e1] bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-extrabold text-[#20271e]">{title}</h3>
        <div className="flex rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-0.5 text-xs font-extrabold">
          {(["equation", "derivative", "integral", "limit"] as SolverMode[]).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`rounded-md px-2.5 py-1 capitalize cursor-pointer ${
                mode === m ? "bg-[#58cc02] text-white" : "text-[#5c6659] hover:text-[#20271e]"
              }`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      {/* Equation & Bounds Inputs */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e] sm:col-span-3">
          <span>Function f(x)</span>
          <input
            type="text"
            value={expr}
            onChange={(e) => setExpr(e.target.value)}
            placeholder="e.g. x^2, sin(x)/x, exp(-x)*cos(x)"
            className="rounded-lg border border-[#cdd6ca] bg-[#fafcf9] px-3 py-2 font-mono text-sm font-bold text-[#2c6305] outline-none focus:border-[#58cc02]"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
          <span>{mode === "integral" ? "Lower Limit (a)" : "Point / Approach (a)"}</span>
          <input
            type="number"
            step="0.5"
            value={a}
            onChange={(e) => setA(Number(e.target.value))}
            className="rounded-lg border border-[#cdd6ca] bg-white px-2.5 py-1.5 font-mono text-sm font-bold outline-none focus:border-[#58cc02]"
          />
          <input
            type="range"
            min={-20}
            max={20}
            step={0.5}
            value={Math.max(-20, Math.min(20, a))}
            onChange={(e) => setA(Number(e.target.value))}
            className="cursor-pointer accent-[#58cc02]"
          />
        </label>

        {mode === "integral" && (
          <label className="flex flex-col gap-1 text-xs font-bold text-[#20271e]">
            <span>Upper Limit (b)</span>
            <input
              type="number"
              step="0.5"
              value={b}
              onChange={(e) => setB(Number(e.target.value))}
              className="rounded-lg border border-[#cdd6ca] bg-white px-2.5 py-1.5 font-mono text-sm font-bold outline-none focus:border-[#58cc02]"
            />
            <input
              type="range"
              min={-20}
              max={20}
              step={0.5}
              value={Math.max(-20, Math.min(20, b))}
              onChange={(e) => setB(Number(e.target.value))}
              className="cursor-pointer accent-[#58cc02]"
            />
          </label>
        )}

        {/* Formatted Live Result Card */}
        <div
          className={`flex flex-col justify-center rounded-xl border border-[#9be06c] bg-[#d7ffb8]/60 px-3.5 py-2.5 ${
            mode === "integral" ? "sm:col-span-1" : "sm:col-span-2"
          }`}
        >
          <span className="font-mono text-[11px] font-bold text-[#2c6305]">
            {computation.primaryLabel}
          </span>
          <span className="mt-0.5 font-mono text-xl font-extrabold text-[#20271e]">
            {computation.primaryValue}
          </span>
        </div>
      </div>

      <div className="rounded-lg bg-[#f2f6f0] px-3 py-1.5 font-mono text-[11px] font-bold text-[#5c6659]">
        {computation.detail}
      </div>

      {/* Live Visual Plot */}
      {plot && (
        <svg
          viewBox={`0 0 ${plot.W} ${plot.H}`}
          className="w-full rounded-xl border border-[#e3e8e1] bg-[#fafcf9]"
        >
          {plot.zeroY >= plot.P && plot.zeroY <= plot.H - plot.P && (
            <line
              x1={plot.P}
              y1={plot.zeroY}
              x2={plot.W - 16}
              y2={plot.zeroY}
              stroke="#9aa596"
              strokeDasharray="4 3"
              strokeWidth="1"
            />
          )}
          {plot.areaPath && <path d={plot.areaPath} fill="#58cc02" fillOpacity="0.22" />}
          <polyline fill="none" stroke="#2c6305" strokeWidth="2.5" points={plot.curve} />
          {/* Tangent line for derivative */}
          {mode === "derivative" &&
            typeof computation.slope === "number" &&
            typeof computation.fa === "number" &&
            Number.isFinite(computation.slope) &&
            Number.isFinite(computation.fa) && (
              <line
                x1={plot.mx(plot.xMin)}
                y1={plot.my(computation.fa + computation.slope * (plot.xMin - a))}
                x2={plot.mx(plot.xMax)}
                y2={plot.my(computation.fa + computation.slope * (plot.xMax - a))}
                stroke="#f59e0b"
                strokeWidth="2"
                strokeDasharray="5 3"
              />
            )}
          {/* Marker at point a (or real equation roots) */}
          {mode === "equation"
            ? roots.map((r, i) => (
                <g key={`${r}-${i}`}>
                  <circle cx={plot.mx(r)} cy={plot.my(0)} r="5" fill="#58cc02" stroke="#ffffff" strokeWidth="1.5" />
                  <text x={plot.mx(r)} y={Math.max(14, plot.my(0) - 8)} textAnchor="middle" fontSize="9" fontWeight="700" fill="#2c6305">
                    x={fmt(r)}
                  </text>
                </g>
              ))
            : compiled &&
              Number.isFinite(compiled({ x: a })) && (
                <circle cx={plot.mx(a)} cy={plot.my(compiled({ x: a }))} r="5" fill="#f59e0b" stroke="#ffffff" strokeWidth="1.5" />
              )}
          <text x={plot.W - 16} y={plot.H - 6} textAnchor="end" fontSize="9" fill="#5c6659">
            x ∈ [{plot.xMin.toFixed(1)}, {plot.xMax.toFixed(1)}]
          </text>
        </svg>
      )}

      {/* Real SymPy Step-by-Step Derivation */}
      {steps.length > 0 && (
        <div className="space-y-2 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-3">
          <div className="flex items-center justify-between text-[11px] font-extrabold uppercase tracking-wider text-[#2c6305]">
            <span>Step-by-Step Solution</span>
            {solvingSympy && <span className="text-[#5c6659]">Recomputing...</span>}
          </div>
          {steps.map((st, idx) => (
            <div
              key={`${st.title}-${idx}`}
              className="rounded-lg border border-[#e3e8e1] bg-white px-3 py-2 text-xs"
            >
              <div className="font-extrabold text-[#20271e]">
                Step {idx + 1}: {st.title}
              </div>
              <div className="mt-1 rounded bg-[#f2f6f0] px-2 py-1 font-mono text-[12px] font-bold text-[#2c6305]">
                {st.math}
              </div>
              {st.detail && <div className="mt-1 text-[11px] font-medium text-[#5c6659]">{st.detail}</div>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
