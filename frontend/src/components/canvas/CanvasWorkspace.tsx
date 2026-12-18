import type { ReactNode } from "react";
import { CenterWorkspace } from "./CenterWorkspace";
import { LeftSidebar } from "./LeftSidebar";
import { RightSidebar } from "./RightSidebar";
import { TopToolbar } from "./TopToolbar";

interface CanvasWorkspaceProps {
  children?: ReactNode;
  onAiCommand?: (prompt: string) => void;
  onUndo?: () => void;
  onRedo?: () => void;
  onPublish?: () => void;
  onBack?: () => void;
}

export function CanvasWorkspace({
  children,
  onAiCommand,
  onUndo,
  onRedo,
  onPublish,
  onBack,
}: CanvasWorkspaceProps) {
  return (
    <div className="flex h-screen w-full flex-col overflow-hidden bg-[#fafcf9] text-[#20271e]">
      <TopToolbar onUndo={onUndo} onRedo={onRedo} onPublish={onPublish} onBack={onBack} />
      <div className="flex min-h-0 flex-1">
        <LeftSidebar />
        <CenterWorkspace>{children}</CenterWorkspace>
        <RightSidebar onAiCommand={onAiCommand} />
      </div>
    </div>
  );
}
