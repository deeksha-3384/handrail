"use client";
import { useEffect } from "react";
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useSpring,
} from "framer-motion";

export function CursorGlow() {
  const x = useMotionValue(-500);
  const y = useMotionValue(-500);
  const sx = useSpring(x, { damping: 30, stiffness: 200 });
  const sy = useSpring(y, { damping: 30, stiffness: 200 });

  useEffect(() => {
    const move = (e: MouseEvent) => {
      x.set(e.clientX);
      y.set(e.clientY);
    };
    window.addEventListener("mousemove", move);
    return () => window.removeEventListener("mousemove", move);
  }, [x, y]);

  const background = useMotionTemplate`radial-gradient(520px circle at ${sx}px ${sy}px, rgba(229,72,77,0.16), rgba(245,165,36,0.07) 40%, transparent 70%)`;

  return (
    <motion.div
      aria-hidden
      style={{ background }}
      className="pointer-events-none fixed inset-0 z-[5] hidden md:block"
    />
  );
}