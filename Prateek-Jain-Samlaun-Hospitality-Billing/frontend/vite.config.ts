import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      // Never register a service worker during `npm run dev` (avoids stale UI).
      devOptions: { enabled: false },
      includeAssets: ["favicon.svg"],
      manifest: {
        name: "Samlaun Food & Beverages",
        short_name: "Samlaun",
        description: "Room-service & restaurant billing",
        theme_color: "#1a4d3e",
        background_color: "#f7f4ef",
        display: "standalone",
        start_url: "/",
        icons: [
          {
            src: "/favicon.svg",
            sizes: "any",
            type: "image/svg+xml",
            purpose: "any maskable",
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: 5173,
    host: true, // LAN phones can open http://<pc-ip>:5173
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
      // WhatsApp guest PDF: only /s/{token} — must NOT match /src (Vite app entry)
      "/s/": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => `/api/public${path}`,
      },
    },
  },
});
