import { defineTheme } from "@astryxdesign/core/theme";

/**
 * The look "Trên vành bánh xe" as an Astryx theme: colours, fonts, shapes and sizes, [light, dark].
 * tokens.css gives these values their Tori names (--text, --panel, ...) and holds what only Tori has: the wheel, the sky, the bench.
 * vite.config.ts turns this file into CSS, so the page has its colours before React starts.
 */
export const theme = {
  ...defineTheme({
    name: "tori",
    tokens: {
      "--color-background-body": ["#f6f8f9", "#171c20"],
      "--color-background-surface": ["#ffffff", "#222a30"],
      "--color-background-card": ["#ffffff", "#222a30"],
      "--color-background-popover": ["#ffffff", "#222a30"],
      "--color-text-primary": ["#20282d", "#f5f8f9"],
      "--color-text-secondary": ["#4e5b63", "#c0ccd2"],
      "--color-text-disabled": ["#4e5b63", "#c0ccd2"],
      "--color-text-accent": ["#50591b", "#d5e67d"],
      "--color-icon-primary": ["#20282d", "#f5f8f9"],
      "--color-icon-secondary": ["#4e5b63", "#c0ccd2"],
      "--color-icon-accent": ["#50591b", "#d5e67d"],
      "--color-accent": ["#50591b", "#d5e67d"],
      "--color-on-accent": ["#ffffff", "#252c0b"],
      "--color-border": ["#cbd4d8", "#4a5c66"],
      "--color-border-emphasized": ["#65737a", "#9bafb9"],
      "--color-border-control": ["#65737a", "#9bafb9"],
      "--color-error": ["#b3261e", "#ffb4ab"],
      "--color-on-error": ["#ffffff", "#20282d"],
      "--color-text-error": ["#b3261e", "#ffb4ab"],
      "--focus-outline-color": "currentColor",
      "--font-family-body": '"Be Vietnam Pro", system-ui, sans-serif',
      "--font-family-heading": '"Manrope Variable", system-ui, sans-serif',
      // Nothing on the page is smaller than 14 px.
      "--font-size-2xs": ".875rem",
      "--font-size-xs": ".875rem",
      "--font-size-sm": ".875rem",
      "--font-size-base": "1rem",
      "--font-size-lg": "1.2rem",
      "--text-body-leading": "1.55",
      "--text-label-leading": "1.55",
      "--radius-inner": ".6rem",
      "--radius-element": "999px",
      "--radius-container": "1.75rem",
      "--radius-full": "999px",
      // 44 px is the smallest target on a phone.
      "--size-element-sm": "2.75rem",
      "--size-element-md": "2.75rem",
      "--size-element-lg": "3.25rem",
    },
  }),
  __built: true as const,
};
