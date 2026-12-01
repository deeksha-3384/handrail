import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "rgb(var(--color-ink) / <alpha-value>)",
        paper: "rgb(var(--color-paper) / <alpha-value>)",
        rail: "rgb(var(--color-rail-blue) / <alpha-value>)",
        approve: "rgb(var(--color-approve-green) / <alpha-value>)",
        amber: "rgb(var(--color-amber) / <alpha-value>)",
        block: "rgb(var(--color-block-red) / <alpha-value>)",
      },
      fontFamily: {
        display: ["var(--font-bricolage)", "sans-serif"],
        body: ["var(--font-instrument)", "sans-serif"],
        mono: ["var(--font-jetbrains)", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;