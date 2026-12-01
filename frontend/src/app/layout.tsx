import type { Metadata } from "next";
import { Bricolage_Grotesque, Instrument_Sans, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { ToastProvider } from "@/components/toast";
import { Nav } from "@/components/nav";
import { CursorGlow } from "@/components/cursor-glow";

const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage", display: "swap" });
const instrument = Instrument_Sans({ subsets: ["latin"], variable: "--font-instrument", display: "swap" });
const jetbrainsMono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "Handrail — MCP Security Gateway",
  description: "Argument-level provenance and deterministic guardrails for AI agents",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${bricolage.variable} ${instrument.variable} ${jetbrainsMono.variable}`}>
      <body className="font-body antialiased bg-[#06070B] text-paper selection:bg-amber/30 selection:text-paper">
        <ToastProvider>
          <CursorGlow />
          <Nav />
          {children}
        </ToastProvider>
      </body>
    </html>
  );
}