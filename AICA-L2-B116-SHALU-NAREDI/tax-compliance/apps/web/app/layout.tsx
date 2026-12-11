import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tax & Statutory Compliance",
  description: "MSME, GST, and TDS compliance platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}