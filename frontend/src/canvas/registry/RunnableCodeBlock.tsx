import { useState } from "react";
import { Play } from "lucide-react";

type InvokeFn = <T = unknown>(cmd: string, args?: Record<string, unknown>) => Promise<T>;

function getInvoke(): InvokeFn | null {
  if (typeof window === "undefined") return null;
  const g = window as unknown as {
    __TAURI__?: { core?: { invoke?: InvokeFn } };
    __TAURI_INTERNALS__?: { invoke?: InvokeFn };
  };
  return g.__TAURI__?.core?.invoke ?? g.__TAURI_INTERNALS__?.invoke ?? null;
}

interface RunResult {
  ok: boolean;
  stdout: string;
  stderr: string;
  exit_code: number;
  duration_ms: number;
}

export function RunnableCodeBlock({
  title,
  language,
  code,
}: {
  title: string;
  language: string;
  code: string;
}) {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<RunResult | null>(null);
  const [editableCode, setEditableCode] = useState(code);

  const canRun = ["python", "py"].includes(language.trim().toLowerCase());

  const handleRun = async () => {
    const invoke = getInvoke();
    if (!invoke) {
      setResult({
        ok: false,
        stdout: "",
        stderr: "Code execution requires the Buddy desktop backend (port 8000).",
        exit_code: -1,
        duration_ms: 0,
      });
      return;
    }
    setRunning(true);
    try {
      const res = await invoke<RunResult>("run_canvas_code", {
        baseUrl: "http://127.0.0.1:8000",
        language,
        code: editableCode,
      });
      setResult(res);
    } catch (err) {
      setResult({
        ok: false,
        stdout: "",
        stderr: String(err),
        exit_code: -1,
        duration_ms: 0,
      });
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="overflow-hidden rounded-xl border border-[#2c3329] bg-[#171c15] text-[#eef4ec]">
      <div className="flex items-center justify-between border-b border-[#2c3329] px-3 py-2 text-xs font-bold">
        <span>{title}</span>
        <div className="flex items-center gap-2">
          <span className="rounded bg-[#263022] px-2 py-0.5 text-[10px] uppercase text-[#a3e635]">
            {language}
          </span>
          {canRun && (
            <button
              type="button"
              disabled={running}
              onClick={() => void handleRun()}
              className="inline-flex items-center gap-1 rounded bg-[#58cc02] px-2.5 py-0.5 text-[10px] font-extrabold text-white hover:bg-[#4cb302] disabled:opacity-50 cursor-pointer"
            >
              <Play className="h-3 w-3" />
              {running ? "Running..." : "Run Code"}
            </button>
          )}
          <button
            type="button"
            onClick={() => void navigator.clipboard?.writeText(editableCode)}
            className="rounded border border-[#3a4536] px-2 py-0.5 text-[10px] hover:bg-[#263022] cursor-pointer"
          >
            Copy
          </button>
        </div>
      </div>
      <textarea
        value={editableCode}
        onChange={(e) => setEditableCode(e.target.value)}
        spellCheck={false}
        rows={Math.min(18, Math.max(5, editableCode.split("\n").length + 1))}
        className="w-full resize-y bg-[#171c15] p-3 font-mono text-xs leading-relaxed text-[#eef4ec] outline-none"
      />
      {result && (
        <div className="border-t border-[#2c3329] bg-[#111510] px-3 py-2 font-mono text-[11px]">
          <div className="mb-1 flex items-center justify-between text-[10px] font-bold">
            <span className={result.ok ? "text-[#a3e635]" : "text-[#fca5a5]"}>
              {result.ok ? "Output" : "Error"} (exit {result.exit_code})
            </span>
            <span className="text-[#7a8576]">{result.duration_ms} ms</span>
          </div>
          {result.stdout && <pre className="whitespace-pre-wrap text-[#e2f5d8]">{result.stdout}</pre>}
          {result.stderr && <pre className="whitespace-pre-wrap text-[#fca5a5]">{result.stderr}</pre>}
          {!result.stdout && !result.stderr && (
            <span className="text-[#7a8576]">(no output)</span>
          )}
        </div>
      )}
    </div>
  );
}
