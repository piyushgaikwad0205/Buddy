import { useState } from "react";
import { Pause, Play } from "lucide-react";
import type { ComponentDefinition } from "../../types/appSpec";

interface FlowNode {
  id: string;
  label: string;
  x: number;
  y: number;
  color?: string;
  detail?: string;
}

interface FlowEdge {
  from: string;
  to: string;
  label?: string;
  color?: string;
}

export function FlowGraphRenderer({ def }: { def: ComponentDefinition }) {
  const props = def.properties || {};
  const title = String(props.title || def.name || "System Flow Diagram");
  const nodes: FlowNode[] = Array.isArray(props.nodes) ? (props.nodes as unknown as FlowNode[]) : [];
  const edges: FlowEdge[] = Array.isArray(props.edges) ? (props.edges as unknown as FlowEdge[]) : [];
  const [activeId, setActiveId] = useState<string | null>(nodes[0]?.id ?? null);
  const [playing, setPlaying] = useState(true);

  const nodeMap = new Map(nodes.map((n) => [n.id, n]));
  const activeNode = activeId ? nodeMap.get(activeId) : null;

  return (
    <div className="flex flex-col gap-2.5 rounded-2xl border border-[#e3e8e1] bg-white p-3.5 shadow-xs">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-extrabold text-[#20271e]">{title}</h3>
        <button
          type="button"
          onClick={() => setPlaying((p) => !p)}
          className="inline-flex items-center gap-1 rounded-lg bg-[#58cc02] px-2.5 py-1 text-xs font-extrabold text-white hover:bg-[#4cb302] cursor-pointer"
        >
          {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          {playing ? "Pause Flow" : "Play Flow"}
        </button>
      </div>

      <svg viewBox="0 0 600 240" className="w-full rounded-xl border border-[#e3e8e1] bg-[#fafcf9]">
        {/* Animated signal edges */}
        {edges.map((edge, idx) => {
          const from = nodeMap.get(edge.from);
          const to = nodeMap.get(edge.to);
          if (!from || !to) return null;
          const midX = (from.x + to.x) / 2;
          const midY = (from.y + to.y) / 2 - 18;
          const pathD = `M ${from.x} ${from.y} Q ${midX} ${midY} ${to.x} ${to.y}`;
          const color = edge.color || "#58cc02";
          return (
            <g key={`${edge.from}-${edge.to}-${idx}`}>
              <path d={pathD} fill="none" stroke="#cdd6ca" strokeWidth="2.5" />
              {playing && (
                <circle r="4.5" fill={color}>
                  <animateMotion dur="2.2s" repeatCount="indefinite" path={pathD} />
                </circle>
              )}
              {edge.label && (
                <text x={midX} y={midY - 4} textAnchor="middle" fontSize="9.5" fontWeight="bold" fill="#5c6659">
                  {edge.label}
                </text>
              )}
            </g>
          );
        })}

        {/* Interactive nodes */}
        {nodes.map((node) => {
          const isSelected = node.id === activeId;
          const stroke = isSelected ? "#2c6305" : node.color || "#58cc02";
          return (
            <g
              key={node.id}
              onClick={() => setActiveId(node.id)}
              className="cursor-pointer"
            >
              <rect
                x={node.x - 58}
                y={node.y - 22}
                width="116"
                height="44"
                rx="12"
                fill={isSelected ? "#d7ffb8" : "#ffffff"}
                stroke={stroke}
                strokeWidth={isSelected ? 2.5 : 2}
              />
              <text
                x={node.x}
                y={node.y + 4}
                textAnchor="middle"
                fontSize="11"
                fontWeight="800"
                fill="#20271e"
              >
                {node.label.slice(0, 18)}
              </text>
            </g>
          );
        })}
      </svg>

      {activeNode && (
        <div className="rounded-xl bg-[#f2f6f0] px-3 py-2 text-xs text-[#20271e]">
          <span className="font-extrabold text-[#2c6305]">{activeNode.label}: </span>
          <span className="font-semibold">
            {activeNode.detail || "Click any node to inspect its role in this system."}
          </span>
        </div>
      )}
    </div>
  );
}
