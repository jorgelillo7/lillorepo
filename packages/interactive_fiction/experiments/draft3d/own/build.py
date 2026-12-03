"""Build a room from its views: Gaussian splats, a textured mesh, the hotspots' places.

    python3 build.py --scene SCENE.json --name NAME VIEW.json [VIEW.json ...]
                     [--out DIR] [--splats N] [--mesh-step DEGREES]
                     [--atlas-step DEGREES]

The views (view.py) come in order of trust: the first is the scene's own
trimmed picture, the ones after widen it. Where two overlap, the earlier one
wins and they blend at its edge. Each needs its depth (depth.py); a later
view's depth is scaled to agree with the earlier ones where they overlap. A
view's `behind` picture is what shows when the camera moves and a thing
uncovers the wall behind it. The room stops a little past the scene's
`bounds`: nothing further can come into view.

SCENE.json holds the scene's `fovY`, `pitch`, `aspect`, `crop`, `bounds` and
`hotspots`, as worlds.json and the scene file give them.

DIR defaults to `<worlds>/NAME/`, where `<worlds>` is the environment variable
IF_WORLDS_DIR or, without it, the folder
`…/game-assets/interactive-fiction/own-worlds` of the Google Drive synced on
this Mac: world files are large and derive from the author's art, so they
live outside the repository.

Writes into DIR: NAME.spz and NAME.glb (the world, in the axes of the draft's
other worlds, the camera at the origin), NAME-atlas.jpg (every view merged, to
look at), and NAME-splats.json and NAME-mesh.json, room files for
compare.html. No camera is fitted: the hotspots are cast through the depth the
room was built from.
"""

import argparse
import json
import os
import struct
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import spz
from view import View, angles, bilinear, direction

EDGE = 0.04
"""Neighbouring depths further apart than this fraction belong to two surfaces."""
SPLAT_SIGMA = 0.5
"""A splat's standard deviation, as a fraction of the gap to its neighbours."""
MAX_GROW = 1.8
"""How many times wider a splat on a surface seen at a slant may be."""
BEHIND_MARGIN = 0.06
"""The picture without furniture is used where it is this fraction deeper or more."""
BEHIND_GAP = 0.02
"""What lies behind is kept at least this fraction further than what is in front."""
DOLLY_MARGIN = 14.0
"""Degrees past the scene's bounds that a camera turned to a hotspot still sees."""
MAX_TEXTURE = 8192

DRIVE_WORLDS = "Mi unidad/Proyectos personales/backups/game-assets/interactive-fiction"

Mesh = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]


def worlds_dir() -> Path:
    """Where built worlds go: IF_WORLDS_DIR, else `own-worlds` in the synced Drive."""
    if os.environ.get("IF_WORLDS_DIR"):
        return Path(os.environ["IF_WORLDS_DIR"])
    drives = (Path.home() / "Library/CloudStorage").glob(
        f"GoogleDrive-*/{DRIVE_WORLDS}"
    )
    found = sorted(d for d in drives if d.is_dir())
    if not found:
        raise SystemExit(
            "Set IF_WORLDS_DIR or pass --out: no synced Drive folder found."
        )
    return found[0] / "own-worlds"


@dataclass
class Atlas:
    """Every view merged on a grid of angles.

    Column 0 is the leftmost longitude, row 0 the highest latitude; `distance`
    is metres from the camera, 0 where no view reaches.
    """

    colour: np.ndarray
    distance: np.ndarray
    lon_left: float
    lat_top: float
    step: float

    def pixel(self, lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return (self.lon_left - lon) / self.step, (self.lat_top - lat) / self.step

    def nearest(
        self, lon: np.ndarray, lat: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        """Row and column of the grid cell nearest each direction."""
        h, w = self.distance.shape
        col, row = self.pixel(lon, lat)
        row = np.clip(np.round(row).astype(int), 0, h - 1)
        return row, np.clip(np.round(col).astype(int), 0, w - 1)

    def grid(self) -> tuple[np.ndarray, np.ndarray]:
        h, w = self.distance.shape
        lon = self.lon_left - np.arange(w) * self.step
        lon, lat = np.meshgrid(lon, self.lat_top - np.arange(h) * self.step)
        return lon, lat

    def torn(self) -> np.ndarray:
        """Where two surfaces meet: cells with a much nearer or further neighbour."""
        kernel = np.ones((3, 3), np.uint8)
        low, high = cv2.erode(self.distance, kernel), cv2.dilate(self.distance, kernel)
        return (high - low) > EDGE * np.maximum(low, 1e-3)

    def normals(self) -> np.ndarray:
        """The unit normal of the surface in each cell, in room axes."""
        points = direction(*self.grid()) * self.distance[..., None]
        normal = np.cross(np.gradient(points, axis=1), np.gradient(points, axis=0))
        length = np.linalg.norm(normal, axis=-1, keepdims=True)
        return (normal / np.maximum(length, 1e-9)).astype(np.float32)


def snap_edges(depth: np.ndarray) -> np.ndarray:
    """Depth with the pixels that float between two surfaces moved onto the nearer one.

    0 where the picture has no depth.
    """
    kernel = np.ones((3, 3), np.uint8)
    finite = np.where(np.isfinite(depth), depth, 0).astype(np.float32)
    low, high = cv2.erode(finite, kernel), cv2.dilate(finite, kernel)
    torn = (high - low) > EDGE * np.maximum(low, 1e-3)
    return np.where(torn, np.where(finite - low < high - finite, low, high), finite)


def agree(
    distance: np.ndarray, reference: np.ndarray, both: np.ndarray, step: float
) -> np.ndarray:
    """`distance` scaled to match `reference` where `both` holds.

    The factor varies smoothly from place to place, and settles on its median
    far from where the two can be compared.
    """
    overall = float(np.median(reference[both] / distance[both]))
    shrink = 1 / 8

    def small(a: np.ndarray) -> np.ndarray:
        a = a.astype(np.float32)
        return cv2.resize(a, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA)

    sigma = np.radians(3) / step * shrink
    ratio = small(np.where(both, reference / np.maximum(distance, 1e-6), 0))
    weight = cv2.GaussianBlur(small(both), (0, 0), sigma)
    field = (cv2.GaussianBlur(ratio, (0, 0), sigma) + 1e-4 * overall) / (weight + 1e-4)
    h, w = distance.shape
    return distance * cv2.resize(field, (w, h), interpolation=cv2.INTER_LINEAR)


def seen(
    view: View, directions: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """What a view shows along room directions.

    Colour (0–1), distance in metres (0 where it has none) and trust (0–1).
    """
    if view.depth is None:
        raise ValueError(f"{view.picture.name} has no depth: run depth.py on its view.")
    picture = view.colour()
    h, w = picture.shape[:2]
    u, v, inside = view.project(directions, (w, h))
    colour = bilinear(picture, u, v).astype(np.float32) / 255
    depth = snap_edges(np.load(view.depth)["depth"])
    row = np.clip(np.round(v).astype(int), 0, h - 1)
    col = np.clip(np.round(u).astype(int), 0, w - 1)
    forward = (directions @ view.rotation())[..., 2]
    distance = np.where(inside, depth[row, col] / np.where(inside, forward, 1), 0)
    trust = np.where(inside & (distance > 0), view.trust(u, v, (w, h)), 0)
    return colour, distance.astype(np.float32), trust.astype(np.float32)


def merge(
    views: list[View], step: float, turn: tuple[float, float] | None
) -> tuple[Atlas, Atlas | None]:
    """The views as one atlas, and the atlas of what lies behind their furniture.

    `turn` keeps only the longitudes, in radians, between its two ends. The
    second atlas is None when no view has a `behind` picture.
    """
    corners = []
    for view in views:
        h, w = cv2.imread(str(view.picture)).shape[:2]
        us, vs = np.meshgrid(np.linspace(0, w - 1, 80), np.linspace(0, h - 1, 80))
        corners.append(np.stack(angles(view.directions(us, vs, (w, h)))))
    lon, lat = np.concatenate(corners, axis=1).reshape(2, -1)
    right, left_end = float(lon.min()), float(lon.max())
    if turn:
        right, left_end = max(right, turn[0]), min(left_end, turn[1])
    rows = int((lat.max() - lat.min()) / step) + 1
    shape = (rows, int((left_end - right) / step) + 1)
    colour = np.zeros((*shape, 3), np.float32)
    atlas = Atlas(colour, np.zeros(shape, np.float32), left_end, float(lat.max()), step)
    directions = direction(*atlas.grid())

    left = np.ones(shape, np.float32)
    behind: Atlas | None = None
    for view in views:
        colour, distance, trust = seen(view, directions)
        both = (trust > 0.5) & (left < 0.5)
        if both.any():
            before = atlas.distance / np.maximum(1 - left, 1e-6)
            factor = np.median(before[both] / distance[both])
            name = view.picture.name
            print(
                f"  {name}: depth scaled by about {factor:.2f} to agree with the rest"
            )
            distance = agree(distance, before, both, step)
        share = left * trust
        atlas.colour += share[..., None] * colour
        atlas.distance += share * distance
        left -= share
        if view.behind:
            far_colour, far_distance, far_trust = seen(view.behind, directions)
            unchanged = (far_trust > 0) & (trust > 0)
            unchanged &= np.abs(far_colour - colour).max(axis=-1) < 0.04
            far_distance = agree(far_distance, distance, unchanged, step)
            far_distance = np.where(far_trust > 0, far_distance, 0)
            behind = Atlas(far_colour, far_distance, left_end, atlas.lat_top, step)
    covered = np.maximum(1 - left, 1e-6)
    reached = covered > 0.02
    atlas.colour = np.where(reached[..., None], atlas.colour / covered[..., None], 0)
    atlas.distance = np.where(reached, atlas.distance / covered, 0)
    if behind is not None:
        further = np.maximum(behind.distance, (1 + BEHIND_GAP) * atlas.distance)
        behind.distance = np.where(behind.distance > 0, further, 0)
    return atlas, behind


def even_rays(atlas: Atlas, step: float) -> tuple[np.ndarray, np.ndarray]:
    """Directions `step` radians apart both ways over the atlas.

    Alternate rows are offset by half a step.
    """
    h, w = atlas.distance.shape
    lon_right = atlas.lon_left - w * atlas.step
    lat_bottom = atlas.lat_top - h * atlas.step
    lons, lats = [], []
    for i, lat in enumerate(np.arange(atlas.lat_top, lat_bottom, -step)):
        across = step / max(np.cos(lat), 0.2)
        row = np.arange(atlas.lon_left - (i % 2) * across / 2, lon_right, -across)
        lons.append(row)
        lats.append(np.full_like(row, lat))
    return np.concatenate(lons), np.concatenate(lats)


def balls(
    rays: np.ndarray, normals: np.ndarray, radius: np.ndarray, flat: np.ndarray
) -> np.ndarray:
    """The radius of each splat: `radius`, and more on a surface seen at a slant.

    A slanted surface's splats lie further apart than the camera's rays, and
    the gaps open when the camera moves towards it. Where `flat` is false (an
    outline, where the surface's direction is unknown) the radius stays.
    """
    facing = np.abs((rays * normals).sum(axis=1, keepdims=True))
    grow = np.minimum(1 / np.sqrt(np.maximum(facing, 1e-3)), MAX_GROW)
    return (radius * np.where(flat[:, None], grow, 1)).astype(np.float32)


def splats_for(atlas: Atlas, behind: Atlas | None, target: int) -> spz.Splats:
    """About `target` splats spread evenly over the atlas, as wide as their gaps."""
    h, w = atlas.distance.shape
    layers = [(atlas, atlas.normals(), ~atlas.torn())]
    if behind is not None:
        layers.append((behind, behind.normals(), ~behind.torn()))
    step = np.sqrt(np.count_nonzero(atlas.distance) * atlas.step**2 / target)
    for _ in range(4):
        shrink = min(1.0, atlas.step / step)
        size = (max(1, round(w * shrink)), max(1, round(h * shrink)))
        lon, lat = even_rays(atlas, step)
        row, col = atlas.nearest(lon, lat)
        u, v = atlas.pixel(lon, lat)
        rays = direction(lon, lat)
        front = atlas.distance[row, col]
        parts = []
        for layer, normals, flat in layers:
            distance = layer.distance[row, col]
            keep = (front > 0) & (distance > 0)
            if layer is not atlas:
                keep &= distance > (1 + BEHIND_MARGIN) * front
            small = cv2.resize(layer.colour, size, interpolation=cv2.INTER_AREA)
            su, sv = (u[keep] + 0.5) * shrink - 0.5, (v[keep] + 0.5) * shrink - 0.5
            at = (row[keep], col[keep])
            radius = distance[keep, None] * step * SPLAT_SIGMA
            radius = balls(rays[keep], normals[at], radius, flat[at])
            points = rays[keep] * distance[keep, None]
            parts.append((points, bilinear(small, su, sv), radius))
        count = sum(len(part[0]) for part in parts)
        if abs(count / target - 1) < 0.02:
            break
        step *= np.sqrt(count / target)
    positions, colours, radius = (np.concatenate(c) for c in zip(*parts))
    return spz.Splats(
        positions=positions.astype(np.float32),
        colours=colours,
        opacities=np.ones(count, np.float32),
        scales=np.repeat(radius, 3, axis=1),
        rotations=np.tile(np.array([0, 0, 0, 1], np.float32), (count, 1)),
    )


def mesh_for(atlas: Atlas, step: float) -> Mesh:
    """A grid of triangles over the atlas, `step` radians apart.

    Positions, texture coordinates, indices and the texture. One sheet: where
    a thing stands before a wall, the sheet stretches from one to the other.
    """
    h, w = atlas.distance.shape
    lon, lat = np.meshgrid(
        np.arange(atlas.lon_left, atlas.lon_left - w * atlas.step, -step),
        np.arange(atlas.lat_top, atlas.lat_top - h * atlas.step, -step),
    )
    distance = atlas.distance[atlas.nearest(lon, lat)]
    points = direction(lon, lat) * distance[..., None]
    index = np.arange(lon.size).reshape(lon.shape)
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, :-1], index[1:, 1:]
    upper = np.stack([a, c, b], axis=-1).reshape(-1, 3)
    lower = np.stack([b, c, d], axis=-1).reshape(-1, 3)
    triangles = np.concatenate([upper, lower])
    triangles = triangles[(distance.ravel()[triangles] > 0).all(axis=1)]
    used = np.unique(triangles)
    renumber = np.zeros(lon.size, np.uint32)
    renumber[used] = np.arange(len(used))
    u, v = atlas.pixel(lon, lat)
    uv = np.stack([(u + 0.5) / w, (v + 0.5) / h], axis=-1).reshape(-1, 2)
    shrink = min(1.0, MAX_TEXTURE / w)
    size = (round(w * shrink), round(h * shrink))
    picture = (atlas.colour * 255).astype(np.uint8)
    texture = cv2.resize(picture, size, interpolation=cv2.INTER_AREA)
    positions = points.reshape(-1, 3)[used].astype(np.float32)
    return positions, uv[used].astype(np.float32), renumber[triangles], texture


def write_glb(path: Path, mesh: Mesh, quality: int = 88) -> int:
    """Write an unlit textured mesh as binary glTF; returns the file's size in bytes."""
    positions, uv, indices, texture = mesh
    chunks: list[bytes] = []
    views: list[dict] = []

    def add(data: bytes, target: int | None = None) -> int:
        offset = sum(len(c) for c in chunks)
        chunks.append(data + b"\0" * (-len(data) % 4))
        view = {"buffer": 0, "byteOffset": offset, "byteLength": len(data)}
        views.append({**view, "target": target} if target else view)
        return len(views) - 1

    float32, uint32, vertices, elements = 5126, 5125, 34962, 34963
    accessors = [
        {
            "bufferView": add(positions.tobytes(), vertices),
            "componentType": float32,
            "count": len(positions),
            "type": "VEC3",
            "min": positions.min(axis=0).tolist(),
            "max": positions.max(axis=0).tolist(),
        },
        {
            "bufferView": add(uv.tobytes(), vertices),
            "componentType": float32,
            "count": len(uv),
            "type": "VEC2",
        },
        {
            "bufferView": add(indices.astype(np.uint32).tobytes(), elements),
            "componentType": uint32,
            "count": indices.size,
            "type": "SCALAR",
        },
    ]
    bgr = cv2.cvtColor(texture, cv2.COLOR_RGB2BGR)
    jpeg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])[1]
    image = {"bufferView": add(jpeg.tobytes()), "mimeType": "image/jpeg"}
    binary = b"".join(chunks)
    linear, mipmapped, clamp = 9729, 9987, 33071
    primitive = {
        "attributes": {"POSITION": 0, "TEXCOORD_0": 1},
        "indices": 2,
        "material": 0,
    }
    material = {
        "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}},
        "doubleSided": True,
        "extensions": {"KHR_materials_unlit": {}},
    }
    sampler = {
        "magFilter": linear,
        "minFilter": mipmapped,
        "wrapS": clamp,
        "wrapT": clamp,
    }
    document = {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [primitive]}],
        "materials": [material],
        "textures": [{"source": 0, "sampler": 0}],
        "samplers": [sampler],
        "images": [image],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(binary)}],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(binary)
    header = struct.pack("<III", 0x46546C67, 2, total)
    json_chunk = struct.pack("<II", len(text), 0x4E4F534A) + text
    path.write_bytes(
        header + json_chunk + struct.pack("<II", len(binary), 0x004E4942) + binary
    )
    return total


def anchors_for(atlas: Atlas, front: View, scene: dict) -> dict[str, list[float]]:
    """Each hotspot's centre in three.js axes.

    Its ray from the camera, as deep as the middle of its rectangle mostly is:
    one ray alone could slip between a bed's rails onto the wall.
    """
    h, w = cv2.imread(str(front.picture)).shape[:2]
    crop_x, crop_y = scene["crop"]

    def rays(x_pct: np.ndarray, y_pct: np.ndarray) -> np.ndarray:
        u = (x_pct / 100 - crop_x) / (1 - 2 * crop_x) * (w - 1)
        v = (y_pct / 100 - crop_y) / (1 - 2 * crop_y) * (h - 1)
        return front.directions(u, v, (w, h))

    anchors = {}
    for spot in scene["hotspots"]:
        x, y, rw, rh = spot["rect"]
        xs = np.linspace(x + rw * 0.3, x + rw * 0.7, 24)
        ys = np.linspace(y + rh * 0.3, y + rh * 0.7, 24)
        patch = atlas.distance[atlas.nearest(*angles(rays(*np.meshgrid(xs, ys))))]
        depth = float(np.median(patch[patch > 0]))
        point = rays(np.array(x + rw / 2), np.array(y + rh / 2)) * depth
        px, py, pz = (round(float(c), 4) for c in point)
        anchors[spot["label"]] = [px, -py, -pz]
    return anchors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("views", type=Path, nargs="+")
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--splats", type=int, default=1_500_000)
    parser.add_argument("--mesh-step", type=float, default=0.3)
    parser.add_argument("--atlas-step", type=float, default=0.045)
    args = parser.parse_args()
    args.out = args.out or worlds_dir() / args.name

    start = time.monotonic()
    scene = json.loads(args.scene.read_text())
    views = [View.read(p) for p in args.views]
    args.out.mkdir(parents=True, exist_ok=True)
    turn = None
    if scene.get("bounds"):
        right, left = scene["bounds"]
        turn = (np.radians(right - DOLLY_MARGIN), np.radians(left + DOLLY_MARGIN))
    atlas, behind = merge(views, float(np.radians(args.atlas_step)), turn)
    picture = cv2.cvtColor((atlas.colour * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(args.out / f"{args.name}-atlas.jpg"), picture)

    splats = splats_for(atlas, behind, args.splats)
    splat_bytes = spz.write(args.out / f"{args.name}.spz", splats)
    mesh = mesh_for(atlas, float(np.radians(args.mesh_step)))
    mesh_bytes = write_glb(args.out / f"{args.name}.glb", mesh)

    keys = ("fovY", "pitch", "crop", "aspect", "bounds", "hotspots")
    room = {key: scene.get(key) for key in keys}
    room["anchors"] = anchors_for(atlas, views[0], scene)
    for kind, file in (("splats", f"{args.name}.spz"), ("mesh", f"{args.name}.glb")):
        described = {"name": f"{args.name} ({kind})", kind: file, **room}
        text = json.dumps(described, indent=1, ensure_ascii=False)
        (args.out / f"{args.name}-{kind}.json").write_text(text)
    lon = np.degrees(atlas.grid()[0][atlas.distance > 0])
    mib = 2**20
    print(
        f"{args.name}: {len(splats):,} splats {splat_bytes / mib:.1f} MiB,"
        f" mesh {len(mesh[2]):,} triangles {mesh_bytes / mib:.1f} MiB"
    )
    print(f"  in {args.out}")
    print(
        f"  covers {lon.min():.0f}° to {lon.max():.0f}° (right negative),"
        f" built in {time.monotonic() - start:.0f} s"
    )


if __name__ == "__main__":
    main()
