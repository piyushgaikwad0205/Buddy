import { useEffect, useRef, useState, type FormEvent } from "react";
import { Check, Send, Sparkles, X } from "lucide-react";
import { useCanvasStore } from "../../store/canvasStore";

interface RightSidebarProps {
  onAiCommand?: (prompt: string) => void;
}

export function RightSidebar({ onAiCommand }: RightSidebarProps) {
  const {
    appSpec,
    appVersion,
    isLoading,
    aiChatMessages,
    pendingMutation,
    addAiChatMessage,
    approvePendingMutation,
    rejectPendingMutation,
  } = useCanvasStore();
  const [command, setCommand] = useState("");
  const [typedMap, setTypedMap] = useState<Record<string, number>>({});
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const last = aiChatMessages[aiChatMessages.length - 1];
    if (!last || last.role !== "assistant" || typedMap[last.id] !== undefined) {
      return;
    }
    const fullLen = last.text.length;
    if (fullLen <= 4) {
      setTypedMap((prev) => ({ ...prev, [last.id]: fullLen }));
      return;
    }
    let cursor = 0;
    const step = Math.max(2, Math.ceil(fullLen / 45));
    setTypedMap((prev) => ({ ...prev, [last.id]: 0 }));
    const timer = window.setInterval(() => {
      cursor = Math.min(fullLen, cursor + step);
      setTypedMap((prev) => ({ ...prev, [last.id]: cursor }));
      if (cursor >= fullLen) {
        window.clearInterval(timer);
      }
    }, 18);
    return () => window.clearInterval(timer);
  }, [aiChatMessages]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [aiChatMessages, isLoading, typedMap]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = command.trim();
    if (!trimmed || isLoading) return;
    addAiChatMessage({ role: "user", text: trimmed });
    onAiCommand?.(trimmed);
    setCommand("");
  };

  return (
    <aside
      className="flex w-80 shrink-0 flex-col border-l border-[#e3e8e1] bg-white"
      aria-label="Canvas AI Mutation Chat"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[#e3e8e1] px-3.5 py-3">
        <span className="inline-flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-[#20271e]">
          <Sparkles className="h-3.5 w-3.5 text-[#58cc02]" />
          Canvas AI Chat
        </span>
        <div className="flex items-center gap-1.5">
          {appSpec && (
            <span className="rounded-full bg-[#f2f6f0] px-2 py-0.5 font-mono text-[10px] font-bold text-[#5c6659]">
              v{appVersion}
            </span>
          )}
          <span
            className={`rounded-full px-2 py-0.5 text-[10px] font-extrabold ${
              isLoading ? "bg-[#d7ffb8] text-[#2c6305]" : "bg-[#f2f6f0] text-[#5c6659]"
            }`}
          >
            {isLoading ? "Mutating..." : "Ready"}
          </span>
        </div>
      </div>

      {/* Scrollable Chat History */}
      <div className="flex-1 space-y-2.5 overflow-y-auto p-3.5">
        {aiChatMessages.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#cdd6ca] bg-[#fafcf9] p-4 text-center text-xs font-semibold leading-relaxed text-[#5c6659]">
            {appSpec
              ? "Ask Buddy to modify this Canvas (change colors, add sliders, adjust 3D motion, or edit text). Only what you request will be mutated."
              : "Ask Buddy to build an interactive 2D micro-app or 3D simulation."}
          </div>
        ) : (
          aiChatMessages.map((msg) => (
            <div
              key={msg.id}
              className={`rounded-xl px-3 py-2 text-xs leading-relaxed ${
                msg.role === "user"
                  ? "ml-6 bg-[#d7ffb8] font-bold text-[#20271e]"
                  : msg.role === "error"
                    ? "mr-4 border border-[#f5c2c7] bg-[#ffd8db] font-semibold text-[#a22f39]"
                    : "mr-4 border border-[#e3e8e1] bg-[#fafcf9] font-medium text-[#20271e]"
              }`}
            >
              <div>
                {msg.role === "assistant" &&
                typedMap[msg.id] !== undefined &&
                typedMap[msg.id] < msg.text.length
                  ? `${msg.text.slice(0, typedMap[msg.id])} ▍`
                  : msg.text}
              </div>
              {typeof msg.opsCount === "number" && (
                <div className="mt-1 font-mono text-[10px] font-bold text-[#2c6305]">
                  Applied {msg.opsCount} atomic mutation{msg.opsCount === 1 ? "" : "s"}
                </div>
              )}
            </div>
          ))
        )}
        {isLoading && (
          <div className="mr-4 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] px-3 py-2 text-xs font-bold text-[#2c6305]">
            Planning mutation proposal...
          </div>
        )}
        {pendingMutation && (
          <div className="rounded-2xl border-2 border-[#58cc02] bg-[#f4fde9] p-3 text-xs shadow-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-extrabold uppercase tracking-wider text-[10px] text-[#2c6305]">
                Review Proposed Change
              </span>
              <span className="rounded-full bg-white px-2 py-0.5 font-mono text-[10px] font-bold text-[#2c6305]">
                {pendingMutation.operations.length} ops
              </span>
            </div>
            <div className="mt-1.5 font-extrabold text-[#20271e]">
              {pendingMutation.summary}
            </div>
            <p className="mt-1 text-[11px] font-semibold leading-relaxed text-[#394236]">
              {pendingMutation.explanation}
            </p>
            {pendingMutation.changes.length > 0 && (
              <ul className="mt-2 space-y-1 rounded-xl border border-[#d5ecc4] bg-white p-2 font-mono text-[10px] font-bold text-[#20271e]">
                {pendingMutation.changes.map((ch, idx) => (
                  <li key={idx} className="truncate" title={ch}>
                    {ch}
                  </li>
                ))}
              </ul>
            )}
            {pendingMutation.suggestions.length > 0 && (
              <div className="mt-2">
                <div className="text-[10px] font-extrabold text-[#5c6659]">
                  Suggestions:
                </div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {pendingMutation.suggestions.map((sug, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setCommand(sug)}
                      className="rounded-lg border border-[#dce3d9] bg-white px-2 py-0.5 text-[10px] font-bold text-[#175d91] hover:bg-[#ddf4ff] cursor-pointer"
                    >
                      + {sug}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div className="mt-3 flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  try {
                    approvePendingMutation();
                  } catch (err) {
                    addAiChatMessage({
                      role: "error",
                      text: `Could not apply mutation: ${String(err)}`,
                    });
                  }
                }}
                className="inline-flex flex-1 items-center justify-center gap-1 rounded-xl bg-[#58cc02] px-2.5 py-1.5 text-[11px] font-extrabold text-white hover:bg-[#4cb302] cursor-pointer"
              >
                <Check className="h-3.5 w-3.5" />
                Approve & Apply
              </button>
              <button
                type="button"
                onClick={rejectPendingMutation}
                className="inline-flex items-center justify-center gap-1 rounded-xl border border-[#f5c2c7] bg-white px-2.5 py-1.5 text-[11px] font-extrabold text-[#a22f39] hover:bg-[#ffd8db] cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
                Reject
              </button>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Bottom Input */}
      <form onSubmit={handleSubmit} className="border-t border-[#e3e8e1] p-3">
        <textarea
          aria-label="AI command input"
          rows={2}
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSubmit(e);
            }
          }}
          placeholder={
            appSpec
              ? "Describe a change to apply to this Canvas..."
              : "Describe a micro-app or 3D simulation..."
          }
          className="w-full resize-none rounded-xl border border-[#cdd6ca] bg-[#fafcf9] p-2.5 text-xs font-semibold text-[#20271e] outline-none focus:border-[#2c6305]"
        />
        <button
          type="submit"
          disabled={!command.trim() || isLoading}
          className="mt-2 inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#58cc02] px-3 py-2 text-xs font-extrabold text-white shadow-xs hover:bg-[#4cb302] disabled:opacity-50 cursor-pointer"
        >
          <Send className="h-3.5 w-3.5" />
          {isLoading ? "Mutating..." : appSpec ? "Apply Change" : "Run Command"}
        </button>
      </form>
    </aside>
  );
}
