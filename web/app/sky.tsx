"use client";

import { createPortal } from "react-dom";
import { useCallback, useEffect, useState } from "react";

type Theme = "dark" | "light";
const THEME_KEY = "faultlines-theme"; // the same key is read by the inline script in layout.tsx

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
/** The light-switch cord in the header, plus the sun it controls. The sun and the parallax
 * follow the scroll in CSS (sky.css), so no scroll handler runs here. */
export function SkyControls() {
  const [theme, setTheme] = useState<Theme>("light");
  const [pulled, setPulled] = useState(false);
  const [setting, setSetting] = useState(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    setMounted(true);
  }, []);

  const apply = useCallback((next: Theme) => {
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // private mode: the choice just does not persist
    }
    setTheme(next);
  }, []);

  const pull = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    if (reduced()) return apply(next);
    setPulled(true);
    setTimeout(() => setPulled(false), 320);
    if (next === "dark") {
      // the sun sinks first, then the page goes dark
      setSetting(true);
      setTimeout(() => {
        apply("dark");
        setSetting(false);
      }, 650);
    } else {
      apply("light");
    }
  };

  const toLight = theme === "dark";
  return (
    <>
      <button
        type="button"
        className={pulled ? "cord pulled" : "cord"}
        onClick={pull}
        aria-label={toLight ? "Switch to light mode" : "Switch to dark mode"}
      >
        <svg viewBox="0 0 24 56" width="24" height="56" aria-hidden="true">
          <rect x="6" y="0" width="12" height="5" rx="1.5" className="cord-mount" />
          <line x1="12" y1="5" x2="12" y2="42" className="cord-line" />
          <circle cx="12" cy="47" r="5.5" className="cord-bead" />
        </svg>
      </button>
      {mounted &&
        createPortal(
          // outside the header: its backdrop filter would otherwise contain the fixed sun
          <>
            <div className="pour-level" aria-hidden="true" />
            <div className={setting ? "sun setting" : "sun"} aria-hidden="true" />
          </>,
          document.body,
        )}
    </>
  );
}
