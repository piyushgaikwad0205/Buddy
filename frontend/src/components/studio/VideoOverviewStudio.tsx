import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  Download,
  Film,
  Headphones,
  HelpCircle,
  Layers,
  Maximize2,
  Network,
  Pause,
  Play,
  Presentation,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Subtitles,
  Volume2,
  VolumeX,
} from "lucide-react";

export interface StudioVideoSceneItem {
  label: string;
  detail: string;
  metric?: string;
}

export interface StudioVideoScene {
  id: string;
  chapter_title: string;
  layout:
    | "title_hero"
    | "concept_diagram"
    | "three_pillars"
    | "process_flow"
    | "metrics_bars"
    | "takeaways";
  heading: string;
  subheading?: string;
  narration: string;
  items: StudioVideoSceneItem[];
  start_sec: number;
  duration_sec: number;
  end_sec: number;
}

export interface StudioVideoOverview {
  video_id: string;
  video_url: string;
  title: string;
  subtitle: string;
  format: string;
  resolution: string;
  total_duration_sec: number;
  scenes: StudioVideoScene[];
  message_count: number;
  source_count: number;
}

interface VideoOverviewStudioProps {
  notebookTitle: string;
  backendUrl: string;
  video: StudioVideoOverview;
  busy: boolean;
  onRegenerate: (formatStyle: string, voiceId: string) => void;
  onClose: () => void;
  onOpenAudioOverview?: () => void;
  onOpenSlideDeck?: () => void;
  onOpenMindMap?: () => void;
  onOpenFlashcards?: () => void;
  onOpenQuiz?: () => void;
  hasAudioOverview?: boolean;
  hasSlideDeck?: boolean;
  hasMindMap?: boolean;
  hasFlashcards?: boolean;
  hasQuiz?: boolean;
}

function formatClock(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export function VideoOverviewStudio({
  notebookTitle,
  backendUrl,
  video,
  busy,
  onRegenerate,
  onClose,
  onOpenAudioOverview,
  onOpenSlideDeck,
  onOpenMindMap,
  onOpenFlashcards,
  onOpenQuiz,
  hasAudioOverview,
  hasSlideDeck,
  hasMindMap,
  hasFlashcards,
  hasQuiz,
}: VideoOverviewStudioProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const playerBoxRef = useRef<HTMLDivElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(video.total_duration_sec || 0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [showCaptions, setShowCaptions] = useState(false);
  const [formatStyle, setFormatStyle] = useState(video.format || "Explainer");
  const [voiceId, setVoiceId] = useState("Ruth");

  const fullVideoUrl = `${backendUrl.replace(/\/+$/, "")}${video.video_url}`;

  useEffect(() => {
    setCurrentTime(0);
    setPlaying(false);
    setDuration(video.total_duration_sec || 0);
    setFormatStyle(video.format || "Explainer");
  }, [video]);

  const activeSceneIdx = Math.max(
    0,
    video.scenes.findIndex(
      (s, i) =>
        currentTime >= s.start_sec &&
        (currentTime < s.end_sec || i === video.scenes.length - 1)
    )
  );
  const activeScene = video.scenes[activeSceneIdx];

  const togglePlay = () => {
    const el = videoRef.current;
    if (!el) return;
    if (el.paused) {
      void el.play();
    } else {
      el.pause();
    }
  };

  const seekTo = (sec: number) => {
    const el = videoRef.current;
    if (!el) return;
    el.currentTime = Math.max(0, sec);
    setCurrentTime(el.currentTime);
    if (el.paused) {
      void el.play();
    }
  };

  const toggleFullscreen = () => {
    const box = playerBoxRef.current;
    if (!box) return;
    if (document.fullscreenElement) {
      void document.exitFullscreen();
    } else {
      void box.requestFullscreen?.();
    }
  };

  const effectiveDuration = duration || video.total_duration_sec || 1;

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
            {video.source_count} sources
          </span>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={formatStyle}
            onChange={(e) => {
              const next = e.target.value;
              setFormatStyle(next);
              onRegenerate(next, voiceId);
            }}
            disabled={busy}
            className="rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] cursor-pointer"
          >
            <option value="Explainer">Format: Explainer</option>
            <option value="Brief">Format: Brief</option>
          </select>

          <select
            value={voiceId}
            onChange={(e) => {
              const next = e.target.value;
              setVoiceId(next);
              onRegenerate(formatStyle, next);
            }}
            disabled={busy}
            className="rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] cursor-pointer"
          >
            <option value="Ruth">Voice: Ruth (Natural)</option>
            <option value="Matthew">Voice: Matthew (Natural)</option>
            <option value="Danielle">Voice: Danielle (Natural)</option>
            <option value="Stephen">Voice: Stephen (Natural)</option>
            <option value="Kajal">Voice: Kajal (Neural)</option>
          </select>

          <button
            type="button"
            onClick={() => onRegenerate(formatStyle, voiceId)}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-1.5 text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            {busy ? "Rendering..." : "Regenerate"}
          </button>

          <a
            href={fullVideoUrl}
            download={`${video.title.replace(/[^a-z0-9]+/gi, "_").toLowerCase()}.mp4`}
            className="flex items-center gap-1.5 rounded-xl bg-[#175d91] px-3.5 py-1.5 text-xs font-extrabold text-white hover:bg-[#124a74]"
          >
            <Download className="h-3.5 w-3.5" />
            Download MP4
          </a>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Left Studio Switcher */}
        <aside className="hidden w-60 shrink-0 flex-col justify-between border-r border-[#e3e8e1] bg-white p-4 lg:flex">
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
              <div className="flex w-full items-center gap-2.5 rounded-xl border border-[#9dd7f7] bg-[#ddf4ff] px-3 py-2.5 text-xs font-extrabold text-[#175d91]">
                <Film className="h-4 w-4" />
                Video Overview
              </div>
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
              <button
                type="button"
                onClick={onOpenQuiz}
                disabled={!hasQuiz}
                className="flex w-full items-center gap-2.5 rounded-xl border border-[#e3e8e1] bg-white px-3 py-2.5 text-left text-xs font-extrabold text-[#20271e] hover:bg-[#f7faf7] disabled:opacity-45 cursor-pointer"
              >
                <HelpCircle className="h-4 w-4 text-[#2c6305]" />
                Quiz
              </button>
            </div>
          </div>

          <div className="rounded-xl border border-[#e3e8e1] bg-[#f7faf7] p-3 text-[11px] font-semibold text-[#5c6659]">
            <div className="font-extrabold text-[#20271e]">Synced Audio + Video</div>
            <div className="mt-1">
              Narrated via Amazon Polly and muxed into 720p H.264 MP4.
            </div>
          </div>
        </aside>

        {/* Center Video Stage + Timeline */}
        <main className="flex min-w-0 flex-1 flex-col overflow-y-auto px-6 py-5">
          <div className="mb-4 rounded-2xl border border-[#e3e8e1] bg-white px-5 py-4">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-[#ddf4ff] px-2.5 py-0.5 text-[11px] font-extrabold text-[#175d91]">
              <Film className="h-3 w-3" />
              Video Overview
            </div>
            <h1 className="mt-1.5 text-xl font-extrabold text-[#20271e]">{video.title}</h1>
            <p className="mt-0.5 text-xs font-semibold text-[#5c6659]">
              {formatClock(effectiveDuration)} · Narrated {video.format} · {video.source_count} sources ·{" "}
              {video.resolution}
            </p>
          </div>

          {/* 16:9 Video Player + Always-Visible Controller */}
          <div
            ref={playerBoxRef}
            className="flex flex-col overflow-hidden rounded-2xl border border-[#dce3d9] bg-[#20271e] shadow-md"
          >
            <div className="relative bg-[#fafcf9]">
              <video
                ref={videoRef}
                src={fullVideoUrl}
                playsInline
                onClick={togglePlay}
                onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)}
                onEnded={() => setPlaying(false)}
                onLoadedMetadata={() => {
                  if (videoRef.current?.duration) {
                    setDuration(videoRef.current.duration);
                  }
                  if (videoRef.current) {
                    videoRef.current.playbackRate = playbackRate;
                  }
                }}
                onTimeUpdate={() => {
                  if (videoRef.current) {
                    setCurrentTime(videoRef.current.currentTime);
                  }
                }}
                className="mx-auto aspect-video max-h-[54vh] w-full cursor-pointer bg-[#fafcf9] object-contain"
              />

              {/* Center Player Button Overlay (only over video stage, never covering controls) */}
              {!playing && (
                <button
                  type="button"
                  onClick={togglePlay}
                  aria-label="Play Video Overview"
                  className="group absolute inset-0 flex flex-col items-center justify-center bg-black/20 transition-colors hover:bg-black/30 cursor-pointer"
                >
                  <div className="flex h-16 w-16 items-center justify-center rounded-full bg-[#58cc02] text-[#0f172a] shadow-xl ring-4 ring-white/50 transition-transform group-hover:scale-110">
                    <Play className="h-7 w-7 fill-current ml-1" />
                  </div>
                  <span className="mt-2.5 rounded-full bg-[#20271e]/90 px-3.5 py-1 text-xs font-extrabold text-white shadow">
                    {currentTime > 0.5 ? "Resume Video" : "Play Video"}
                  </span>
                </button>
              )}

              {/* Optional Full-Sentence Transcript Overlay (CC) */}
              {showCaptions && activeScene && (
                <div className="pointer-events-none absolute inset-x-8 bottom-4 flex justify-center">
                  <div className="max-w-2xl rounded-xl border border-white/15 bg-[#20271e]/90 px-4 py-2 text-center text-xs font-semibold leading-relaxed text-white backdrop-blur-sm">
                    {activeScene.narration}
                  </div>
                </div>
              )}
            </div>

            {/* Always-Visible Video Controller Bar */}
            <div className="flex shrink-0 flex-col gap-2 border-t border-white/10 bg-[#20271e] px-4 py-3 text-white">
              <input
                type="range"
                min={0}
                max={effectiveDuration}
                step={0.1}
                value={Math.min(currentTime, effectiveDuration)}
                onChange={(e) => seekTo(Number(e.target.value))}
                className="h-1.5 w-full cursor-pointer accent-[#58cc02]"
              />
              <div className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={togglePlay}
                    title={playing ? "Pause" : "Play"}
                    className="flex h-8 w-8 items-center justify-center rounded-full bg-[#58cc02] text-[#0f172a] hover:bg-[#6ee012] cursor-pointer"
                  >
                    {playing ? <Pause className="h-4 w-4 fill-current" /> : <Play className="h-4 w-4 fill-current ml-0.5" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => seekTo(Math.max(0, currentTime - 5))}
                    title="Back 5s"
                    className="flex items-center gap-0.5 rounded-lg bg-white/10 px-2 py-1 text-[11px] font-bold hover:bg-white/20 cursor-pointer"
                  >
                    <RotateCcw className="h-3 w-3" />
                    5s
                  </button>
                  <button
                    type="button"
                    onClick={() => seekTo(Math.min(effectiveDuration, currentTime + 5))}
                    title="Forward 5s"
                    className="flex items-center gap-0.5 rounded-lg bg-white/10 px-2 py-1 text-[11px] font-bold hover:bg-white/20 cursor-pointer"
                  >
                    5s
                    <RotateCw className="h-3 w-3" />
                  </button>
                  <span className="ml-1 font-mono font-bold">
                    {formatClock(currentTime)} / {formatClock(effectiveDuration)}
                  </span>
                </div>

                <div className="flex items-center gap-2.5">
                  <div className="hidden sm:flex items-center gap-1">
                    {[1, 1.25, 1.5].map((spd) => (
                      <button
                        key={spd}
                        type="button"
                        onClick={() => {
                          setPlaybackRate(spd);
                          if (videoRef.current) videoRef.current.playbackRate = spd;
                        }}
                        className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-extrabold cursor-pointer ${
                          playbackRate === spd
                            ? "bg-[#58cc02] text-[#0f172a]"
                            : "bg-white/10 text-white hover:bg-white/20"
                        }`}
                      >
                        {spd}x
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      const next = !muted;
                      setMuted(next);
                      if (videoRef.current) videoRef.current.muted = next;
                    }}
                    className="hover:text-[#7dd3fc] cursor-pointer"
                  >
                    {muted || volume === 0 ? (
                      <VolumeX className="h-4 w-4" />
                    ) : (
                      <Volume2 className="h-4 w-4" />
                    )}
                  </button>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={muted ? 0 : volume}
                    onChange={(e) => {
                      const v = Number(e.target.value);
                      setVolume(v);
                      setMuted(v === 0);
                      if (videoRef.current) {
                        videoRef.current.volume = v;
                        videoRef.current.muted = v === 0;
                      }
                    }}
                    className="h-1 w-20 cursor-pointer accent-white"
                  />
                  <button
                    type="button"
                    onClick={() => setShowCaptions((c) => !c)}
                    title="Toggle Captions"
                    className={`rounded px-1.5 py-0.5 text-[11px] font-extrabold cursor-pointer ${
                      showCaptions ? "bg-[#58cc02] text-[#0f172a]" : "bg-white/15 text-white"
                    }`}
                  >
                    <Subtitles className="inline h-3.5 w-3.5 mr-1" />
                    CC
                  </button>
                  <span className="rounded bg-white/15 px-1.5 py-0.5 text-[10px] font-extrabold">
                    {video.resolution}
                  </span>
                  <button
                    type="button"
                    onClick={toggleFullscreen}
                    className="hover:text-[#7dd3fc] cursor-pointer"
                  >
                    <Maximize2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Chapters & Timeline */}
          <div className="mt-4 rounded-2xl border border-[#e3e8e1] bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-extrabold text-[#20271e]">Chapters & Timeline</h2>
              <span className="rounded-full bg-[#d7ffb8] px-2.5 py-0.5 text-[11px] font-extrabold text-[#2c6305]">
                {formatClock(currentTime)}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
              {video.scenes.map((scene, idx) => {
                const isActive = idx === activeSceneIdx;
                return (
                  <button
                    key={scene.id}
                    type="button"
                    onClick={() => seekTo(scene.start_sec)}
                    className={`rounded-xl border p-2.5 text-left transition-all cursor-pointer ${
                      isActive
                        ? "border-[#58cc02] bg-[#f4fde9]"
                        : "border-[#e3e8e1] bg-[#fbfdfb] hover:bg-[#f2f6f1]"
                    }`}
                  >
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#e3e8e1]">
                      <div
                        className={`h-full rounded-full ${isActive ? "bg-[#58cc02]" : "bg-[#94a3b8]"}`}
                        style={{
                          width:
                            currentTime >= scene.end_sec
                              ? "100%"
                              : currentTime <= scene.start_sec
                                ? "0%"
                                : `${Math.min(
                                    100,
                                    ((currentTime - scene.start_sec) / Math.max(0.1, scene.duration_sec)) *
                                      100
                                  )}%`,
                        }}
                      />
                    </div>
                    <div className="mt-2 truncate text-xs font-extrabold text-[#20271e]">
                      {scene.chapter_title}
                    </div>
                    <div className="text-[10px] font-semibold text-[#5c6659]">
                      {formatClock(scene.start_sec)} - {formatClock(scene.end_sec)}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </main>

        {/* Right Sidebar: Chapters & Scenes */}
        <aside className="hidden w-76 shrink-0 flex-col border-l border-[#e3e8e1] bg-white p-4 xl:flex overflow-y-auto">
          <div className="mb-3">
            <h2 className="text-sm font-extrabold text-[#20271e]">Chapters & Scenes</h2>
            <p className="text-[11px] font-semibold text-[#5c6659]">
              {video.scenes.length} Chapters · {formatClock(effectiveDuration)}
            </p>
          </div>
          <div className="space-y-2.5">
            {video.scenes.map((scene, idx) => {
              const isActive = idx === activeSceneIdx;
              return (
                <button
                  key={scene.id}
                  type="button"
                  onClick={() => seekTo(scene.start_sec)}
                  className={`flex w-full items-center gap-3 rounded-2xl border p-2.5 text-left transition-all cursor-pointer ${
                    isActive
                      ? "border-[#58cc02] bg-[#f4fde9]"
                      : "border-[#e3e8e1] bg-white hover:bg-[#f7faf7]"
                  }`}
                >
                  <div className="flex h-14 w-22 shrink-0 flex-col justify-between rounded-lg border border-[#d7e2d3] bg-[#fafcf9] p-1.5 text-[#20271e]">
                    <span className="text-[8px] font-extrabold uppercase text-[#2c6305] truncate">
                      {scene.layout.replace("_", " ")}
                    </span>
                    <span className="line-clamp-2 text-[9px] font-extrabold leading-tight">
                      {scene.heading}
                    </span>
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="font-mono text-[10px] font-bold text-[#5c6659]">
                      {formatClock(scene.start_sec)}
                    </div>
                    <div className="truncate text-xs font-extrabold text-[#20271e]">
                      {scene.chapter_title}
                    </div>
                    <div className="text-[10px] font-semibold text-[#5c6659]">
                      {formatClock(scene.duration_sec)}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </aside>
      </div>
    </div>
  );
}
