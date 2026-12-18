import { Boxes, FileText, FolderTree, Search } from "lucide-react";
import { useCanvasStore, type LeftSidebarTab } from "../../store/canvasStore";

const AVAILABLE_COMPONENTS = [
  { category: "Layout", items: ["container", "row", "column", "grid", "card", "section"] },
  {
    category: "Input",
    items: ["input", "textarea", "select", "checkbox", "radio_group", "date_picker"],
  },
  { category: "Actions", items: ["button", "icon_button", "dropdown_menu"] },
  {
    category: "Display",
    items: ["text", "heading", "badge", "image", "avatar", "divider", "alert"],
  },
  {
    category: "Data Visualization",
    items: ["table", "bar_chart", "line_chart", "progress", "stat_card"],
  },
  {
    category: "3D Web Graphics",
    items: [
      "scene_3d",
      "object_3d",
      "model_3d",
      "text_3d",
      "background_3d",
      "particles_3d",
      "environment_3d",
      "light_3d",
      "camera_3d",
      "group_3d",
    ],
  },
];

export function LeftSidebar() {
  const {
    appSpec,
    leftTab,
    componentSearch,
    selectedComponentId,
    activePage,
    setLeftTab,
    setComponentSearch,
    selectComponent,
    setActivePage,
  } = useCanvasStore();

  const query = componentSearch.trim().toLowerCase();

  const renderTreeNodes = (parentId: string, depth = 0) => {
    if (!appSpec) return null;
    const nodes = appSpec.layout.filter((n) => n.parent_id === parentId);
    return nodes.map((node) => {
      const def = appSpec.component_definitions.find((c) => c.id === node.component_id);
      if (!def) return null;
      const matches =
        !query ||
        def.name.toLowerCase().includes(query) ||
        def.id.toLowerCase().includes(query) ||
        def.type.toLowerCase().includes(query);

      return (
        <div key={def.id}>
          {matches && (
            <button
              type="button"
              onClick={() => selectComponent(def.id)}
              style={{ paddingLeft: `${10 + depth * 14}px` }}
              className={`flex w-full items-center justify-between rounded-lg py-1.5 pr-2 text-left text-xs font-bold cursor-pointer ${
                selectedComponentId === def.id
                  ? "bg-[#d7ffb8] text-[#2c6305]"
                  : "text-[#20271e] hover:bg-[#f2f6f0]"
              }`}
            >
              <span className="truncate">{def.name}</span>
              <span className="ml-2 shrink-0 font-mono text-[10px] text-[#5c6659]">{def.type}</span>
            </button>
          )}
          {renderTreeNodes(def.id, depth + 1)}
        </div>
      );
    });
  };

  const tabs: { id: LeftSidebarTab; label: string; icon: typeof FolderTree }[] = [
    { id: "tree", label: "Tree", icon: FolderTree },
    { id: "components", label: "Components", icon: Boxes },
    { id: "pages", label: "Pages", icon: FileText },
  ];

  return (
    <aside
      className="flex w-64 shrink-0 flex-col border-r border-[#e3e8e1] bg-white"
      aria-label="Left Sidebar"
    >
      <div className="flex border-b border-[#e3e8e1] p-1.5 gap-1" role="tablist">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const active = leftTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setLeftTab(tab.id)}
              className={`flex flex-1 items-center justify-center gap-1 rounded-lg py-1.5 text-xs font-bold cursor-pointer ${
                active
                  ? "bg-[#d7ffb8] text-[#2c6305]"
                  : "text-[#5c6659] hover:bg-[#fafcf9] hover:text-[#20271e]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      <div className="border-b border-[#e3e8e1] p-2.5">
        <label className="flex items-center gap-2 rounded-lg border border-[#e3e8e1] bg-[#fafcf9] px-2.5 py-1.5">
          <Search className="h-3.5 w-3.5 text-[#5c6659]" />
          <input
            type="search"
            value={componentSearch}
            onChange={(e) => setComponentSearch(e.target.value)}
            placeholder="Search components..."
            aria-label="Search components"
            className="w-full bg-transparent text-xs font-semibold text-[#20271e] outline-none"
          />
        </label>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5">
        {leftTab === "tree" && (
          <div>
            <div className="mb-2 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
              Component Hierarchy
            </div>
            {appSpec ? (
              <div className="space-y-0.5">{renderTreeNodes("")}</div>
            ) : (
              <p className="text-xs font-semibold text-[#5c6659]">
                No AppSpec loaded. Generate or load an app to inspect its hierarchy.
              </p>
            )}
          </div>
        )}

        {leftTab === "components" && (
          <div className="space-y-3">
            {AVAILABLE_COMPONENTS.map((group) => {
              const items = group.items.filter((item) => !query || item.includes(query));
              if (!items.length) return null;
              return (
                <div key={group.category}>
                  <div className="mb-1 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
                    {group.category}
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {items.map((item) => (
                      <div
                        key={item}
                        className="rounded-lg border border-[#e3e8e1] bg-[#fafcf9] px-2 py-1.5 font-mono text-[11px] font-bold text-[#20271e]"
                      >
                        {item}
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {leftTab === "pages" && (
          <div className="space-y-1">
            <div className="mb-2 text-[11px] font-extrabold uppercase tracking-wider text-[#5c6659]">
              Application Pages
            </div>
            {["main"].map((page) => (
              <button
                key={page}
                type="button"
                onClick={() => setActivePage(page)}
                className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-bold cursor-pointer ${
                  activePage === page
                    ? "bg-[#d7ffb8] text-[#2c6305]"
                    : "text-[#20271e] hover:bg-[#fafcf9]"
                }`}
              >
                <span>/{page}</span>
                <span className="text-[10px] uppercase">Active</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}
