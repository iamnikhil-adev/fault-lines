"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type Theme = "dark" | "light";
const THEME_KEY = "faultlines-theme"; // the same key is read by the inline script in layout.tsx
const SUN = 64; // px, matches .sun in sky.css

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

/** The light-switch cord in the header, plus the sun it controls and the scroll value the
 * parallax uses. One passive scroll listener, throttled to animation frames. */
export function SkyControls() {
  const [theme, setTheme] = useState<Theme>("dark");
  const [pulled, setPulled] = useState(false);
  const [setting, setSetting] = useState(false);
  const sun = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
  }, []);

  // Sun position and the --sy parallax value follow the scroll; both stop with reduced motion.
  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const root = document.documentElement;
      if (reduced()) {
        root.style.setProperty("--sy", "0");
        sun.current?.style.setProperty("--sun-y", "0px");
        sun.current?.style.setProperty("--sun-o", "1");
        return;
      }
      const room = Math.max(1, root.scrollHeight - window.innerHeight);
      const p = Math.min(1, Math.max(0, window.scrollY / room));
      root.style.setProperty("--sy", String(Math.round(window.scrollY)));
      const y = Math.round(p * (window.innerHeight - SUN - 16));
      sun.current?.style.setProperty("--sun-y", `${y}px`);
      sun.current?.style.setProperty("--sun-o", String(1 - smooth(0.9, 1, p)));
    };
    const queue = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue, { passive: true });
    return () => {
      window.removeEventListener("scroll", queue);
      window.removeEventListener("resize", queue);
      cancelAnimationFrame(frame);
    };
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
      <div ref={sun} className={setting ? "sun setting" : "sun"} aria-hidden="true" />
    </>
  );
}
