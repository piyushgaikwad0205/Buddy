import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Environment, Html, OrbitControls, useGLTF } from "@react-three/drei";
import * as THREE from "three";
import { useCanvasStore } from "../../store/canvasStore";
import { compileMathExpression, extractNumericStateVars } from "../math/safeMath";
import type {
  Animation3DConfig,
  ComponentDefinition,
  LayoutNode,
  Material3DConfig,
  Transform3D,
} from "../../types/appSpec";

function isWebGLAvailable(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext("webgl2") || canvas.getContext("webgl"))
    );
  } catch {
    return false;
  }
}

function asVec3(val: unknown, fallback: [number, number, number]): [number, number, number] {
  if (Array.isArray(val) && val.length === 3 && val.every((n) => typeof n === "number")) {
    return [val[0], val[1], val[2]];
  }
  return fallback;
}

function resolveRuntimeNumber(
  stateBindings: Record<string, string>,
  animation: Animation3DConfig | undefined,
  key: string,
  fallback: number
): number {
  const liveState = useCanvasStore.getState().runtimeState;
  const bound = stateBindings[key] || key;
  const direct = liveState[bound];
  if (typeof direct === "number" && !Number.isNaN(direct)) return direct;

  // Fuzzy match common parameter names (e.g. pendulum_length -> length, sim_speed -> speed)
  const lowerKey = key.toLowerCase();
  for (const [k, v] of Object.entries(liveState)) {
    if (
      typeof v === "number" &&
      !Number.isNaN(v) &&
      (k.toLowerCase() === lowerKey || k.toLowerCase().includes(lowerKey))
    ) {
      return v;
    }
  }

  const animVal = animation ? (animation as unknown as Record<string, unknown>)[key] : undefined;
  if (typeof animVal === "number" && !Number.isNaN(animVal)) return animVal;
  return fallback;
}

function isSimulationPaused(stateBindings: Record<string, string>): boolean {
  const liveState = useCanvasStore.getState().runtimeState;
  const pausedKey = stateBindings.paused || "paused";
  if (liveState[pausedKey] !== undefined) return Boolean(liveState[pausedKey]);
  for (const [k, v] of Object.entries(liveState)) {
    if (k.toLowerCase().includes("pause") && typeof v === "boolean") {
      return v;
    }
  }
  return false;
}

function AnimatedMeshNode({
  def,
  childrenNodes,
}: {
  def: ComponentDefinition;
  childrenNodes: React.ReactNode;
}) {
  const meshRef = useRef<THREE.Mesh>(null);
  const [hovered, setHovered] = useState(false);
  const [clicked, setClicked] = useState(false);
  const {
    mode,
    selectedComponentId,
    selectComponent,
    hoverComponent,
    triggerAction,
  } = useCanvasStore();

  const props = def.properties || {};
  const transform = (props.transform || {}) as Transform3D;
  const material = (props.material || {}) as Material3DConfig;
  const animation = props.animation as unknown as Animation3DConfig | undefined;
  const stateBindings = (props.state_bindings || {}) as Record<string, string>;
  const shape = String(props.geometry || props.shape || "box").toLowerCase();
  const customArgs = Array.isArray(props.args)
    ? props.args.filter((n): n is number => typeof n === "number")
    : null;

  const pos = asVec3(transform.position ?? props.position, [0, 0, 0]);
  const rot = asVec3(transform.rotation ?? props.rotation, [0, 0, 0]);
  const scale = asVec3(transform.scale ?? props.scale, [1, 1, 1]);
  const elapsedRef = useRef(0);

  // Pre-compile safe declarative math expressions for generic Physics/Math/Engineering motion
  const exprs = (props.expressions || (animation as unknown as Record<string, unknown> | undefined) || {}) as Record<string, unknown>;
  const exprX = useMemo(() => (typeof exprs.expr_x === "string" ? compileMathExpression(exprs.expr_x) : null), [exprs.expr_x]);
  const exprY = useMemo(() => (typeof exprs.expr_y === "string" ? compileMathExpression(exprs.expr_y) : null), [exprs.expr_y]);
  const exprZ = useMemo(() => (typeof exprs.expr_z === "string" ? compileMathExpression(exprs.expr_z) : null), [exprs.expr_z]);
  const exprRz = useMemo(() => (typeof exprs.expr_rz === "string" ? compileMathExpression(exprs.expr_rz) : null), [exprs.expr_rz]);
  const exprRy = useMemo(() => (typeof exprs.expr_ry === "string" ? compileMathExpression(exprs.expr_ry) : null), [exprs.expr_ry]);
  const exprScale = useMemo(() => (typeof exprs.expr_scale === "string" ? compileMathExpression(exprs.expr_scale) : null), [exprs.expr_scale]);
  const hasFormula = Boolean(exprX || exprY || exprZ || exprRz || exprRy || exprScale);

  const reducedMotion =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

  useFrame((_, delta) => {
    if (!meshRef.current || reducedMotion) return;
    if (isSimulationPaused(stateBindings)) return;
    if (animation && animation.autoplay === false && !clicked && !hovered) return;

    const speed = resolveRuntimeNumber(stateBindings, animation, "speed", 1.0);
    elapsedRef.current += delta * speed;
    const t = elapsedRef.current;

    if (hasFormula) {
      const vars = extractNumericStateVars(useCanvasStore.getState().runtimeState);
      vars.t = t;
      if (exprX) {
        const vx = exprX(vars);
        if (Number.isFinite(vx)) meshRef.current.position.x = vx;
      }
      if (exprY) {
        const vy = exprY(vars);
        if (Number.isFinite(vy)) meshRef.current.position.y = vy;
      }
      if (exprZ) {
        const vz = exprZ(vars);
        if (Number.isFinite(vz)) meshRef.current.position.z = vz;
      }
      if (exprRz) {
        const vrz = exprRz(vars);
        if (Number.isFinite(vrz)) meshRef.current.rotation.z = vrz;
      }
      if (exprRy) {
        const vry = exprRy(vars);
        if (Number.isFinite(vry)) meshRef.current.rotation.y = vry;
      }
      if (exprScale) {
        const vs = exprScale(vars);
        if (Number.isFinite(vs) && vs > 0.05) meshRef.current.scale.setScalar(vs);
      }
      return;
    }
    const axis = animation?.axis || "y";
    const prop = String(animation?.property || "none");
    const lowerId = def.id.toLowerCase();
    const lowerName = def.name.toLowerCase();

    // Live H2O molecular geometry (bond_length & bond_angle sliders drive Hydrogen & Bond transforms!)
    const isH1 =
      prop === "bond_h1" ||
      ((lowerId.includes("hydrogen") || lowerName.includes("hydrogen")) &&
        (lowerId.endsWith("1") || lowerName.includes("1") || pos[0] > 0.2));
    const isH2 =
      prop === "bond_h2" ||
      ((lowerId.includes("hydrogen") || lowerName.includes("hydrogen")) &&
        (lowerId.endsWith("2") || lowerName.includes("2") || pos[0] < -0.2));
    const isBond1 =
      prop === "bond_cyl_1" ||
      (lowerId.includes("bond") && (lowerId.endsWith("1") || pos[0] > 0.1));
    const isBond2 =
      prop === "bond_cyl_2" ||
      (lowerId.includes("bond") && (lowerId.endsWith("2") || pos[0] < -0.1));

    const liveState = useCanvasStore.getState().runtimeState;
    const hasBondAngle = Object.keys(liveState).some((k) => k.toLowerCase().includes("angle"));
    const hasBondLength = Object.keys(liveState).some((k) =>
      k.toLowerCase().includes("bond_length") || (k.toLowerCase().includes("length") && (isH1 || isH2 || isBond1 || isBond2))
    );

    if ((isH1 || isH2 || isBond1 || isBond2) && (hasBondAngle || hasBondLength)) {
      const bondLen = Math.max(0.4, resolveRuntimeNumber(stateBindings, animation, "bond_length", resolveRuntimeNumber(stateBindings, animation, "length", 1.15)));
      const angleDeg = resolveRuntimeNumber(stateBindings, animation, "bond_angle", resolveRuntimeNumber(stateBindings, animation, "angle", 104.5));
      const halfRad = (angleDeg * Math.PI) / 360;
      const dist = bondLen * 1.15;
      const sign = isH1 || isBond1 ? 1 : -1;
      if (isH1 || isH2) {
        const vib = resolveRuntimeNumber(stateBindings, animation, "amplitude", 0.04);
        meshRef.current.position.set(
          sign * Math.sin(halfRad) * dist + Math.sin(t * 10 + sign) * vib,
          Math.cos(halfRad) * dist + Math.cos(t * 12) * vib,
          pos[2]
        );
      } else {
        meshRef.current.position.set(
          sign * Math.sin(halfRad) * (dist * 0.5),
          Math.cos(halfRad) * (dist * 0.5),
          pos[2]
        );
        meshRef.current.rotation.z = -sign * halfRad;
        meshRef.current.scale.y = dist / 1.15;
      }
      return;
    }

    if (!animation || prop === "none") return;

    const active =
      !animation.trigger ||
      animation.trigger === "on_load" ||
      (animation.trigger === "on_hover" && hovered) ||
      (animation.trigger === "on_click" && clicked) ||
      animation.trigger === "on_state_change";

    if (!active) return;

    if (prop === "dissolve") {
      // NaCl ionic dissolution: crystal separates outward & drifts as concentration rises
      const conc = Math.max(
        0,
        resolveRuntimeNumber(
          stateBindings,
          animation,
          "nacl_concentration",
          resolveRuntimeNumber(stateBindings, animation, "concentration", 0.8)
        )
      );
      const spread = 1 + conc * 0.9;
      const drift = conc * 0.16;
      const phase = pos[0] * 3.1 + pos[1] * 2.3 + pos[2] * 4.7;
      meshRef.current.position.set(
        pos[0] * (1 + (spread - 1) * 0.45) + Math.sin(t * 1.4 + phase) * drift,
        pos[1] * spread + Math.cos(t * 1.1 + phase) * drift,
        pos[2] * spread + Math.sin(t * 1.6 + phase * 0.7) * drift
      );
    } else if (prop === "pendulum") {
      const length = Math.max(0.2, resolveRuntimeNumber(stateBindings, animation, "length", 1.5));
      const gravity = Math.max(0.5, resolveRuntimeNumber(stateBindings, animation, "gravity", 9.81));
      const amp = resolveRuntimeNumber(stateBindings, animation, "amplitude", 0.55);
      const damping = Math.max(0, resolveRuntimeNumber(stateBindings, animation, "damping", 0.02));
      const omega = Math.sqrt(gravity / length);
      meshRef.current.rotation[animation.axis || "z"] =
        amp * Math.exp(-damping * t * 0.2) * Math.cos(omega * t);
      meshRef.current.scale.y = scale[1] * (length / 1.5);
    } else if (prop === "vibration") {
      const amp = resolveRuntimeNumber(stateBindings, animation, "amplitude", 0.06);
      meshRef.current.position.set(
        pos[0] + Math.sin(t * 14) * amp,
        pos[1] + Math.cos(t * 17) * amp,
        pos[2] + Math.sin(t * 11) * amp
      );
    } else if (prop === "orbit") {
      const radius = resolveRuntimeNumber(stateBindings, animation, "radius", Math.hypot(pos[0], pos[2]) || 1.8);
      meshRef.current.position.set(Math.cos(t) * radius, pos[1], Math.sin(t) * radius);
    } else if (prop === "rotation") {
      meshRef.current.rotation[axis] += delta * speed;
    } else if (prop === "scale") {
      const pulse = 1 + Math.sin(t * 2.5) * 0.14;
      meshRef.current.scale.set(scale[0] * pulse, scale[1] * pulse, scale[2] * pulse);
    } else if (prop === "position" || prop === "wave") {
      const amp = resolveRuntimeNumber(stateBindings, animation, "amplitude", 0.35);
      meshRef.current.position[axis] =
        pos[axis === "x" ? 0 : axis === "y" ? 1 : 2] + Math.sin(t * 2.0) * amp;
    }
  });

  const isSelected = mode === "edit" && selectedComponentId === def.id;
  const color = String(material.color || props.color || "#58cc02");

  return (
    <mesh
      ref={meshRef}
      position={pos}
      rotation={rot}
      scale={scale}
      castShadow
      receiveShadow
      onClick={(e) => {
        e.stopPropagation();
        if (mode === "edit") {
          selectComponent(def.id);
        } else {
          setClicked((c) => !c);
          triggerAction(def.id, "click");
        }
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        setHovered(true);
        if (mode === "edit") hoverComponent(def.id);
      }}
      onPointerOut={() => {
        setHovered(false);
        if (mode === "edit") hoverComponent(null);
      }}
    >
      {shape === "sphere" ? (
        <sphereGeometry
          args={
            (customArgs as [number, number, number]) || [0.8, 32, 32]
          }
        />
      ) : shape === "cylinder" ? (
        <cylinderGeometry
          args={
            (customArgs as [number, number, number, number]) || [0.7, 0.7, 1.4, 32]
          }
        />
      ) : shape === "cone" ? (
        <coneGeometry
          args={(customArgs as [number, number, number]) || [0.8, 1.5, 32]}
        />
      ) : shape === "torus" ? (
        <torusGeometry
          args={
            (customArgs as [number, number, number, number]) || [0.75, 0.25, 16, 48]
          }
        />
      ) : shape === "plane" ? (
        <planeGeometry args={(customArgs as [number, number]) || [4, 4]} />
      ) : (
        <boxGeometry args={(customArgs as [number, number, number]) || [1.2, 1.2, 1.2]} />
      )}
      <meshStandardMaterial
        color={color}
        metalness={typeof material.metalness === "number" ? material.metalness : 0.2}
        roughness={typeof material.roughness === "number" ? material.roughness : 0.45}
        opacity={typeof material.opacity === "number" ? material.opacity : 1}
        transparent={typeof material.opacity === "number" && material.opacity < 1}
        wireframe={Boolean(material.wireframe)}
        emissive={isSelected ? "#2c6305" : "#000000"}
        emissiveIntensity={isSelected ? 0.35 : 0}
      />
      {childrenNodes}
    </mesh>
  );
}

function ParticlesNode({ def }: { def: ComponentDefinition }) {
  const pointsRef = useRef<THREE.Points>(null);
  const props = def.properties || {};
  const count = Math.min(500, Math.max(20, Number(props.count || 180)));
  const primaryColor = String(props.color || "#ef4444");
  const secondaryColor = String(props.secondary_color || "#3b82f6");
  const particleSize = Number(props.size || (props.mode ? 0.11 : 0.06));
  const mode = String(
    props.mode || (props.animation as Record<string, unknown> | undefined)?.property || "cloud"
  ).toLowerCase();
  const stateBindings = (props.state_bindings || {}) as Record<string, string>;
  const phaseRef = useRef(0);

  const isFlow = mode === "blood_flow" || mode === "stream" || mode === "flow";

  const { geometry, seeds } = useMemo(() => {
    const geom = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const c1 = new THREE.Color(primaryColor);
    const c2 = new THREE.Color(secondaryColor);
    const seedVals = new Float32Array(count * 2);

    for (let i = 0; i < count; i += 1) {
      seedVals[i * 2] = (i / count) * Math.PI * 2;
      seedVals[i * 2 + 1] = ((i * 7) % 13) / 13;
      if (isFlow) {
        const isBlue = i % 2 === 1;
        const c = isBlue ? c2 : c1;
        colors[i * 3] = c.r;
        colors[i * 3 + 1] = c.g;
        colors[i * 3 + 2] = c.b;
      } else {
        colors[i * 3] = c1.r;
        colors[i * 3 + 1] = c1.g;
        colors[i * 3 + 2] = c1.b;
        positions[i * 3] = (Math.random() - 0.5) * 8;
        positions[i * 3 + 1] = (Math.random() - 0.5) * 8;
        positions[i * 3 + 2] = (Math.random() - 0.5) * 8;
      }
    }
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geom.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    return { geometry: geom, seeds: seedVals };
  }, [count, primaryColor, secondaryColor, isFlow]);

  useEffect(() => {
    return () => {
      geometry.dispose();
    };
  }, [geometry]);

  useFrame((_, delta) => {
    if (!pointsRef.current || isSimulationPaused(stateBindings)) return;
    const speed = resolveRuntimeNumber(
      stateBindings,
      undefined,
      "flow_speed",
      resolveRuntimeNumber(stateBindings, undefined, "speed", 1.0)
    );
    if (!isFlow) {
      pointsRef.current.rotation.y += delta * 0.15 * speed;
      return;
    }

    phaseRef.current += delta * 1.4 * speed;
    const posAttr = geometry.getAttribute("position") as THREE.BufferAttribute;
    const arr = posAttr.array as Float32Array;
    for (let i = 0; i < count; i += 1) {
      const t = phaseRef.current + seeds[i * 2];
      const jitter = (seeds[i * 2 + 1] - 0.5) * 0.22;
      const isBlue = i % 2 === 1;
      if (isBlue) {
        // Deoxygenated stream: enters from right-side vessels into heart & curves up Pulmonary loop
        const u = ((t * 0.45) % 1 + 1) % 1;
        const angle = u * Math.PI * 1.85;
        arr[i * 3] = -0.55 + Math.cos(angle) * 0.72 + jitter;
        arr[i * 3 + 1] = -0.95 + u * 2.35 + jitter * 0.5;
        arr[i * 3 + 2] = 0.65 + Math.sin(angle) * 0.78 + jitter;
      } else {
        // Oxygenated stream: sweeps through left chambers & arcs visibly out the top Aorta
        const u = ((t * 0.45 + 0.5) % 1 + 1) % 1;
        const angle = u * Math.PI * 1.85;
        arr[i * 3] = 0.55 + Math.sin(angle) * 0.72 + jitter;
        arr[i * 3 + 1] = -0.85 + u * 2.35 + jitter * 0.5;
        arr[i * 3 + 2] = 0.7 + Math.cos(angle) * 0.75 + jitter;
      }
    }
    posAttr.needsUpdate = true;
  });

  return (
    <points ref={pointsRef} geometry={geometry}>
      <pointsMaterial size={particleSize} vertexColors sizeAttenuation transparent opacity={0.92} />
    </points>
  );
}

function AnimatedGroupNode({
  def,
  childrenNodes,
}: {
  def: ComponentDefinition;
  childrenNodes: React.ReactNode;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const props = def.properties || {};
  const transform = (props.transform || {}) as Transform3D;
  const animation = props.animation as unknown as Animation3DConfig | undefined;
  const stateBindings = (props.state_bindings || {}) as Record<string, string>;

  const pos = asVec3(transform.position ?? props.position, [0, 0, 0]);
  const rot = asVec3(transform.rotation ?? props.rotation, [0, 0, 0]);
  const scale = asVec3(transform.scale ?? props.scale, [1, 1, 1]);
  const elapsedRef = useRef(0);

  // Pre-compile safe declarative math expressions for generic Physics/Math/Engineering motion
  const exprs = (props.expressions || (animation as unknown as Record<string, unknown> | undefined) || {}) as Record<string, unknown>;
  const exprX = useMemo(() => (typeof exprs.expr_x === "string" ? compileMathExpression(exprs.expr_x) : null), [exprs.expr_x]);
  const exprY = useMemo(() => (typeof exprs.expr_y === "string" ? compileMathExpression(exprs.expr_y) : null), [exprs.expr_y]);
  const exprZ = useMemo(() => (typeof exprs.expr_z === "string" ? compileMathExpression(exprs.expr_z) : null), [exprs.expr_z]);
  const exprRz = useMemo(() => (typeof exprs.expr_rz === "string" ? compileMathExpression(exprs.expr_rz) : null), [exprs.expr_rz]);
  const exprRy = useMemo(() => (typeof exprs.expr_ry === "string" ? compileMathExpression(exprs.expr_ry) : null), [exprs.expr_ry]);
  const exprScale = useMemo(() => (typeof exprs.expr_scale === "string" ? compileMathExpression(exprs.expr_scale) : null), [exprs.expr_scale]);
  const hasFormula = Boolean(exprX || exprY || exprZ || exprRz || exprRy || exprScale);

  useFrame((_, delta) => {
    if (!groupRef.current || !animation) return;
    if (isSimulationPaused(stateBindings)) return;
    const speed = resolveRuntimeNumber(stateBindings, animation, "speed", 1.0);
    elapsedRef.current += delta * speed;
    const t = elapsedRef.current;

    if (hasFormula) {
      const vars = extractNumericStateVars(useCanvasStore.getState().runtimeState);
      vars.t = t;
      if (exprX) {
        const vx = exprX(vars);
        if (Number.isFinite(vx)) groupRef.current.position.x = vx;
      }
      if (exprY) {
        const vy = exprY(vars);
        if (Number.isFinite(vy)) groupRef.current.position.y = vy;
      }
      if (exprZ) {
        const vz = exprZ(vars);
        if (Number.isFinite(vz)) groupRef.current.position.z = vz;
      }
      if (exprRz) {
        const vrz = exprRz(vars);
        if (Number.isFinite(vrz)) groupRef.current.rotation.z = vrz;
      }
      if (exprRy) {
        const vry = exprRy(vars);
        if (Number.isFinite(vry)) groupRef.current.rotation.y = vry;
      }
      if (exprScale) {
        const vs = exprScale(vars);
        if (Number.isFinite(vs) && vs > 0.05) groupRef.current.scale.setScalar(vs);
      }
      return;
    }
    const prop = String(animation.property || "rotation");

    if (prop === "pendulum") {
      const length = Math.max(0.2, resolveRuntimeNumber(stateBindings, animation, "length", 1.5));
      const gravity = Math.max(0.5, resolveRuntimeNumber(stateBindings, animation, "gravity", 9.81));
      const amp = resolveRuntimeNumber(stateBindings, animation, "amplitude", 0.55);
      const damping = Math.max(0, resolveRuntimeNumber(stateBindings, animation, "damping", 0.02));
      const omega = Math.sqrt(gravity / length);
      groupRef.current.rotation[animation.axis || "z"] =
        amp * Math.exp(-damping * t * 0.2) * Math.cos(omega * t);
      groupRef.current.scale.y = scale[1] * (length / 1.5);
    } else if (prop === "vibration") {
      const amp = resolveRuntimeNumber(stateBindings, animation, "amplitude", 0.05);
      groupRef.current.position.set(
        pos[0] + Math.sin(t * 14) * amp,
        pos[1] + Math.cos(t * 17) * amp,
        pos[2] + Math.sin(t * 11) * amp
      );
      groupRef.current.rotation.y += delta * 0.3 * speed;
    } else if (prop === "rotation") {
      groupRef.current.rotation[animation.axis || "y"] += delta * speed;
    }
    if (Object.keys(useCanvasStore.getState().runtimeState).some((k) => k.toLowerCase().includes("scale"))) {
      const liveScale = resolveRuntimeNumber(stateBindings, animation, "scale", 1.0);
      groupRef.current.scale.set(scale[0] * liveScale, scale[1] * liveScale, scale[2] * liveScale);
    }
  });

  return (
    <group ref={groupRef} position={pos} rotation={rot} scale={scale}>
      {childrenNodes}
    </group>
  );
}

function GLTFModelInner({
  url,
  def,
  childrenNodes,
  showLabels,
}: {
  url: string;
  def: ComponentDefinition;
  childrenNodes: React.ReactNode;
  showLabels: boolean;
}) {
  const gltf = useGLTF(url);
  const groupRef = useRef<THREE.Group>(null);
  const elapsedRef = useRef(0);
  const { mode, selectedComponentId, selectComponent, hoverComponent, triggerAction } =
    useCanvasStore();

  const props = def.properties || {};
  const transform = (props.transform || {}) as Transform3D;
  const animation = props.animation as unknown as Animation3DConfig | undefined;
  const stateBindings = (props.state_bindings || {}) as Record<string, string>;
  const pos = asVec3(transform.position ?? props.position, [0, 0, 0]);
  const rot = asVec3(transform.rotation ?? props.rotation, [0, 0, 0]);
  const baseScale = asVec3(transform.scale ?? props.scale, [1, 1, 1]);

  const modelTint =
    typeof props.color === "string"
      ? props.color
      : typeof (props.material as Record<string, unknown> | undefined)?.color === "string"
        ? String((props.material as Record<string, unknown>).color)
        : undefined;

  const { normalizedScene, normFactor } = useMemo(() => {
    const cloned = gltf.scene.clone(true);
    const box = new THREE.Box3().setFromObject(cloned);
    const size = new THREE.Vector3();
    const center = new THREE.Vector3();
    box.getSize(size);
    box.getCenter(center);
    const maxDim = Math.max(size.x, size.y, size.z, 0.001);
    const factor = 2.6 / maxDim;
    cloned.position.set(-center.x * factor, -center.y * factor, -center.z * factor);
    cloned.scale.setScalar(factor);
    cloned.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        if (modelTint && mesh.material) {
          const mat = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
          if (mat && "color" in mat) {
            const clonedMat = mat.clone() as THREE.MeshStandardMaterial;
            clonedMat.color = new THREE.Color(modelTint);
            mesh.material = clonedMat;
          }
        }
      }
    });
    return { normalizedScene: cloned, normFactor: factor };
  }, [gltf.scene, modelTint]);

  useFrame((_, delta) => {
    if (!groupRef.current) return;
    if (isSimulationPaused(stateBindings)) return;
    const speed = resolveRuntimeNumber(stateBindings, animation, "speed", 1.0);
    elapsedRef.current += delta * speed;
    const t = elapsedRef.current;
    const prop = String(animation?.property || "rotation");
    const userScale = resolveRuntimeNumber(stateBindings, animation, "scale", 1.0);

    if (prop === "heartbeat") {
      const bpm = resolveRuntimeNumber(stateBindings, animation, "bpm", 72);
      const cycleSec = 60 / Math.max(30, Math.min(200, bpm));
      const phase = ((t * (60 / (cycleSec * 60))) % 1 + 1) % 1;
      const p2 = ((t / cycleSec) % 1 + 1) % 1;
      const lub = Math.exp(-Math.pow((p2 - 0.14) / 0.055, 2));
      const dub = 0.65 * Math.exp(-Math.pow((p2 - 0.34) / 0.055, 2));
      const pulse = 1 + 0.09 * (lub + dub) + 0.001 * phase;
      groupRef.current.scale.set(
        baseScale[0] * pulse * userScale,
        baseScale[1] * pulse * userScale,
        baseScale[2] * pulse * userScale
      );
      groupRef.current.rotation.y += delta * 0.25 * speed;
    } else if (prop === "orbit") {
      const animAny = animation as unknown as Record<string, unknown>;
      const baseRadius =
        typeof animAny?.orbit_radius === "number"
          ? animAny.orbit_radius
          : Math.hypot(pos[0], pos[2]) || 2.5;
      const radiusFactor = resolveRuntimeNumber(stateBindings, animation, "orbital_radius", 1.0);
      const orbSpeed =
        (typeof animAny?.orbit_speed === "number" ? animAny.orbit_speed : 0.6) *
        resolveRuntimeNumber(stateBindings, animation, "orbital_speed", 1.0);
      const phase0 = typeof animAny?.orbit_phase === "number" ? animAny.orbit_phase : 0.0;
      const angle = phase0 + t * orbSpeed;
      const r = baseRadius * radiusFactor;
      groupRef.current.position.set(Math.cos(angle) * r, pos[1], Math.sin(angle) * r);
      groupRef.current.rotation.y += delta * 0.9 * speed;
      groupRef.current.scale.set(
        baseScale[0] * userScale,
        baseScale[1] * userScale,
        baseScale[2] * userScale
      );
    } else if (prop === "scale") {
      const pulse = 1 + Math.sin(t * 2.2) * 0.08;
      groupRef.current.scale.set(
        baseScale[0] * pulse * userScale,
        baseScale[1] * pulse * userScale,
        baseScale[2] * pulse * userScale
      );
    } else if (prop === "rotation") {
      groupRef.current.rotation[animation?.axis || "y"] += delta * 0.6 * speed;
      groupRef.current.scale.set(
        baseScale[0] * userScale,
        baseScale[1] * userScale,
        baseScale[2] * userScale
      );
    }
  });

  const isSelected = mode === "edit" && selectedComponentId === def.id;
  const labelText = typeof props.label === "string" ? props.label : "";

  return (
    <group
      ref={groupRef}
      position={pos}
      rotation={rot}
      scale={baseScale}
      data-norm={normFactor}
      onClick={(e) => {
        e.stopPropagation();
        if (mode === "edit") selectComponent(def.id);
        else triggerAction(def.id, "click");
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        if (mode === "edit") hoverComponent(def.id);
      }}
      onPointerOut={() => {
        if (mode === "edit") hoverComponent(null);
      }}
    >
      <primitive object={normalizedScene} />
      {showLabels && labelText && (
        <Html position={[0, 1.55, 0]} center distanceFactor={9} style={{ pointerEvents: "none" }}>
          <div className="whitespace-nowrap rounded-full border border-[#9be06c] bg-white/95 px-2 py-0.5 text-[10px] font-extrabold text-[#20271e] shadow-sm">
            {labelText}
          </div>
        </Html>
      )}
      {isSelected && (
        <mesh>
          <boxGeometry args={[2.7, 2.7, 2.7]} />
          <meshBasicMaterial color="#58cc02" wireframe />
        </mesh>
      )}
      {childrenNodes}
    </group>
  );
}

function GLTFModelNode({
  def,
  childrenNodes,
  showLabels,
}: {
  def: ComponentDefinition;
  childrenNodes: React.ReactNode;
  showLabels: boolean;
}) {
  const rawUrl = String(def.properties?.model_url || "");
  const isSafeLocalUrl =
    rawUrl.startsWith("/") ||
    rawUrl.startsWith("http://127.0.0.1:") ||
    rawUrl.startsWith("http://localhost:");

  if (!isSafeLocalUrl) {
    return <AnimatedMeshNode def={def} childrenNodes={childrenNodes} />;
  }

  return (
    <Suspense
      fallback={
        <Html center>
          <div className="rounded-xl border border-[#e3e8e1] bg-white/90 px-3 py-1.5 text-xs font-extrabold text-[#2c6305] shadow-xs">
            Loading 3D model...
          </div>
        </Html>
      }
    >
      <GLTFModelInner url={rawUrl} def={def} childrenNodes={childrenNodes} showLabels={showLabels} />
    </Suspense>
  );
}

function SceneNodeTree({
  nodeId,
  compMap,
  childrenMap,
  showLabels,
}: {
  nodeId: string;
  compMap: Map<string, ComponentDefinition>;
  childrenMap: Map<string, LayoutNode[]>;
  showLabels: boolean;
}) {
  const def = compMap.get(nodeId);
  if (!def) return null;

  const childNodes = (childrenMap.get(def.id) || []).map((child) => (
    <SceneNodeTree
      key={child.component_id}
      nodeId={child.component_id}
      compMap={compMap}
      childrenMap={childrenMap}
      showLabels={showLabels}
    />
  ));

  const props = def.properties || {};

  switch (def.type) {
    case "group_3d":
    case "three_group":
      return <AnimatedGroupNode def={def} childrenNodes={childNodes} />;
    case "light_3d":
    case "three_lighting": {
      const kind = String(props.light_type || "directional");
      const intensity = typeof props.intensity === "number" ? props.intensity : 1.2;
      const color = String(props.color || "#ffffff");
      const pos = asVec3(props.position, [4, 6, 4]);
      if (kind === "ambient") return <ambientLight intensity={intensity} color={color} />;
      if (kind === "point") return <pointLight position={pos} intensity={intensity} color={color} />;
      return <directionalLight position={pos} intensity={intensity} color={color} castShadow />;
    }
    case "background_3d":
    case "three_background":
      return <color attach="background" args={[String(props.color || "#f4f7f3")]} />;
    case "environment_3d":
    case "three_environment":
      return (
        <Environment
          preset={
            (props.preset as "studio" | "city" | "sunset" | "dawn" | "warehouse") || "studio"
          }
        />
      );
    case "particles_3d":
    case "three_particles":
      return <ParticlesNode def={def} />;
    case "text_3d":
    case "three_text":
      if (!showLabels) return null;
      return (
        <group position={asVec3(props.position, [0, 1.2, 0])}>
          <mesh>
            <sphereGeometry args={[0.045, 12, 12]} />
            <meshBasicMaterial color={String(props.color || "#2c6305")} />
          </mesh>
          <Html center distanceFactor={8} style={{ pointerEvents: "none" }}>
            <div className="whitespace-nowrap rounded-full border border-[#9be06c] bg-white/95 px-2 py-0.5 text-[10px] font-extrabold text-[#20271e] shadow-sm">
              {String(props.text || def.name)}
            </div>
          </Html>
        </group>
      );
    case "model_3d":
    case "three_model":
      return <GLTFModelNode def={def} childrenNodes={childNodes} showLabels={showLabels} />;
    case "object_3d":
    case "three_object":
    default:
      return <AnimatedMeshNode def={def} childrenNodes={childNodes} />;
  }
}

export function ThreeSceneRenderer({
  sceneDef,
  childLayoutNodes,
  compMap,
  childrenMap,
}: {
  sceneDef: ComponentDefinition;
  childLayoutNodes: LayoutNode[];
  compMap: Map<string, ComponentDefinition>;
  childrenMap: Map<string, LayoutNode[]>;
}) {
  const [contextLost, setContextLost] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const webglSupported = useMemo(() => isWebGLAvailable(), []);
  const bg = String(sceneDef.properties?.background || "#f4f7f3");
  const height = Number(sceneDef.properties?.height || 340);
  const hasLabels = useMemo(() => {
    for (const def of compMap.values()) {
      if (
        def.type === "three_text" ||
        def.type === "text_3d" ||
        (def.type === "three_model" && typeof def.properties?.label === "string" && def.properties.label.length > 0)
      ) {
        return true;
      }
    }
    return false;
  }, [compMap]);

  if (!webglSupported) {
    return (
      <div
        data-component-id={sceneDef.id}
        className="flex h-64 items-center justify-center rounded-xl border border-[#e3e8e1] bg-[#fafcf9] p-4 text-center text-xs font-bold text-[#5c6659]"
      >
        3D Scene ({sceneDef.name}): WebGL is unavailable in this environment.
      </div>
    );
  }

  if (contextLost) {
    return (
      <div
        data-component-id={sceneDef.id}
        className="flex h-64 flex-col items-center justify-center gap-2 rounded-xl border border-[#ffd8db] bg-[#ffd8db]/40 p-4 text-xs font-bold text-[#a22f39]"
      >
        <span>WebGL context was lost.</span>
        <button
          type="button"
          onClick={() => setContextLost(false)}
          className="rounded-lg bg-white px-3 py-1 text-[#20271e] border border-[#e3e8e1] cursor-pointer"
        >
          Restore 3D Scene
        </button>
      </div>
    );
  }

  return (
    <div
      data-component-id={sceneDef.id}
      style={{ height: `${height}px` }}
      className="relative w-full overflow-hidden rounded-xl border border-[#e3e8e1]"
    >
      {hasLabels && (
        <button
          type="button"
          onClick={() => setShowLabels((v) => !v)}
          className="absolute top-2.5 right-2.5 z-10 rounded-full border border-[#cdd6ca] bg-white/90 px-2.5 py-1 text-[10px] font-extrabold text-[#2c6305] shadow-xs hover:bg-[#d7ffb8] cursor-pointer"
        >
          {showLabels ? "Labels: On" : "Labels: Off"}
        </button>
      )}
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{
          position: asVec3(sceneDef.properties?.camera_position, [0, 2, 5]),
          fov: 45,
        }}
        onCreated={({ gl }) => {
          gl.domElement.addEventListener("webglcontextlost", (e) => {
            e.preventDefault();
            setContextLost(true);
          });
        }}
      >
        <color attach="background" args={[bg]} />
        <ambientLight intensity={0.7} />
        <directionalLight position={[5, 8, 5]} intensity={1.1} castShadow />
        <Suspense fallback={null}>
          {childLayoutNodes.map((node) => (
            <SceneNodeTree
              key={node.component_id}
              nodeId={node.component_id}
              compMap={compMap}
              childrenMap={childrenMap}
              showLabels={showLabels}
            />
          ))}
        </Suspense>
        <OrbitControls makeDefault enableDamping />
      </Canvas>
    </div>
  );
}
