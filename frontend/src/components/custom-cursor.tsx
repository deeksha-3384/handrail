"use client";

import { useEffect, useState } from "react";
import { motion, useMotionValue, useSpring } from "framer-motion";

const INTERACTIVE =
  'a, button, summary, select, label, [role="button"], [data-cursor="hover"], .glass-hover, input[type="checkbox"], input[type="radio"], input[type="range"]';
const TEXT_FIELD =
  'input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([type="button"]):not([type="submit"]), textarea, [contenteditable="true"]';

// Hide the native cursor everywhere except text fields.
const CURSOR_CSS = `
html.has-custom-cursor, html.has-custom-cursor * { cursor: none !important; }
html.has-custom-cursor input:not([type="checkbox"]):not([type="radio"]):not([type="range"]):not([type="button"]):not([type="submit"]),
html.has-custom-cursor textarea,
html.has-custom-cursor [contenteditable="true"] { cursor: text !important; }
`;

type Mode = "idle" | "hover" | "text";

export function CustomCursor() {
  const [enabled, setEnabled] = useState(false);
  const [mode, setMode] = useState<Mode>("idle");
  const [pressed, setPressed] = useState(false);
  const [visible, setVisible] = useState(false);

  const x = useMotionValue(-100);
  const y = useMotionValue(-100);
  const ringX = useSpring(x, { stiffness: 520, damping: 40, mass: 0.45 });
  const ringY = useSpring(y, { stiffness: 520, damping: 40, mass: 0.45 });
  const shadeX = useSpring(x, { stiffness: 170, damping: 26, mass: 0.6 });
  const shadeY = useSpring(y, { stiffness: 170, damping: 26, mass: 0.6 });
  const glowX = useSpring(x, { stiffness: 100, damping: 22, mass: 0.7 });
  const glowY = useSpring(y, { stiffness: 100, damping: 22, mass: 0.7 });

  // Desktop (fine pointer) only, and not with reduced motion.
  useEffect(() => {
    const fine = window.matchMedia("(hover: hover) and (pointer: fine)");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setEnabled(fine.matches && !reduced.matches);
    update();
    fine.addEventListener("change", update);
    reduced.addEventListener("change", update);
    return () => {
      fine.removeEventListener("change", update);
      reduced.removeEventListener("change", update);
    };
  }, []);

  useEffect(() => {
    if (!enabled) return;
    document.documentElement.classList.add("has-custom-cursor");

    const onMove = (e: MouseEvent) => {
      x.set(e.clientX);
      y.set(e.clientY);
      setVisible(true);
    };
    const onOver = (e: MouseEvent) => {
      const t = e.target as Element | null;
      if (!t || typeof t.closest !== "function") return;
      if (t.closest(TEXT_FIELD)) setMode("text");
      else if (t.closest(INTERACTIVE)) setMode("hover");
      else setMode("idle");
    };
    const onDown = () => setPressed(true);
    const onUp = () => setPressed(false);
    const onOut = (e: MouseEvent) => {
      if (!e.relatedTarget) setVisible(false);
    };

    window.addEventListener("mousemove", onMove, { passive: true });
    window.addEventListener("mouseover", onOver, { passive: true });
    window.addEventListener("mousedown", onDown);
    window.addEventListener("mouseup", onUp);
    document.addEventListener("mouseout", onOut);

    return () => {
      document.documentElement.classList.remove("has-custom-cursor");
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseover", onOver);
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("mouseup", onUp);
      document.removeEventListener("mouseout", onOut);
    };
  }, [enabled, x, y]);

  if (!enabled) return null;

  const hover = mode === "hover";
  const hidden = !visible || mode === "text";

  return (
    <>
      <style>{CURSOR_CSS}</style>

      {/* Soft ember light */}
      <motion.div
        aria-hidden="true"
        className="pointer-events-none fixed left-0 top-0 z-[80]"
        style={{ x: glowX, y: glowY, opacity: visible ? 1 : 0 }}
      >
        <div
          style={{
            width: 260,
            height: 260,
            marginLeft: -130,
            marginTop: -130,
            borderRadius: 9999,
            background:
              "radial-gradient(closest-side, rgba(255,91,20,0.16), rgba(255,91,20,0.05) 55%, transparent)",
          }}
        />
      </motion.div>

      {/* Trailing diamond shade */}
      <motion.div
        aria-hidden="true"
        className="pointer-events-none fixed left-0 top-0 z-[80]"
        style={{ x: shadeX, y: shadeY, opacity: hidden ? 0 : 1 }}
      >
        <motion.div
          animate={{ scale: hover ? 1.7 : 1, rotate: hover ? 90 : 45 }}
          transition={{ type: "spring", stiffness: 160, damping: 20 }}
          style={{
            width: 54,
            height: 54,
            marginLeft: -27,
            marginTop: -27,
            border: "1px solid rgba(255,91,20,0.25)",
            boxShadow: "0 0 30px rgba(255,91,20,0.18)",
          }}
        />
      </motion.div>

      {/* Sharp ring */}
      <motion.div
        aria-hidden="true"
        className="pointer-events-none fixed left-0 top-0 z-[80]"
        style={{ x: ringX, y: ringY, opacity: hidden ? 0 : 1 }}
      >
        <motion.div
          animate={{
            scale: pressed ? (hover ? 1.5 : 0.8) : hover ? 1.9 : 1,
            rotate: hover ? 135 : 45,
            backgroundColor: hover ? "rgba(255,91,20,0.14)" : "rgba(255,91,20,0)",
          }}
          transition={{ type: "spring", stiffness: 300, damping: 24 }}
          style={{
            width: 36,
            height: 36,
            marginLeft: -18,
            marginTop: -18,
            border: "1.5px solid #FF5B14",
            boxShadow:
              "0 0 22px rgba(255,91,20,0.55), inset 0 0 12px rgba(255,91,20,0.25)",
          }}
        />
      </motion.div>

      {/* Sharp dot */}
      <motion.div
        aria-hidden="true"
        className="pointer-events-none fixed left-0 top-0 z-[80]"
        style={{ x, y, opacity: hidden ? 0 : 1 }}
      >
        <motion.div
          animate={{ scale: hover ? 0 : pressed ? 0.7 : 1 }}
          transition={{ type: "spring", stiffness: 400, damping: 26 }}
          style={{
            width: 6,
            height: 6,
            marginLeft: -3,
            marginTop: -3,
            rotate: 45,
            background: "#FFB070",
            boxShadow: "0 0 10px #FF5B14, 0 0 2px #fff",
          }}
        />
      </motion.div>
    </>
  );
}