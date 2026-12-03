/**
 * The 3D room: a world's Gaussian splats (three.js + Spark) seen from the
 * camera that reproduces the scene's picture, turned by dragging or by key
 * within the world's bounds, with the hotspot buttons kept over their places.
 * Loaded only once the device has given a WebGL2 context: nothing else in the
 * reader imports the renderer.
 */

import { SparkRenderer, SplatMesh } from "@sparkjsdev/spark";
import * as THREE from "three";
import type { BakedRoom, ServedWorld } from "../contract.ts";
import type { Scene } from "../engine/scenes.ts";
import { keyTurn, qualityPlan } from "./rooms.ts";

/** Marble worlds use OpenCV axes (y down, z forward); three.js has y up, z back. */
const OPENCV_TO_THREE = new THREE.Quaternion(1, 0, 0, 0);
const PITCH_RANGE = 0.35;
/** How far the camera moves towards the thing being inspected, as a fraction of the way. */
const DOLLY = 0.12;

/** A world as one chapter shows it. */
export interface LoadedRoom {
  key: string;
  /** The world's scene as the playing chapter has it: its hotspots, and so its anchors, differ between chapters. */
  scene: Scene;
  world: ServedWorld;
  figures: THREE.Object3D[];
  anchors: Map<string, THREE.Vector3>;
}

/** A button of the page kept over a place in the room; one without a place is left where the page put it. */
export interface Placed {
  el: HTMLElement;
  at?: THREE.Vector3;
}

export interface Room3dOptions {
  canvas: HTMLCanvasElement;
  stage: HTMLElement;
  /** Whether the view may ease, sway and keep a drag's speed. */
  moves: () => boolean;
  /** A press on this target is not the start of a drag. */
  ignoresDrag: (target: HTMLElement) => boolean;
  onDrag: () => void;
  /** The system took the graphics context away. */
  onLost: () => void;
  /** A splat file's download moved: 0–1, or null while its size is unknown. */
  onProgress: (file: string, done: number | null) => void;
  /** Rooms stay at their light quality. */
  slow: boolean;
}

export type Room3d = ReturnType<typeof createRoom3d>;

export function createRoom3d(o: Room3dOptions) {
  const { canvas, stage } = o;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene3d = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(46, 1, 0.01, 200);
  scene3d.add(new SparkRenderer({ renderer }));

  /** A world's splats by its full file, shared by every chapter and scene that shows its room; `splat` is the best quality arrived so far. */
  interface Asset {
    splat: SplatMesh;
    dropped: boolean;
  }
  const assets = new Map<string, Promise<Asset>>();
  const loaded = new Map<string, Promise<LoadedRoom>>();
  const settled = new Set<string>();
  let current: LoadedRoom | null = null;
  let currentSplat: SplatMesh | null = null;
  let lost = false;

  /** Where the view is, easing towards where the reader has turned it (`aim`), which keeps a little of the drag's speed on release. */
  let yaw = 0;
  let pitch = 0;
  const aim = { yaw: 0, pitch: 0, yawSpeed: 0, pitchSpeed: 0 };

  function splatFrom(url: string, onProgress?: (done: number | null) => void): Promise<SplatMesh> {
    const splat = new SplatMesh({
      url,
      // Every event is a sign of life, also from a host that does not say how long the file is.
      onProgress: (e) => onProgress?.(e.lengthComputable && e.total ? e.loaded / e.total : null),
    });
    splat.quaternion.copy(OPENCV_TO_THREE);
    return splat.initialized.then(() => splat);
  }

  function loadAsset(world: ServedWorld): Promise<Asset> {
    let p = assets.get(world.splats);
    if (!p) {
      const plan = qualityPlan(world, o.slow);
      // A missing or broken light file must not cost the room: the full one is tried in its place, on any connection.
      const instead = plan.first === world.splats ? undefined : world.splats;
      o.onProgress(world.splats, null);
      p = (async () => {
        const first = await splatFrom(plan.first, (done) => o.onProgress(world.splats, done)).catch((e) => {
          if (!instead) throw e;
          return null;
        });
        const asset: Asset = { splat: first ?? (await splatFrom(instead!, (done) => o.onProgress(world.splats, done))), dropped: false };
        o.onProgress(world.splats, 1);
        if (first && plan.then) void sharpen(asset, plan.then);
        return asset;
      })();
      assets.set(world.splats, p);
    }
    return p;
  }

  /** Replace an asset's light splats with the full ones once they have arrived, on screen too. */
  async function sharpen(asset: Asset, url: string): Promise<void> {
    const full = await splatFrom(url).catch(() => null);
    if (!full) return;
    if (asset.dropped || lost) {
      full.dispose();
      return;
    }
    const light = asset.splat;
    asset.splat = full;
    if (currentSplat === light) {
      scene3d.remove(light);
      scene3d.add(full);
      currentSplat = full;
    }
    light.dispose();
  }

  /** A cut-out laid into the room on the quad the build placed for it: sharp where a world bakes a person in soft. */
  async function figure(f: BakedRoom["figures"][number]): Promise<THREE.Object3D> {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(f.corners.flat(), 3));
    geometry.setAttribute("uv", new THREE.Float32BufferAttribute([0, 1, 1, 1, 0, 0, 1, 0], 2));
    geometry.setIndex([0, 2, 1, 1, 2, 3]);
    const texture = await new THREE.TextureLoader().loadAsync(f.image);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
    const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ map: texture, transparent: true, depthTest: false, depthWrite: false, side: THREE.DoubleSide }));
    mesh.renderOrder = 10;
    return mesh;
  }

  function disposeFigure(f: THREE.Object3D): void {
    const mesh = f as THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>;
    mesh.geometry.dispose();
    mesh.material.map?.dispose();
    mesh.material.dispose();
  }

  /** Width over height of the trimmed picture the world was generated from. */
  function pictureAspect(scene: Scene, world: ServedWorld): number {
    const [w, h] = scene.aspect;
    return (w * (1 - 2 * world.crop[0])) / (h * (1 - 2 * world.crop[1]));
  }

  /**
   * The vertical field of view that keeps the picture's whole width in view on a
   * narrower stage (capped, so a phone in portrait looks around instead of warping).
   */
  function fovFor(l: LoadedRoom, aspect: number): number {
    // The picture's width is what the world knows: a wider screen trims top and bottom rather than show more sideways.
    const halfTan = Math.tan(THREE.MathUtils.degToRad(l.world.fovY / 2)) * pictureAspect(l.scene, l.world);
    return Math.min(90, THREE.MathUtils.radToDeg(2 * Math.atan(halfTan / aspect)));
  }

  /** The turn allowed now, in radians: the view's edges stay inside the world's bounds. */
  function yawRange(l: LoadedRoom): [number, number] {
    const half = THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.aspect));
    const picture = THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(l.world.fovY / 2)) * pictureAspect(l.scene, l.world)));
    const [right, left] = l.world.bounds ?? [-(picture + 10), picture + 10];
    // A world clean all the way round turns freely.
    if (left - right >= 360) return [-Infinity, Infinity];
    const lo = right + half;
    const hi = left - half;
    const deg = lo <= hi ? [lo, hi] : [(lo + hi) / 2, (lo + hi) / 2];
    return [THREE.MathUtils.degToRad(deg[0]), THREE.MathUtils.degToRad(deg[1])];
  }

  function resize(): void {
    const { clientWidth: w, clientHeight: h } = stage;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = current ? fovFor(current, camera.aspect) : 46;
    camera.updateProjectionMatrix();
    if (current) {
      const [lo, hi] = yawRange(current);
      yaw = THREE.MathUtils.clamp(yaw, lo, hi);
      aim.yaw = THREE.MathUtils.clamp(aim.yaw, lo, hi);
    }
  }
  new ResizeObserver(resize).observe(stage);

  /** The object being inspected: the camera moves part of the way towards it and turns to face it. */
  let focus: THREE.Vector3 | null = null;
  const lastFocus = new THREE.Vector3();
  let focusAmount = 0;
  const baseQ = new THREE.Quaternion();
  const lookQ = new THREE.Quaternion();
  const euler = new THREE.Euler(0, 0, 0, "YXZ");
  const look = new THREE.Matrix4();
  const eye = new THREE.Vector3();
  const origin = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);

  let shown: Placed[] = [];
  const projected = new THREE.Vector3();
  let drag: { id: number; x: number; y: number; at: number } | null = null;
  let last = performance.now();

  function frame(now: number): void {
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    if (current && !lost) {
      focusAmount = THREE.MathUtils.clamp(focusAmount + (focus ? dt : -dt) * 1.4, 0, 1);
      if (focus) lastFocus.copy(focus);
      const t = focusAmount * focusAmount * (3 - 2 * focusAmount);
      turn(current, dt);
      // A breath of movement while nothing is touched, so the room is a place and not a photograph.
      const sway = !o.moves() || drag ? 0 : Math.sin(now / 2600) * 0.004;
      euler.set(THREE.MathUtils.degToRad(current.world.pitch) + pitch + sway * 0.5, yaw + sway, 0);
      baseQ.setFromEuler(euler);
      origin.fromArray(current.world.camera ?? [0, 0, 0]);
      eye.copy(lastFocus).sub(origin).multiplyScalar((current.world.dolly ?? DOLLY) * t).add(origin);
      look.lookAt(eye, lastFocus, up);
      lookQ.setFromRotationMatrix(look);
      camera.position.copy(eye);
      camera.quaternion.copy(baseQ).slerp(lookQ, t);
      renderer.render(scene3d, camera);
      const { clientWidth: w, clientHeight: h } = stage;
      for (const s of shown) {
        if (!s.at) continue;
        projected.copy(s.at).project(camera);
        const visible = projected.z < 1 && Math.abs(projected.x) < 1.02 && Math.abs(projected.y) < 1.02;
        // Out of view it stays a button a key can reach, at the edge it lies beyond; focusing it turns the view to it.
        s.el.classList.toggle("away", !visible);
        const x = projected.z < 1 ? projected.x : -Math.sign(projected.x || 1);
        s.el.style.left = `${((THREE.MathUtils.clamp(x, -1, 1) + 1) / 2) * w}px`;
        s.el.style.top = `${((1 - THREE.MathUtils.clamp(projected.y, -1, 1)) / 2) * h}px`;
      }
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  /** Ease the view towards where it was turned, within the part of the room the picture showed. */
  function turn(l: LoadedRoom, dt: number): void {
    const [lo, hi] = yawRange(l);
    const moves = o.moves();
    if (!drag && moves) {
      // The drag's last speed carries on and dies away.
      aim.yaw += aim.yawSpeed * dt;
      aim.pitch += aim.pitchSpeed * dt;
      const fade = Math.exp(-dt * 8);
      aim.yawSpeed *= fade;
      aim.pitchSpeed *= fade;
    }
    aim.yaw = THREE.MathUtils.clamp(aim.yaw, lo, hi);
    aim.pitch = THREE.MathUtils.clamp(aim.pitch, -PITCH_RANGE, PITCH_RANGE);
    const ease = moves ? 1 - Math.exp(-dt * 16) : 1;
    yaw += (aim.yaw - yaw) * ease;
    pitch += (aim.pitch - pitch) * ease;
  }

  // Drag to look around. The pointer is captured, so a drag that leaves the window or is taken over by the system still ends.
  stage.addEventListener("pointerdown", (e) => {
    if (o.ignoresDrag(e.target as HTMLElement) || !current || focus) return;
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, at: performance.now() };
    aim.yawSpeed = aim.pitchSpeed = 0;
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id || !current) return;
    const k = THREE.MathUtils.degToRad(camera.fov) / stage.clientHeight;
    const [dx, dy] = [(e.clientX - drag.x) * k, (e.clientY - drag.y) * k];
    const dt = Math.max(0.008, (performance.now() - drag.at) / 1000);
    aim.yaw += dx;
    aim.pitch += dy;
    // Blend towards this move's speed: one jittery sample must not fling the view.
    aim.yawSpeed = aim.yawSpeed * 0.6 + (dx / dt) * 0.4;
    aim.pitchSpeed = aim.pitchSpeed * 0.6 + (dy / dt) * 0.4;
    drag.x = e.clientX;
    drag.y = e.clientY;
    drag.at = performance.now();
    o.onDrag();
  });
  const endDrag = (e: PointerEvent) => {
    if (!drag || e.pointerId !== drag.id) return;
    // A pointer held still before letting go throws nothing.
    if (e.type === "pointercancel" || performance.now() - drag.at > 80) aim.yawSpeed = aim.pitchSpeed = 0;
    drag = null;
  };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
  stage.addEventListener("lostpointercapture", endDrag);

  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    lost = true;
    // What the renderer was still reading back goes with the context and rejects with nothing: not an error of the page.
    const dropped = (ev: PromiseRejectionEvent) => {
      if (ev.reason === undefined) ev.preventDefault();
    };
    addEventListener("unhandledrejection", dropped);
    setTimeout(() => removeEventListener("unhandledrejection", dropped), 5000);
    o.onLost();
  });

  return {
    /** Whether `key`'s room is downloaded and can be shown at once. */
    ready: (key: string) => settled.has(key),

    /** A chapter's scene in its world, downloaded once and shared with whoever asks again. */
    load(key: string, world: ServedWorld, scene: Scene, room: BakedRoom): Promise<LoadedRoom> {
      let p = loaded.get(key);
      if (!p) {
        p = (async () => {
          const [, figures] = await Promise.all([loadAsset(world), Promise.all(room.figures.map(figure))]);
          settled.add(key);
          return { key, scene, world, figures, anchors: new Map(Object.entries(room.anchors).map(([label, at]) => [label, new THREE.Vector3(...at)])) };
        })();
        // A failed download is not kept: the next visit to the room tries again.
        p.catch(() => {
          loaded.delete(key);
          assets.delete(world.splats);
        });
        loaded.set(key, p);
      }
      return p;
    },

    /** Put a room on screen, taking out the one there before; null empties the stage. */
    async place(next: LoadedRoom | null): Promise<void> {
      if (current === next) return;
      if (current) scene3d.remove(...current.figures);
      if (currentSplat) scene3d.remove(currentSplat);
      currentSplat = next ? (await loadAsset(next.world)).splat : null;
      if (next && currentSplat) scene3d.add(currentSplat, ...next.figures);
      current = next;
      yaw = pitch = aim.yaw = aim.pitch = aim.yawSpeed = aim.pitchSpeed = 0;
      focus = null;
      focusAmount = 0;
      if (next) resize();
    },

    /** Free every world whose splats are not among `files` (and not on screen). */
    keepOnly(files: ReadonlySet<string>): void {
      for (const [file, p] of assets) {
        if (files.has(file) || current?.world.splats === file) continue;
        assets.delete(file);
        for (const [key, l] of loaded) {
          void l
            .then((room) => {
              if (room.world.splats !== file || loaded.get(key) !== l) return;
              loaded.delete(key);
              settled.delete(key);
              room.figures.forEach(disposeFigure);
            })
            .catch(() => undefined);
        }
        void p
          .then((asset) => {
            asset.dropped = true;
            asset.splat.dispose();
          })
          .catch(() => undefined);
      }
    },

    /** The buttons to keep over their places in the room on screen. */
    show(placed: Placed[]): void {
      shown = placed;
    },

    /** Move towards a thing and face it, or step back with null. */
    inspect(at: THREE.Vector3 | null): void {
      focus = at;
    },

    inspecting: () => focus !== null,

    /** Turn the view so a place in the room is on screen, as far as the room's bounds allow. */
    turnTo(at: THREE.Vector3): void {
      if (!current) return;
      origin.fromArray(current.world.camera ?? [0, 0, 0]);
      const [lo, hi] = yawRange(current);
      aim.yaw = THREE.MathUtils.clamp(Math.atan2(origin.x - at.x, origin.z - at.z), lo, hi);
      aim.yawSpeed = aim.pitchSpeed = 0;
    },

    /** An arrow key's turn; false for any other key, or with no room on screen. */
    key(key: string): boolean {
      if (!current || focus) return false;
      const to = keyTurn(key, aim, yawRange(current), PITCH_RANGE);
      if (!to) return false;
      aim.yaw = to.yaw;
      aim.pitch = to.pitch;
      aim.yawSpeed = aim.pitchSpeed = 0;
      return true;
    },
  };
}
