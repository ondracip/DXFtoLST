import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vývoj: frontend na :5173, API (uvicorn) na :8000. Proxy odstraňuje potřebu CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // 127.0.0.1 místo "localhost": na Windows se localhost přeloží na IPv6 (::1),
    // ale uvicorn poslouchá na IPv4 → ECONNREFUSED ::1:8000.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
