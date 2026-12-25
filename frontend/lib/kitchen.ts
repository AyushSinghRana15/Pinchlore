// The 3D picture on the home page. Everything is built from simple shapes here, so there are no model files to load.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { mergeVertices } from "three/addons/utils/BufferGeometryUtils.js";

const { sin, cos, PI, sqrt, min, max } = Math;
const clamp = (x: number) => min(1, max(0, x));
/** The same "random" numbers every time, so the picture never changes between visits. */
function dice(seed: number) {
  return () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32; };
}
const lathe = (points: [number, number][], turns = 96) => new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x, y)), turns);

/** A round sheet of points without a seam, so light runs smoothly across it. */
function disc(radius: number, around: number, rings: number) {
  const g = new THREE.RingGeometry(0.0001, radius, around, rings).rotateX(-PI / 2);
  g.deleteAttribute("uv"); g.deleteAttribute("normal");
  return mergeVertices(g, 1e-3);
}

function bounce(t: number) {
  if (t >= 1) return 1;
  if (t < 0.72) return (t / 0.72) ** 2;
  const u = (t - 0.86) / 0.14;
  return 1 - 0.07 * (1 - u * u);
}

/** Many copies of one shape that drop into the pan, then lift out as the page scrolls. */
class Topping {
  readonly mesh: THREE.InstancedMesh;
  private spots: { x: number; y: number; z: number; turn: THREE.Euler; size: number; wait: number; lift: number; spin: number }[] = [];
  private one = new THREE.Object3D();

  constructor(shape: THREE.BufferGeometry, look: THREE.Material, count: number, spread: number, height: number, wait: number, roll: () => number, tilt: number, colours: string[]) {
    this.mesh = new THREE.InstancedMesh(shape, look, count);
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.mesh.frustumCulled = false;
    for (let i = 0; i < count; i++) {
      const r = spread * sqrt((i + 0.5) / count), a = i * 2.39996 + roll() * 0.5;
      this.spots.push({
        x: r * cos(a), z: r * sin(a), y: height + roll() * 0.05, size: 0.85 + roll() * 0.35, wait: wait + roll() * 0.55, lift: 0.5 + roll() * 2.6, spin: (roll() - 0.5) * 3,
        turn: new THREE.Euler((roll() - 0.5) * tilt, roll() * PI * 2, (roll() - 0.5) * tilt),
      });
      this.mesh.setColorAt(i, new THREE.Color(colours[Math.floor(roll() * colours.length)]));
    }
  }
  place(time: number, scroll: number) {
    this.spots.forEach((s, i) => {
      const landed = bounce(clamp((time - s.wait) / 0.8)), up = scroll * scroll * s.lift * 1.7;
      this.one.position.set(s.x * (1 + scroll * 0.16), s.y + (1 - landed) * 6.5 + up, s.z * (1 + scroll * 0.16));
      this.one.rotation.set(s.turn.x + up * s.spin * 0.5, s.turn.y + (1 - landed) * 2 + up * s.spin * 0.3, s.turn.z + up * s.spin * 0.4);
      this.one.scale.setScalar(landed > 0 ? s.size : 0.0001);
      this.one.updateMatrix();
      this.mesh.setMatrixAt(i, this.one.matrix);
    });
    this.mesh.instanceMatrix.needsUpdate = true;
  }
}

function leaf() {
  const s = new THREE.Shape();
  s.moveTo(0, -0.3); s.bezierCurveTo(-0.05, -0.12, -0.36, -0.16, -0.33, 0.06); s.bezierCurveTo(-0.24, 0.16, -0.16, 0.08, -0.13, 0.12);
  s.bezierCurveTo(-0.2, 0.32, 0.2, 0.32, 0.13, 0.12); s.bezierCurveTo(0.16, 0.08, 0.24, 0.16, 0.33, 0.06); s.bezierCurveTo(0.36, -0.16, 0.05, -0.12, 0, -0.3);
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.015, bevelEnabled: true, bevelSize: 0.012, bevelThickness: 0.01, bevelSegments: 2, curveSegments: 10 });
  g.rotateX(-PI / 2);
  const p = g.attributes.position; // a slight curl
  for (let i = 0; i < p.count; i++) p.setY(i, p.getY(i) + 0.9 * p.getX(i) ** 2);
  g.computeVertexNormals();
  return g;
}
function chilli() {
  const curve = new THREE.CatmullRomCurve3([[-1, 0, 0.12], [-0.45, 0.05, -0.1], [0.2, 0.04, -0.08], [0.85, 0, 0.22]].map((p) => new THREE.Vector3(...p)));
  const long = 48, round = 14, g = new THREE.TubeGeometry(curve, long, 0.17, round), p = g.attributes.position, v = new THREE.Vector3();
  for (let i = 0; i <= long; i++) {
    const c = curve.getPointAt(i / long), k = min(1, 0.55 + i / 14) * (1 - (i / long) ** 3 * 0.96);
    for (let j = 0; j <= round; j++) { const at = i * (round + 1) + j; v.fromBufferAttribute(p, at).sub(c).multiplyScalar(k).add(c); p.setXYZ(at, v.x, v.y, v.z); }
  }
  g.computeVertexNormals();
  return g;
}

export function cook(canvas: HTMLCanvasElement, hero: HTMLElement, spot: HTMLElement, still: boolean): () => void {
  const gl = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
  gl.toneMapping = THREE.NeutralToneMapping;
  gl.shadowMap.enabled = true;
  gl.shadowMap.type = THREE.PCFShadowMap;
  const night = matchMedia("(prefers-color-scheme: dark)");
  const scene = new THREE.Scene(), table = new THREE.Group(), pan = new THREE.Group(), roll = dice(7);
  const camera = new THREE.PerspectiveCamera(27, 1, 1, 60);
  camera.position.set(0.1, 14.6, 12.9); camera.lookAt(0.2, 0, 0.35);
  const studio = new THREE.PMREMGenerator(gl), room = studio.fromScene(new RoomEnvironment(), 0.03);
  scene.environment = room.texture;
  const sun = new THREE.DirectionalLight("#fff1d6", 2.6);
  sun.position.set(-6, 12, -5); sun.castShadow = true;
  sun.shadow.mapSize.set(1536, 1536); sun.shadow.radius = 5; sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03;
  Object.assign(sun.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: 1, far: 30 });
  scene.add(sun, table); table.add(pan);

  const solid = (shape: THREE.BufferGeometry, look: THREE.Material, into: THREE.Object3D = pan) => {
    const m = new THREE.Mesh(shape, look); m.castShadow = m.receiveShadow = true; into.add(m); return m;
  };
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.ShadowMaterial({ color: "#04120c" }));
  floor.rotation.x = -PI / 2; floor.position.y = -0.18; floor.receiveShadow = true; table.add(floor);

  // The pan
  const iron = new THREE.MeshStandardMaterial({ color: "#2b2930", metalness: 0.75, roughness: 0.42, side: THREE.DoubleSide });
  solid(lathe([[0, 0], [2.4, 0], [2.72, 0.16], [2.98, 0.86], [3.06, 0.95], [3.17, 0.94], [3.18, 0.84], [2.9, 0.04], [2.62, -0.16], [0, -0.17]], 128), iron);
  const grip = solid(new THREE.CapsuleGeometry(0.3, 2.5, 8, 24), new THREE.MeshStandardMaterial({ color: "#241f22", roughness: 0.55, metalness: 0.1 }));
  grip.scale.z = 0.5; grip.rotation.set(PI / 2, 0, -PI / 2 + 0.72); grip.position.set(4.55 * cos(0.72), 0.98, 4.55 * sin(0.72));
  const neck = solid(new THREE.BoxGeometry(0.9, 0.12, 0.34), iron); neck.position.set(3.3 * cos(0.72), 0.86, 3.3 * sin(0.72)); neck.rotation.y = -0.72;

  // The dal, with a slow simmer
  const surface = disc(2.84, 90, 22), flat = surface.attributes.position.array.slice();
  solid(surface, new THREE.MeshPhysicalMaterial({ color: "#dd9000", roughness: 0.42, clearcoat: 0.55, clearcoatRoughness: 0.28, side: THREE.DoubleSide })).position.y = 0.56;
  function simmer(t: number) {
    const p = surface.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = flat[i * 3], z = flat[i * 3 + 2];
      p.setY(i, 0.035 * sin(x * 2.1 + t * 0.8) * cos(z * 2.4 - t * 0.6) + 0.018 * sin(x * 5.3 - z * 4.1 + t * 1.1));
    }
    p.needsUpdate = true; surface.computeVertexNormals();
  }

  // What goes into it
  const matte = (roughness: number) => new THREE.MeshStandardMaterial({ roughness });
  const slice = new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(new THREE.Vector3(-0.34, 0, 0.1), new THREE.Vector3(0, 0.09, -0.3), new THREE.Vector3(0.34, 0, 0.12)), 20, 0.068, 8);
  const toppings = [
    new Topping(new THREE.SphereGeometry(0.09, 12, 8).scale(1, 0.55, 1), matte(0.5), 120, 2.62, 0.58, -2, roll, 0.4, ["#f2a516", "#e6940c", "#f7b63a"]),
    new Topping(slice, new THREE.MeshPhysicalMaterial({ roughness: 0.38, clearcoat: 0.5 }), 64, 1.95, 0.68, 0.15, roll, 0.7, ["#6e2f0b", "#87400f", "#5a2408", "#a05218"]),
    new Topping(new THREE.SphereGeometry(0.075, 10, 8).scale(1, 0.4, 0.42), matte(0.7), 70, 2.5, 0.63, 0.7, roll, 0.5, ["#3e220a", "#5a3512"]),
    new Topping(leaf(), new THREE.MeshStandardMaterial({ roughness: 0.6, side: THREE.DoubleSide }), 13, 2.2, 0.78, 1.0, roll, 0.6, ["#1f6f36", "#17582a", "#2f8443"]),
  ];
  toppings.forEach((t) => pan.add(t.mesh));

  // The bowls
  const steel = new THREE.MeshStandardMaterial({ color: "#dfe5e8", metalness: 1, roughness: 0.2, side: THREE.DoubleSide });
  const bowls = ([[-3.75, -2.95, 1.08, "#d88700"], [-4.3, -0.2, 0.84, "#a32410"], [-3.45, 2.85, 1.14, "#f1ece0"]] as const).map(([x, z, r, fill]) => {
    const g = new THREE.Group(); g.position.set(x, 0, z); table.add(g);
    solid(lathe([[0, -0.12], [0.55 * r, -0.12], [0.86 * r, 0.22 * r], [r, 0.72 * r], [1.05 * r, 0.75 * r], [1.03 * r, 0.68 * r], [0.9 * r, 0.16 * r], [0.6 * r, -0.17], [0, -0.17]]), steel, g);
    const heap = disc(0.93 * r, 110, 46), p = heap.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const d = Math.hypot(p.getX(i), p.getZ(i)) / r;
      const lump = 0.05 * sin(p.getX(i) * 5.1 + r) * cos(p.getZ(i) * 4.3);
      p.setY(i, r * (0.46 + 0.62 * max(0, 1 - d) ** 0.9) + (d < 0.93 ? lump + (roll() - 0.5) * 0.034 : 0));
    }
    heap.computeVertexNormals();
    solid(heap, new THREE.MeshStandardMaterial({ color: fill, roughness: 1, envMapIntensity: 0.7 }), g);
    return g;
  });
  const pepper = chilli(), red = new THREE.MeshPhysicalMaterial({ color: "#c02414", roughness: 0.3, clearcoat: 0.9, clearcoatRoughness: 0.15 }), green = new THREE.MeshStandardMaterial({ color: "#4c7a32", roughness: 0.7 });
  const peppers = [[-1.0, 4.15, 0.35], [-0.25, 4.6, -0.25]].map(([x, z, turn]) => {
    const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = turn; table.add(g); solid(pepper, red, g);
    const stalk = solid(new THREE.CylinderGeometry(0.035, 0.06, 0.42, 10), green, g); stalk.rotation.z = 1.35; stalk.position.set(-1.16, 0.02, 0.17);
    return g;
  });

  function size() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    gl.setPixelRatio(min(devicePixelRatio, w > 700 ? 1.75 : 2)); gl.setSize(w, h, false);
    // The canvas covers the whole band, and the pan is aimed at its own place in the layout.
    const all = canvas.getBoundingClientRect(), box = spot.getBoundingClientRect();
    camera.aspect = box.width / box.height;
    camera.setViewOffset(box.width, box.height, all.left - box.left, all.top - box.top, all.width, all.height);
    if (still) draw();
  }
  function light() {
    const dark = night.matches;
    scene.environmentIntensity = dark ? 0.3 : 0.5; sun.intensity = dark ? 1.9 : 2.3; (floor.material as THREE.ShadowMaterial).opacity = dark ? 0.45 : 0.26;
    if (still) draw();
  }

  const aim = { x: 0, y: 0 }, now = { x: 0, y: 0, scroll: 0 };
  let time = still ? 99 : 0, last = 0, frame = 0, seen = true;
  function draw() {
    const s = now.scroll;
    table.rotation.set(now.y * 0.11 - s * 0.34, now.x * 0.2 + s * 0.5, 0);
    pan.position.y = s * 0.5;
    bowls.forEach((b, i) => { b.position.y = s * s * (1.2 + i * 0.7); b.rotation.z = -s * 0.22; });
    peppers.forEach((p, i) => { p.position.y = 0.02 + s * s * (1.6 + i); p.rotation.x = s * (1 + i); });
    toppings.forEach((t) => t.place(time, s));
    simmer(time);
    gl.render(scene, camera);
  }
  function tick(at: number) {
    frame = requestAnimationFrame(tick);
    const dt = min(0.12, (at - last) / 1000); last = at; time += dt;
    const ease = 1 - Math.exp(-dt * 6), rect = hero.getBoundingClientRect();
    now.x += (aim.x - now.x) * ease; now.y += (aim.y - now.y) * ease; now.scroll += (clamp(-rect.top / rect.height) - now.scroll) * ease;
    draw();
  }
  function run() {
    const go = seen && !document.hidden && !still;
    if (go && !frame) { last = performance.now(); frame = requestAnimationFrame(tick); }
    if (!go && frame) { cancelAnimationFrame(frame); frame = 0; }
  }
  const move = (e: PointerEvent) => { if (e.pointerType === "touch") return; const r = hero.getBoundingClientRect(); aim.x = clamp((e.clientX - r.left) / r.width) * 2 - 1; aim.y = clamp((e.clientY - r.top) / r.height) * 2 - 1; };
  const sizes = new ResizeObserver(size), sight = new IntersectionObserver(([e]) => { seen = e.isIntersecting; run(); });
  light(); size(); simmer(time);
  sizes.observe(canvas); sizes.observe(spot); sight.observe(hero);
  addEventListener("pointermove", move, { passive: true }); document.addEventListener("visibilitychange", run); night.addEventListener("change", light);

  return () => {
    cancelAnimationFrame(frame); sizes.disconnect(); sight.disconnect();
    removeEventListener("pointermove", move); document.removeEventListener("visibilitychange", run); night.removeEventListener("change", light);
    scene.traverse((o) => { if (o instanceof THREE.Mesh) { o.geometry.dispose(); (o.material as THREE.Material).dispose(); } });
    room.dispose(); studio.dispose(); gl.dispose();
  };
}
