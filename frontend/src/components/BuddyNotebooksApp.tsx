import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  Maximize2,
  Mic,
  MoreHorizontal,
  Plus,
  Search,
  Send,
  Settings,
  Sparkles,
  Trash2,
  Volume2,
  VolumeX,
} from "lucide-react";
import { AppSpecRenderer } from "../canvas/renderer/AppSpecRenderer";
import { useCanvasStore } from "../store/canvasStore";
import type { AppSpec } from "../types/appSpec";
import { CanvasWorkspace } from "./canvas/CanvasWorkspace";

type InvokeFn = <T = unknown>(cmd: string, args?: Record<string, unknown>) => Promise<T>;

function getInvoke(): InvokeFn | undefined {
  return (window as unknown as { __TAURI__?: { core?: { invoke?: InvokeFn } } }).__TAURI__?.core
    ?.invoke;
}

interface NotebookItem {
  notebook_id: string;
  title: string;
  updated_at?: string;
  theme: string;
}

interface SourceItem {
  source_id: string;
  name: string;
  source_type: string;
  status: string;
  checked: boolean;
}

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
}

const THEMES = ["lavender", "sky", "coral", "lime", "honey"] as const;
const THEME_CLASSES: Record<string, string> = {
  lavender: "bg-[#edd1ff] text-[#72366e]",
  sky: "bg-[#ddf4ff] text-[#175d91]",
  coral: "bg-[#ffd8db] text-[#a22f39]",
  lime: "bg-[#d7ffb8] text-[#2c6305]",
  honey: "bg-[#ffeca6] text-[#7a4a00]",
};

function shouldCompileToCanvas(prompt: string): boolean {
  return /\b(create|build|make|design|generate|compile|render|draw|3d|diagram|simulation|heart|model|form|quiz|flashcards?|mind\s*map|report|slide\s*deck|infographic|dashboard|tracker|calculator|todo|checklist|app|ui|canvas|screen|page)\b/i.test(
    prompt
  );
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderMarkdownHtml(rawText: string): string {
  const escaped = escapeHtml(rawText || "");
  return escaped
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/`([^`]+)`/g, '<code class="rounded bg-[#eef3eb] px-1 text-[#2c6305]">$1</code>')
    .replace(
      /\[(\d+)\]/g,
      '<span class="inline-block rounded bg-[#ddf4ff] px-1.5 text-[11px] font-extrabold text-[#175d91]">[$1]</span>'
    )
    .replace(/\n/g, "<br/>");
}

function stripMarkdownForSpeech(rawText: string): string {
  return String(rawText || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]+)\]\(https?:\/\/[^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\[(\d+)\]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function BuddyNotebooksApp() {
  const invoke = getInvoke();
  const {
    activeView,
    appSpec,
    setActiveView,
    loadAppSpec,
    setLoading: setCanvasLoading,
    setError: setCanvasError,
    clearApp,
  } = useCanvasStore();

  const [backendUrl, setBackendUrl] = useState("http://127.0.0.1:8000");
  const [backendOnline, setBackendOnline] = useState(false);
  const [modelInfo, setModelInfo] = useState("Checking backend...");

  const [notebooks, setNotebooks] = useState<NotebookItem[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeNotebook, setActiveNotebook] = useState<NotebookItem | null>(null);
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);

  const [sources, setSources] = useState<SourceItem[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [chatError, setChatError] = useState("");

  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [listening, setListening] = useState(false);
  const activeAudioRef = useRef<HTMLAudioElement | null>(null);
  const recorderRef = useRef<{
    stream: MediaStream;
    ctx: AudioContext;
    processor: ScriptProcessorNode;
    source: MediaStreamAudioSourceNode;
    chunks: Float32Array[];
    sampleRate: number;
  } | null>(null);

  // Modals
  const [showNewNbModal, setShowNewNbModal] = useState(false);
  const [newNbTitle, setNewNbTitle] = useState("");
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [showAddSourceModal, setShowAddSourceModal] = useState(false);
  const [sourceTab, setSourceTab] = useState<"file" | "url" | "text">("file");
  const [sourceUrl, setSourceUrl] = useState("");
  const [sourceTitle, setSourceTitle] = useState("");
  const [sourceText, setSourceText] = useState("");
  const [sourceBusy, setSourceBusy] = useState(false);
  const [sourceError, setSourceError] = useState("");

  const checkBackend = async () => {
    if (!invoke) {
      setBackendOnline(false);
      setModelInfo("Tauri IPC unavailable.");
      return;
    }
    try {
      const res = await invoke<{
        healthy: boolean;
        inference_provider?: string;
        bedrock_model_id?: string;
        aws_region?: string;
      }>("check_backend_health", { baseUrl: backendUrl });
      setBackendOnline(Boolean(res.healthy));
      setModelInfo(
        res.bedrock_model_id
          ? `${res.inference_provider || "Bedrock"} · ${res.bedrock_model_id} (${res.aws_region || ""})`
          : "Connected to FastAPI backend."
      );
      if (res.healthy) {
        const list = await invoke<{ notebook_id: string; title: string; updated_at?: string }[]>(
          "list_notebooks",
          { baseUrl: backendUrl }
        );
        if (Array.isArray(list)) {
          setNotebooks(
            list.map((n, idx) => ({
              ...n,
              theme: THEMES[idx % THEMES.length],
            }))
          );
        }
      }
    } catch (err) {
      setBackendOnline(false);
      setModelInfo(String(err));
    }
  };

  useEffect(() => {
    void checkBackend();
  }, []);

  const stopSpeaking = () => {
    if (activeAudioRef.current) {
      activeAudioRef.current.pause();
      activeAudioRef.current = null;
    }
  };

  const speakText = async (text: string) => {
    const clean = stripMarkdownForSpeech(text);
    if (!clean || !invoke || !backendOnline) return;
    stopSpeaking();
    try {
      const res = await invoke<{ audio_base64: string; content_type?: string }>(
        "synthesize_speech",
        { baseUrl: backendUrl, text: clean }
      );
      if (res?.audio_base64) {
        const bin = atob(res.audio_base64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
        const blob = new Blob([bytes], { type: res.content_type || "audio/mpeg" });
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        activeAudioRef.current = audio;
        audio.onended = () => URL.revokeObjectURL(url);
        await audio.play();
      }
    } catch (err) {
      setChatError(`Voice playback error: ${String(err)}`);
    }
  };

  const openNotebook = async (nb: NotebookItem) => {
    setActiveNotebook(nb);
    setChatError("");
    clearApp();
    if (invoke && backendOnline) {
      try {
        const srcs = await invoke<
          { source_id: string; name: string; source_type: string; status: string }[]
        >("list_local_sources", { baseUrl: backendUrl, notebookId: nb.notebook_id });
        setSources(Array.isArray(srcs) ? srcs.map((s) => ({ ...s, checked: true })) : []);
      } catch {
        setSources([]);
      }
      try {
        const msgs = await invoke<{ role: "user" | "assistant"; content: string }[]>(
          "list_notebook_messages",
          { baseUrl: backendUrl, notebookId: nb.notebook_id }
        );
        setMessages(
          Array.isArray(msgs) ? msgs.map((m) => ({ role: m.role, text: m.content })) : []
        );
      } catch {
        setMessages([]);
      }
    }
  };

  const runPrompt = async (prompt: string, forceCanvas = false) => {
    if (!invoke || !backendOnline || !activeNotebook) {
      setChatError("Backend is offline. Start FastAPI (8000) and A2A (8001).");
      return;
    }
    setChatBusy(true);
    setChatError("");
    if (forceCanvas || shouldCompileToCanvas(prompt)) {
      setCanvasLoading(true);
      setCanvasError(null);
      try {
        const spec = await invoke<AppSpec>("generate_app_spec", {
          baseUrl: backendUrl,
          prompt,
        });
        loadAppSpec(null, spec, 1);
        const reply = `Compiled "${spec.title || prompt}" in Canvas (${spec.component_definitions.length} components).`;
        setMessages((prev) => [...prev, { role: "assistant", text: reply }]);
        if (voiceEnabled) void speakText(reply);
      } catch (err) {
        setCanvasError(String(err));
        setChatError(String(err));
      } finally {
        setCanvasLoading(false);
        setChatBusy(false);
      }
      return;
    }

    try {
      const sourceIds = sources.filter((s) => s.checked).map((s) => s.source_id);
      const res = await invoke<{
        answer: string;
        citations?: { index: string; source_name: string }[];
      }>("local_notebook_chat", {
        baseUrl: backendUrl,
        notebookId: activeNotebook.notebook_id,
        question: prompt,
        sourceIds,
      });
      const answer = res?.answer || "No reply returned.";
      const used = (res?.citations || []).filter((c) => answer.includes(`[${c.index}]`));
      const suffix = used.length
        ? `\n\nSources: ${used.map((c) => `[${c.index}] ${c.source_name}`).join(" · ")}`
        : "";
      const full = `${answer}${suffix}`;
      setMessages((prev) => [...prev, { role: "assistant", text: full }]);
      if (voiceEnabled) void speakText(full);
    } catch (err) {
      setChatError(String(err));
    } finally {
      setChatBusy(false);
    }
  };

  const handleChatSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const prompt = chatInput.trim();
    if (!prompt || chatBusy) return;
    setMessages((prev) => [...prev, { role: "user", text: prompt }]);
    setChatInput("");
    await runPrompt(prompt, false);
  };

  const handleMicToggle = async () => {
    if (!invoke || chatBusy) return;
    stopSpeaking();
    if (listening && recorderRef.current) {
      const { stream, ctx, processor, source, chunks, sampleRate } = recorderRef.current;
      recorderRef.current = null;
      setListening(false);
      try {
        processor.disconnect();
        source.disconnect();
        stream.getTracks().forEach((t) => t.stop());
        await ctx.close();
        const total = chunks.reduce((acc, c) => acc + c.length, 0);
        const merged = new Float32Array(total);
        let pos = 0;
        for (const c of chunks) {
          merged.set(c, pos);
          pos += c.length;
        }
        const buf = new ArrayBuffer(44 + merged.length * 2);
        const view = new DataView(buf);
        const w = (o: number, s: string) => {
          for (let i = 0; i < s.length; i += 1) view.setUint8(o + i, s.charCodeAt(i));
        };
        w(0, "RIFF");
        view.setUint32(4, 36 + merged.length * 2, true);
        w(8, "WAVE");
        w(12, "fmt ");
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, 1, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        w(36, "data");
        view.setUint32(40, merged.length * 2, true);
        let off = 44;
        for (let i = 0; i < merged.length; i += 1) {
          const s = Math.max(-1, Math.min(1, merged[i]));
          view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
          off += 2;
        }
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
        const res = await invoke<{ text: string }>("transcribe_audio_aws", {
          baseUrl: backendUrl,
          audioBase64: btoa(bin),
        });
        if (res?.text) {
          setMessages((prev) => [...prev, { role: "user", text: res.text }]);
          await runPrompt(res.text, false);
        }
      } catch (err) {
        setChatError(String(err));
      }
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext({ sampleRate: 16000 });
      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      const chunks: Float32Array[] = [];
      processor.onaudioprocess = (ev) => {
        chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
      };
      source.connect(processor);
      processor.connect(ctx.destination);
      recorderRef.current = { stream, ctx, processor, source, chunks, sampleRate: ctx.sampleRate };
      setListening(true);
    } catch (err) {
      setChatError(`Microphone error: ${String(err)}`);
    }
  };

  if (activeView === "canvas") {
    return (
      <CanvasWorkspace
        onBack={() => setActiveView("notebooks")}
        onAiCommand={(cmd) => void runPrompt(cmd, true)}
      />
    );
  }

  const filteredNotebooks = notebooks.filter((n) =>
    n.title.toLowerCase().includes(searchQuery.trim().toLowerCase())
  );

  return (
    <div className="min-h-screen bg-[#fafcf9] text-[#20271e]">
      {!activeNotebook ? (
        /* ==================== HOME PAGE: MY NOTEBOOKS ==================== */
        <>
          <header className="border-b border-[#e3e8e1] bg-white">
            <div className="mx-auto flex max-w-7xl items-center justify-between px-8 py-3">
              <div className="flex items-center gap-6">
                <img src="/src/assets/Buddylogo.png" alt="Buddy" className="h-10 w-auto" />
                <span className="rounded-xl border border-[#9be06c] bg-[#d7ffb8] px-3.5 py-1.5 text-sm font-bold text-[#2c6305]">
                  My notebooks
                </span>
              </div>
              <div className="flex items-center gap-2.5">
                <label className="flex h-10 w-60 items-center gap-2 rounded-xl border border-[#e3e8e1] bg-[#fafcf9] px-3">
                  <Search className="h-4 w-4 text-[#5c6659]" />
                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search notebooks"
                    className="w-full bg-transparent text-sm font-semibold outline-none"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => setShowSettingsModal(true)}
                  aria-label="Settings"
                  className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#e3e8e1] bg-white hover:bg-[#f2f6f0] cursor-pointer"
                >
                  <Settings className="h-4 w-4" />
                </button>
              </div>
            </div>
          </header>

          <main className="mx-auto max-w-7xl px-8 py-9">
            <div className="mb-7 flex items-end justify-between gap-4">
              <div>
                <div className="text-xs font-extrabold uppercase tracking-widest text-[#2c6305]">
                  YOUR LIBRARY
                </div>
                <h1 className="text-4xl font-black tracking-tight">My notebooks</h1>
                <p className="mt-1 text-base font-semibold text-[#5c6659]">
                  Organize your sources and pick up where you left off.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowNewNbModal(true)}
                className="inline-flex h-11 items-center gap-2 rounded-xl border-b-[3px] border-[#46a302] bg-[#58cc02] px-5 text-sm font-black text-[#20271e] hover:bg-[#62dc07] cursor-pointer"
              >
                <Plus className="h-4 w-4" />
                NEW NOTEBOOK
              </button>
            </div>

            <div className="mb-4 flex items-center gap-2.5">
              <h2 className="text-lg font-extrabold">All notebooks</h2>
              <span className="rounded-full bg-[#d7ffb8] px-2.5 py-0.5 text-xs font-extrabold text-[#2c6305]">
                {filteredNotebooks.length}
              </span>
            </div>

            {!filteredNotebooks.length ? (
              <div className="rounded-2xl border border-dashed border-[#cdd6ca] bg-white p-10 text-center">
                <p className="text-base font-extrabold">
                  {backendOnline ? "No notebooks in database yet" : "Backend offline or no notebooks"}
                </p>
                <p className="mt-1 text-sm font-semibold text-[#5c6659]">
                  Click <strong>+ NEW NOTEBOOK</strong> to create your first notebook.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
                {filteredNotebooks.map((nb) => (
                  <div
                    key={nb.notebook_id}
                    onClick={() => void openNotebook(nb)}
                    className="relative flex cursor-pointer flex-col gap-3 rounded-2xl border border-b-2 border-[#e3e8e1] bg-white p-2.5 transition hover:-translate-y-0.5 hover:shadow-md"
                  >
                    <div
                      className={`flex h-24 items-start justify-between rounded-xl p-3 ${
                        THEME_CLASSES[nb.theme] || THEME_CLASSES.lavender
                      }`}
                    >
                      <span className="rounded-xl bg-white p-2 shadow-xs">
                        <Sparkles className="h-5 w-5" />
                      </span>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpenMenuId(openMenuId === nb.notebook_id ? null : nb.notebook_id);
                        }}
                        aria-label="Notebook options"
                        className="rounded-lg p-1 hover:bg-white/50 cursor-pointer"
                      >
                        <MoreHorizontal className="h-4 w-4" />
                      </button>
                    </div>
                    <div className="px-1.5 pb-1">
                      <div className="truncate text-sm font-extrabold">{nb.title}</div>
                      <div className="text-xs font-semibold text-[#5c6659]">Notebook</div>
                    </div>

                    {openMenuId === nb.notebook_id && (
                      <div
                        onClick={(e) => e.stopPropagation()}
                        className="absolute right-2.5 top-11 z-20 w-36 rounded-xl border border-[#e3e8e1] bg-white p-1 shadow-lg"
                      >
                        <button
                          type="button"
                          onClick={async () => {
                            setOpenMenuId(null);
                            if (invoke && backendOnline) {
                              await invoke("delete_notebook_backend", {
                                baseUrl: backendUrl,
                                notebookId: nb.notebook_id,
                              });
                              setNotebooks((prev) =>
                                prev.filter((item) => item.notebook_id !== nb.notebook_id)
                              );
                            }
                          }}
                          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-bold text-[#a22f39] hover:bg-[#ffd8db] cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </main>
        </>
      ) : (
        /* ==================== 3-COLUMN WORKSPACE ==================== */
        <div className="flex h-screen flex-col overflow-hidden bg-[#f4f7f3]">
          <header className="flex items-center justify-between border-b border-[#e3e8e1] bg-white px-5 py-2.5">
            <div className="flex items-center gap-3 min-w-0">
              <img src="/src/assets/Buddylogo.png" alt="Buddy" className="h-8 w-auto" />
              <button
                type="button"
                onClick={() => setActiveNotebook(null)}
                aria-label="Back to My notebooks"
                className="flex h-8 w-8 items-center justify-center rounded-full border border-[#e3e8e1] hover:bg-[#f2f6f0] cursor-pointer"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <div className="min-w-0">
                <div className="text-[10px] font-extrabold uppercase tracking-wider text-[#5c6659]">
                  MY NOTEBOOKS
                </div>
                <h1 className="truncate text-base font-extrabold">{activeNotebook.title}</h1>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowSettingsModal(true)}
                className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#e3e8e1] hover:bg-[#f2f6f0] cursor-pointer"
                aria-label="Settings"
              >
                <Settings className="h-4 w-4" />
              </button>
            </div>
          </header>

          <div className="grid min-h-0 flex-1 grid-cols-1 gap-3.5 p-3.5 lg:grid-cols-[272px_1fr_320px]">
            {/* Left: Sources */}
            <aside className="flex min-h-0 flex-col gap-2.5 rounded-2xl border border-[#e3e8e1] bg-white p-3.5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-extrabold">Sources</h2>
                <span className="rounded-full bg-[#d7ffb8] px-2 py-0.5 text-xs font-extrabold text-[#2c6305]">
                  {sources.length}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setShowAddSourceModal(true)}
                className="flex h-9 items-center justify-center gap-1.5 rounded-xl bg-[#d7ffb8] text-xs font-extrabold text-[#2c6305] hover:bg-[#c7f8a3] cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                Add sources
              </button>
              <ul className="flex-1 space-y-1.5 overflow-y-auto">
                {!sources.length ? (
                  <li className="py-3 text-xs font-semibold text-[#5c6659]">
                    No sources attached yet.
                  </li>
                ) : (
                  sources.map((src) => (
                    <li
                      key={src.source_id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-[#e3e8e1] px-2.5 py-2 text-xs font-bold"
                    >
                      <span className="truncate">{src.name}</span>
                      <input
                        type="checkbox"
                        checked={src.checked}
                        onChange={(e) =>
                          setSources((prev) =>
                            prev.map((s) =>
                              s.source_id === src.source_id
                                ? { ...s, checked: e.target.checked }
                                : s
                            )
                          )
                        }
                        className="accent-[#58cc02]"
                      />
                    </li>
                  ))
                )}
              </ul>
            </aside>

            {/* Center: Notebook Chat */}
            <main className="flex min-h-0 flex-col rounded-2xl border border-[#e3e8e1] bg-white p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-black tracking-wider text-[#2c6305]">
                  <Sparkles className="h-3.5 w-3.5" />
                  NOTEBOOK CHAT
                </span>
                <button
                  type="button"
                  onClick={() => {
                    const next = !voiceEnabled;
                    setVoiceEnabled(next);
                    if (!next) stopSpeaking();
                  }}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-extrabold cursor-pointer ${
                    voiceEnabled
                      ? "border-[#9be06c] bg-[#d7ffb8] text-[#2c6305]"
                      : "border-[#e3e8e1] bg-[#fafcf9] text-[#5c6659]"
                  }`}
                >
                  {voiceEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
                  {voiceEnabled ? "Voice: On" : "Voice: Off"}
                </button>
              </div>

              <div className="flex flex-1 flex-col gap-3 overflow-y-auto pr-1">
                {!messages.length && (
                  <p className="text-sm font-medium text-[#5c6659]">
                    Ask a question for a text reply, or ask Buddy to create/build a 2D or 3D UI to
                    render it in Canvas.
                  </p>
                )}
                {messages.map((m, idx) => (
                  <div
                    key={idx}
                    className={
                      m.role === "user"
                        ? "self-end rounded-2xl bg-[#d7ffb8] px-3.5 py-2 text-sm font-bold"
                        : "self-start rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-3 text-sm"
                    }
                  >
                    {m.role === "assistant" ? (
                      <>
                        <div dangerouslySetInnerHTML={{ __html: renderMarkdownHtml(m.text) }} />
                        <button
                          type="button"
                          onClick={() => void speakText(m.text)}
                          className="mt-2 rounded-lg border border-[#e3e8e1] bg-white px-2.5 py-1 text-xs font-bold hover:bg-[#f2f6f0] cursor-pointer"
                        >
                          Speak
                        </button>
                      </>
                    ) : (
                      m.text
                    )}
                  </div>
                ))}
                {chatBusy && (
                  <div className="self-start rounded-xl border border-[#e3e8e1] bg-[#fafcf9] px-3.5 py-2 text-xs font-bold text-[#2c6305]">
                    Buddy is thinking...
                  </div>
                )}
              </div>

              {chatError && (
                <div className="my-2 rounded-xl bg-[#ffd8db] px-3 py-2 text-xs font-bold text-[#a22f39]">
                  {chatError}
                </div>
              )}

              <form
                onSubmit={handleChatSubmit}
                className="mt-3 flex items-center gap-2 rounded-2xl border border-[#cdd6ca] bg-white px-3 py-2"
              >
                <input
                  type="text"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder={listening ? "Recording... click mic again to send" : "Ask a question or create something"}
                  className="flex-1 bg-transparent text-sm font-semibold outline-none"
                />
                <span className="rounded-full bg-[#f1f5ef] px-2.5 py-1 text-xs font-extrabold text-[#5c6659]">
                  {sources.filter((s) => s.checked).length} sources
                </span>
                <button
                  type="button"
                  onClick={() => void handleMicToggle()}
                  aria-label="Speak with microphone"
                  className={`flex h-9 w-9 items-center justify-center rounded-xl border cursor-pointer ${
                    listening
                      ? "border-[#a22f39] bg-[#ffd8db] text-[#a22f39]"
                      : "border-[#e3e8e1] bg-[#fafcf9]"
                  }`}
                >
                  <Mic className="h-4 w-4" />
                </button>
                <button
                  type="submit"
                  disabled={chatBusy || !chatInput.trim()}
                  className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#58cc02] text-[#20271e] disabled:opacity-45 cursor-pointer"
                >
                  <Send className="h-4 w-4" />
                </button>
              </form>
            </main>

            {/* Right: Canvas + Studio */}
            <aside className="flex min-h-0 flex-col gap-3.5">
              <section className="flex min-h-[260px] flex-1 flex-col rounded-2xl border border-[#e3e8e1] bg-white p-3.5">
                <div className="mb-2 flex items-center justify-between">
                  <h2 className="text-base font-extrabold">Canvas</h2>
                  <button
                    type="button"
                    onClick={() => setActiveView("canvas")}
                    aria-label="Expand Canvas Editor"
                    title="Expand Canvas Editor"
                    className="rounded-lg p-1.5 text-[#5c6659] hover:bg-[#f2f6f0] hover:text-[#20271e] cursor-pointer"
                  >
                    <Maximize2 className="h-4 w-4" />
                  </button>
                </div>
                <div className="flex-1 overflow-y-auto rounded-xl border border-[#e3e8e1] p-3">
                  {appSpec ? (
                    <AppSpecRenderer spec={appSpec} />
                  ) : (
                    <div className="flex h-full items-center justify-center text-center text-xs font-semibold text-[#5c6659]">
                      Ask Buddy to create a UI, quiz, or 3D scene—or click ⛶ to open the Canvas
                      Visual Editor.
                    </div>
                  )}
                </div>
              </section>

              <section className="rounded-2xl border border-[#e3e8e1] bg-white p-3.5">
                <h2 className="mb-2.5 text-base font-extrabold">Studio</h2>
                <div className="grid grid-cols-2 gap-2">
                  {[
                    { label: "Audio Overview", cls: "bg-[#ddf4ff] text-[#175d91]" },
                    { label: "Slide Deck", cls: "bg-[#ffd8db] text-[#a22f39]" },
                    { label: "Mind Map", cls: "bg-[#edd1ff] text-[#72366e]" },
                    { label: "Flashcards", cls: "bg-[#ffeca6] text-[#7a4a00]" },
                    { label: "Quiz", cls: "bg-[#d7ffb8] text-[#2c6305]" },
                    { label: "3D Scene", cls: "bg-[#ddf4ff] text-[#175d91]" },
                  ].map((tile) => (
                    <button
                      key={tile.label}
                      type="button"
                      onClick={() =>
                        void runPrompt(
                          `Create a compact interactive ${tile.label} for "${activeNotebook.title}".`,
                          true
                        )
                      }
                      className={`rounded-xl px-3 py-2.5 text-left text-xs font-extrabold cursor-pointer ${tile.cls}`}
                    >
                      {tile.label}
                    </button>
                  ))}
                </div>
              </section>
            </aside>
          </div>
        </div>
      )}

      {/* Modal: New Notebook */}
      {showNewNbModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!invoke || !backendOnline || !newNbTitle.trim()) return;
              const created = await invoke<{ notebook_id: string; title: string }>(
                "create_notebook_backend",
                { baseUrl: backendUrl, title: newNbTitle.trim() }
              );
              const item: NotebookItem = {
                notebook_id: created.notebook_id,
                title: created.title,
                theme: THEMES[notebooks.length % THEMES.length],
              };
              setNotebooks((prev) => [item, ...prev]);
              setNewNbTitle("");
              setShowNewNbModal(false);
              void openNotebook(item);
            }}
            className="w-full max-w-md rounded-2xl border border-[#e3e8e1] bg-white p-5 shadow-xl"
          >
            <h2 className="mb-3 text-base font-extrabold">New notebook</h2>
            <input
              type="text"
              value={newNbTitle}
              onChange={(e) => setNewNbTitle(e.target.value)}
              placeholder="Notebook name"
              required
              className="mb-4 w-full rounded-xl border border-[#cdd6ca] px-3 py-2 text-sm font-semibold"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowNewNbModal(false)}
                className="rounded-xl border border-[#e3e8e1] px-4 py-2 text-xs font-bold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-[#58cc02] px-4 py-2 text-xs font-extrabold text-[#20271e] cursor-pointer"
              >
                Create
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal: Settings */}
      {showSettingsModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-md rounded-2xl border border-[#e3e8e1] bg-white p-5 shadow-xl">
            <h2 className="mb-3 text-base font-extrabold">Settings &amp; Backend</h2>
            <input
              type="url"
              value={backendUrl}
              onChange={(e) => setBackendUrl(e.target.value)}
              className="mb-3 w-full rounded-xl border border-[#cdd6ca] px-3 py-2 text-sm font-mono"
            />
            <p className="mb-4 text-xs font-semibold text-[#5c6659]">{modelInfo}</p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => void checkBackend()}
                className="rounded-xl border border-[#e3e8e1] px-4 py-2 text-xs font-bold cursor-pointer"
              >
                Refresh
              </button>
              <button
                type="button"
                onClick={() => setShowSettingsModal(false)}
                className="rounded-xl bg-[#58cc02] px-4 py-2 text-xs font-extrabold text-[#20271e] cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Add Sources */}
      {showAddSourceModal && activeNotebook && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <div className="w-full max-w-lg rounded-2xl border border-[#e3e8e1] bg-white p-5 shadow-xl">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-base font-extrabold">Add sources</h2>
              <button
                type="button"
                onClick={() => setShowAddSourceModal(false)}
                className="text-xs font-bold text-[#5c6659] cursor-pointer"
              >
                Close
              </button>
            </div>
            <div className="mb-3 flex gap-2 border-b border-[#e3e8e1] pb-2">
              {(["file", "url", "text"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setSourceTab(t)}
                  className={`rounded-lg px-3 py-1 text-xs font-extrabold cursor-pointer ${
                    sourceTab === t ? "bg-[#d7ffb8] text-[#2c6305]" : "text-[#5c6659]"
                  }`}
                >
                  {t === "file" ? "Upload files" : t === "url" ? "Website URL" : "Copied text"}
                </button>
              ))}
            </div>

            {sourceTab === "file" && (
              <input
                type="file"
                accept=".txt,.md,.csv,.json,.html"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (!f || !invoke) return;
                  setSourceBusy(true);
                  setSourceError("");
                  try {
                    const buf = await f.arrayBuffer();
                    const bytes = new Uint8Array(buf);
                    let bin = "";
                    for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
                    const created = await invoke<SourceItem>("add_local_file_source", {
                      baseUrl: backendUrl,
                      notebookId: activeNotebook.notebook_id,
                      filename: f.name,
                      contentBase64: btoa(bin),
                    });
                    setSources((prev) => [...prev, { ...created, checked: true }]);
                    setShowAddSourceModal(false);
                  } catch (err) {
                    setSourceError(String(err));
                  } finally {
                    setSourceBusy(false);
                  }
                }}
                className="w-full text-xs"
              />
            )}

            {sourceTab === "url" && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!invoke || !sourceUrl.trim()) return;
                  setSourceBusy(true);
                  setSourceError("");
                  try {
                    const created = await invoke<SourceItem>("add_local_url_source", {
                      baseUrl: backendUrl,
                      notebookId: activeNotebook.notebook_id,
                      url: sourceUrl.trim(),
                      title: sourceTitle.trim() || null,
                    });
                    setSources((prev) => [...prev, { ...created, checked: true }]);
                    setSourceUrl("");
                    setSourceTitle("");
                    setShowAddSourceModal(false);
                  } catch (err) {
                    setSourceError(String(err));
                  } finally {
                    setSourceBusy(false);
                  }
                }}
                className="flex flex-col gap-2"
              >
                <input
                  type="url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://en.wikipedia.org/wiki/Organic_chemistry"
                  required
                  className="rounded-xl border border-[#cdd6ca] px-3 py-2 text-xs font-semibold"
                />
                <button
                  type="submit"
                  disabled={sourceBusy}
                  className="self-end rounded-xl bg-[#58cc02] px-4 py-2 text-xs font-extrabold cursor-pointer"
                >
                  {sourceBusy ? "Fetching..." : "Add website"}
                </button>
              </form>
            )}

            {sourceTab === "text" && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!invoke || !sourceTitle.trim() || !sourceText.trim()) return;
                  setSourceBusy(true);
                  setSourceError("");
                  try {
                    const created = await invoke<SourceItem>("add_local_text_source", {
                      baseUrl: backendUrl,
                      notebookId: activeNotebook.notebook_id,
                      title: sourceTitle.trim(),
                      content: sourceText.trim(),
                    });
                    setSources((prev) => [...prev, { ...created, checked: true }]);
                    setSourceTitle("");
                    setSourceText("");
                    setShowAddSourceModal(false);
                  } catch (err) {
                    setSourceError(String(err));
                  } finally {
                    setSourceBusy(false);
                  }
                }}
                className="flex flex-col gap-2"
              >
                <input
                  type="text"
                  value={sourceTitle}
                  onChange={(e) => setSourceTitle(e.target.value)}
                  placeholder="Source title"
                  required
                  className="rounded-xl border border-[#cdd6ca] px-3 py-2 text-xs font-semibold"
                />
                <textarea
                  rows={4}
                  value={sourceText}
                  onChange={(e) => setSourceText(e.target.value)}
                  placeholder="Paste text..."
                  required
                  className="rounded-xl border border-[#cdd6ca] px-3 py-2 text-xs font-semibold"
                />
                <button
                  type="submit"
                  disabled={sourceBusy}
                  className="self-end rounded-xl bg-[#58cc02] px-4 py-2 text-xs font-extrabold cursor-pointer"
                >
                  {sourceBusy ? "Indexing..." : "Insert text"}
                </button>
              </form>
            )}

            {sourceError && (
              <p className="mt-2 rounded-lg bg-[#ffd8db] p-2 text-xs font-bold text-[#a22f39]">
                {sourceError}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
