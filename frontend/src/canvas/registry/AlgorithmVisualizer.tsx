import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from "lucide-react";
import { motion } from "framer-motion";
import type { ComponentDefinition } from "../../types/appSpec";

interface AlgoStep {
  values: (number | string)[];
  pointers?: Record<string, number>;
  visited?: number[];
  stack?: (number | string)[];
  found?: number;
  message: string;
}

const POINTER_COLORS: Record<string, string> = {
  low: "bg-[#38bdf8] text-[#082f49]",
  mid: "bg-[#f59e0b] text-[#451a03]",
  high: "bg-[#a855f7] text-white",
  i: "bg-[#38bdf8] text-[#082f49]",
  j: "bg-[#f59e0b] text-[#451a03]",
  curr: "bg-[#f59e0b] text-[#451a03]",
  top: "bg-[#58cc02] text-white",
  front: "bg-[#38bdf8] text-[#082f49]",
  rear: "bg-[#a855f7] text-white",
};

function computeBinarySearchSteps(values: number[], target: number): AlgoStep[] {
  const sorted = [...values].sort((a, b) => a - b);
  const steps: AlgoStep[] = [];
  let low = 0;
  let high = sorted.length - 1;
  while (low <= high) {
    const mid = Math.floor((low + high) / 2);
    const val = sorted[mid];
    if (val === target) {
      steps.push({
        values: sorted,
        pointers: { low, mid, high },
        found: mid,
        message: `mid=${mid} (arr[${mid}]=${val}) == target ${target} — FOUND!`,
      });
      return steps;
    }
    if (val < target) {
      steps.push({
        values: sorted,
        pointers: { low, mid, high },
        message: `mid=${mid} (arr[${mid}]=${val}) < ${target} → search right half (low = ${mid + 1})`,
      });
      low = mid + 1;
    } else {
      steps.push({
        values: sorted,
        pointers: { low, mid, high },
        message: `mid=${mid} (arr[${mid}]=${val}) > ${target} → search left half (high = ${mid - 1})`,
      });
      high = mid - 1;
    }
  }
  steps.push({
    values: sorted,
    pointers: {},
    message: `Target ${target} not found in array.`,
  });
  return steps;
}

export function AlgorithmVisualizer({ def }: { def: ComponentDefinition }) {
  const props = def.properties || {};
  const title = String(props.title || def.name || "Algorithm Visualizer");
  const kind = String(props.kind || "array").toLowerCase();
  const isBinarySearch = title.toLowerCase().includes("binary search");

  const initialVals = useMemo(
    () => (Array.isArray(props.values) ? (props.values as (number | string)[]) : []),
    [props.values]
  );
  const [arrayInput, setArrayInput] = useState(initialVals.join(", "));
  const [targetInput, setTargetInput] = useState(
    props.target !== undefined && props.target !== "" ? String(props.target) : ""
  );

  useEffect(() => {
    setArrayInput(initialVals.join(", "));
    setTargetInput(props.target !== undefined && props.target !== "" ? String(props.target) : "");
  }, [def.id, props.target, initialVals]);

  const steps: AlgoStep[] = useMemo(() => {
    if (isBinarySearch) {
      const nums = arrayInput
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isFinite(n));
      const tgt = Number(targetInput);
      if (nums.length > 0 && Number.isFinite(tgt)) {
        return computeBinarySearchSteps(nums, tgt);
      }
    }
    return Array.isArray(props.steps) && props.steps.length > 0
      ? (props.steps as unknown as AlgoStep[])
      : [{ values: initialVals, pointers: {}, message: initialVals.length ? "Ready to animate." : "No steps provided." }];
  }, [isBinarySearch, arrayInput, targetInput, props.steps, initialVals]);

  const [stepIdx, setStepIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speedMs, setSpeedMs] = useState(1100);

  useEffect(() => {
    setStepIdx(0);
    setPlaying(false);
  }, [def.id, arrayInput, targetInput, props.steps]);

  useEffect(() => {
    if (!playing || steps.length <= 1) return;
    const timer = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev + 1 >= steps.length) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, speedMs);
    return () => window.clearInterval(timer);
  }, [playing, speedMs, steps.length]);

  const current = steps[Math.min(stepIdx, steps.length - 1)] || { values: initialVals, message: "" };
  const pointers = current.pointers || {};
  const lowPtr = typeof pointers.low === "number" ? pointers.low : -1;
  const highPtr = typeof pointers.high === "number" ? pointers.high : -1;
  const hasRange = lowPtr >= 0 && highPtr >= 0;

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-[#e3e8e1] bg-white p-4 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-extrabold text-[#20271e]">{title}</h3>
          <p className="text-[11px] font-bold text-[#5c6659]">
            Step {stepIdx + 1} / {steps.length}
            {targetInput !== "" ? ` · Target: ${targetInput}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              setStepIdx((i) => Math.max(0, i - 1));
            }}
            disabled={stepIdx === 0}
            aria-label="Previous step"
            className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#20271e] hover:bg-[#f2f6f0] disabled:opacity-40 cursor-pointer"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              if (stepIdx >= steps.length - 1) setStepIdx(0);
              setPlaying((p) => !p);
            }}
            disabled={steps.length <= 1}
            className="inline-flex items-center gap-1 rounded-lg bg-[#58cc02] px-3 py-1.5 text-xs font-extrabold text-white hover:bg-[#4cb302] disabled:opacity-40 cursor-pointer"
          >
            {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {playing ? "Pause" : "Play"}
          </button>
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              setStepIdx((i) => Math.min(steps.length - 1, i + 1));
            }}
            disabled={stepIdx >= steps.length - 1}
            aria-label="Next step"
            className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#20271e] hover:bg-[#f2f6f0] disabled:opacity-40 cursor-pointer"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              setStepIdx(0);
            }}
            aria-label="Reset animation"
            className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-1.5 text-[#5c6659] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Live editable Array + Target inputs for real Binary Search */}
      {isBinarySearch && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-[11px] font-bold text-[#20271e] sm:col-span-2">
            <span>Sorted Array (comma-separated)</span>
            <input
              type="text"
              value={arrayInput}
              onChange={(e) => setArrayInput(e.target.value)}
              className="rounded-lg border border-[#cdd6ca] bg-[#fafcf9] px-2.5 py-1 font-mono text-xs font-bold outline-none focus:border-[#58cc02]"
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] font-bold text-[#20271e]">
            <span>Target</span>
            <input
              type="number"
              value={targetInput}
              onChange={(e) => setTargetInput(e.target.value)}
              className="rounded-lg border border-[#cdd6ca] bg-[#fafcf9] px-2.5 py-1 font-mono text-xs font-bold outline-none focus:border-[#58cc02]"
            />
          </label>
        </div>
      )}

      {/* Stage */}
      {kind === "tree" ? (
        <div className="flex flex-col gap-2 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-3">
          <svg viewBox="0 0 520 220" className="w-full">
            {(() => {
              const vals = current.values;
              const visitedSet = new Set(current.visited || []);
              const currIdx = typeof pointers.curr === "number" ? pointers.curr : -1;
              // Binary tree layout using heap indices (i -> 2i+1, 2i+2)
              const coords = vals.map((_, i) => {
                const level = Math.floor(Math.log2(i + 1));
                const levelStart = Math.pow(2, level) - 1;
                const countInLevel = Math.pow(2, level);
                const posInLevel = i - levelStart;
                const x = ((posInLevel + 0.5) / countInLevel) * 480 + 20;
                const y = 36 + level * 70;
                return { x, y };
              });
              return (
                <>
                  {vals.map((_, i) => {
                    const left = 2 * i + 1;
                    const right = 2 * i + 2;
                    return (
                      <g key={`edges-${i}`}>
                        {left < vals.length && (
                          <line
                            x1={coords[i].x}
                            y1={coords[i].y}
                            x2={coords[left].x}
                            y2={coords[left].y}
                            stroke={visitedSet.has(left) ? "#58cc02" : "#cdd6ca"}
                            strokeWidth={visitedSet.has(left) ? 3 : 2}
                          />
                        )}
                        {right < vals.length && (
                          <line
                            x1={coords[i].x}
                            y1={coords[i].y}
                            x2={coords[right].x}
                            y2={coords[right].y}
                            stroke={visitedSet.has(right) ? "#58cc02" : "#cdd6ca"}
                            strokeWidth={visitedSet.has(right) ? 3 : 2}
                          />
                        )}
                      </g>
                    );
                  })}
                  {vals.map((v, i) => {
                    const isCurr = i === currIdx;
                    const isVisited = visitedSet.has(i);
                    const isFound = current.found === i;
                    const fill = isFound
                      ? "#58cc02"
                      : isCurr
                        ? "#f59e0b"
                        : isVisited
                          ? "#d7ffb8"
                          : "#ffffff";
                    const stroke = isFound
                      ? "#2c6305"
                      : isCurr
                        ? "#b45309"
                        : isVisited
                          ? "#58cc02"
                          : "#9aa596";
                    const textFill = isFound || isCurr ? "#ffffff" : "#20271e";
                    return (
                      <g key={`node-${i}`}>
                        <circle
                          cx={coords[i].x}
                          cy={coords[i].y}
                          r={isCurr ? 24 : 21}
                          fill={fill}
                          stroke={stroke}
                          strokeWidth={isCurr ? 3.5 : 2.5}
                        />
                        <text
                          x={coords[i].x}
                          y={coords[i].y + 5}
                          textAnchor="middle"
                          fontSize="13"
                          fontWeight="800"
                          fill={textFill}
                        >
                          {String(v)}
                        </text>
                        {isCurr && (
                          <text
                            x={coords[i].x}
                            y={coords[i].y - 29}
                            textAnchor="middle"
                            fontSize="9"
                            fontWeight="800"
                            fill="#b45309"
                          >
                            CURR
                          </text>
                        )}
                      </g>
                    );
                  })}
                </>
              );
            })()}
          </svg>
          {Array.isArray(current.stack) && (
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-bold text-[#5c6659]">
              <span>Call Stack:</span>
              {current.stack.length === 0 ? (
                <span className="font-mono text-[#7a8576]">[empty]</span>
              ) : (
                current.stack.map((s, idx) => (
                  <span
                    key={`${s}-${idx}`}
                    className="rounded-md border border-[#cdd6ca] bg-white px-2 py-0.5 font-mono text-xs font-extrabold text-[#2c6305]"
                  >
                    {String(s)}
                  </span>
                ))
              )}
            </div>
          )}
        </div>
      ) : (
      <div className="flex min-h-[120px] flex-wrap items-end justify-center gap-2 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-4">
        {current.values.map((val, idx) => {
          const labels = Object.entries(pointers)
            .filter(([, pIdx]) => pIdx === idx)
            .map(([name]) => name);
          const isFound = current.found === idx;
          const outOfRange = hasRange && (idx < lowPtr || idx > highPtr);
          const numVal = Number(val);
          const heightPx =
            kind === "array" && Number.isFinite(numVal)
              ? Math.max(38, Math.min(110, 30 + numVal * 6))
              : 46;

          return (
            <div key={`${idx}-${val}`} className="flex flex-col items-center gap-1">
              <div className="flex min-h-[18px] flex-wrap justify-center gap-0.5">
                {labels.map((name) => (
                  <span
                    key={name}
                    className={`rounded px-1.5 py-0.5 text-[9px] font-extrabold uppercase ${
                      POINTER_COLORS[name] || "bg-[#2c6305] text-white"
                    }`}
                  >
                    {name}
                  </span>
                ))}
              </div>
              <motion.div
                layout
                transition={{ duration: 0.25 }}
                style={{ height: kind === "stack" ? 38 : heightPx }}
                className={`flex min-w-[44px] items-center justify-center rounded-xl border-2 px-2 text-sm font-extrabold shadow-xs transition-colors ${
                  isFound
                    ? "border-[#2c6305] bg-[#58cc02] text-white scale-105"
                    : labels.length > 0
                      ? "border-[#f59e0b] bg-[#fef3c7] text-[#451a03]"
                      : outOfRange
                        ? "border-[#e3e8e1] bg-[#f1f5ef] text-[#9aa596] opacity-55"
                        : "border-[#cdd6ca] bg-white text-[#20271e]"
                }`}
              >
                {String(val)}
              </motion.div>
              <span className="font-mono text-[10px] font-bold text-[#7a8576]">
                {kind === "linked_list" && idx < current.values.length - 1 ? `${idx} →` : `[${idx}]`}
              </span>
            </div>
          );
        })}
      </div>
      )}

      {/* Live Step Explanation + Step Scrubber + Speed */}
      <div className="flex flex-col gap-2 rounded-xl bg-[#f2f6f0] px-3 py-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-extrabold text-[#2c6305]">{current.message}</span>
          <label className="flex items-center gap-2 text-[10px] font-extrabold text-[#5c6659]">
            <span>Speed</span>
            <input
              type="range"
              min={300}
              max={2000}
              step={100}
              value={2300 - speedMs}
              onChange={(e) => setSpeedMs(2300 - Number(e.target.value))}
              className="w-20 cursor-pointer accent-[#58cc02]"
            />
          </label>
        </div>
        {steps.length > 1 && (
          <input
            type="range"
            min={0}
            max={steps.length - 1}
            step={1}
            value={stepIdx}
            onChange={(e) => {
              setPlaying(false);
              setStepIdx(Number(e.target.value));
            }}
            aria-label="Step scrubber"
            className="w-full cursor-pointer accent-[#58cc02]"
          />
        )}
      </div>
    </div>
  );
}
