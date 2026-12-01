"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

export function Preloader() {
  const [visible, setVisible] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setVisible(false), 650);
    return () => clearTimeout(timer);
  }, []);

  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          initial={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.45, ease: "easeInOut" }}
          className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#06070B]"
        >
          <div className="flex items-center gap-2.5 font-mono text-xs uppercase tracking-[0.3em] text-paper/80">
            <span className="h-3.5 w-[2px] bg-amber shadow-[0_0_12px_#F5A524]" />
            <span>HANDRAIL</span>
          </div>
          <div className="mt-4 h-[1px] w-36 overflow-hidden bg-paper/10">
            <motion.div
              initial={{ x: "-100%" }}
              animate={{ x: "0%" }}
              transition={{ duration: 0.55, ease: "easeOut" }}
              className="h-full w-full bg-gradient-to-r from-block via-amber to-paper"
            />
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}