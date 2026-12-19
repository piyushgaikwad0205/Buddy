import { useEffect, useState } from "react";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  Headphones,
  Layers,
  Lightbulb,
  Network,
  Presentation,
  RefreshCw,
  RotateCcw,
  Shuffle,
} from "lucide-react";

export interface StudioFlashcard {
  id: string;
  front: string;
  back: string;
  hint?: string;
  tag: string;
  source: string;
}

export interface StudioFlashcardDeck {
  title: string;
  subtitle: string;
  cards: StudioFlashcard[];
  message_count: number;
  source_count: number;
}

interface FlashcardsStudioProps {
  notebookTitle: string;
  deck: StudioFlashcardDeck;
  busy: boolean;
  onRegenerate: () => void;
  onClose: () => void;
  onOpenAudioOverview?: () => void;
  onOpenSlideDeck?: () => void;
  onOpenMindMap?: () => void;
  hasAudioOverview?: boolean;
  hasSlideDeck?: boolean;
  hasMindMap?: boolean;
}

export function FlashcardsStudio({
  notebookTitle,
  deck,
  busy,
  onRegenerate,
  onClose,
  onOpenAudioOverview,
  onOpenSlideDeck,
  onOpenMindMap,
  hasAudioOverview,
  hasSlideDeck,
  hasMindMap,
}: FlashcardsStudioProps) {
  const [cards, setCards] = useState<StudioFlashcard[]>(deck.cards);
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [showHint, setShowHint] = useState(false);
  const [mastered, setMastered] = useState<Record<string, boolean>>({});
  const [reviewOnly, setReviewOnly] = useState(false);

  useEffect(() => {
    setCards(deck.cards);
    setIndex(0);
    setFlipped(false);
    setShowHint(false);
    setMastered({});
  }, [deck]);

  const visibleCards = reviewOnly ? cards.filter((c) => !mastered[c.id]) : cards;
  const safeIndex = Math.min(index, Math.max(0, visibleCards.length - 1));
  const cur = visibleCards[safeIndex];
  const masteredCount = cards.filter((c) => mastered[c.id]).length;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code === "Space") {
        e.preventDefault();
        setFlipped((f) => !f);
      } else if (e.key === "ArrowRight" && visibleCards.length > 0) {
        setIndex((i) => Math.min(visibleCards.length - 1, i + 1));
        setFlipped(false);
        setShowHint(false);
      } else if (e.key === "ArrowLeft" && visibleCards.length > 0) {
        setIndex((i) => Math.max(0, i - 1));
        setFlipped(false);
        setShowHint(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visibleCards.length]);

  const handleShuffle = () => {
    const copy = [...cards];
    for (let i = copy.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    setCards(copy);
    setIndex(0);
    setFlipped(false);
    setShowHint(false);
  };

  const handleMark = (isKnown: boolean) => {
    if (!cur) return;
    setMastered((prev) => ({ ...prev, [cur.id]: isKnown }));
    setFlipped(false);
    setShowHint(false);
    if (safeIndex < visibleCards.length - 1) {
      setIndex(safeIndex + 1);
    } else if (reviewOnly) {
      setIndex(0);
    }
  };

  const handleExportCsv = () => {
    const esc = (s: string) => `"${String(s || "").replace(/"/g, '""')}"`;
    const csv = [
      "front,back,tag,source",
      ...cards.map((c) => [esc(c.front), esc(c.back), esc(c.tag), esc(c.source)].join(",")),
    ].join("\n");
    const url = `data:text/csv;charset=utf-8,${encodeURIComponent(csv)}`;
    const a = document.createElement("a");
    a.href = url;
    a.download = `${deck.title.replace(/[^a-z0-9]+/gi, "_").toLowerCase() || "flashcards"}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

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
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#ffeca6] px-3 py-1 text-xs font-extrabold text-[#7a4a00]">
            <Layers className="h-3.5 w-3.5" />
            Flashcards
          </span>
          <div>
            <h1 className="text-sm font-extrabold text-[#20271e]">{deck.title}</h1>
            <p className="text-[11px] font-semibold text-[#5c6659]">
              Mastered {masteredCount} of {cards.length} cards
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setReviewOnly((v) => !v);
              setIndex(0);
              setFlipped(false);
            }}
            className={`rounded-xl border px-3 py-1.5 text-xs font-extrabold cursor-pointer ${
              reviewOnly
                ? "border-[#f6d365] bg-[#ffeca6] text-[#7a4a00]"
                : "border-[#e3e8e1] bg-white text-[#20271e] hover:bg-[#f2f6f0]"
            }`}
          >
            {reviewOnly ? "Showing To Review" : "All Cards"}
          </button>
          <button
            type="button"
            onClick={handleShuffle}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <Shuffle className="h-3.5 w-3.5" />
            Shuffle
          </button>
          <button
            type="button"
            onClick={() => {
              setMastered({});
              setReviewOnly(false);
              setIndex(0);
              setFlipped(false);
            }}
            className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f2f6f0] cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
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
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#58cc02] px-3.5 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#4cb302] cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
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
            {hasMindMap && onOpenMindMap && (
              <button
                type="button"
                onClick={onOpenMindMap}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-2.5 text-left hover:bg-[#f2f6f0] cursor-pointer"
              >
                <Network className="h-4 w-4 text-[#72366e]" />
                <div className="min-w-0">
                  <div className="truncate text-xs font-extrabold text-[#20271e]">Mind Map</div>
                  <div className="text-[10px] font-semibold text-[#5c6659]">Open Radial Map</div>
                </div>
              </button>
            )}
            <div className="flex items-center gap-2.5 rounded-xl border border-[#f6d365] bg-[#fff9e2] p-2.5">
              <Layers className="h-4 w-4 shrink-0 text-[#7a4a00]" />
              <div className="min-w-0">
                <div className="truncate text-xs font-extrabold text-[#20271e]">{deck.title}</div>
                <div className="text-[10px] font-semibold text-[#5c6659]">
                  {cards.length} cards · {deck.message_count} chats
                </div>
              </div>
            </div>
          </div>
        </aside>

        {/* Center Study Stage */}
        <main className="flex flex-1 flex-col items-center justify-center p-6">
          {/* Mastery Progress Bar */}
          <div className="mb-5 w-full max-w-2xl">
            <div className="mb-1.5 flex items-center justify-between text-xs font-bold text-[#5c6659]">
              <span>Mastery Progress</span>
              <span className="font-mono text-[#2c6305]">
                {masteredCount} / {cards.length}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[#e3e8e1]">
              <div
                className="h-full rounded-full bg-[#58cc02] transition-all"
                style={{ width: `${cards.length ? (masteredCount / cards.length) * 100 : 0}%` }}
              />
            </div>
          </div>

          {!cur ? (
            <div className="w-full max-w-2xl rounded-3xl border border-[#9be06c] bg-white p-10 text-center shadow-md">
              <h2 className="text-2xl font-extrabold text-[#2c6305]">All Cards Mastered!</h2>
              <p className="mt-2 text-sm font-semibold text-[#5c6659]">
                You reviewed every card in this deck. Switch back to All Cards or Reset to practice again.
              </p>
              <button
                type="button"
                onClick={() => setReviewOnly(false)}
                className="mt-5 rounded-xl bg-[#58cc02] px-5 py-2.5 text-xs font-extrabold text-[#20271e] cursor-pointer"
              >
                Show All Cards
              </button>
            </div>
          ) : (
            <>
              {/* Interactive Flip Card */}
              <div
                role="button"
                tabIndex={0}
                onClick={() => setFlipped((f) => !f)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") setFlipped((f) => !f);
                }}
                className={`flex min-h-[320px] w-full max-w-2xl cursor-pointer flex-col justify-between rounded-3xl border-2 p-8 shadow-lg transition-all ${
                  flipped
                    ? "border-[#9be06c] bg-[#f8fff4]"
                    : "border-[#e3e8e1] bg-white hover:border-[#cdd6ca]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="rounded-full bg-[#ffeca6] px-3 py-1 text-[11px] font-extrabold text-[#7a4a00]">
                    {cur.tag}
                  </span>
                  <div className="flex items-center gap-2">
                    {mastered[cur.id] && (
                      <span className="rounded-full bg-[#d7ffb8] px-2.5 py-0.5 text-[10px] font-extrabold text-[#2c6305]">
                        Mastered
                      </span>
                    )}
                    <span className="font-mono text-xs font-bold text-[#5c6659]">
                      {safeIndex + 1} / {visibleCards.length}
                    </span>
                  </div>
                </div>

                <div className="my-6 text-center">
                  <div className="mb-2 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
                    {flipped ? "Answer" : "Question / Concept"}
                  </div>
                  <p className="text-xl leading-relaxed font-extrabold text-[#20271e]">
                    {flipped ? cur.back : cur.front}
                  </p>
                  {!flipped && showHint && cur.hint && (
                    <div className="mx-auto mt-4 max-w-md rounded-xl border border-[#f6d365] bg-[#fff9e2] px-4 py-2 text-xs font-bold text-[#7a4a00]">
                      Hint: {cur.hint}
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between text-[11px] font-semibold text-[#5c6659]">
                  <span>Source: {cur.source}</span>
                  <div className="flex items-center gap-3">
                    {!flipped && cur.hint && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setShowHint((h) => !h);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#f6d365] bg-[#fff9e2] px-2.5 py-1 font-bold text-[#7a4a00] cursor-pointer"
                      >
                        <Lightbulb className="h-3 w-3" />
                        {showHint ? "Hide Hint" : "Show Hint"}
                      </button>
                    )}
                    <span>Click card or press Space to flip</span>
                  </div>
                </div>
              </div>

              {/* Navigation & Mastery Buttons */}
              <div className="mt-5 flex w-full max-w-2xl items-center justify-between gap-3">
                <button
                  type="button"
                  disabled={safeIndex <= 0}
                  onClick={() => {
                    setIndex((i) => Math.max(0, i - 1));
                    setFlipped(false);
                    setShowHint(false);
                  }}
                  className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-4 py-2.5 text-xs font-extrabold text-[#20271e] disabled:opacity-40 cursor-pointer"
                >
                  <ChevronLeft className="h-4 w-4" /> Prev
                </button>

                <div className="flex items-center gap-2.5">
                  <button
                    type="button"
                    onClick={() => handleMark(false)}
                    className="rounded-xl border border-[#f6d365] bg-[#ffeca6] px-4 py-2.5 text-xs font-extrabold text-[#7a4a00] hover:bg-[#ffe282] cursor-pointer"
                  >
                    Still Learning
                  </button>
                  <button
                    type="button"
                    onClick={() => handleMark(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#58cc02] px-5 py-2.5 text-xs font-extrabold text-[#20271e] hover:bg-[#4cb302] cursor-pointer"
                  >
                    <Check className="h-4 w-4" />
                    Got It
                  </button>
                </div>

                <button
                  type="button"
                  disabled={safeIndex >= visibleCards.length - 1}
                  onClick={() => {
                    setIndex((i) => Math.min(visibleCards.length - 1, i + 1));
                    setFlipped(false);
                    setShowHint(false);
                  }}
                  className="inline-flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-4 py-2.5 text-xs font-extrabold text-[#20271e] disabled:opacity-40 cursor-pointer"
                >
                  Next <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
