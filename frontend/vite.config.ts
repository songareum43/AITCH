import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// FastAPI Gateway(8000)로 프록시 — 프론트 코드는 /api/* 만 호출
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ""),
      },
    },
  },
});
