import type { NextConfig } from "next";

const PDF_FILES = ["./node_modules/pdfkit/js/standard-fonts/**", "./node_modules/pdfkit/js/data/**"];

const nextConfig: NextConfig = {
  // The Admin's "Load NSE list" action reads the bundled CSV at run time. Uploads (holdings Excel) are up to 5 MB.
  // PDFs (@react-pdf → pdfkit) load pdfkit's built-in fonts and font data from files at run time;
  // Vercel's file tracing misses them, so the certificate and report downloads failed in production.
  outputFileTracingIncludes: {
    "/settings/general": ["./data/EQUITY_L.csv"],
    "/certificates/*": PDF_FILES,
    "/conflicts/export": PDF_FILES,
    "/reports/export/*": PDF_FILES,
  },
  // "My certificates" was folded into My declarations (18 Dec 2026); old links and bookmarks land there.
  async redirects() {
    return [{ source: "/my/certificates", destination: "/my/declarations", permanent: false }];
  },
  experimental: {
    serverActions: { bodySizeLimit: "6mb" },
    // Keep pages the browser has already loaded (or loaded ahead from the sidebar and tab links)
    // for 30 seconds, so moving between tabs does not wait for the server every time. Any save
    // (a Server Action calling revalidatePath) clears this cache at once, so a person always sees
    // their own changes straight away; another person's change shows within 30 seconds.
    staleTimes: { dynamic: 30, static: 30 },
  },
};

export default nextConfig;
