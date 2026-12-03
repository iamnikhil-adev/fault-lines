"use client";

import { createPortal } from "react-dom";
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
  const [theme, setTheme] = useState<Theme>("light");
  const [pulled, setPulled] = useState(false);
  const [setting, setSetting] = useState(false);
  const sun = useRef<HTMLDivElement>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    setMounted(true);
  }, []);

  // Sun position and the parallax layers follow the scroll; both stop with reduced motion.
  useEffect(() => {
    let frame = 0;
    const layers = document.querySelectorAll<HTMLElement>("[data-par]");
    let room = 1;
    const measure = () => {
      room = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
    };
    const update = () => {
      frame = 0;
      if (reduced()) {
        layers.forEach((el) => (el.style.transform = ""));
        sun.current?.style.setProperty("--sun-y", "0px");
        sun.current?.style.setProperty("--sun-o", "1");
        return;
      }
      const p = Math.min(1, Math.max(0, window.scrollY / room));
      // parallax: each layer moves at its own fraction of the scroll, by transform only
      layers.forEach((el) => {
        el.style.transform = `translate3d(0, ${(window.scrollY * Number(el.dataset.par)).toFixed(1)}px, 0)`;
      });
      const y = Math.round(p * (window.innerHeight - SUN - 16));
      sun.current?.style.setProperty("--sun-y", `${y}px`);
      sun.current?.style.setProperty("--sun-o", String(1 - smooth(0.9, 1, p)));
    };
    const queue = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    const resize = () => {
      measure();
      queue();
    };
    measure();
    update();
    // the page grows as live rows load, so the height is re-read now and then, not per frame
    const grow = setInterval(measure, 2000);
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", resize, { passive: true });
    return () => {
      window.removeEventListener("scroll", queue);
      window.removeEventListener("resize", resize);
      clearInterval(grow);
      cancelAnimationFrame(frame);
    };
  }, [mounted]);;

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
            <div ref={sun} className={setting ? "sun setting" : "sun"} aria-hidden="true" />
          </>,
          document.body,
        )}
    </>
  );
}
