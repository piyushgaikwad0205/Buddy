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
      let renderedChildren: React.ReactNode = null;
      if (def.type !== "scene_3d" && def.type !== "three_scene") {
        const grouped: React.ReactNode[] = [];
        let controlBatch: LayoutNode[] = [];
        const flushBatch = (batchKey: number) => {
          if (!controlBatch.length) return;
          if (controlBatch.length === 1) {
            grouped.push(renderNode(controlBatch[0]));
          } else {
            grouped.push(
              <div
                key={`ctrl-grid-${def.id}-${batchKey}`}
                className="grid grid-cols-1 gap-2.5 sm:grid-cols-2"
              >
                {controlBatch.map((child) => renderNode(child))}
              </div>
            );
          }
          controlBatch = [];
        };
        childNodes.forEach((child, idx) => {
          const childDef = compMap.get(child.component_id);
          const isControl =
            childDef &&
            (childDef.type === "slider" ||
              childDef.type === "statistics_card" ||
              childDef.type === "stat_card");
          if (isControl) {
            controlBatch.push(child);
          } else {
            flushBatch(idx);
            grouped.push(renderNode(child));
          }
        });
        flushBatch(childNodes.length);
        renderedChildren = grouped;
      }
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
