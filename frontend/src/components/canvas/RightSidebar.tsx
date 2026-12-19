import { useEffect, useRef, useState, type FormEvent } from "react";
import { Send, Sparkles } from "lucide-react";
import { useCanvasStore } from "../../store/canvasStore";

interface RightSidebarProps {
  onAiCommand?: (prompt: string) => void;
}

export function RightSidebar({ onAiCommand }: RightSidebarProps) {
  const { appSpec, appVersion, isLoading, aiChatMessages, addAiChatMessage } = useCanvasStore();
  const [command, setCommand] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [aiChatMessages, isLoading]);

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
              <div>{msg.text}</div>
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
            Applying live mutation...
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
