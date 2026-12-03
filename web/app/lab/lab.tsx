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
const Core = dynamic(() => import("./scene").then((m) => m.Core), { ssr: false });

const NAMES = ["cloud-a", "dns", "cdn", "auth", "pay", "chat", "ci", "mail"];
const FAIL_AT = [4, 9, 14, 19, 27, 33, 41, 48];
const LAYERS = [
  { speed: -18, tone: "var(--s2)", text: "Layer 3: most distant, moves least" },
  { speed: -40, tone: "var(--s3)", text: "Layer 2: middle" },
  { speed: -70, tone: "var(--s5)", text: "Layer 1: nearest, moves most" },
];
const NUMBERS = [
  { to: 1473, label: "incident pairs tested (placeholder)" },
  { to: 38, label: "pairs that passed the corrected test (placeholder)" },
  { to: 7, label: "days of prospective data (placeholder)" },
];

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

  const turb = useRef(0.1);
  const temp = useRef(0.1);
  const minute = useRef(0);
  const coreRoot = useRef<HTMLElement>(null);
  const cascadeRoot = useRef<HTMLElement>(null);
  const countOut = useRef<HTMLSpanElement>(null);
  const shareOut = useRef<HTMLSpanElement>(null);
  const minuteOut = useRef<HTMLSpanElement>(null);
  const failedOut = useRef<HTMLOListElement>(null);
  const depthRoot = useRef<HTMLElement>(null);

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

  const setCore = useCallback((p: number) => {
    turb.current = 0.1 + 0.9 * p;
    temp.current = 0.1 + 0.8 * p;
    if (countOut.current) countOut.current.textContent = String(Math.round(2 + 38 * p));
    if (shareOut.current) shareOut.current.textContent = `${Math.round(8 + 52 * p)}%`;
  }, []);

  // Scroll-linked scenes. In reduced motion nothing is scrubbed; sliders set the state instead.
  useEffect(() => {
    if (reduced) {
      setCore(1);
      setMinute(60);
      return;
    }
    gsap.registerPlugin(ScrollTrigger);
    setCore(0);
    setMinute(0);
    const ctx = gsap.context(() => {
      ScrollTrigger.create({
        trigger: coreRoot.current,
        start: "top top",
        end: "bottom bottom",
        scrub: true,
        onUpdate: (s) => setCore(s.progress),
      });
      ScrollTrigger.create({
        trigger: cascadeRoot.current,
        start: "top top",
        end: "bottom bottom",
        scrub: true,
        onUpdate: (s) => setMinute(s.progress * 60),
      });
      gsap.utils.toArray<HTMLElement>("[data-speed]").forEach((el) => {
        gsap.to(el, {
          y: Number(el.dataset.speed),
          ease: "none",
          scrollTrigger: {
            trigger: depthRoot.current,
            start: "top bottom",
            end: "bottom top",
            scrub: true,
          },
        });
      });
      gsap.utils.toArray<HTMLElement>("[data-count]").forEach((el) => {
        const to = Number(el.dataset.count);
        const o = { v: 0 };
        gsap.to(o, {
          v: to,
          duration: 1.4,
          ease: "power3.out",
          scrollTrigger: { trigger: el, start: "top 85%", once: true },
          onUpdate: () => {
            el.textContent = Math.round(o.v).toLocaleString("en");
          },
        });
      });
    });
    return () => ctx.revert();
  }, [reduced, setCore, setMinute]);

  return (
    <main id="main" className="lab">
      <section className="wrap lab-intro">
        <h1>Scroll lab</h1>
        <p>
          Four ways to show the data while scrolling, on placeholder numbers. Scroll slowly
          through each, then note which you would keep. Nothing here is real data.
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

      <section ref={coreRoot} className={reduced ? "lab-static" : "lab-tall"} aria-labelledby="a">
        <div className="lab-stage">
          <NearScreen>
            <Core turb={turb} temp={temp} tier={tier} />
          </NearScreen>
          <div className="wrap lab-over">
            <h2 id="a">A. Pinned core</h2>
            <p>
              Turbulence follows the open-incident count; colour warms as more upstreams are in
              incident.
            </p>
            <p className="lab-big">
              <span ref={countOut}>2</span> open · <span ref={shareOut}>8%</span> of upstreams
            </p>
            {reduced ? (
              <label>
                Open incidents{" "}
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.01}
                  defaultValue={1}
                  onChange={(e) => setCore(Number(e.target.value))}
                />
              </label>
            ) : null}
          </div>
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
            <h2 id="b">B. Cascade replay</h2>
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

      <section ref={depthRoot} className="lab-depth" aria-labelledby="c">
        <div className="wrap">
          <h2 id="c">C. Depth layers</h2>
          <p>Cut first if it costs frames: layers of strata that drift at different speeds.</p>
        </div>
        <div className="lab-layers" aria-hidden="true">
          {LAYERS.map((l) => (
            <div
              key={l.text}
              data-speed={reduced ? undefined : l.speed}
              className="lab-layer"
              style={{ background: l.tone }}
            >
              {l.text}
            </div>
          ))}
        </div>
      </section>

      <section className="wrap lab-numbers" aria-labelledby="d">
        <h2 id="d">D. Number reveals</h2>
        <ul>
          {NUMBERS.map((n) => (
            <li key={n.label}>
              <span className="lab-big" data-count={reduced ? undefined : n.to}>
                {n.to.toLocaleString("en")}
              </span>
              <span>{n.label}</span>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
