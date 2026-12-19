import { useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Download,
  Headphones,
  MessageSquareText,
  Pencil,
  Play,
  Presentation,
  RefreshCw,
  X,
} from "lucide-react";

export interface SlideMetric {
  value: string;
  label: string;
  sublabel?: string;
}

export interface SlideChartBar {
  label: string;
  value_label: string;
  percent: number;
}

export interface SlideCardItem {
  title: string;
  body: string;
}

export interface StudioSlide {
  slide_number: number;
  title: string;
  subtitle?: string;
  layout: string;
  metrics?: SlideMetric[];
  chart_title?: string;
  chart_bars?: SlideChartBar[];
  cards?: SlideCardItem[];
  bullets: string[];
  highlight?: string;
  speaker_notes?: string[];
}

export interface StudioSlideDeck {
  title: string;
  subtitle: string;
  slides: StudioSlide[];
  message_count: number;
  source_count: number;
}

interface SlideDeckStudioProps {
  notebookTitle: string;
  notebookId: string;
  backendUrl: string;
  deck: StudioSlideDeck;
  busy: boolean;
  onUpdateDeck: (next: StudioSlideDeck) => void;
  onRegenerate: () => void;
  onClose: () => void;
  hasAudioOverview?: boolean;
}

export function SlideDeckStudio({
  notebookTitle,
  notebookId,
  backendUrl,
  deck,
  busy,
  onUpdateDeck,
  onRegenerate,
  onClose,
  hasAudioOverview,
}: SlideDeckStudioProps) {
  const [slideIndex, setSlideIndex] = useState(0);
  const [isEditing, setIsEditing] = useState(false);
  const [isPresenting, setIsPresenting] = useState(false);
  const [notesOpen, setNotesOpen] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");

  const slides = deck.slides;
  const safeIndex = Math.min(slideIndex, Math.max(0, slides.length - 1));
  const cur = slides[safeIndex];

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isEditing) return;
      if (e.key === "ArrowRight") {
        setSlideIndex((i) => Math.min(slides.length - 1, i + 1));
      } else if (e.key === "ArrowLeft") {
        setSlideIndex((i) => Math.max(0, i - 1));
      } else if (e.key === "Escape" && isPresenting) {
        setIsPresenting(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [slides.length, isEditing, isPresenting]);

  const handleExportPptx = async () => {
    setExporting(true);
    setExportError("");
    try {
      const base = backendUrl.replace(/\/+$/, "");
      const resp = await fetch(
        `${base}/api/v1/notebooks/${encodeURIComponent(notebookId)}/studio/slide-deck/export-pptx`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(deck),
        }
      );
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err?.detail || `Export failed (${resp.status})`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${deck.title.replace(/[^a-z0-9]+/gi, "_").toLowerCase() || "slide_deck"}.pptx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  };

  const updateCurrentSlide = (patch: Partial<StudioSlide>) => {
    const nextSlides = slides.map((s, idx) => (idx === safeIndex ? { ...s, ...patch } : s));
    onUpdateDeck({ ...deck, slides: nextSlides });
  };

  const renderSlideBody = (slide: StudioSlide, compact = false) => {
    const metrics = slide.metrics || [];
    const cards = slide.cards || [];
    const bars = slide.chart_bars || [];
    const bullets = slide.bullets || [];

    return (
      <div className={`flex h-full flex-col justify-between ${compact ? "gap-1.5" : "gap-5"}`}>
        {/* Title & Subtitle */}
        <div className="shrink-0">
          <h2
            className={`${
              compact ? "text-[10px] leading-tight" : "text-3xl leading-tight"
            } font-extrabold text-[#20271e]`}
          >
            {slide.title}
          </h2>
          {slide.subtitle && (
            <p className={`${compact ? "text-[7.5px] mt-0.5 line-clamp-1" : "text-base mt-1.5"} font-medium text-[#5c6659]`}>
              {slide.subtitle}
            </p>
          )}
        </div>

        {/* Middle Content Expands to Fill 16:9 Slide */}
        <div className={`flex min-h-0 flex-1 flex-col justify-evenly ${compact ? "gap-1.5" : "gap-5"}`}>
          {/* KPI Metric Cards */}
          {metrics.length > 0 && (
            <div className={`grid gap-3 ${metrics.length === 2 ? "grid-cols-2" : "grid-cols-3"}`}>
              {metrics.slice(0, 3).map((m, i) => (
                <div
                  key={`${m.label}-${i}`}
                  className={`flex flex-col justify-center rounded-xl border border-[#f5d5d8] bg-[#fff5f6] ${
                    compact ? "p-1.5" : "px-5 py-4"
                  }`}
                >
                  <div className={`${compact ? "text-[9px]" : "text-2xl"} font-extrabold text-[#20271e]`}>
                    {m.value}
                  </div>
                  <div className={`${compact ? "text-[6.5px]" : "text-sm"} font-bold text-[#a22f39]`}>
                    {m.label}
                  </div>
                  {!compact && m.sublabel && (
                    <div className="mt-1 text-xs font-medium text-[#5c6659]">{m.sublabel}</div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Structured Cards */}
          {cards.length > 0 && (
            <div className={`grid gap-3.5 ${cards.length === 2 ? "grid-cols-2" : "grid-cols-3"}`}>
              {cards.slice(0, 3).map((c, i) => (
                <div
                  key={`${c.title}-${i}`}
                  className={`flex flex-col justify-between rounded-xl border border-[#e3e8e1] bg-[#f8fbf7] ${
                    compact ? "p-1.5" : "p-5"
                  }`}
                >
                  <div className={`${compact ? "text-[7.5px]" : "text-base"} font-extrabold text-[#20271e]`}>
                    {c.title}
                  </div>
                  {!compact && (
                    <p className="mt-2 text-sm leading-relaxed font-medium text-[#5c6659]">{c.body}</p>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Chart + Key Takeaways Split */}
          {(bars.length > 0 || bullets.length > 0) && (
            <div className={`grid items-center gap-6 ${bars.length > 0 && bullets.length > 0 ? "grid-cols-1 md:grid-cols-2" : "grid-cols-1"}`}>
              {bars.length > 0 && (
                <div className="space-y-2.5">
                  <div className={`${compact ? "text-[7.5px]" : "text-sm"} font-extrabold text-[#20271e]`}>
                    {slide.chart_title || "Comparison"}
                  </div>
                  <div className={compact ? "space-y-1" : "space-y-3"}>
                    {bars.slice(0, 4).map((b, idx) => (
                      <div key={`${b.label}-${idx}`} className="flex items-center gap-2.5">
                        <span
                          className={`${
                            compact ? "w-12 text-[6.5px]" : "w-36 text-sm"
                          } shrink-0 truncate font-semibold text-[#3b4438]`}
                        >
                          {b.label}
                        </span>
                        <div className={`flex-1 overflow-hidden rounded-md bg-[#eef2ed] ${compact ? "h-2" : "h-5"}`}>
                          <div
                            className="h-full rounded-md transition-all"
                            style={{
                              width: `${Math.max(6, Math.min(100, b.percent))}%`,
                              backgroundColor: idx === 0 ? "#cbd5e1" : idx === 1 ? "#f3a6ad" : "#e06d77",
                            }}
                          />
                        </div>
                        <span className={`${compact ? "text-[6.5px]" : "text-sm"} w-14 shrink-0 text-right font-extrabold text-[#20271e]`}>
                          {b.value_label}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {bullets.length > 0 && (
                <div className={!compact && bars.length === 0 ? "rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-5" : ""}>
                  <div className={`${compact ? "text-[7.5px]" : "text-sm"} mb-2 font-extrabold text-[#20271e]`}>
                    Key Takeaways
                  </div>
                  <ul className={`list-disc pl-5 ${compact ? "space-y-0.5 text-[6.5px]" : "space-y-2.5 text-sm"} font-medium text-[#3b4438]`}>
                    {bullets.map((b, i) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Highlight Banner */}
        {!compact && slide.highlight && (
          <div className="shrink-0 rounded-xl border border-[#f5c2c7] bg-[#fff5f6] px-5 py-3 text-sm font-extrabold text-[#a22f39]">
            {slide.highlight}
          </div>
        )}
      </div>
    );
  };

  if (!cur) return null;

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#f7faf6] text-[#20271e]">
      {/* Top Studio Header */}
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
          <span className="rounded-full bg-[#ffd8db] px-3 py-1 text-xs font-extrabold text-[#a22f39] inline-flex items-center gap-1.5">
            <Presentation className="h-3.5 w-3.5" />
            Slide Deck
          </span>
          <h1 className="text-sm font-extrabold text-[#20271e] truncate max-w-[280px]">{deck.title}</h1>
          <div className="flex items-center gap-1 rounded-lg border border-[#e3e8e1] bg-[#fafcf9] px-2 py-1 text-xs font-bold text-[#5c6659]">
            <button
              type="button"
              disabled={safeIndex <= 0}
              onClick={() => setSlideIndex((i) => Math.max(0, i - 1))}
              className="disabled:opacity-35 cursor-pointer"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="px-1 font-mono text-[11px] font-extrabold text-[#20271e]">
              Slide {safeIndex + 1} of {slides.length}
            </span>
            <button
              type="button"
              disabled={safeIndex >= slides.length - 1}
              onClick={() => setSlideIndex((i) => Math.min(slides.length - 1, i + 1))}
              className="disabled:opacity-35 cursor-pointer"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onRegenerate}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            Regenerate
          </button>
          <button
            type="button"
            onClick={() => setIsPresenting(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <Play className="h-3.5 w-3.5 text-[#a22f39]" />
            Present
          </button>
          <button
            type="button"
            onClick={() => setIsEditing((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-extrabold cursor-pointer ${
              isEditing
                ? "border-[#a22f39] bg-[#ffd8db] text-[#a22f39]"
                : "border-[#e3e8e1] bg-white text-[#20271e] hover:bg-[#f2f6f0]"
            }`}
          >
            <Pencil className="h-3.5 w-3.5" />
            {isEditing ? "Done Editing" : "Edit"}
          </button>
          <button
            type="button"
            onClick={() => void handleExportPptx()}
            disabled={exporting}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#58cc02] px-3.5 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#4cb302] cursor-pointer disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            {exporting ? "Exporting..." : "Export PPTX"}
          </button>
        </div>
      </header>

      {exportError && (
        <div className="mx-4 mt-2 rounded-xl border border-[#f5c2c7] bg-[#ffd8db] px-3 py-2 text-xs font-bold text-[#a22f39]">
          {exportError}
        </div>
      )}

      {/* Main Split: Left Studio Outputs Sidebar + Center Slide Stage */}
      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-64 shrink-0 flex-col border-r border-[#e3e8e1] bg-white p-3.5 lg:flex">
          <div className="mb-3 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
            Studio Outputs
          </div>
          <div className="space-y-2">
            {hasAudioOverview && (
              <button
                type="button"
                onClick={onClose}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-2.5 text-left hover:bg-[#f2f6f0] cursor-pointer"
              >
                <Headphones className="h-4 w-4 text-[#175d91]" />
                <div className="min-w-0">
                  <div className="truncate text-xs font-extrabold text-[#20271e]">Audio Overview</div>
                  <div className="text-[10px] font-semibold text-[#5c6659]">Open in Studio</div>
                </div>
              </button>
            )}
            <div className="flex items-center gap-2.5 rounded-xl border border-[#f5c2c7] bg-[#fff5f6] p-2.5">
              <Presentation className="h-4 w-4 shrink-0 text-[#a22f39]" />
              <div className="min-w-0">
                <div className="truncate text-xs font-extrabold text-[#20271e]">{deck.title}</div>
                <div className="text-[10px] font-semibold text-[#5c6659]">
                  {slides.length} slides · {deck.message_count} chats · {deck.source_count} sources
                </div>
              </div>
            </div>
          </div>
        </aside>

        {/* Center Slide Stage + Filmstrip + Speaker Notes */}
        <main className="flex min-w-0 flex-1 flex-col overflow-y-auto p-5">
          {/* 16:9 Slide Card */}
          <div className="mx-auto flex aspect-video w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-[#e3e8e1] bg-white p-8 shadow-md">
            {isEditing ? (
              <div className="space-y-3">
                <input
                  type="text"
                  value={cur.title}
                  onChange={(e) => updateCurrentSlide({ title: e.target.value })}
                  className="w-full rounded-xl border border-[#cdd6ca] px-3 py-2 text-lg font-extrabold text-[#20271e]"
                />
                <input
                  type="text"
                  value={cur.subtitle || ""}
                  onChange={(e) => updateCurrentSlide({ subtitle: e.target.value })}
                  placeholder="Slide subtitle..."
                  className="w-full rounded-xl border border-[#cdd6ca] px-3 py-1.5 text-sm font-medium text-[#5c6659]"
                />
                <textarea
                  rows={4}
                  value={cur.bullets.join("\n")}
                  onChange={(e) =>
                    updateCurrentSlide({
                      bullets: e.target.value.split("\n").map((l) => l.trim()).filter(Boolean),
                    })
                  }
                  placeholder="One bullet per line..."
                  className="w-full rounded-xl border border-[#cdd6ca] px-3 py-2 text-xs font-medium text-[#20271e]"
                />
                <input
                  type="text"
                  value={cur.highlight || ""}
                  onChange={(e) => updateCurrentSlide({ highlight: e.target.value })}
                  placeholder="Key highlight callout..."
                  className="w-full rounded-xl border border-[#cdd6ca] px-3 py-1.5 text-xs font-bold text-[#a22f39]"
                />
              </div>
            ) : (
              renderSlideBody(cur, false)
            )}
          </div>

          {/* Filmstrip Thumbnails */}
          <div className="mx-auto mt-4 flex w-full max-w-4xl gap-2.5 overflow-x-auto pb-2">
            {slides.map((s, idx) => (
              <button
                key={s.slide_number}
                type="button"
                onClick={() => setSlideIndex(idx)}
                className={`group flex w-40 shrink-0 flex-col items-center gap-1 cursor-pointer`}
              >
                <div
                  className={`aspect-video w-full overflow-hidden rounded-xl border bg-white p-2 text-left transition-all ${
                    idx === safeIndex
                      ? "border-2 border-[#e06d77] shadow-sm"
                      : "border-[#e3e8e1] hover:border-[#cdd6ca]"
                  }`}
                >
                  {renderSlideBody(s, true)}
                </div>
                <span
                  className={`text-[11px] font-bold ${
                    idx === safeIndex ? "text-[#a22f39]" : "text-[#5c6659]"
                  }`}
                >
                  {s.slide_number}
                </span>
              </button>
            ))}
          </div>

          {/* Speaker Notes Drawer */}
          <div className="mx-auto mt-2 w-full max-w-4xl rounded-2xl border border-[#e3e8e1] bg-white">
            <button
              type="button"
              onClick={() => setNotesOpen((v) => !v)}
              className="flex w-full items-center justify-between px-4 py-2.5 text-xs font-extrabold text-[#20271e] cursor-pointer"
            >
              <span className="inline-flex items-center gap-2">
                <MessageSquareText className="h-3.5 w-3.5 text-[#5c6659]" />
                Speaker Notes · Slide {safeIndex + 1}
              </span>
              {notesOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
            {notesOpen && (
              <div className="border-t border-[#e3e8e1] px-5 py-3">
                {cur.speaker_notes && cur.speaker_notes.length > 0 ? (
                  <ul className="list-disc space-y-1 pl-4 text-xs font-medium text-[#3b4438]">
                    {cur.speaker_notes.map((n, i) => (
                      <li key={i}>{n}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs font-medium text-[#5c6659]">No speaker notes for this slide.</p>
                )}
              </div>
            )}
          </div>
        </main>
      </div>

      {/* Fullscreen Presenter Overlay */}
      {isPresenting && (
        <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#141913]/95 p-8">
          <button
            type="button"
            onClick={() => setIsPresenting(false)}
            aria-label="Exit Presentation"
            className="absolute top-5 right-5 rounded-xl bg-white/10 p-2 text-white hover:bg-white/20 cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
          <div className="flex aspect-video w-full max-w-5xl flex-col justify-between overflow-y-auto rounded-3xl bg-white p-10 shadow-2xl">
            {renderSlideBody(cur, false)}
          </div>
          <div className="mt-5 flex items-center gap-4 text-white">
            <button
              type="button"
              disabled={safeIndex <= 0}
              onClick={() => setSlideIndex((i) => Math.max(0, i - 1))}
              className="rounded-xl bg-white/10 px-4 py-2 text-xs font-extrabold disabled:opacity-35 cursor-pointer"
            >
              Previous
            </button>
            <span className="font-mono text-xs font-bold">
              {safeIndex + 1} / {slides.length}
            </span>
            <button
              type="button"
              disabled={safeIndex >= slides.length - 1}
              onClick={() => setSlideIndex((i) => Math.min(slides.length - 1, i + 1))}
              className="rounded-xl bg-[#58cc02] px-4 py-2 text-xs font-extrabold text-[#20271e] disabled:opacity-35 cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
