import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Headphones,
  HelpCircle,
  Layers,
  Lightbulb,
  Network,
  Presentation,
  RefreshCw,
  RotateCcw,
  Trophy,
  XCircle,
} from "lucide-react";

export interface StudioQuizQuestion {
  id: string;
  question: string;
  options: string[];
  correct_index: number;
  explanation: string;
  hint?: string;
  topic: string;
  source: string;
}

export interface StudioQuiz {
  title: string;
  subtitle: string;
  questions: StudioQuizQuestion[];
  message_count: number;
  source_count: number;
}

interface QuizStudioProps {
  notebookTitle: string;
  quiz: StudioQuiz;
  busy: boolean;
  onRegenerate: () => void;
  onClose: () => void;
  onOpenAudioOverview?: () => void;
  onOpenSlideDeck?: () => void;
  onOpenMindMap?: () => void;
  onOpenFlashcards?: () => void;
  hasAudioOverview?: boolean;
  hasSlideDeck?: boolean;
  hasMindMap?: boolean;
  hasFlashcards?: boolean;
}

const OPTION_LETTERS = ["A", "B", "C", "D"];

export function QuizStudio({
  notebookTitle,
  quiz,
  busy,
  onRegenerate,
  onClose,
  onOpenAudioOverview,
  onOpenSlideDeck,
  onOpenMindMap,
  onOpenFlashcards,
  hasAudioOverview,
  hasSlideDeck,
  hasMindMap,
  hasFlashcards,
}: QuizStudioProps) {
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [showHint, setShowHint] = useState<Record<string, boolean>>({});
  const [showSummary, setShowSummary] = useState(false);

  useEffect(() => {
    setIndex(0);
    setAnswers({});
    setShowHint({});
    setShowSummary(false);
  }, [quiz]);

  const questions = quiz.questions;
  const cur = questions[index];
  const answeredCount = questions.filter((q) => answers[q.id] !== undefined).length;
  const correctCount = questions.filter((q) => answers[q.id] === q.correct_index).length;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (showSummary || !cur) return;
      if (e.key === "ArrowRight") {
        setIndex((i) => Math.min(questions.length - 1, i + 1));
      } else if (e.key === "ArrowLeft") {
        setIndex((i) => Math.max(0, i - 1));
      } else if (["1", "2", "3", "4"].includes(e.key) && answers[cur.id] === undefined) {
        const idx = Number(e.key) - 1;
        if (idx >= 0 && idx < cur.options.length) {
          setAnswers((prev) => ({ ...prev, [cur.id]: idx }));
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [answers, cur, questions.length, showSummary]);

  const handleSelectOption = (optIdx: number) => {
    if (!cur || answers[cur.id] !== undefined) return;
    setAnswers((prev) => ({ ...prev, [cur.id]: optIdx }));
  };

  const handleRetake = () => {
    setAnswers({});
    setShowHint({});
    setIndex(0);
    setShowSummary(false);
  };

  const scorePct =
    questions.length > 0 ? Math.round((correctCount / questions.length) * 100) : 0;

  return (
    <div className="flex h-screen flex-col bg-[#f7faf7] text-[#20271e] font-['Nunito',sans-serif]">
      {/* Top Bar */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#e3e8e1] bg-white px-5">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onClose}
            className="flex items-center gap-1.5 rounded-xl border border-[#e3e8e1] bg-[#f7faf7] px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#eef4ec] cursor-pointer"
          >
            <ChevronLeft className="h-4 w-4" />
            Back to Notebook
          </button>
          <span className="truncate text-sm font-extrabold text-[#20271e]">
            {notebookTitle}
          </span>
          <span className="rounded-full bg-[#e3e8e1] px-2.5 py-0.5 text-[11px] font-bold text-[#4a5447]">
            {quiz.source_count} sources
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleRetake}
            className="flex items-center gap-1.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retake
          </button>
          <button
            type="button"
            onClick={onRegenerate}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-xl bg-[#2c6305] px-3.5 py-1.5 text-xs font-extrabold text-white hover:bg-[#235004] disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            {busy ? "Generating..." : "Regenerate Quiz"}
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Left Studio Switcher */}
        <aside className="hidden w-64 shrink-0 flex-col justify-between border-r border-[#e3e8e1] bg-white p-4 md:flex">
          <div>
            <div className="mb-3 text-xs font-extrabold uppercase tracking-wider text-[#5c6659]">
              Studio
            </div>
            <div className="space-y-2">
              <button
                type="button"
                onClick={onOpenAudioOverview}
                disabled={!hasAudioOverview}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-2.5 text-left text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-45 cursor-pointer"
              >
                <Headphones className="h-4 w-4 text-[#175d91]" />
                Audio Overview
              </button>
              <button
                type="button"
                onClick={onOpenSlideDeck}
                disabled={!hasSlideDeck}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-2.5 text-left text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-45 cursor-pointer"
              >
                <Presentation className="h-4 w-4 text-[#a22f39]" />
                Slide Deck
              </button>
              <button
                type="button"
                onClick={onOpenMindMap}
                disabled={!hasMindMap}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-2.5 text-left text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-45 cursor-pointer"
              >
                <Network className="h-4 w-4 text-[#72366e]" />
                Mind Map
              </button>
              <button
                type="button"
                onClick={onOpenFlashcards}
                disabled={!hasFlashcards}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-2.5 text-left text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-45 cursor-pointer"
              >
                <Layers className="h-4 w-4 text-[#7a6016]" />
                Flashcards
              </button>
              <div className="flex w-full items-center gap-2.5 rounded-xl border border-[#a8e882] bg-[#d7ffb8] px-3 py-2.5 text-xs font-extrabold text-[#2c6305]">
                <HelpCircle className="h-4 w-4" />
                Quiz
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-[#e3e8e1] bg-[#f7faf7] p-3 text-xs">
            <div className="font-extrabold text-[#20271e]">Quiz Progress</div>
            <div className="mt-1 font-semibold text-[#5c6659]">
              {answeredCount} of {questions.length} answered · {correctCount} correct
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#e3e8e1]">
              <div
                className="h-full rounded-full bg-[#58cc02] transition-all"
                style={{
                  width: `${questions.length ? (answeredCount / questions.length) * 100 : 0}%`,
                }}
              />
            </div>
            {answeredCount === questions.length && questions.length > 0 && (
              <button
                type="button"
                onClick={() => setShowSummary(true)}
                className="mt-3 w-full rounded-lg bg-[#2c6305] px-2.5 py-1.5 text-[11px] font-extrabold text-white hover:bg-[#235004] cursor-pointer"
              >
                View Final Score ({scorePct}%)
              </button>
            )}
          </div>
        </aside>

        {/* Main Quiz Area */}
        <main className="flex flex-1 flex-col items-center overflow-y-auto px-6 py-8">
          <div className="w-full max-w-3xl">
            <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h1 className="text-xl font-extrabold text-[#20271e]">{quiz.title}</h1>
                <p className="text-xs font-semibold text-[#5c6659]">{quiz.subtitle}</p>
              </div>
              <div className="flex items-center gap-1.5">
                {questions.map((q, i) => {
                  const ans = answers[q.id];
                  const isAnswered = ans !== undefined;
                  const isRight = ans === q.correct_index;
                  const isCurrent = !showSummary && i === index;
                  return (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => {
                        setShowSummary(false);
                        setIndex(i);
                      }}
                      className={`flex h-7 w-7 items-center justify-center rounded-lg text-xs font-extrabold cursor-pointer transition-all ${
                        isCurrent
                          ? "ring-2 ring-[#2c6305] bg-white text-[#2c6305]"
                          : isAnswered
                            ? isRight
                              ? "bg-[#d7ffb8] text-[#2c6305]"
                              : "bg-[#ffd8db] text-[#a22f39]"
                            : "bg-white border border-[#e3e8e1] text-[#5c6659]"
                      }`}
                    >
                      {i + 1}
                    </button>
                  );
                })}
              </div>
            </div>

            {showSummary ? (
              <div className="rounded-3xl border border-[#e3e8e1] bg-white p-8 text-center shadow-sm">
                <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-[#d7ffb8] text-[#2c6305]">
                  <Trophy className="h-8 w-8" />
                </div>
                <h2 className="text-2xl font-extrabold text-[#20271e]">
                  You scored {correctCount} / {questions.length} ({scorePct}%)
                </h2>
                <p className="mt-1.5 text-sm font-semibold text-[#5c6659]">
                  {scorePct >= 80
                    ? "Excellent mastery of your notebook material!"
                    : scorePct >= 50
                      ? "Solid progress — review the missed explanations below."
                      : "Keep practicing — revisit your sources or flashcards and try again."}
                </p>

                <div className="mt-6 space-y-3 text-left">
                  {questions.map((q, i) => {
                    const ans = answers[q.id];
                    const isRight = ans === q.correct_index;
                    return (
                      <div
                        key={q.id}
                        className={`rounded-2xl border p-4 ${
                          isRight
                            ? "border-[#b8e994] bg-[#f4fde9]"
                            : "border-[#f5c2c7] bg-[#fff5f6]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="text-xs font-extrabold text-[#20271e]">
                            {i + 1}. {q.question}
                          </div>
                          {isRight ? (
                            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#2c6305]" />
                          ) : (
                            <XCircle className="h-4 w-4 shrink-0 text-[#a22f39]" />
                          )}
                        </div>
                        <div className="mt-1.5 text-[11px] font-semibold text-[#4a5447]">
                          Correct: <span className="font-extrabold">{q.options[q.correct_index]}</span>
                          {!isRight && ans !== undefined && (
                            <>
                              {" · "}Your answer:{" "}
                              <span className="font-bold text-[#a22f39]">{q.options[ans]}</span>
                            </>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="mt-6 flex items-center justify-center gap-3">
                  <button
                    type="button"
                    onClick={() => setShowSummary(false)}
                    className="rounded-xl border border-[#e3e8e1] bg-white px-4 py-2 text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] cursor-pointer"
                  >
                    Review Questions
                  </button>
                  <button
                    type="button"
                    onClick={handleRetake}
                    className="rounded-xl bg-[#2c6305] px-4 py-2 text-xs font-extrabold text-white hover:bg-[#235004] cursor-pointer"
                  >
                    Retake Quiz
                  </button>
                </div>
              </div>
            ) : cur ? (
              <div className="rounded-3xl border border-[#e3e8e1] bg-white p-6 shadow-sm">
                <div className="mb-4 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-[#d7ffb8] px-2.5 py-0.5 text-[11px] font-extrabold text-[#2c6305]">
                      Question {index + 1} of {questions.length}
                    </span>
                    <span className="rounded-full bg-[#f3f6f2] px-2.5 py-0.5 text-[11px] font-bold text-[#5c6659]">
                      {cur.topic}
                    </span>
                  </div>
                  <span className="text-[11px] font-bold text-[#5c6659]">
                    Source: {cur.source}
                  </span>
                </div>

                <h2 className="text-lg font-extrabold leading-snug text-[#20271e]">
                  {cur.question}
                </h2>

                {cur.hint && (
                  <div className="mt-3">
                    <button
                      type="button"
                      onClick={() =>
                        setShowHint((prev) => ({ ...prev, [cur.id]: !prev[cur.id] }))
                      }
                      className="inline-flex items-center gap-1.5 text-xs font-extrabold text-[#7a6016] hover:underline cursor-pointer"
                    >
                      <Lightbulb className="h-3.5 w-3.5" />
                      {showHint[cur.id] ? "Hide Hint" : "Show Hint"}
                    </button>
                    {showHint[cur.id] && (
                      <div className="mt-1.5 rounded-xl border border-[#f7da7c] bg-[#fffbeb] px-3 py-2 text-xs font-semibold text-[#6b5311]">
                        {cur.hint}
                      </div>
                    )}
                  </div>
                )}

                <div className="mt-5 space-y-2.5">
                  {cur.options.map((opt, optIdx) => {
                    const selected = answers[cur.id];
                    const isAnswered = selected !== undefined;
                    const isSelected = selected === optIdx;
                    const isCorrect = optIdx === cur.correct_index;

                    let cardCls =
                      "border-[#e3e8e1] bg-[#fbfdfb] hover:border-[#a8e882] hover:bg-[#f4fde9]";
                    if (isAnswered) {
                      if (isCorrect) {
                        cardCls = "border-[#58cc02] bg-[#d7ffb8]/70 text-[#20271e]";
                      } else if (isSelected) {
                        cardCls = "border-[#f5c2c7] bg-[#ffd8db] text-[#a22f39]";
                      } else {
                        cardCls = "border-[#e3e8e1] bg-[#f7faf7] opacity-65";
                      }
                    }

                    return (
                      <button
                        key={optIdx}
                        type="button"
                        disabled={isAnswered}
                        onClick={() => handleSelectOption(optIdx)}
                        className={`flex w-full items-center justify-between gap-3 rounded-2xl border px-4 py-3.5 text-left transition-all cursor-pointer disabled:cursor-default ${cardCls}`}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-black/10 bg-white text-xs font-extrabold text-[#20271e]">
                            {OPTION_LETTERS[optIdx] ?? optIdx + 1}
                          </span>
                          <span className="text-sm font-bold leading-snug">{opt}</span>
                        </div>
                        {isAnswered && isCorrect && (
                          <CheckCircle2 className="h-5 w-5 shrink-0 text-[#2c6305]" />
                        )}
                        {isAnswered && isSelected && !isCorrect && (
                          <XCircle className="h-5 w-5 shrink-0 text-[#a22f39]" />
                        )}
                      </button>
                    );
                  })}
                </div>

                {answers[cur.id] !== undefined && (
                  <div
                    className={`mt-5 rounded-2xl border p-4 ${
                      answers[cur.id] === cur.correct_index
                        ? "border-[#b8e994] bg-[#f4fde9]"
                        : "border-[#f5c2c7] bg-[#fff5f6]"
                    }`}
                  >
                    <div className="text-xs font-extrabold text-[#20271e]">
                      {answers[cur.id] === cur.correct_index ? "Correct!" : "Not quite —"}
                    </div>
                    <p className="mt-1 text-xs font-semibold leading-relaxed text-[#394236]">
                      {cur.explanation}
                    </p>
                  </div>
                )}

                <div className="mt-6 flex items-center justify-between border-t border-[#e3e8e1] pt-4">
                  <button
                    type="button"
                    disabled={index === 0}
                    onClick={() => setIndex((i) => Math.max(0, i - 1))}
                    className="flex items-center gap-1 rounded-xl border border-[#e3e8e1] bg-white px-3.5 py-2 text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronLeft className="h-4 w-4" />
                    Previous
                  </button>

                  {index === questions.length - 1 ? (
                    <button
                      type="button"
                      onClick={() => setShowSummary(true)}
                      className="flex items-center gap-1.5 rounded-xl bg-[#2c6305] px-4 py-2 text-xs font-extrabold text-white hover:bg-[#235004] cursor-pointer"
                    >
                      <Trophy className="h-3.5 w-3.5" />
                      Finish & View Score
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setIndex((i) => Math.min(questions.length - 1, i + 1))}
                      className="flex items-center gap-1 rounded-xl bg-[#20271e] px-4 py-2 text-xs font-extrabold text-white hover:bg-[#313b2e] cursor-pointer"
                    >
                      Next
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ) : null}
          </div>
        </main>
      </div>
    </div>
  );
}
