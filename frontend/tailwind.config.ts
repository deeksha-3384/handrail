import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        void: "rgb(var(--color-void) / <alpha-value>)",
        ink: "rgb(var(--color-ink) / <alpha-value>)",
        obsidian: "rgb(var(--color-obsidian) / <alpha-value>)",
        graphite: "rgb(var(--color-graphite) / <alpha-value>)",
        paper: "rgb(var(--color-paper) / <alpha-value>)",
        ember: "rgb(var(--color-ember) / <alpha-value>)",
        flame: "rgb(var(--color-flame) / <alpha-value>)",
        glow: "rgb(var(--color-glow) / <alpha-value>)",
        rust: "rgb(var(--color-rust) / <alpha-value>)",
        rail: "rgb(var(--color-rail-blue) / <alpha-value>)",
        approve: "rgb(var(--color-approve-green) / <alpha-value>)",
        amber: "rgb(var(--color-amber) / <alpha-value>)",
        caution: "rgb(var(--color-amber) / <alpha-value>)",
        block: "rgb(var(--color-block-red) / <alpha-value>)",
      },
      fontFamily: {
        display: ["var(--font-display)", "sans-serif"],
        body: ["var(--font-instrument)", "sans-serif"],
        mono: ["var(--font-jetbrains)", "monospace"],
        serif: ["var(--font-serif)", "serif"],
      },
      borderRadius: {
        sm: "0.875rem",
        DEFAULT: "0.875rem",
        md: "1rem",
        lg: "1.125rem",
        xl: "1.5rem",
        "2xl": "1.75rem",
        "3xl": "2rem",
      },
      boxShadow: {
        ember: "0 0 40px -8px rgb(var(--color-ember) / 0.55)",
        "ember-sm": "0 0 18px -4px rgb(var(--color-ember) / 0.6)",
      },
    },
  },
  plugins: [],
};

export default config;