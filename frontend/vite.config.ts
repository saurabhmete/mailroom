/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The app is served by the API server under /app/ (see docs/frontend-design.md), so every asset URL starts there.
export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  server: {
    // `npm run dev` talks to a locally running API; the same-origin proxy keeps cookies and the Origin check happy.
    proxy: Object.fromEntries(
      ["/auth", "/documents", "/deadlines", "/reminders", "/notifications", "/admin"].map((p) => [
        p,
        { target: "http://127.0.0.1:8200", changeOrigin: false },
      ]),
    ),
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
  },
});
