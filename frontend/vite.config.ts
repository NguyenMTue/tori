import { generateThemeCSS } from "@astryxdesign/core/theme";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

import { theme } from "./src/theme";

// Without it Astryx writes the same CSS in the browser, after the first paint.
const themeCss: Plugin = {
  name: "tori-theme-css",
  resolveId: (id) => id === "virtual:theme.css" ? "\0theme.css" : undefined,
  load: (id) => id === "\0theme.css" ? `@layer astryx-theme {\n${generateThemeCSS(theme).component}\n}` : undefined,
};

export default defineConfig(({ mode }) => {
  // The production build passes the host Caddy serves; without it the tags stay relative.
  const site = loadEnv(mode, ".", "TORI_SITE").TORI_SITE ?? "";
  const siteOrigin = !site || site.includes("://") ? site : `https://${site}`;
  return {
    plugins: [react(), tailwindcss(), themeCss, {
      name: "site-origin",
      transformIndexHtml: (html) => html.replaceAll("%SITE_ORIGIN%", siteOrigin),
    }],
    resolve: { tsconfigPaths: true },
    build: {
      assetsInlineLimit: (filePath) => /\.woff2?$/.test(filePath) ? false : undefined,
    },
    server: {
      proxy: { "/api": loadEnv(mode, ".", "TORI_API_").TORI_API_ORIGIN ?? "http://127.0.0.1:8000" },
    },
  };
});
