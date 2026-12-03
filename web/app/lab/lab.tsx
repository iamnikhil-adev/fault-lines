"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";
import dynamic from "next/dynamic";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import "./lab.css";
import type { Tier } from "./scene";

// 3D is lazy-loaded so the text above it never waits for it (PLAN 13.3).
const Cascade = dynamic(() => import("./scene").then((m) => m.Cascade), { ssr: false });

const NAMES = ["cloud-a", "dns", "cdn", "auth", "pay", "chat", "ci", "mail"];
const FAIL_AT = [4, 9, 14, 19, 27, 33, 41, 48];
/** Mounts its children (the 3D canvas) only once the section is near the screen, so the first paint is text. */
function NearScreen({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(false);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setNear(true);
          io.disconnect();
        }
      },
      { rootMargin: "400px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <div ref={box} className="lab-canvas">
      {near ? children : null}
    </div>
  );
}

/** One scroll driver for the whole page: Lenis feeds ScrollTrigger, gsap's ticker drives Lenis. */
function useScrollDriver(reduced: boolean) {
  useEffect(() => {
    if (reduced) return;
    gsap.registerPlugin(ScrollTrigger);
    const lenis = new Lenis({ lerp: 0.1 });
    lenis.on("scroll", ScrollTrigger.update);
    const tick = (t: number) => lenis.raf(t * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);
    return () => {
      gsap.ticker.remove(tick);
      lenis.destroy();
    };
  }, [reduced]);
}

/** Frames per second from rAF, reported once a second. */
function useFps() {
  const [fps, setFps] = useState(0);
  useEffect(() => {
    let frames = 0;
    let last = performance.now();
    let id = 0;
    const loop = (now: number) => {
      frames += 1;
      if (now - last >= 1000) {
        setFps(Math.round((frames * 1000) / (now - last)));
        frames = 0;
        last = now;
      }
      id = requestAnimationFrame(loop);
    };
    id = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(id);
  }, []);
  return fps;
}

function gpuName(): string {
  try {
    const gl = document.createElement("canvas").getContext("webgl");
    const ext = gl?.getExtension("WEBGL_debug_renderer_info");
    return gl && ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "unknown";
  } catch {
    return "unknown";
  }
}

export function Lab() {
  const [systemReduced, setSystemReduced] = useState(false);
  const [forceReduced, setForceReduced] = useState(false);
  const reduced = systemReduced || forceReduced;
  const [auto, setAuto] = useState<Tier>(2);
  const [override, setOverride] = useState<"auto" | Tier>("auto");
  const [gpu, setGpu] = useState("");
  const fps = useFps();
  const tier: Tier = override === "auto" ? auto : override;

  const minute = useRef(0);
  const cascadeRoot = useRef<HTMLElement>(null);
  const minuteOut = useRef<HTMLSpanElement>(null);
  const failedOut = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setSystemReduced(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    setGpu(gpuName());
    return () => mq.removeEventListener("change", sync);
  }, []);

  useScrollDriver(reduced);

  const setMinute = useCallback((m: number) => {
    minute.current = m;
    if (minuteOut.current) minuteOut.current.textContent = String(Math.round(m));
    const down = NAMES.filter((_, i) => m > (FAIL_AT[i] ?? 0));
    failedOut.current?.replaceChildren(
      ...down.map((name) => Object.assign(document.createElement("li"), { textContent: name })),
    );
  }, []);

  // Scroll-linked scenes. In reduced motion nothing is scrubbed; sliders set the state instead.
  useEffect(() => {
    if (reduced) {
      setMinute(60);
      return;
    }
    gsap.registerPlugin(ScrollTrigger);
    setMinute(0);
    const ctx = gsap.context(() => {
      ScrollTrigger.create({
        trigger: cascadeRoot.current,
        start: "top top",
        end: "bottom bottom",
        scrub: true,
        onUpdate: (s) => setMinute(s.progress * 60),
      });
    });
    return () => ctx.revert();
  }, [reduced, setMinute]);

  return (
    <main id="main" className="lab">
      <section className="wrap lab-intro">
        <h1>Scroll lab</h1>
        <p>
          The chosen scroll scene: a cascade replayed minute by minute, on placeholder numbers.
          The other three candidates were cut. Nothing here is real data.
        </p>
        <div className="lab-panel" role="group" aria-label="Test controls">
          <p>
            <strong>{fps} fps</strong> · tier {tier}
            {override === "auto" ? " (auto)" : " (forced)"} · GPU: {gpu || "reading"}
          </p>
          <label>
            Quality tier{" "}
            <select
              value={String(override)}
              onChange={(e) => {
                const v = e.target.value;
                setOverride(v === "auto" ? "auto" : (Number(v) as Tier));
              }}
            >
              <option value="auto">auto (measured frame time)</option>
              <option value="0">0 cheap</option>
              <option value="1">1 standard</option>
              <option value="2">2 glass</option>
            </select>
          </label>
          <label>
            <input
              type="checkbox"
              checked={forceReduced}
              onChange={(e) => setForceReduced(e.target.checked)}
            />{" "}
            Test the reduced-motion path{systemReduced ? " (your system asks for it)" : ""}
          </label>
        </div>
      </section>

      <section
        ref={cascadeRoot}
        className={reduced ? "lab-static" : "lab-tall"}
        aria-labelledby="b"
      >
        <div className="lab-stage">
          <NearScreen>
            <Cascade minute={minute} tier={tier} onTier={setAuto} />
          </NearScreen>
          <div className="wrap lab-over">
            <h2 id="b">Cascade replay</h2>
            <p>
              Scroll moves a placeholder cascade forward minute by minute. Services turn red as
              they fail and the thread to the next one lights.
            </p>
            <p className="lab-big">
              Minute <span ref={minuteOut}>0</span>
            </p>
            <p>Failed so far:</p>
            <ol ref={failedOut} className="lab-failed" aria-live="polite" />
            {reduced ? (
              <label>
                Minute{" "}
                <input
                  type="range"
                  min={0}
                  max={60}
                  step={1}
                  defaultValue={60}
                  onChange={(e) => setMinute(Number(e.target.value))}
                />
              </label>
            ) : null}
          </div>
        </div>
      </section>

    </main>
  );
}
