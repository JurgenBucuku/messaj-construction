import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  // Dev only: lets the app be opened through a tunnel (Cloudflare/ngrok). Without this, `next dev`
  // blocks the /_next scripts from other origins, so the page never hydrates and buttons are dead.
  allowedDevOrigins: ["*.trycloudflare.com", "*.ngrok-free.app", "*.ngrok-free.dev", "*.loca.lt"],
  // Dev in Docker on Windows/macOS (docker-compose.dev.yml sets WATCHPACK_POLLING): the bind
  // mount sends no file events and Turbopack ignores WATCHPACK_POLLING, so edits never showed
  // up without a restart. Polling is the documented last resort; it is off everywhere else.
  ...(process.env.WATCHPACK_POLLING === "true" ? { watchOptions: { pollIntervalMs: 1000 } } : {}),
  experimental: {
    // Scanned contracts (FR-024) are uploaded through a Server Action; the API enforces
    // the real limit (DOCUMENT_MAX_BYTES, 15 MB) plus type sniffing and malware scanning.
    serverActions: { bodySizeLimit: "16mb" },
    proxyClientMaxBodySize: "16mb",
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default withNextIntl(nextConfig);
