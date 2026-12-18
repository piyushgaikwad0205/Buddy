import type { ReactNode } from "react";
import { AlertTriangle, Layers, Loader2, ZoomIn, ZoomOut } from "lucide-react";
import { AppSpecRenderer } from "../../canvas/renderer/AppSpecRenderer";
import { useCanvasStore, type ViewportSize } from "../../store/canvasStore";

interface CenterWorkspaceProps {
  children?: ReactNode;
}

const VIEWPORT_WIDTHS: Record<ViewportSize, string> = {
  desktop: "100%",
  tablet: "768px",
  mobile: "390px",
};

export function CenterWorkspace({ children }: CenterWorkspaceProps) {
  const { appSpec, viewport, zoom, mode, isLoading, error, setZoom } = useCanvasStore();

  return (
    <main
      className="relative flex flex-1 flex-col overflow-hidden bg-[#f4f7f3]"
      aria-label="Canvas Center Workspace"
    >
      <div className="flex items-center justify-between border-b border-[#e3e8e1] bg-white/80 px-4 py-1.5 text-xs font-bold text-[#5c6659]">
        <div className="flex items-center gap-2">
          <span className="rounded-md bg-[#ddf4ff] px-2 py-0.5 text-[#175d91]">
            {viewport.toUpperCase()} ({VIEWPORT_WIDTHS[viewport]})
          </span>
          <span className="rounded-md bg-[#d7ffb8] px-2 py-0.5 text-[#2c6305]">
            {mode === "edit" ? "EDITING MODE" : "INTERACTIVE PREVIEW"}
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setZoom(zoom - 10)}
            aria-label="Zoom out"
            className="rounded-md border border-[#e3e8e1] bg-white p-1 hover:bg-[#fafcf9] cursor-pointer"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <span className="w-11 text-center font-mono text-xs text-[#20271e]" data-testid="zoom-level">
            {zoom}%
          </span>
          <button
            type="button"
            onClick={() => setZoom(zoom + 10)}
            aria-label="Zoom in"
            className="rounded-md border border-[#e3e8e1] bg-white p-1 hover:bg-[#fafcf9] cursor-pointer"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="flex flex-1 items-start justify-center overflow-auto p-6">
        <div
          style={{
            width: VIEWPORT_WIDTHS[viewport],
            transform: `scale(${zoom / 100})`,
            transformOrigin: "top center",
          }}
          className="min-h-[420px] rounded-2xl border border-[#e3e8e1] bg-white p-6 shadow-sm transition-all"
        >
          {isLoading ? (
            <div className="flex h-80 flex-col items-center justify-center gap-3 text-[#2c6305]">
              <Loader2 className="h-8 w-8 animate-spin" />
              <p className="text-sm font-bold">Executing backend agent...</p>
            </div>
          ) : error ? (
            <div
              className="flex h-80 flex-col items-center justify-center gap-2 rounded-xl border border-[#ffd8db] bg-[#ffd8db]/40 p-6 text-center text-[#a22f39]"
              role="alert"
            >
              <AlertTriangle className="h-7 w-7" />
              <p className="text-sm font-extrabold">Canvas Runtime Error</p>
              <p className="max-w-md text-xs font-semibold">{error}</p>
            </div>
          ) : !appSpec ? (
            <div className="flex h-80 flex-col items-center justify-center gap-2 text-center text-[#5c6659]">
              <Layers className="h-9 w-9 text-[#2c6305]" />
              <h2 className="text-base font-extrabold text-[#20271e]">No Micro-App Loaded</h2>
              <p className="max-w-sm text-xs font-semibold">
                Use the AI Interaction Panel on the right to compile a new micro-application from
                natural language.
              </p>
            </div>
          ) : (
            children ?? <AppSpecRenderer spec={appSpec} />
          )}
        </div>
      </div>
    </main>
  );
}
