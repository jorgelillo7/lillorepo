/**
 * Bakes a series' rooms at build: reads each world's collider mesh from disk,
 * casts the hotspots and cut-outs of every chapter's scenes onto it, and
 * returns their places. A collider (1–10 MB a room) is never served; a room
 * drawn from a mesh is cast onto that mesh.
 */

import { readFileSync } from "node:fs";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { readMeshRoom } from "../src/app/glb.ts";
import type { BakedRoom, ChapterData } from "../src/contract.ts";
import { colliderPath, type WorldSource } from "./worlds.ts";
import { bakeRoom, OPENCV_TO_THREE } from "./room-geometry.ts";

const colliders = new Map<string, Promise<THREE.Object3D>>();

/** A mesh room's surface, seen from either side: its picture is not needed to cast onto it. */
function meshRoom(file: ArrayBuffer): THREE.Object3D {
  const room = readMeshRoom(file);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(room.positions, 3));
  geometry.setIndex(new THREE.BufferAttribute(room.indices, 1));
  return new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
}

/**
 * A collider, parsed once per file and turned into the page's axes. `drawn` says the file is the
 * mesh the room is drawn from, which embeds a picture a loader could not decode here.
 */
function loadCollider(file: string, drawn: boolean): Promise<THREE.Object3D> {
  let p = colliders.get(file);
  if (!p) {
    const bytes = readFileSync(file);
    const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
    p = (drawn ? Promise.resolve(meshRoom(buffer)) : new GLTFLoader().parseAsync(buffer, "").then((gltf) => gltf.scene as THREE.Object3D)).then((collider) => {
      collider.quaternion.copy(OPENCV_TO_THREE);
      collider.updateMatrixWorld(true);
      return collider;
    });
    colliders.set(file, p);
  }
  return p;
}

/**
 * The baked rooms of every chapter, keyed `chapter/scene`, for the scenes that have a world.
 * `file` resolves a path of worlds.json on disk; `image` gives a cut-out's served name.
 */
export async function bakeRooms(
  chapters: { id: string; data: ChapterData }[],
  worlds: Record<string, WorldSource>,
  file: (path: string) => string,
  image: (path: string) => string,
): Promise<Record<string, BakedRoom>> {
  const rooms: Record<string, BakedRoom> = {};
  for (const { id, data } of chapters) {
    for (const [sceneId, scene] of Object.entries(data.scenes?.scenes ?? {})) {
      const world = worlds[sceneId];
      if (!world) continue;
      const collider = colliderPath(world)!;
      rooms[`${id}/${sceneId}`] = bakeRoom(world, scene, await loadCollider(file(collider), collider === world.mesh), image);
    }
  }
  return rooms;
}
