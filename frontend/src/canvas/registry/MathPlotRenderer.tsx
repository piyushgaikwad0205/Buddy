import { useEffect, useMemo, useState } from "react";
import { Pause, Play, RotateCcw } from "lucide-react";
import { useCanvasStore } from "../../store/canvasStore";
import type { ComponentDefinition } from "../../types/appSpec";
import { compileMathExpression, extractNumericStateVars } from "../math/safeMath";

interface FormulaSeries {
  label: string;
  expr: string;
  color?: string;
}

const DEFAULT_COLORS = ["#58cc02", "#38bdf8", "#a855f7", "#f59e0b", "#ef4444"];

export function MathPlotRenderer({ def }: { def: ComponentDefinition }) {
  const runtimeState = useCanvasStore((s) => s.runtimeState);
  const props = def.properties || {};
  const title = String(props.title || def.name || "Live Parametric Plot");
  const xMin = typeof props.x_min === "number" ? props.x_min : 0;
  const xMax = typeof props.x_max === "number" && props.x_max > xMin ? props.x_max : xMin + 10;
  const yMinProp = typeof props.y_min === "number" ? props.y_min : null;
  const yMaxProp = typeof props.y_max === "number" ? props.y_max : null;
  const xLabel = String(props.x_label || "x");
  const yLabel = String(props.y_label || "y");
  const animateTime = Boolean(props.animate_time);

  const series: FormulaSeries[] = useMemo(() => {
    if (Array.isArray(props.expressions) && props.expressions.length > 0) {
      return (props.expressions as unknown as FormulaSeries[]).filter((s) => s && typeof s.expr === "string");
    }
    if (typeof props.expr === "string" && props.expr.trim()) {
      return [{ label: yLabel, expr: props.expr, color: "#58cc02" }];
    }
    return [];
  }, [props.expressions, props.expr, yLabel]);

  const compiled = useMemo(
    () =>
      series.map((s, idx) => ({
        label: s.label || `f${idx + 1}`,
        expr: s.expr,
        color: s.color || DEFAULT_COLORS[idx % DEFAULT_COLORS.length],
        fn: compileMathExpression(s.expr),
      })),
    [series]
  );

  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(animateTime);

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (!runtimeState.paused) {
        const spd = typeof runtimeState.speed === "number" ? runtimeState.speed : 1;
        setT((prev) => prev + dt * spd);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, runtimeState.paused, runtimeState.speed]);

  const { polylines, yMin, yMax, errors } = useMemo(() => {
    const vars = extractNumericStateVars(runtimeState);
    vars.t = t;
    const samples = 180;
    const rawCurves: { label: string; color: string; pts: [number, number][] }[] = [];
    const errs: string[] = [];
    let autoMin = Infinity;
    let autoMax = -Infinity;

    for (const c of compiled) {
      if (!c.fn) {
        errs.push(`Invalid formula: ${c.expr}`);
        continue;
      }
      const pts: [number, number][] = [];
      for (let i = 0; i <= samples; i += 1) {
        const x = xMin + ((xMax - xMin) * i) / samples;
        vars.x = x;
        const y = c.fn(vars);
        if (Number.isFinite(y)) {
          pts.push([x, y]);
          if (y < autoMin) autoMin = y;
          if (y > autoMax) autoMax = y;
        }
      }
      rawCurves.push({ label: c.label, color: c.color, pts });
    }

    if (!Number.isFinite(autoMin) || !Number.isFinite(autoMax)) {
      autoMin = -1;
      autoMax = 1;
    } else if (Math.abs(autoMax - autoMin) < 1e-6) {
      autoMin -= 1;
      autoMax += 1;
    }
    const pad = (autoMax - autoMin) * 0.1;
    const finalYMin = yMinProp !== null ? yMinProp : autoMin - pad;
    const finalYMax = yMaxProp !== null && yMaxProp > finalYMin ? yMaxProp : autoMax + pad;

    const W = 560;
    const H = 220;
    const P = 34;
    const mapX = (x: number) => P + ((x - xMin) / (xMax - xMin)) * (W - P * 1.6);
    const mapY = (y: number) => H - P - ((y - finalYMin) / (finalYMax - finalYMin)) * (H - P * 1.5);

    return {
      polylines: rawCurves.map((c) => ({
        label: c.label,
        color: c.color,
        points: c.pts.map(([x, y]) => `${mapX(x).toFixed(1)},${mapY(y).toFixed(1)}`).join(" "),
      })),
      yMin: finalYMin,
      yMax: finalYMax,
      errors: errs,
    };
  }, [compiled, runtimeState, t, xMin, xMax, yMinProp, yMaxProp]);

  const W = 560;
  const H = 220;
  const P = 34;
  const zeroY =
    yMin < 0 && yMax > 0 ? H - P - ((0 - yMin) / (yMax - yMin)) * (H - P * 1.5) : null;

  return (
    <div className="flex flex-col gap-2.5 rounded-2xl border border-[#e3e8e1] bg-white p-3.5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-extrabold text-[#20271e]">{title}</h3>
          <div className="flex flex-wrap gap-2 text-[11px] font-mono text-[#5c6659]">
            {series.map((s, idx) => (
              <span key={idx} className="inline-flex items-center gap-1">
                <span
                  className="inline-block h-2 w-2 rounded-full"
                  style={{ backgroundColor: s.color || DEFAULT_COLORS[idx % DEFAULT_COLORS.length] }}
                />
                {s.label}: {s.expr}
              </span>
            ))}
          </div>
        </div>
        {animateTime && (
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setPlaying((p) => !p)}
              className="inline-flex items-center gap-1 rounded-lg bg-[#58cc02] px-2.5 py-1 text-xs font-extrabold text-white hover:bg-[#4cb302] cursor-pointer"
            >
              {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              {playing ? "Pause" : "Play"}
            </button>
            <button
              type="button"
              onClick={() => setT(0)}
              aria-label="Reset time"
              className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#5c6659] hover:bg-[#f2f6f0] cursor-pointer"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full rounded-xl border border-[#e3e8e1] bg-[#fafcf9]">
        {/* Horizontal gridlines */}
        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const y = H - P - frac * (H - P * 1.5);
          const val = yMin + frac * (yMax - yMin);
          return (
            <g key={frac}>
              <line x1={P} y1={y} x2={W - 18} y2={y} stroke="#e3e8e1" strokeWidth="1" />
              <text x={P - 5} y={y + 3} textAnchor="end" fontSize="9" fill="#7a8576">
                {val.toFixed(1)}
              </text>
            </g>
          );
        })}
        {/* X-axis ticks */}
        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const x = P + frac * (W - P * 1.6);
          const val = xMin + frac * (xMax - xMin);
          return (
            <text key={frac} x={x} y={H - 14} textAnchor="middle" fontSize="9" fill="#7a8576">
              {val.toFixed(1)}
            </text>
          );
        })}
        {/* Zero axis */}
        {zeroY !== null && (
          <line x1={P} y1={zeroY} x2={W - 18} y2={zeroY} stroke="#9aa596" strokeDasharray="4 3" strokeWidth="1.2" />
        )}
        {/* Live computed curves */}
        {polylines.map((pl) => (
          <polyline
            key={pl.label}
            fill="none"
            stroke={pl.color}
            strokeWidth="2.5"
            strokeLinejoin="round"
            points={pl.points}
          />
        ))}
        <text x={W - 18} y={H - 4} textAnchor="end" fontSize="10" fontWeight="bold" fill="#20271e">
          {xLabel}
        </text>
        <text x={P + 4} y={14} fontSize="10" fontWeight="bold" fill="#20271e">
          {yLabel}
        </text>
      </svg>

      {errors.length > 0 && (
        <div className="rounded-lg bg-[#ffd8db] px-2.5 py-1.5 text-[11px] font-bold text-[#a22f39]">
          {errors.join(" · ")}
        </div>
      )}
    </div>
  );
}
