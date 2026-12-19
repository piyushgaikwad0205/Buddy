/**
 * Central AnimationController separating Simulation Clock from Rendering Clock.
 * Supports play, pause, resume, reset, stop, setSpeed, seek, getCurrentProgress, getAnimationStatus.
 */

export type AnimationStatus = "idle" | "playing" | "paused" | "completed" | "stopped";

export interface AnimationStateSnapshot {
  status: AnimationStatus;
  simTime: number;
  duration: number;
  progress: number; // 0..1
  speed: number;
  stepIndex: number;
  totalSteps: number;
}

type Listener = (snap: AnimationStateSnapshot) => void;

export class AnimationController {
  private status: AnimationStatus = "idle";
  private simTime = 0;
  private duration = 1;
  private speed = 1;
  private loop = false;
  private totalSteps = 1;
  private rafId: number | null = null;
  private lastFrameMs = 0;
  private listeners = new Set<Listener>();

  constructor(options?: { duration?: number; speed?: number; loop?: boolean; totalSteps?: number }) {
    if (options?.duration && options.duration > 0) this.duration = options.duration;
    if (options?.speed && options.speed > 0) this.speed = options.speed;
    if (options?.loop !== undefined) this.loop = options.loop;
    if (options?.totalSteps && options.totalSteps > 0) this.totalSteps = options.totalSteps;
  }

  configure(options: { duration?: number; totalSteps?: number; loop?: boolean }) {
    if (options.duration !== undefined && options.duration > 0) this.duration = options.duration;
    if (options.totalSteps !== undefined && options.totalSteps > 0) this.totalSteps = options.totalSteps;
    if (options.loop !== undefined) this.loop = options.loop;
    this.emit();
  }

  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    listener(this.getSnapshot());
    return () => {
      this.listeners.delete(listener);
    };
  }

  getSnapshot(): AnimationStateSnapshot {
    const progress = this.duration > 0 ? Math.min(1, Math.max(0, this.simTime / this.duration)) : 0;
    const stepIndex =
      this.totalSteps <= 1
        ? 0
        : Math.min(this.totalSteps - 1, Math.floor(progress * (this.totalSteps - 1) + 1e-6));
    return {
      status: this.status,
      simTime: this.simTime,
      duration: this.duration,
      progress,
      speed: this.speed,
      stepIndex,
      totalSteps: this.totalSteps,
    };
  }

  getCurrentProgress(): number {
    return this.getSnapshot().progress;
  }

  getAnimationStatus(): AnimationStatus {
    return this.status;
  }

  play(): void {
    if (this.status === "completed") this.simTime = 0;
    if (this.rafId !== null) return; // Prevent duplicate animation loops
    this.status = "playing";
    this.lastFrameMs = typeof performance !== "undefined" ? performance.now() : Date.now();
    this.emit();
    this.scheduleNext();
  }

  pause(): void {
    if (this.status !== "playing") return;
    this.cancelLoop();
    this.status = "paused";
    this.emit();
  }

  resume(): void {
    if (this.status === "paused") this.play();
  }

  stop(): void {
    this.cancelLoop();
    this.status = "stopped";
    this.emit();
  }

  reset(): void {
    this.cancelLoop();
    this.simTime = 0;
    this.status = "idle";
    this.emit();
  }

  setSpeed(nextSpeed: number): void {
    if (!Number.isFinite(nextSpeed) || nextSpeed <= 0) return;
    this.speed = Math.min(10, Math.max(0.1, nextSpeed));
    this.emit();
  }

  seek(progress: number): void {
    const clamped = Math.min(1, Math.max(0, progress));
    this.simTime = clamped * this.duration;
    if (clamped >= 1 && !this.loop) {
      this.cancelLoop();
      this.status = "completed";
    }
    this.emit();
  }

  stepForward(): void {
    this.cancelLoop();
    const cur = this.getSnapshot().stepIndex;
    const next = Math.min(this.totalSteps - 1, cur + 1);
    const prog = this.totalSteps > 1 ? next / (this.totalSteps - 1) : 1;
    this.status = "paused";
    this.seek(prog);
  }

  dispose(): void {
    this.cancelLoop();
    this.listeners.clear();
  }

  private cancelLoop(): void {
    if (this.rafId !== null && typeof cancelAnimationFrame !== "undefined") {
      cancelAnimationFrame(this.rafId);
    }
    this.rafId = null;
  }

  private scheduleNext(): void {
    if (typeof requestAnimationFrame === "undefined") return;
    this.rafId = requestAnimationFrame((nowMs) => {
      this.rafId = null;
      if (this.status !== "playing") return;
      const dtRender = Math.min(0.1, Math.max(0, (nowMs - this.lastFrameMs) / 1000));
      this.lastFrameMs = nowMs;
      this.advance(dtRender * this.speed);
      if (this.status === "playing") this.scheduleNext();
    });
  }

  /** Advance simulation clock deterministically (callable directly in headless tests). */
  advance(dtSim: number): void {
    if (dtSim <= 0) return;
    this.simTime += dtSim;
    if (this.simTime >= this.duration) {
      if (this.loop) {
        this.simTime = this.simTime % this.duration;
      } else {
        this.simTime = this.duration;
        this.cancelLoop();
        this.status = "completed";
      }
    }
    this.emit();
  }

  private emit(): void {
    const snap = this.getSnapshot();
    for (const listener of this.listeners) listener(snap);
  }
}
