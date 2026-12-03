/**
 * Shows one room from the poses the reader allows, with the reader's own
 * camera rules (src/app/room3d.ts): the field of view that keeps the picture's
 * width, the turn that keeps the view's edges inside `bounds`, and the dolly
 * towards a hotspot. The room is described by a JSON file named in `?room=`
 * (see README.md); its world is Gaussian splats (`splats`) or a textured mesh
 * (`mesh`), read as the reader reads it.
 *
 * For shots.py: `window.ready`, `window.pose(name, label?)` and `window.anchors`.
 */

import { SparkRenderer, SplatMesh } from "@sparkjsdev/spark";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { readMeshRoom } from "../../../src/app/glb.ts";

interface Room {
  name: string;
  splats?: string;
  mesh?: string;
  /** A mesh to cast the hotspots onto when the room brings no `anchors`. */
  collider?: string;
  fovY: number;
  pitch: number;
  crop: [number, number];
  aspect: [number, number];
  bounds?: [number, number];
  dolly?: number;
  hotspots: { label: string; rect: [number, number, number, number] }[];
  /** Hotspot centres in three.js axes. */
  anchors?: Record<string, [number, number, number]>;
}

type Pose = "head" | "right" | "left" | "dolly";

/** World files use OpenCV axes (y down, z forward); three.js has y up, z back. */
const OPENCV_TO_THREE = new THREE.Quaternion(1, 0, 0, 0);
const DOLLY = 0.12;
const SETTLE_FRAMES = 24;
/** How far the reader lets the view tilt up or down, in radians. */
const PITCH_RANGE = 0.35;

const params = new URLSearchParams(location.search);
const status = document.getElementById("status") as HTMLOutputElement;
const canvas = document.getElementById("c") as HTMLCanvasElement;
if (params.has("bare")) document.body.classList.add("bare");

const roomUrl = new URL(params.get("room") ?? "room.json", location.href);
const room = (await (await fetch(roomUrl)).json()) as Room;
/** A room's files are named relative to the room file. */
const file = (path: string) => new URL(path, roomUrl).href;
document.getElementById("name")!.textContent = room.name;

const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(room.fovY, 1, 0.01, 200);
const gltf = new GLTFLoader();

if (room.splats) {
  scene.add(new SparkRenderer({ renderer }));
  const splat = new SplatMesh({ url: file(room.splats) });
  splat.quaternion.copy(OPENCV_TO_THREE);
  scene.add(splat);
  await splat.initialized;
}
if (room.mesh) {
  const read = readMeshRoom(await (await fetch(file(room.mesh))).arrayBuffer());
  const texture = new THREE.Texture(await createImageBitmap(new Blob([read.image.bytes as BlobPart], { type: read.image.mime })));
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.flipY = false;
  texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
  texture.needsUpdate = true;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(read.positions, 3));
  geometry.setAttribute("uv", new THREE.BufferAttribute(read.uvs, 2));
  geometry.setIndex(new THREE.BufferAttribute(read.indices, 1));
  // The picture carries its own light: draw the texture as it is.
  const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ map: texture, side: THREE.DoubleSide }));
  mesh.quaternion.copy(OPENCV_TO_THREE);
  mesh.frustumCulled = false;
  scene.add(mesh);
}

const pictureAspect = (room.aspect[0] * (1 - 2 * room.crop[0])) / (room.aspect[1] * (1 - 2 * room.crop[1]));
const rad = THREE.MathUtils.degToRad;
const deg = THREE.MathUtils.radToDeg;

/** The picture's camera, for casting its hotspots. */
function pictureCamera(): THREE.PerspectiveCamera {
  const cam = new THREE.PerspectiveCamera(room.fovY, pictureAspect, 0.01, 200);
  cam.rotation.order = "YXZ";
  cam.rotation.x = rad(room.pitch);
  cam.updateMatrixWorld(true);
  return cam;
}

async function castAnchors(): Promise<Record<string, [number, number, number]>> {
  if (!room.collider) return {};
  const { scene: collider } = await gltf.loadAsync(file(room.collider));
  collider.quaternion.copy(OPENCV_TO_THREE);
  collider.updateMatrixWorld(true);
  collider.traverse((o) => {
    const m = o as THREE.Mesh<THREE.BufferGeometry, THREE.Material>;
    if (m.isMesh) m.material.side = THREE.DoubleSide;
  });
  const cam = pictureCamera();
  const ray = new THREE.Raycaster();
  const out: Record<string, [number, number, number]> = {};
  for (const { label, rect } of room.hotspots) {
    const [x, y, w, h] = rect;
    const u = ((x + w / 2) / 100 - room.crop[0]) / (1 - 2 * room.crop[0]);
    const v = ((y + h / 2) / 100 - room.crop[1]) / (1 - 2 * room.crop[1]);
    ray.setFromCamera(new THREE.Vector2(u * 2 - 1, 1 - v * 2), cam);
    const hit = ray.intersectObject(collider, true)[0];
    out[label] = (hit ? hit.point : ray.ray.at(2, new THREE.Vector3())).toArray();
  }
  return out;
}
const anchors = room.anchors ?? (await castAnchors());

let yaw = 0;
let pitch = 0;
let focus: THREE.Vector3 | null = null;

/** The turn allowed, in radians: the view's edges stay inside the room's bounds. */
function yawRange(): [number, number] {
  const half = deg(Math.atan(Math.tan(rad(camera.fov / 2)) * camera.aspect));
  const picture = deg(Math.atan(Math.tan(rad(room.fovY / 2)) * pictureAspect));
  const [right, left] = room.bounds ?? [-(picture + 10), picture + 10];
  const lo = right + half;
  const hi = left - half;
  return lo <= hi ? [rad(lo), rad(hi)] : [rad((lo + hi) / 2), rad((lo + hi) / 2)];
}

function resize(): void {
  const { clientWidth: w, clientHeight: h } = canvas;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  // A wider screen trims top and bottom rather than show more sideways.
  const halfTan = Math.tan(rad(room.fovY / 2)) * pictureAspect;
  camera.fov = Math.min(90, deg(2 * Math.atan(halfTan / camera.aspect)));
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(canvas);
resize();

const euler = new THREE.Euler(0, 0, 0, "YXZ");
const look = new THREE.Matrix4();
const up = new THREE.Vector3(0, 1, 0);
function draw(): void {
  const [lo, hi] = yawRange();
  yaw = THREE.MathUtils.clamp(yaw, lo, hi);
  if (focus) {
    camera.position.copy(focus).multiplyScalar(room.dolly ?? DOLLY);
    camera.quaternion.setFromRotationMatrix(look.lookAt(camera.position, focus, up));
  } else {
    camera.position.set(0, 0, 0);
    camera.quaternion.setFromEuler(euler.set(rad(room.pitch) + pitch, yaw, 0));
  }
  renderer.render(scene, camera);
  status.value = focus ? "dolly" : `yaw ${deg(yaw).toFixed(0)}° (allowed ${deg(lo).toFixed(0)}° to ${deg(hi).toFixed(0)}°)`;
}
renderer.setAnimationLoop(draw);

const frames = (n: number) =>
  new Promise<void>((done) => {
    let left = n;
    const tick = () => (--left <= 0 ? done() : requestAnimationFrame(tick));
    requestAnimationFrame(tick);
  });

/**
 * Take a pose and wait until the splats have sorted for it. `label` names the hotspot a dolly moves
 * towards; `tilt` is how far the view looks up (1) or down (−1) of what the reader allows.
 */
async function pose(name: Pose, label?: string, tilt = 0): Promise<string> {
  const [lo, hi] = yawRange();
  focus = null;
  pitch = tilt * PITCH_RANGE;
  if (name === "head") yaw = 0;
  if (name === "right") yaw = lo;
  if (name === "left") yaw = hi;
  if (name === "dolly") {
    const at = label ? anchors[label] : undefined;
    if (!at) throw new Error(`No hotspot "${label}" in ${room.name}.`);
    focus = new THREE.Vector3(...at);
  }
  await frames(SETTLE_FRAMES);
  return status.value;
}

for (const b of document.querySelectorAll<HTMLButtonElement>("button[data-pose]")) {
  b.addEventListener("click", () => void pose(b.dataset.pose as Pose));
}
for (const label of Object.keys(anchors)) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = `Dolly: ${label}`;
  b.addEventListener("click", () => void pose("dolly", label));
  status.before(b);
}

let drag: { id: number; x: number; y: number } | null = null;
canvas.addEventListener("pointerdown", (e) => {
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY };
  focus = null;
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener("pointermove", (e) => {
  if (!drag || e.pointerId !== drag.id) return;
  const k = rad(camera.fov) / canvas.clientHeight;
  yaw += (e.clientX - drag.x) * k;
  pitch = THREE.MathUtils.clamp(pitch + (e.clientY - drag.y) * k, -PITCH_RANGE, PITCH_RANGE);
  drag.x = e.clientX;
  drag.y = e.clientY;
});
const endDrag = (e: PointerEvent) => {
  if (drag && e.pointerId === drag.id) drag = null;
};
canvas.addEventListener("pointerup", endDrag);
canvas.addEventListener("pointercancel", endDrag);

await frames(SETTLE_FRAMES);
status.value = "ready";
Object.assign(window, { pose, anchors, ready: true });
