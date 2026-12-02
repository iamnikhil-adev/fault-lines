"use client";

import { AdaptiveDpr, MeshTransmissionMaterial, PerformanceMonitor } from "@react-three/drei";
import { Canvas, useFrame } from "@react-three/fiber";
import { type MutableRefObject, useMemo, useRef } from "react";
import * as THREE from "three";

export type Tier = 0 | 1 | 2; // 0 cheap, 1 standard, 2 glass

/** Placeholder cascade: node, position, and the minute it fails. Not real data. */
const NODES: { name: string; pos: [number, number, number]; t: number }[] = [
  { name: "cloud-a", pos: [-3.2, 0.2, 0], t: 4 },
  { name: "dns", pos: [-1.6, 1.4, -0.8], t: 9 },
  { name: "cdn", pos: [-1.4, -1.3, 0.6], t: 14 },
  { name: "auth", pos: [0.2, 0.5, 1], t: 19 },
  { name: "pay", pos: [1.5, 1.6, -0.5], t: 27 },
  { name: "chat", pos: [1.7, -0.9, 0.2], t: 33 },
  { name: "ci", pos: [3.1, 0.3, -0.9], t: 41 },
  { name: "mail", pos: [0.1, -1.9, -0.6], t: 48 },
];
const node = (i: number) => NODES[i] as (typeof NODES)[number];
const EDGES: [number, number][] = [
  [0, 1],
  [0, 2],
  [1, 3],
  [2, 3],
  [3, 4],
  [3, 5],
  [5, 6],
  [2, 7],
  [4, 6],
];
const OK = new THREE.Color("#199e70");
const FAIL = new THREE.Color("#d03b3b");
const WARN = new THREE.Color("#fab219");
const THREAD_OFF = new THREE.Color("#3b4237");

const age = (minute: number, t: number) => minute - t;

function Thread({ a, b, ia, ib, minute }: ThreadProps) {
  const ref = useRef<THREE.Mesh>(null);
  const { position, quaternion, length } = useMemo(() => {
    const va = new THREE.Vector3(...a);
    const vb = new THREE.Vector3(...b);
    const dir = vb.clone().sub(va);
    return {
      position: va.clone().add(vb).multiplyScalar(0.5),
      length: dir.length(),
      quaternion: new THREE.Quaternion().setFromUnitVectors(
        new THREE.Vector3(0, 1, 0),
        dir.normalize(),
      ),
    };
  }, [a, b]);
  useFrame(() => {
    const m = ref.current?.material as THREE.MeshBasicMaterial | undefined;
    if (!m) return;
    const live = age(minute.current, node(ia).t) > 0 && age(minute.current, node(ib).t) > -6;
    m.color.copy(live ? WARN : THREAD_OFF);
  });
  return (
    <mesh ref={ref} position={position} quaternion={quaternion}>
      <cylinderGeometry args={[0.025, 0.025, length, 6]} />
      <meshBasicMaterial />
    </mesh>
  );
}
type ThreadProps = {
  a: [number, number, number];
  b: [number, number, number];
  ia: number;
  ib: number;
  minute: MutableRefObject<number>;
};

function Node({ i, tier, minute }: { i: number; tier: Tier; minute: MutableRefObject<number> }) {
  const group = useRef<THREE.Group>(null);
  const mat = useRef<THREE.MeshStandardMaterial>(null);
  const n = node(i);
  useFrame(({ clock }) => {
    const a = age(minute.current, n.t);
    const failed = a > 0;
    const color = failed ? FAIL : a > -5 ? WARN : OK;
    mat.current?.color.copy(color);
    if (mat.current) mat.current.emissive.copy(failed ? FAIL : WARN).multiplyScalar(failed ? 0.35 : 0);
    // a failed node shivers once, then settles: motion encodes the event, not decoration
    const shake = failed && a < 2 ? Math.sin(clock.elapsedTime * 60) * 0.04 * (2 - a) : 0;
    group.current?.position.set(n.pos[0] + shake, n.pos[1], n.pos[2]);
    group.current?.scale.setScalar(failed ? 0.9 : 1);
  });
  return (
    <group ref={group} position={n.pos}>
      <mesh scale={tier === 2 ? 0.55 : 1}>
        <icosahedronGeometry args={[0.32, tier === 0 ? 1 : 2]} />
        <meshStandardMaterial ref={mat} roughness={0.5} metalness={0.1} />
      </mesh>
      {tier === 2 ? (
        <mesh>
          <icosahedronGeometry args={[0.34, 3]} />
          <MeshTransmissionMaterial
            samples={4}
            resolution={256}
            thickness={0.4}
            roughness={0.15}
            chromaticAberration={0.02}
            backside={false}
          />
        </mesh>
      ) : null}
    </group>
  );
}

/** Pattern B: a placeholder cascade scrubbed by scroll (or a slider when motion is reduced). */
export function Cascade({
  minute,
  tier,
  onTier,
}: {
  minute: MutableRefObject<number>;
  tier: Tier;
  onTier: (t: Tier) => void;
}) {
  return (
    <Canvas
      dpr={tier === 0 ? 1 : [1, 2]}
      camera={{ position: [0, 0.4, 9], fov: 40 }}
      gl={{ antialias: tier > 0, powerPreference: "high-performance" }}
      aria-label="Placeholder cascade: eight services fail one after another"
      role="img"
    >
      <PerformanceMonitor
        onDecline={() => onTier(Math.max(0, tier - 1) as Tier)}
        onIncline={() => onTier(Math.min(2, tier + 1) as Tier)}
      />
      <AdaptiveDpr pixelated />
      <ambientLight intensity={0.7} />
      <directionalLight position={[3, 4, 5]} intensity={1.6} />
      <group position={[1.8, 0, 0]}>
      {EDGES.map(([x, y]) => (
        <Thread
          key={`${x}-${y}`}
          a={node(x).pos}
          b={node(y).pos}
          ia={x}
          ib={y}
          minute={minute}
        />
      ))}
      {NODES.map((_, i) => (
        <Node key={node(i).name} i={i} tier={tier} minute={minute} />
      ))}
      </group>
    </Canvas>
  );
}

const VERT = `varying vec2 v; void main(){ v = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;
const FRAG = `
precision highp float;
varying vec2 v;
uniform float uTime; uniform float uTurb; uniform float uTemp;
float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f);
  return mix(mix(h(i),h(i+vec2(1,0)),f.x), mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x), f.y); }
float fbm(vec2 p){ float s=0.0, a=0.5; for(int i=0;i<5;i++){ s+=a*n(p); p*=2.02; a*=0.5; } return s; }
void main(){
  vec2 p = v * 3.0;
  vec2 q = vec2(fbm(p + uTime*0.05), fbm(p + 4.0 - uTime*0.04));
  float f = fbm(p + uTurb * 3.0 * q + uTime * 0.03 * (0.4 + uTurb));
  vec3 cool = mix(vec3(0.114,0.129,0.110), vec3(0.098,0.620,0.439), f * 0.55);
  vec3 hot  = mix(vec3(0.114,0.129,0.110), vec3(0.925,0.514,0.353), f * 0.9);
  vec3 col = mix(cool, hot, uTemp);
  col += vec3(0.78,0.52,0.0) * smoothstep(0.62, 0.9, f) * uTurb * 0.45;
  gl_FragColor = vec4(col, 1.0);
}`;

function Fluid({ turb, temp }: { turb: MutableRefObject<number>; temp: MutableRefObject<number> }) {
  const mat = useRef<THREE.ShaderMaterial>(null);
  const uniforms = useMemo(
    () => ({ uTime: { value: 0 }, uTurb: { value: 0 }, uTemp: { value: 0 } }),
    [],
  );
  useFrame(({ clock }) => {
    uniforms.uTime.value = clock.elapsedTime;
    uniforms.uTurb.value = turb.current;
    uniforms.uTemp.value = temp.current;
  });
  return (
    <mesh frustumCulled={false}>
      <planeGeometry args={[2, 2]} />
      <shaderMaterial ref={mat} vertexShader={VERT} fragmentShader={FRAG} uniforms={uniforms} />
    </mesh>
  );
}

/** Pattern A: open-incident count drives turbulence, share of upstreams in incident drives colour temperature. */
export function Core({
  turb,
  temp,
  tier,
}: {
  turb: MutableRefObject<number>;
  temp: MutableRefObject<number>;
  tier: Tier;
}) {
  return (
    <Canvas
      dpr={tier === 0 ? 0.5 : tier === 1 ? 1 : [1, 1.5]}
      gl={{ antialias: false, powerPreference: "high-performance" }}
      aria-label="Placeholder fluid: turbulence follows the open-incident count"
      role="img"
    >
      <Fluid turb={turb} temp={temp} />
    </Canvas>
  );
}
