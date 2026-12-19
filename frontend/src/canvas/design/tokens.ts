/**
 * Centralized Design System Tokens scoped strictly to the Canvas subsystem.
 */
export const CANVAS_TOKENS = {
  colors: {
    brandPrimary: "#58cc02",
    brandPrimaryDark: "#2c6305",
    brandTint: "#d7ffb8",
    surface: "#ffffff",
    surfaceSubtle: "#fafcf9",
    surfaceMuted: "#f2f6f0",
    border: "#e3e8e1",
    borderStrong: "#cdd6ca",
    ink: "#20271e",
    inkMuted: "#5c6659",
    inkSubtle: "#7a8576",
    accentInfo: "#38bdf8",
    accentViolet: "#8b5cf6",
    accentDanger: "#ef4444",
  },
  radius: {
    card: "rounded-2xl",
    control: "rounded-xl",
    input: "rounded-lg",
    pill: "rounded-full",
  },
  shadow: {
    card: "shadow-xs",
    thumb: "shadow-sm",
  },
  spacing: {
    sectionGap: "gap-3",
    controlPad: "px-3.5 py-2.5",
  },
} as const;
