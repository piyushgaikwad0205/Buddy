import { describe, expect, it } from "vitest";
import { AnimationController } from "../animation/AnimationController";
import { compileMathExpression } from "../math/safeMath";

describe("AnimationController", () => {
  it("supports deterministic advance, setSpeed, pause, resume, seek, stepForward, and reset", () => {
    const ctrl = new AnimationController({ duration: 4, speed: 1, totalSteps: 5 });
    expect(ctrl.getAnimationStatus()).toBe("idle");
    expect(ctrl.getCurrentProgress()).toBe(0);

    ctrl.setSpeed(2);
    expect(ctrl.getSnapshot().speed).toBe(2);

    ctrl.advance(1.0);
    expect(ctrl.getCurrentProgress()).toBeCloseTo(0.25, 4);
    expect(ctrl.getSnapshot().stepIndex).toBe(1);

    ctrl.stepForward();
    expect(ctrl.getSnapshot().stepIndex).toBe(2);
    expect(ctrl.getAnimationStatus()).toBe("paused");

    ctrl.seek(1);
    expect(ctrl.getAnimationStatus()).toBe("completed");
    expect(ctrl.getCurrentProgress()).toBe(1);

    ctrl.reset();
    expect(ctrl.getAnimationStatus()).toBe("idle");
    expect(ctrl.getCurrentProgress()).toBe(0);
    ctrl.dispose();
  });
});

describe("safeMath AST evaluator", () => {
  it("evaluates real math expressions without eval()", () => {
    const f = compileMathExpression("amplitude * sin(pi / 2) + x^2");
    expect(f).not.toBeNull();
    expect(f!({ amplitude: 3, x: 2 })).toBeCloseTo(7, 6);

    // Supports physics trig degree helpers + comparisons/ternary
    const banking = compileMathExpression("deg(atan((v * v) / (r * 9.81)))");
    expect(banking).not.toBeNull();
    expect(banking!({ v: 20, r: 100 })).toBeCloseTo(22.18, 2);

    const tir = compileMathExpression("n1 > n2 ? 1 : 0");
    expect(tir!({ n1: 1.5, n2: 1.0 })).toBe(1);
    expect(tir!({ n1: 1.0, n2: 1.5 })).toBe(0);

    // Rejects arbitrary code / unsupported tokens
    expect(compileMathExpression("alert(1)")).toBeNull();
    expect(compileMathExpression("window.location")).toBeNull();
  });
});
