import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  server: {
    port: 5194,
    strictPort: true,
    proxy: {
      "/gw": { target: "http://127.0.0.1:8040", rewrite: (p) => p.replace(/^\/gw/, "") },
      "/rag": { target: "http://127.0.0.1:8041", rewrite: (p) => p.replace(/^\/rag/, "") },
    },
  },
});
