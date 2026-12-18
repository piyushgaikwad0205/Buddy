import { useMemo } from "react";
import { useCanvasStore } from "../../store/canvasStore";
import type { AppSpec, ComponentDefinition, LayoutNode } from "../../types/appSpec";
import { COMPONENT_REGISTRY, isSupportedComponentType } from "../registry/componentRegistry";
import { ComponentErrorBoundary } from "./ComponentErrorBoundary";

interface AppSpecRendererProps {
  spec: AppSpec;
  onComponentError?: (componentId: string, error: Error) => void;
}

export function AppSpecRenderer({ spec, onComponentError }: AppSpecRendererProps) {
  const {
    mode,
    selectedComponentId,
    hoveredComponentId,
    runtimeState,
    hiddenComponents,
    selectComponent,
    hoverComponent,
    setStateValue,
    triggerAction,
  } = useCanvasStore();

  const { compMap, childrenMap, roots } = useMemo(() => {
    const cMap = new Map<string, ComponentDefinition>();
    for (const def of spec.component_definitions || []) {
      cMap.set(def.id, def);
    }
    const chMap = new Map<string, LayoutNode[]>();
    const rootNodes: LayoutNode[] = [];
    for (const node of spec.layout || []) {
      if (!node.parent_id) {
        rootNodes.push(node);
      } else {
        const list = chMap.get(node.parent_id) || [];
        list.push(node);
        chMap.set(node.parent_id, list);
      }
    }
    return { compMap: cMap, childrenMap: chMap, roots: rootNodes };
  }, [spec]);

  const renderNode = (node: LayoutNode): React.ReactNode => {
    if (hiddenComponents.includes(node.component_id)) return null;
    const def = compMap.get(node.component_id);
    if (!def) return null;

    const childNodes = childrenMap.get(def.id) || [];
    const renderer = COMPONENT_REGISTRY[def.type];

    let inner: React.ReactNode;
    if (!isSupportedComponentType(def.type) || !renderer) {
      inner = (
        <div className="rounded-xl border border-[#ffeca6] bg-[#ffeca6]/40 p-3 text-xs font-bold text-[#7a4a00]">
          Unsupported component type: <span className="font-mono">{def.type}</span>
        </div>
      );
    } else {
      const renderedChildren =
        def.type === "scene_3d" ? null : childNodes.map((child) => renderNode(child));
      inner = renderer({
        def,
        layoutNode: node,
        children: renderedChildren,
        childLayoutNodes: childNodes,
        compMap,
        childrenMap,
        runtimeState,
        setStateValue,
        triggerAction,
      });
    }

    const isSelected = mode === "edit" && selectedComponentId === def.id;
    const isHovered = mode === "edit" && hoveredComponentId === def.id && !isSelected;

    return (
      <ComponentErrorBoundary
        key={def.id}
        componentId={def.id}
        componentType={def.type}
        onError={onComponentError}
      >
        <div
          data-component-id={def.id}
          data-component-type={def.type}
          onClick={
            mode === "edit"
              ? (e) => {
                  e.stopPropagation();
                  selectComponent(def.id);
                }
              : undefined
          }
          onMouseOver={
            mode === "edit"
              ? (e) => {
                  e.stopPropagation();
                  hoverComponent(def.id);
                }
              : undefined
          }
          onMouseOut={
            mode === "edit"
              ? (e) => {
                  e.stopPropagation();
                  hoverComponent(null);
                }
              : undefined
          }
          className={`relative rounded-xl transition-shadow ${
            isSelected
              ? "ring-2 ring-[#58cc02] ring-offset-2"
              : isHovered
                ? "ring-1 ring-[#2c6305]/50"
                : ""
          }`}
        >
          {inner}
        </div>
      </ComponentErrorBoundary>
    );
  };

  return (
    <div
      className="flex flex-col gap-3"
      onClick={mode === "edit" ? () => selectComponent(null) : undefined}
    >
      {roots.map((root) => renderNode(root))}
    </div>
  );
}
