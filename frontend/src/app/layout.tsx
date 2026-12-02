import type { Metadata } from "next";
import { Space_Grotesk, Instrument_Sans, Instrument_Serif, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { ToastProvider } from "@/components/toast";
import { Nav } from "@/components/nav";
import { CustomCursor } from "@/components/custom-cursor";

const display = Space_Grotesk({ subsets: ["latin"], variable: "--font-display", display: "swap" });
const instrument = Instrument_Sans({ subsets: ["latin"], variable: "--font-instrument", display: "swap" });
const serif = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
  variable: "--font-serif",
  display: "swap",
});
const jetbrainsMono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "Handrail — MCP Security Gateway",
  description: "Argument-level provenance and deterministic guardrails for AI agents",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      className={`${display.variable} ${instrument.variable} ${serif.variable} ${jetbrainsMono.variable}`}
    >
      <body className="font-body antialiased bg-void text-paper selection:bg-ember/30 selection:text-paper">
        <ToastProvider>
          <CustomCursor />
          <Nav />
          {children}
        </ToastProvider>
      </body>
    </html>
  );
}