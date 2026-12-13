import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "CA ORBIT — AI-Powered CA Practice & Compliance Platform",
  description:
    "CA ORBIT brings client data, compliance, documents, tasks and AI review into one intelligent workspace for Chartered Accountants.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col bg-(--background) text-(--foreground)">
        {children}
      </body>
    </html>
  );
}
