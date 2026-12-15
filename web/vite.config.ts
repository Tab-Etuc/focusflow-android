import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(
      [
        "/auth",
        "/me",
        "/courses",
        "/dashboard",
        "/shorts",
        "/notifications",
        "/admin",
        "/reports",
        "/web-media",
        "/line",
      ].map((path) => [
        path,
        {
          target: process.env.FOCUSFLOW_DEV_API || "http://127.0.0.1:8766",
          changeOrigin: true,
        },
      ]),
    ),
  },
});
