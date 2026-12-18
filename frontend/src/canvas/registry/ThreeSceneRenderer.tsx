import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Environment, OrbitControls, Text } from "@react-three/drei";
import * as THREE from "three";
import { useCanvasStore } from "../../store/canvasStore";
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
  const { mode, selectedComponentId, selectComponent, hoverComponent, triggerAction } =
    useCanvasStore();

  const props = def.properties || {};
  const transform = (props.transform || {}) as Transform3D;
  const material = (props.material || {}) as Material3DConfig;
  const animation = props.animation as unknown as Animation3DConfig | undefined;
  const shape = String(props.geometry || props.shape || "box").toLowerCase();

  const pos = asVec3(transform.position ?? props.position, [0, 0, 0]);
  const rot = asVec3(transform.rotation ?? props.rotation, [0, 0, 0]);
  const scale = asVec3(transform.scale ?? props.scale, [1, 1, 1]);

  const reducedMotion =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

  useFrame((_, delta) => {
    if (!meshRef.current || !animation || reducedMotion) return;
    if (animation.autoplay === false && !clicked && !hovered) return;

    const active =
      animation.trigger === "on_load" ||
      (animation.trigger === "on_hover" && hovered) ||
      (animation.trigger === "on_click" && clicked) ||
      animation.trigger === "on_state_change";

    if (!active) return;
    const speed = typeof animation.speed === "number" ? animation.speed : 1.0;
    const axis = animation.axis || "y";

    if (animation.property === "rotation") {
      meshRef.current.rotation[axis] += delta * speed;
    } else if (animation.property === "scale") {
      const pulse = 1 + Math.sin(performance.now() * 0.003 * speed) * 0.12;
      meshRef.current.scale.set(scale[0] * pulse, scale[1] * pulse, scale[2] * pulse);
    } else if (animation.property === "position") {
      meshRef.current.position[axis] =
        pos[axis === "x" ? 0 : axis === "y" ? 1 : 2] +
        Math.sin(performance.now() * 0.002 * speed) * 0.35;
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
        <sphereGeometry args={[0.8, 32, 32]} />
      ) : shape === "cylinder" ? (
        <cylinderGeometry args={[0.7, 0.7, 1.4, 32]} />
      ) : shape === "cone" ? (
        <coneGeometry args={[0.8, 1.5, 32]} />
      ) : shape === "torus" ? (
        <torusGeometry args={[0.75, 0.25, 16, 48]} />
      ) : shape === "plane" ? (
        <planeGeometry args={[4, 4]} />
      ) : (
        <boxGeometry args={[1.2, 1.2, 1.2]} />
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
  const count = Number(def.properties?.count || 200);
  const color = String(def.properties?.color || "#58cc02");

  const geometry = useMemo(() => {
    const geom = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count * 3; i += 1) {
      positions[i] = (Math.random() - 0.5) * 8;
    }
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    return geom;
  }, [count]);

  useEffect(() => {
    return () => {
      geometry.dispose();
    };
  }, [geometry]);

  useFrame((_, delta) => {
    if (pointsRef.current) {
      pointsRef.current.rotation.y += delta * 0.15;
    }
  });

  return (
    <points ref={pointsRef} geometry={geometry}>
      <pointsMaterial size={0.06} color={color} sizeAttenuation />
    </points>
  );
}

function SceneNodeTree({
  nodeId,
  compMap,
  childrenMap,
}: {
  nodeId: string;
  compMap: Map<string, ComponentDefinition>;
  childrenMap: Map<string, LayoutNode[]>;
}) {
  const def = compMap.get(nodeId);
  if (!def) return null;

  const childNodes = (childrenMap.get(def.id) || []).map((child) => (
    <SceneNodeTree
      key={child.component_id}
      nodeId={child.component_id}
      compMap={compMap}
      childrenMap={childrenMap}
    />
  ));

  const props = def.properties || {};

  switch (def.type) {
    case "group_3d": {
      const t = (props.transform || {}) as Transform3D;
      return (
        <group
          position={asVec3(t.position, [0, 0, 0])}
          rotation={asVec3(t.rotation, [0, 0, 0])}
          scale={asVec3(t.scale, [1, 1, 1])}
        >
          {childNodes}
        </group>
      );
    }
    case "light_3d": {
      const kind = String(props.light_type || "directional");
      const intensity = typeof props.intensity === "number" ? props.intensity : 1.2;
      const color = String(props.color || "#ffffff");
      const pos = asVec3(props.position, [4, 6, 4]);
      if (kind === "ambient") return <ambientLight intensity={intensity} color={color} />;
      if (kind === "point") return <pointLight position={pos} intensity={intensity} color={color} />;
      return <directionalLight position={pos} intensity={intensity} color={color} castShadow />;
    }
    case "background_3d":
      return <color attach="background" args={[String(props.color || "#f4f7f3")]} />;
    case "environment_3d":
      return (
        <Environment
          preset={
            (props.preset as "studio" | "city" | "sunset" | "dawn" | "warehouse") || "studio"
          }
        />
      );
    case "particles_3d":
      return <ParticlesNode def={def} />;
    case "text_3d":
      return (
        <Text
          position={asVec3(props.position, [0, 1.5, 0])}
          fontSize={typeof props.size === "number" ? props.size : 0.4}
          color={String(props.color || "#20271e")}
        >
          {String(props.text || def.name)}
        </Text>
      );
    case "model_3d":
    case "object_3d":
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
  const webglSupported = useMemo(() => isWebGLAvailable(), []);
  const bg = String(sceneDef.properties?.background || "#f4f7f3");
  const height = Number(sceneDef.properties?.height || 340);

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
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{ position: [0, 2, 5], fov: 45 }}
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
            />
          ))}
        </Suspense>
        <OrbitControls makeDefault enableDamping />
      </Canvas>
    </div>
  );
}
