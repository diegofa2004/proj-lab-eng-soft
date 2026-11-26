"use client";

import { useState } from "react";

type DisplayMode = "light" | "dark";

export default function DisplayModeToggle({
  userId,
  initialMode,
}: {
  userId: number;
  initialMode: DisplayMode;
}) {
  const [mode, setMode] = useState<DisplayMode>(initialMode);

  function toggleMode() {
    const next = mode === "light" ? "dark" : "light";
    setMode(next);
    document.body.dataset.livruspMode = next;
    document.cookie = `livrusp_display_mode_${userId}=${next}; Path=/; Max-Age=31536000; SameSite=Lax`;
  }

  return (
    <button
      aria-label={mode === "light" ? "Switch to dark mode" : "Switch to light mode"}
      aria-pressed={mode === "dark"}
      className="livrusp-display-toggle"
      onClick={toggleMode}
      title={mode === "light" ? "Switch to dark mode" : "Switch to light mode"}
      type="button"
    >
      {mode === "light" ? (
        <svg aria-hidden="true" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.8">
          <path strokeLinecap="round" strokeLinejoin="round" d="M20.9 13.2A8.8 8.8 0 0 1 10.8 3.1 8.9 8.9 0 1 0 20.9 13.2Z" />
        </svg>
      ) : (
        <svg aria-hidden="true" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.8">
          <circle cx="12" cy="12" r="4" />
          <path strokeLinecap="round" d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" />
        </svg>
      )}
    </button>
  );
}
