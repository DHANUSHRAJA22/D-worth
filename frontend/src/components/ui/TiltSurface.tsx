"use client";

import { useState, type MouseEvent, type ReactNode } from "react";

/**
 * Tactile 3D perspective slab with calibrated antique-brass light reflection.
 * Solid opaque framing; automatically flat under prefers-reduced-motion.
 */
export function TiltSurface({
  children,
  className = "",
  intensity = 5,
}: {
  children: ReactNode;
  className?: string;
  intensity?: number;
}) {
  const [pose, setPose] = useState({ rx: 0, ry: 0, gx: 50, gy: 50, active: false });

  function handleMove(e: MouseEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    setPose({
      rx: (0.5 - py) * intensity,
      ry: (px - 0.5) * intensity,
      gx: px * 100,
      gy: py * 100,
      active: true,
    });
  }

  function handleLeave() {
    setPose({ rx: 0, ry: 0, gx: 50, gy: 50, active: false });
  }

  return (
    <div
      className="dw-perspective"
      onMouseMove={handleMove}
      onMouseLeave={handleLeave}
    >
      <div
        className={`dw-vault-slab relative overflow-hidden ${className}`}
        style={{
          transform: pose.active
            ? `rotateX(${pose.rx}deg) rotateY(${pose.ry}deg) translateZ(6px)`
            : "rotateX(0deg) rotateY(0deg) translateZ(0px)",
        }}
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-0 transition-opacity duration-300"
          style={{
            opacity: pose.active ? 1 : 0,
            background: `radial-gradient(480px circle at ${pose.gx}% ${pose.gy}%, rgba(212,172,84,0.11), rgba(22,128,95,0.06) 40%, transparent 68%)`,
          }}
        />
        <div className="relative z-10">{children}</div>
      </div>
    </div>
  );
}
