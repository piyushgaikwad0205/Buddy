import { useMemo, useRef, useState } from "react";
import {
  ChevronLeft,
  Download,
  Headphones,
  Maximize2,
  Minimize2,
  Minus,
  Network,
  Plus,
  Presentation,
  RefreshCw,
  Sparkles,
  X,
} from "lucide-react";

export interface MindMapLeafNode {
  id: string;
  label: string;
  summary: string;
  sources: string[];
}

export interface MindMapBranchNode {
  id: string;
  label: string;
  side: "left" | "right";
  color_theme: "sky" | "honey" | "lavender" | "lime";
  summary: string;
  sources: string[];
  children: MindMapLeafNode[];
}

export interface StudioMindMap {
  title: string;
  root_label: string;
  root_summary: string;
  branches: MindMapBranchNode[];
  node_count: number;
  message_count: number;
  source_count: number;
}

interface SelectedNodeInfo {
  id: string;
  label: string;
  summary: string;
  sources: string[];
  x: number;
  y: number;
}

interface MindMapStudioProps {
  notebookTitle: string;
  notebookId: string;
  backendUrl: string;
  mindMap: StudioMindMap;
  busy: boolean;
  onRegenerate: () => void;
  onClose: () => void;
  onOpenAudioOverview?: () => void;
  onOpenSlideDeck?: () => void;
  hasAudioOverview?: boolean;
  hasSlideDeck?: boolean;
}

const THEME_STYLES: Record<
  "sky" | "honey" | "lavender" | "lime",
  { stroke: string; fill: string; border: string; text: string; pillBg: string }
> = {
  sky: {
    stroke: "#7cc4f8",
    fill: "#e6f5ff",
    border: "#9dd7f7",
    text: "#175d91",
    pillBg: "#ddf4ff",
  },
  honey: {
    stroke: "#f4c852",
    fill: "#fff5cf",
    border: "#f6d365",
    text: "#7a4a00",
    pillBg: "#ffeca6",
  },
  lavender: {
    stroke: "#c093f8",
    fill: "#f3e6ff",
    border: "#d7b4fc",
    text: "#62289e",
    pillBg: "#edd1ff",
  },
  lime: {
    stroke: "#74d45b",
    fill: "#e6fbe0",
    border: "#9be06c",
    text: "#2c6305",
    pillBg: "#d7ffb8",
  },
};

export function MindMapStudio({
  notebookTitle,
  notebookId,
  backendUrl,
  mindMap,
  busy,
  onRegenerate,
  onClose,
  onOpenAudioOverview,
  onOpenSlideDeck,
  hasAudioOverview,
  hasSlideDeck,
}: MindMapStudioProps) {
  const [collapsedBranches, setCollapsedBranches] = useState<Record<string, boolean>>({});
  const [selectedNode, setSelectedNode] = useState<SelectedNodeInfo | null>(null);
  const [zoom, setZoom] = useState(100);
  const [explaining, setExplaining] = useState(false);
  const [explainedText, setExplainedText] = useState("");
  const svgRef = useRef<SVGSVGElement | null>(null);

  const toggleBranch = (id: string) => {
    setCollapsedBranches((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const expandAll = () => setCollapsedBranches({});
  const collapseAll = () => {
    const next: Record<string, boolean> = {};
    for (const b of mindMap.branches) next[b.id] = true;
    setCollapsedBranches(next);
  };

  const handleExplainNode = async (node: SelectedNodeInfo) => {
    setExplaining(true);
    setExplainedText("");
    try {
      const base = backendUrl.replace(/\/+$/, "");
      const resp = await fetch(
        `${base}/api/v1/notebooks/${encodeURIComponent(notebookId)}/local-chat`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: `Explain the concept "${node.label}" concisely in 2-3 sentences based on our notebook.`,
            source_ids: [],
          }),
        }
      );
      const data = await resp.json().catch(() => ({}));
      if (resp.ok && data?.answer) {
        setExplainedText(String(data.answer));
      } else {
        setExplainedText(node.summary);
      }
    } catch {
      setExplainedText(node.summary);
    } finally {
      setExplaining(false);
    }
  };

  const handleExportPng = () => {
    const svg = svgRef.current;
    if (!svg) return;
    const xml = new XMLSerializer().serializeToString(svg);
    const svgBlob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = 2200;
      canvas.height = 1280;
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.fillStyle = "#fafcf9";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const pngUrl = canvas.toDataURL("image/png");
        const a = document.createElement("a");
        a.href = pngUrl;
        a.download = `${mindMap.title.replace(/[^a-z0-9]+/gi, "_").toLowerCase() || "mind_map"}.png`;
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
      URL.revokeObjectURL(url);
    };
    img.src = url;
  };

  // Compute radial coordinates in a 1100 x 640 virtual canvas
  const layout = useMemo(() => {
    const W = 1100;
    const H = 640;
    const cx = W / 2;
    const cy = H / 2;

    const leftBranches = mindMap.branches.filter((b) => b.side === "left");
    const rightBranches = mindMap.branches.filter((b) => b.side !== "left");

    interface PlacedBranch {
      branch: MindMapBranchNode;
      bx: number;
      by: number;
      leaves: { leaf: MindMapLeafNode; lx: number; ly: number }[];
    }

    const placed: PlacedBranch[] = [];
    const placeSide = (list: MindMapBranchNode[], isLeft: boolean) => {
      const bx = isLeft ? cx - 250 : cx + 250;
      const ySlots = list.length === 1 ? [cy] : [cy - 145, cy + 145];
      list.forEach((branch, idx) => {
        const by = ySlots[idx] ?? cy;
        const n = branch.children.length;
        const span = Math.min(220, Math.max(110, (n - 1) * 52));
        const leaves = branch.children.map((leaf, li) => {
          const offset = n <= 1 ? 0 : -span / 2 + (li * span) / (n - 1);
          return {
            leaf,
            lx: isLeft ? bx - 205 : bx + 205,
            ly: by + offset,
          };
        });
        placed.push({ branch, bx, by, leaves });
      });
    };

    placeSide(leftBranches, true);
    placeSide(rightBranches, false);
    return { W, H, cx, cy, placed };
  }, [mindMap]);

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#f7faf6] text-[#20271e]">
      {/* Header */}
      <header className="flex items-center justify-between border-b border-[#e3e8e1] bg-white px-4 py-2.5">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#eef3eb] cursor-pointer"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Back to {notebookTitle}
          </button>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#edd1ff] px-3 py-1 text-xs font-extrabold text-[#72366e]">
            <Network className="h-3.5 w-3.5" />
            Mind Map
          </span>
          <div>
            <h1 className="text-sm font-extrabold text-[#20271e]">{mindMap.title}</h1>
            <p className="text-[11px] font-semibold text-[#5c6659]">
              {mindMap.source_count} sources · {mindMap.node_count} nodes
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={expandAll}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <Maximize2 className="h-3.5 w-3.5" />
            Expand All
          </button>
          <button
            type="button"
            onClick={collapseAll}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <Minimize2 className="h-3.5 w-3.5" />
            Collapse
          </button>
          <button
            type="button"
            onClick={onRegenerate}
            disabled={busy}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            Regenerate
          </button>
          <button
            type="button"
            onClick={handleExportPng}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#58cc02] px-3.5 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#4cb302] cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Export PNG
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Left Studio Outputs Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col border-r border-[#e3e8e1] bg-white p-3.5 lg:flex">
          <div className="mb-3 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
            Studio Outputs
          </div>
          <div className="space-y-2">
            {hasAudioOverview && onOpenAudioOverview && (
              <button
                type="button"
                onClick={onOpenAudioOverview}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-2.5 text-left hover:bg-[#f2f6f0] cursor-pointer"
              >
                <Headphones className="h-4 w-4 text-[#175d91]" />
                <div className="min-w-0">
                  <div className="truncate text-xs font-extrabold text-[#20271e]">Audio Overview</div>
                  <div className="text-[10px] font-semibold text-[#5c6659]">Open in Studio</div>
                </div>
              </button>
            )}
            {hasSlideDeck && onOpenSlideDeck && (
              <button
                type="button"
                onClick={onOpenSlideDeck}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-2.5 text-left hover:bg-[#f2f6f0] cursor-pointer"
              >
                <Presentation className="h-4 w-4 text-[#a22f39]" />
                <div className="min-w-0">
                  <div className="truncate text-xs font-extrabold text-[#20271e]">Slide Deck</div>
                  <div className="text-[10px] font-semibold text-[#5c6659]">Open Presenter</div>
                </div>
              </button>
            )}
            <div className="flex items-center gap-2.5 rounded-xl border border-[#d7b4fc] bg-[#f8f2ff] p-2.5">
              <Network className="h-4 w-4 shrink-0 text-[#72366e]" />
              <div className="min-w-0">
                <div className="truncate text-xs font-extrabold text-[#20271e]">{mindMap.title}</div>
                <div className="text-[10px] font-semibold text-[#5c6659]">
                  {mindMap.node_count} nodes · {mindMap.message_count} chats
                </div>
              </div>
            </div>
          </div>
        </aside>

        {/* Interactive Dotted Radial Canvas */}
        <main
          className="relative flex-1 overflow-auto"
          style={{
            backgroundColor: "#fafcf9",
            backgroundImage: "radial-gradient(#d8e0d6 1.25px, transparent 1.25px)",
            backgroundSize: "20px 20px",
          }}
        >
          <div className="flex min-h-full min-w-full items-center justify-center p-6">
            <svg
              ref={svgRef}
              viewBox={`0 0 ${layout.W} ${layout.H}`}
              style={{ width: `${(zoom / 100) * 1020}px` }}
              className="max-w-none select-none transition-all duration-150"
            >
              {/* Curved Bezier Links: Root -> Branches -> Leaves */}
              {layout.placed.map(({ branch, bx, by, leaves }) => {
                const st = THEME_STYLES[branch.color_theme] || THEME_STYLES.sky;
                const isCollapsed = Boolean(collapsedBranches[branch.id]);
                const mx = (layout.cx + bx) / 2;
                const rootPath = `M ${layout.cx} ${layout.cy} C ${mx} ${layout.cy}, ${mx} ${by}, ${bx} ${by}`;
                return (
                  <g key={`edges-${branch.id}`}>
                    <path d={rootPath} fill="none" stroke={st.stroke} strokeWidth={2.5} strokeOpacity={0.85} />
                    {!isCollapsed &&
                      leaves.map(({ leaf, lx, ly }) => {
                        const lmx = (bx + lx) / 2;
                        const leafPath = `M ${bx} ${by} C ${lmx} ${by}, ${lmx} ${ly}, ${lx} ${ly}`;
                        return (
                          <path
                            key={`edge-${leaf.id}`}
                            d={leafPath}
                            fill="none"
                            stroke={st.stroke}
                            strokeWidth={1.8}
                            strokeOpacity={0.75}
                          />
                        );
                      })}
                  </g>
                );
              })}

              {/* Central Root Node */}
              <g
                className="cursor-pointer"
                onClick={() => {
                  setExplainedText("");
                  setSelectedNode({
                    id: "root",
                    label: mindMap.root_label,
                    summary: mindMap.root_summary,
                    sources: ["Notebook Overview"],
                    x: layout.cx,
                    y: layout.cy,
                  });
                }}
              >
                <rect
                  x={layout.cx - 108}
                  y={layout.cy - 22}
                  width={216}
                  height={44}
                  rx={12}
                  fill="#edd1ff"
                  stroke="#9f67e8"
                  strokeWidth={2}
                />
                <text
                  x={layout.cx}
                  y={layout.cy + 5}
                  textAnchor="middle"
                  fontSize="13"
                  fontWeight="800"
                  fill="#4c1d7a"
                >
                  {mindMap.root_label.slice(0, 28)}
                </text>
              </g>

              {/* Branch & Leaf Nodes */}
              {layout.placed.map(({ branch, bx, by, leaves }) => {
                const st = THEME_STYLES[branch.color_theme] || THEME_STYLES.sky;
                const isCollapsed = Boolean(collapsedBranches[branch.id]);
                const isBranchSelected = selectedNode?.id === branch.id;
                return (
                  <g key={`nodes-${branch.id}`}>
                    <g
                      className="cursor-pointer"
                      onClick={() => {
                        setExplainedText("");
                        setSelectedNode({
                          id: branch.id,
                          label: branch.label,
                          summary: branch.summary,
                          sources: branch.sources,
                          x: bx,
                          y: by,
                        });
                      }}
                      onDoubleClick={() => toggleBranch(branch.id)}
                    >
                      <rect
                        x={bx - 82}
                        y={by - 19}
                        width={164}
                        height={38}
                        rx={10}
                        fill={st.fill}
                        stroke={isBranchSelected ? "#4c1d7a" : st.border}
                        strokeWidth={isBranchSelected ? 2.5 : 1.8}
                      />
                      <text
                        x={bx}
                        y={by + 4}
                        textAnchor="middle"
                        fontSize="12"
                        fontWeight="800"
                        fill={st.text}
                      >
                        {branch.label.slice(0, 22)}
                      </text>
                      {/* Collapse/Expand badge */}
                      <g
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleBranch(branch.id);
                        }}
                      >
                        <circle
                          cx={branch.side === "left" ? bx - 82 : bx + 82}
                          cy={by}
                          r={8}
                          fill="#ffffff"
                          stroke={st.border}
                          strokeWidth={1.5}
                        />
                        <text
                          x={branch.side === "left" ? bx - 82 : bx + 82}
                          y={by + 3.5}
                          textAnchor="middle"
                          fontSize="10"
                          fontWeight="800"
                          fill={st.text}
                        >
                          {isCollapsed ? "+" : "−"}
                        </text>
                      </g>
                    </g>

                    {!isCollapsed &&
                      leaves.map(({ leaf, lx, ly }) => {
                        const isLeafSelected = selectedNode?.id === leaf.id;
                        return (
                          <g
                            key={leaf.id}
                            className="cursor-pointer"
                            onClick={() => {
                              setExplainedText("");
                              setSelectedNode({
                                id: leaf.id,
                                label: leaf.label,
                                summary: leaf.summary,
                                sources: leaf.sources,
                                x: lx,
                                y: ly,
                              });
                            }}
                          >
                            <rect
                              x={lx - 78}
                              y={ly - 16}
                              width={156}
                              height={32}
                              rx={9}
                              fill="#ffffff"
                              stroke={isLeafSelected ? "#7c3aed" : st.border}
                              strokeWidth={isLeafSelected ? 2.5 : 1.4}
                            />
                            <text
                              x={lx}
                              y={ly + 4}
                              textAnchor="middle"
                              fontSize="11"
                              fontWeight="700"
                              fill="#20271e"
                            >
                              {leaf.label.slice(0, 22)}
                            </text>
                          </g>
                        );
                      })}
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Floating Node Inspector Popover */}
          {selectedNode && (
            <div className="fixed top-20 right-6 z-30 w-80 rounded-2xl border border-[#d7b4fc] bg-white p-4 shadow-xl">
              <div className="flex items-start justify-between gap-2">
                <div className="text-sm font-extrabold text-[#20271e]">{selectedNode.label}</div>
                <div className="flex items-center gap-1.5">
                  <span className="rounded-full bg-[#f2f6f0] px-2 py-0.5 text-[10px] font-bold text-[#5c6659]">
                    {selectedNode.sources.length || 1} source{selectedNode.sources.length === 1 ? "" : "s"}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedNode(null)}
                    aria-label="Close Node Inspector"
                    className="rounded-md p-0.5 text-[#5c6659] hover:bg-[#f2f6f0] cursor-pointer"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>
              <p className="mt-2 text-xs leading-relaxed font-medium text-[#3b4438]">
                {explainedText || selectedNode.summary}
              </p>
              <button
                type="button"
                disabled={explaining}
                onClick={() => void handleExplainNode(selectedNode)}
                className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#6d5ce8] px-3 py-2 text-xs font-extrabold text-white hover:bg-[#5b4ad6] disabled:opacity-60 cursor-pointer"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {explaining ? "Explaining Node..." : "Explain Node"}
              </button>
              {selectedNode.sources.length > 0 && (
                <div className="mt-2.5 border-t border-[#e3e8e1] pt-2 text-[11px] font-semibold text-[#5c6659]">
                  Sources: {selectedNode.sources.join(", ")}
                </div>
              )}
            </div>
          )}

          {/* Bottom-Right Zoom Controls */}
          <div className="fixed right-6 bottom-5 z-20 flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-2 py-1.5 shadow-md">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(60, z - 15))}
              aria-label="Zoom out"
              className="rounded-md p-1 text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
            >
              <Minus className="h-3.5 w-3.5" />
            </button>
            <span className="w-11 text-center font-mono text-xs font-extrabold text-[#20271e]">
              {zoom}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(160, z + 15))}
              aria-label="Zoom in"
              className="rounded-md p-1 text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
        </main>
      </div>
    </div>
  );
}
