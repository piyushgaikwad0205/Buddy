import { useMemo, useState } from "react";
import { RotateCcw, Sparkles } from "lucide-react";
import type { ComponentDefinition } from "../../types/appSpec";

function injectStrictSandboxCsp(rawHtml: string): string {
  const cspTag =
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; font-src data:;" />';
  const html = rawHtml?.trim() || "<!DOCTYPE html><html><body><p>Empty simulation.</p></body></html>";
  if (/<head[^>]*>/i.test(html)) {
    return html.replace(/<head[^>]*>/i, (m) => `${m}\n${cspTag}`);
  }
  if (/<html[^>]*>/i.test(html)) {
    return html.replace(/<html[^>]*>/i, (m) => `${m}\n<head>${cspTag}</head>`);
  }
  return `<!DOCTYPE html><html><head>${cspTag}</head><body>${html}</body></html>`;
}

export function SimulationArtifactRenderer({ def }: { def: ComponentDefinition }) {
  const [runKey, setRunKey] = useState(0);
  const title = String(def.properties?.title || def.name || "Interactive Simulation");
  const subtitle = String(def.properties?.subtitle || "");
  const height = Math.max(360, Math.min(720, Number(def.properties?.height || 540)));
  const rawHtml = String(def.properties?.html || "");

  const safeDoc = useMemo(() => injectStrictSandboxCsp(rawHtml), [rawHtml]);

  return (
    <div
      data-component-id={def.id}
      className="overflow-hidden rounded-2xl border border-[#dce3d9] bg-white shadow-xs"
    >
      <div className="flex items-center justify-between gap-2 border-b border-[#e3e8e1] bg-[#fafcf9] px-3.5 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#d7ffb8] px-2 py-0.5 text-[10px] font-extrabold text-[#2c6305]">
            <Sparkles className="h-3 w-3" />
            Interactive Simulation
          </span>
          <span className="truncate text-xs font-extrabold text-[#20271e]">{title}</span>
        </div>
        <button
          type="button"
          onClick={() => setRunKey((k) => k + 1)}
          title="Reload Simulation"
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#e3e8e1] bg-white px-2 py-1 text-[11px] font-extrabold text-[#20271e] hover:bg-[#eef4ec] cursor-pointer"
        >
          <RotateCcw className="h-3 w-3" />
          Reload
        </button>
      </div>
      {subtitle && (
        <div className="border-b border-[#eef2ec] bg-white px-3.5 py-1.5 text-[11px] font-semibold text-[#5c6659]">
          {subtitle}
        </div>
      )}
      <iframe
        key={runKey}
        title={title}
        sandbox="allow-scripts"
        srcDoc={safeDoc}
        style={{ height }}
        className="w-full border-0 bg-[#fafcf9]"
      />
    </div>
  );
}
