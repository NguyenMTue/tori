import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  build: {
    assetsInlineLimit: (filePath) => /\.woff2?$/.test(filePath) ? false : undefined,
  },
  server: {
    proxy: { "/api": loadEnv(mode, ".", "TORI_API_").TORI_API_ORIGIN ?? "http://127.0.0.1:8000" },
  },
}));
