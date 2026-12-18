import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  Laptop,
  Pencil,
  Redo2,
  Rocket,
  Smartphone,
  Tablet,
  Undo2,
} from "lucide-react";
import { useCanvasStore, type ViewportSize } from "../../store/canvasStore";

interface TopToolbarProps {
  onUndo?: () => void;
  onRedo?: () => void;
  onPublish?: () => void;
  onBack?: () => void;
}

const VIEWPORTS: { id: ViewportSize; label: string; icon: typeof Laptop }[] = [
  { id: "desktop", label: "Desktop viewport", icon: Laptop },
  { id: "tablet", label: "Tablet viewport", icon: Tablet },
  { id: "mobile", label: "Mobile viewport", icon: Smartphone },
];

export function TopToolbar({ onUndo, onRedo, onPublish, onBack }: TopToolbarProps) {
  const {
    appName,
    saveStatus,
    mode,
    viewport,
    appVersion,
    canUndo,
    canRedo,
    setMode,
    setViewport,
    undo,
    redo,
  } = useCanvasStore();

  const statusLabel =
    saveStatus === "saving"
      ? "Saving..."
      : saveStatus === "unsaved"
        ? "Unsaved"
        : saveStatus === "error"
          ? "Sync error"
          : "Saved";

  return (
    <header
      className="flex h-14 shrink-0 items-center justify-between border-b border-[#e3e8e1] bg-white px-4"
      aria-label="Canvas Toolbar"
    >
      <div className="flex items-center gap-3 min-w-0">
        {onBack && (
          <button
            type="button"
            onClick={onBack}
            aria-label="Back to Notebook"
            title="Back to Notebook"
            className="inline-flex items-center gap-1 rounded-lg border border-[#e3e8e1] bg-[#fafcf9] px-2.5 py-1 text-xs font-bold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Notebook
          </button>
        )}
        <img src="/src/assets/Buddylogo.png" alt="Buddy" className="h-7 w-auto object-contain" />
        <span className="h-5 w-px bg-[#e3e8e1]" aria-hidden="true" />
        <h1 className="truncate text-sm font-extrabold text-[#20271e]">{appName}</h1>
        <span
          className="inline-flex items-center gap-1 rounded-full bg-[#d7ffb8] px-2.5 py-0.5 text-xs font-bold text-[#2c6305]"
          data-testid="save-status"
        >
          <CheckCircle2 className="h-3.5 w-3.5" />
          {statusLabel}
        </span>
        <span
          className="rounded-md border border-[#e3e8e1] bg-[#fafcf9] px-2 py-0.5 font-mono text-xs font-bold text-[#5c6659]"
          data-testid="version-indicator"
        >
          v{appVersion}
        </span>
      </div>

      <div className="flex items-center gap-2">
        <div className="flex items-center rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-0.5">
          <button
            type="button"
            onClick={onUndo ?? undo}
            disabled={!canUndo}
            aria-label="Undo"
            title="Undo"
            className="rounded-md p-1.5 text-[#20271e] hover:bg-white disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
          >
            <Undo2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onRedo ?? redo}
            disabled={!canRedo}
            aria-label="Redo"
            title="Redo"
            className="rounded-md p-1.5 text-[#20271e] hover:bg-white disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
          >
            <Redo2 className="h-4 w-4" />
          </button>
        </div>

        <div
          className="flex items-center rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-0.5"
          role="group"
          aria-label="Viewport size"
        >
          {VIEWPORTS.map((vp) => {
            const Icon = vp.icon;
            const active = viewport === vp.id;
            return (
              <button
                key={vp.id}
                type="button"
                onClick={() => setViewport(vp.id)}
                aria-label={vp.label}
                aria-pressed={active}
                title={vp.label}
                className={`rounded-md p-1.5 cursor-pointer transition-colors ${
                  active
                    ? "bg-[#ddf4ff] text-[#175d91]"
                    : "text-[#5c6659] hover:bg-white hover:text-[#20271e]"
                }`}
              >
                <Icon className="h-4 w-4" />
              </button>
            );
          })}
        </div>

        <div
          className="flex items-center rounded-lg border border-[#e3e8e1] bg-[#fafcf9] p-0.5"
          role="group"
          aria-label="Editor mode"
        >
          <button
            type="button"
            onClick={() => setMode("edit")}
            aria-pressed={mode === "edit"}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-bold cursor-pointer ${
              mode === "edit"
                ? "bg-[#d7ffb8] text-[#2c6305]"
                : "text-[#5c6659] hover:text-[#20271e]"
            }`}
          >
            <Pencil className="h-3.5 w-3.5" />
            Edit
          </button>
          <button
            type="button"
            onClick={() => setMode("preview")}
            aria-pressed={mode === "preview"}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-bold cursor-pointer ${
              mode === "preview"
                ? "bg-[#d7ffb8] text-[#2c6305]"
                : "text-[#5c6659] hover:text-[#20271e]"
            }`}
          >
            <Eye className="h-3.5 w-3.5" />
            Preview
          </button>
        </div>

        <button
          type="button"
          onClick={onPublish}
          className="inline-flex items-center gap-1.5 rounded-lg border-b-2 border-[#46a302] bg-[#58cc02] px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#62dc07] cursor-pointer"
        >
          <Rocket className="h-3.5 w-3.5" />
          Publish
        </button>
      </div>
    </header>
  );
}
