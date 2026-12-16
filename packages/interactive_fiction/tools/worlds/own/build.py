"""Build a room from its views: a textured mesh, its hotspots, splats if asked.

    python3 build.py --scene SCENE.json --name NAME VIEW.json [VIEW.json ...]
                     [--out DIR] [--splats N] [--mesh-step DEGREES]
                     [--atlas-step DEGREES]

The views (view.py) come in order of trust: the first is the scene's own
trimmed picture, the ones after widen it. Where two overlap, the earlier one
wins and they blend at its edge. Each needs its depth (depth.py); a later
view's depth is scaled to agree with the earlier ones where they overlap. A
view's `behind` picture is what shows when the camera moves and a thing
uncovers the wall behind it. The room stops a little past the scene's
`bounds` and past the highest and lowest the reader's camera tilts: nothing
further can come into view. What no view reaches inside that is continued
from the nearest painted part, so the room has no hole.

SCENE.json holds the scene's `fovY`, `pitch`, `aspect`, `crop`, `bounds` and
`hotspots`, as worlds.json and the scene file give them.

DIR defaults to the room's folder in the worlds folder (folders.py); the room
is then also recorded in `own-worlds/worlds.json`, the entry the stories build
reads. Writes into DIR:

- NAME-mesh.glb and NAME-mesh-light.glb: the room the reader draws, and a
  lighter one it shows first. One unlit mesh in the axes of the reader's other
  worlds, the camera at the origin, with its picture embedded.
- NAME-splats.spz, with `--splats N`: the same room as N Gaussian splats.
- NAME-atlas.jpg: every view merged, to look at.
- NAME-room.json (and NAME-room-splats.json): room files for compare.html.

No camera is fitted: the hotspots are cast through the depth the room was
built from.
"""

import argparse
import json
import struct
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import folders
import numpy as np
import spz
from scipy import ndimage
from view import View, angles, bilinear, direction

EDGE = 0.04
"""Neighbouring depths further apart than this fraction belong to two surfaces."""
OUTLINE_REACH = 1 / 500
"""How far from a jump in depth an outline is looked for, as a fraction of the width."""
OUTLINE_CLEAR = 6.0
"""How much closer (CIELAB) a pixel's colour must be to a surface to be given to it."""
MESH_EDGE = 0.07
"""A triangle whose corners differ in depth by more than this spans two surfaces."""
BEHIND_REACH = 3.0
"""Degrees around an outline where the room behind the furniture is drawn too."""
THING_REACH = 3.0
"""Degrees around a small thing within which the wall behind it is looked for."""
BEHIND_DIRECT = 0.3
"""The room behind is what a thing uncovers when no more than this fraction further."""
NEAR_LIFT = 0.004
"""The fraction an outline's triangle is drawn nearer than the one stretched behind."""
GUTTER = 8
"""Pixels left between the two pictures of a mesh's texture."""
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
TILT = 20.1
"""Degrees the reader's camera tilts up or down from the picture's pitch (room3d.ts)."""
MAX_HALF_FOV = 45.0
"""Half the tallest field of view the reader gives a narrow screen (room3d.ts)."""
MAX_TEXTURE = 4096
"""The widest and tallest texture every phone's WebGL2 takes."""
COARSE = 4
"""How many times further apart a mesh's rows are where no view reached."""
SKY = 40.0
"""Metres to the open sky, and the furthest anything is placed under it."""
BATCH = 21_845
"""Triangles in one primitive of a mesh: their corners then fit 16-bit indices."""

Mesh = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]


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

    def continued(self) -> int:
        """Fill the cells no view reaches from the nearest one that a view does.

        Returns how many cells were filled. The colour is softened there, so a
        row of tiles does not run on as stripes.
        """
        empty = self.distance <= 0
        if not empty.any() or empty.all():
            return 0
        _, (row, col) = ndimage.distance_transform_edt(empty, return_indices=True)
        self.distance = self.distance[row, col]
        sigma = 2 / np.degrees(self.step)
        soft = cv2.GaussianBlur(self.colour[row, col], (0, 0), sigma)
        self.colour = np.where(empty[..., None], soft, self.colour)
        return int(empty.sum())


def snap_edges(depth: np.ndarray, picture: np.ndarray) -> np.ndarray:
    """Depth with its outlines moved onto the picture's; 0 where there is none.

    A depth map's outlines run a pixel or two off the picture's, and between
    two surfaces its pixels float. Near a jump in depth each pixel is given to
    the nearer or the further surface, whichever its colour belongs to; where
    the colours do not tell, to the one its depth is closer to.
    """
    finite = np.where(np.isfinite(depth), depth, 0).astype(np.float32)
    reach = max(2, round(depth.shape[1] * OUTLINE_REACH))
    wide = np.ones((2 * reach + 1, 2 * reach + 1), np.uint8)
    low, high = cv2.erode(finite, wide), cv2.dilate(finite, wide)
    band = (low > 0) & ((high - low) > EDGE * np.maximum(low, 1e-3))
    if not band.any():
        return finite
    nearer = finite < np.sqrt(low * high)
    core = np.ones((3, 3), np.uint8)
    floating = (cv2.dilate(finite, core) - cv2.erode(finite, core)) > EDGE * np.maximum(
        finite, 1e-3
    )
    lab = cv2.cvtColor(picture, cv2.COLOR_RGB2LAB).astype(np.float32)
    window = (4 * reach + 1, 4 * reach + 1)

    def surface(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The mean colour and depth of a surface around each pixel, and whether any."""
        weight = (mask & ~floating & (finite > 0)).astype(np.float32)
        count = cv2.blur(weight, window)
        some = np.maximum(count, 1e-6)
        colour = cv2.blur(lab * weight[..., None], window) / some[..., None]
        return colour, cv2.blur(finite * weight, window) / some, count > 1e-4

    near_colour, near_depth, near_any = surface(nearer)
    far_colour, far_depth, far_any = surface(~nearer)
    to_near = np.linalg.norm(lab - near_colour, axis=-1)
    to_far = np.linalg.norm(lab - far_colour, axis=-1)
    told = near_any & far_any & (np.abs(to_near - to_far) > OUTLINE_CLEAR)
    is_near = np.where(told, to_near < to_far, nearer)
    is_near = cv2.medianBlur(is_near.astype(np.uint8), 3) > 0
    snapped = np.where(
        is_near, np.where(near_any, near_depth, low), np.where(far_any, far_depth, high)
    )
    return np.where(band, snapped, finite).astype(np.float32)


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
    view: View, directions: np.ndarray, outdoors: bool = False
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """What a view shows along room directions.

    Colour (0–1), distance in metres (0 where it has none) and trust (0–1).
    `outdoors`, what has no depth is the sky, at `SKY` metres.
    """
    if view.depth is None:
        raise ValueError(f"{view.picture.name} has no depth: run depth.py on its view.")
    picture = view.colour()
    h, w = picture.shape[:2]
    u, v, inside = view.project(directions, (w, h))
    colour = bilinear(picture, u, v).astype(np.float32) / 255
    depth = snap_edges(np.load(view.depth)["depth"], picture)
    row = np.clip(np.round(v).astype(int), 0, h - 1)
    col = np.clip(np.round(u).astype(int), 0, w - 1)
    forward = (directions @ view.rotation())[..., 2]
    distance = np.where(inside, depth[row, col] / np.where(inside, forward, 1), 0)
    if outdoors:
        sky = ~np.isfinite(distance) | (distance <= 0)
        distance = np.where(inside, np.where(sky, SKY, np.minimum(distance, SKY)), 0)
    trust = np.where(inside & (distance > 0), view.trust(u, v, (w, h)), 0)
    return colour, distance.astype(np.float32), trust.astype(np.float32)


def merge(
    views: list[View],
    step: float,
    turn: tuple[float, float] | None,
    tilt: tuple[float, float] | None,
    outdoors: bool = False,
) -> tuple[Atlas, Atlas | None]:
    """The views as one atlas, and the atlas of what lies behind their furniture.

    `turn` keeps only the longitudes, in radians, between its two ends, and
    `tilt` makes the atlas span exactly those latitudes, lowest first. The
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
    bottom, top = tilt or (float(lat.min()), float(lat.max()))
    shape = (int((top - bottom) / step) + 1, int((left_end - right) / step) + 1)
    colour = np.zeros((*shape, 3), np.float32)
    atlas = Atlas(colour, np.zeros(shape, np.float32), left_end, top, step)
    directions = direction(*atlas.grid())

    left = np.ones(shape, np.float32)
    behind: Atlas | None = None
    for view in views:
        colour, distance, trust = seen(view, directions, outdoors)
        both = (trust > 0.5) & (left < 0.5)
        sky = outdoors & (distance >= SKY)
        both &= ~sky
        if both.any():
            before = atlas.distance / np.maximum(1 - left, 1e-6)
            factor = np.median(before[both] / distance[both])
            name = view.picture.name
            print(
                f"  {name}: depth scaled by about {factor:.2f} to agree with the rest"
            )
            distance = np.where(sky, distance, agree(distance, before, both, step))
        if outdoors:
            distance = np.minimum(distance, SKY)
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
            behind = Atlas(far_colour, far_distance, left_end, top, step)
    covered = np.maximum(1 - left, 1e-6)
    reached = covered > 0.02
    atlas.colour = np.where(reached[..., None], atlas.colour / covered[..., None], 0)
    atlas.distance = np.where(reached, atlas.distance / covered, 0)
    if behind is not None:
        cleared(behind, atlas)
        behind.colour = relit(behind, atlas)
        further = np.maximum(behind.distance, (1 + BEHIND_GAP) * atlas.distance)
        behind.distance = np.where(behind.distance > 0, further, 0)
    return atlas, behind


def cleared(behind: Atlas, atlas: Atlas) -> None:
    """Take out of the room behind the furniture the things its picture kept.

    A lamp on its cord that the furniture-less picture still shows would be
    seen twice when the camera moves: once where it hangs and once on the wall
    behind. What stands nearer than everything within THING_REACH of it, and
    what the furnished room has nearer in the very same colours, is given the
    depth and the colour of what surrounds it.
    """
    reach = 2 * round(THING_REACH / np.degrees(behind.step)) + 1
    around = cv2.dilate(behind.distance, np.ones((reach, reach), np.uint8))
    known = behind.distance > 0
    thing = known & (around > (1 + BEHIND_MARGIN) * behind.distance)
    kept = known & (behind.distance > (1 + BEHIND_MARGIN) * atlas.distance)
    kept &= (atlas.distance > 0) & (np.abs(behind.colour - atlas.colour).max(-1) < 0.15)
    thing |= cv2.dilate(kept.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    thing &= known
    if not thing.any() or not (known & ~thing).any():
        return
    _, (row, col) = ndimage.distance_transform_edt(thing | ~known, return_indices=True)
    behind.colour = np.where(thing[..., None], behind.colour[row, col], behind.colour)
    behind.distance = np.where(thing, around, behind.distance)


def relit(behind: Atlas, atlas: Atlas) -> np.ndarray:
    """The colour of the room behind the furniture, lit as the room with it is.

    The picture without furniture has no shadow where a bed stood, so what a
    moving camera uncovers under it would show too light. Its colour is scaled
    to match the furnished room's where both show the same surface, and the
    scale carries on smoothly under the furniture.
    """
    same = (behind.distance > 0) & (atlas.distance > 0)
    same &= behind.distance < (1 + BEHIND_MARGIN) * atlas.distance
    shrink = 1 / 8
    sigma = np.radians(1.5) / atlas.step * shrink

    def soft(a: np.ndarray) -> np.ndarray:
        a = np.where(same[..., None], a, 0).astype(np.float32)
        small = cv2.resize(a, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(small, (0, 0), sigma)

    gain = (soft(atlas.colour) + 1e-4) / (soft(behind.colour) + 1e-4)
    h, w = atlas.distance.shape
    gain = cv2.resize(np.clip(gain, 0.3, 1.5), (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(behind.colour * gain, 0, 1)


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


def mesh_for(
    atlas: Atlas,
    behind: Atlas | None,
    step: float,
    shrink: float,
    painted: tuple[float, float],
) -> Mesh:
    """Triangles over the atlas, `step` radians apart, and their texture.

    Positions, texture coordinates, indices and the texture, whose pictures
    are the atlas scaled by `shrink` and, under it, what lies behind. Outside
    the latitudes `painted` (lowest first), where the atlas only continues
    what was painted, the rows lie further apart.

    A triangle that spans two surfaces is drawn at the nearer one, so a thing
    keeps its outline when the camera moves. What it then uncovers is the room
    behind the furniture, where `behind` has it right behind the thing; else
    the same triangle stretched from one surface to the other.
    """
    h, w = atlas.distance.shape
    lat_bottom = atlas.lat_top - (h - 1) * atlas.step
    low, high = max(painted[0], lat_bottom), min(painted[1], atlas.lat_top)
    lats = np.concatenate(
        [
            np.arange(atlas.lat_top, high, -COARSE * step),
            np.arange(high, low, -step),
            np.arange(low, lat_bottom, -COARSE * step),
            [lat_bottom],
        ]
    )
    lon, lat = np.meshgrid(
        np.arange(atlas.lon_left, atlas.lon_left - w * atlas.step, -step), lats
    )
    rows, cols = lon.shape
    cell = atlas.nearest(lon, lat)
    rays = direction(lon, lat).reshape(-1, 3)
    u, v = (a.ravel() for a in atlas.pixel(lon, lat))
    front = atlas.distance[cell].ravel()
    # A thing thinner than the grid still has to be found between two corners.
    around = max(1, round(step / atlas.step))
    far_off = np.where(atlas.distance > 0, atlas.distance, np.inf)
    nearest = cv2.erode(far_off, np.ones((around, around), np.uint8))[cell].ravel()

    index = np.arange(lon.size).reshape(lon.shape)
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, :-1], index[1:, 1:]
    upper = np.stack([a, c, b], axis=-1).reshape(-1, 3)
    lower = np.stack([b, c, d], axis=-1).reshape(-1, 3)
    triangles = np.concatenate([upper, lower])
    quads = (rows - 1) * (cols - 1)
    whole = (front[triangles] > 0).all(axis=1)
    near = nearest[triangles].min(axis=1)
    far = front[triangles].max(axis=1)
    torn = whole & (far > (1 + MESH_EDGE) * near)

    front_w, front_h = round(w * shrink), round(h * shrink)
    texture = cv2.resize(
        (atlas.colour * 255).astype(np.uint8),
        (front_w, front_h),
        interpolation=cv2.INTER_AREA,
    )
    uv_front = np.stack([(u + 0.5) / w * front_w, (v + 0.5) / h * front_h], axis=-1)
    positions = [rays * front[:, None]]
    uvs = [uv_front]
    faces = [triangles[whole & ~torn]]
    count = lon.size

    def loose(corners: np.ndarray, distance: np.ndarray) -> None:
        """Triangles of their own, every corner at the triangle's `distance`."""
        nonlocal count
        if not len(corners):
            return
        positions.append(rays[corners.ravel()] * np.repeat(distance, 3)[:, None])
        uvs.append(uv_front[corners.ravel()])
        faces.append(count + np.arange(corners.size).reshape(-1, 3))
        count += corners.size

    loose(triangles[torn], near[torn] * (1 - NEAR_LIFT))
    stretched = torn
    if behind is not None and torn.any():
        reach = 2 * round(BEHIND_REACH / np.degrees(step)) + 1
        torn_quads = (torn[:quads] | torn[quads:]).reshape(rows - 1, cols - 1)
        close = cv2.dilate(torn_quads.astype(np.uint8), np.ones((reach, reach))) > 0
        back = behind.distance[cell].ravel()
        shown = (back[triangles] > 0).all(axis=1) & np.tile(close.ravel(), 2)
        if shown.any():
            used = np.unique(triangles[shown])
            top, bottom = v[used].min(), v[used].max()
            left, right = u[used].min(), u[used].max()
            half = shrink / 2
            back_h = round((bottom - top + 1) * half)
            back_w = round((right - left + 1) * half)
            crop = behind.colour[
                round(top) : round(bottom) + 1, round(left) : round(right) + 1
            ]
            picture = cv2.resize(
                (crop * 255).astype(np.uint8),
                (back_w, back_h),
                interpolation=cv2.INTER_AREA,
            )
            sheet = np.zeros(
                (front_h + GUTTER + back_h, max(front_w, back_w), 3), np.uint8
            )
            sheet[:front_h, :front_w] = texture
            sheet[front_h + GUTTER :, :back_w] = picture
            texture = sheet
            uv_back = np.stack(
                [
                    (u - left + 0.5) * half,
                    front_h + GUTTER + (v - top + 0.5) * half,
                ],
                axis=-1,
            )
            positions.append(rays * back[:, None])
            uvs.append(uv_back)
            faces.append(count + triangles[shown])
            count += lon.size
            # Behind a rail there may be a mattress, not the empty room.
            direct = back[triangles].max(axis=1) < (1 + BEHIND_DIRECT) * far
            stretched = torn & ~(shown & direct)
    faces.append(triangles[stretched])

    indices = np.concatenate(faces)
    points, uv = np.concatenate(positions), np.concatenate(uvs)
    used = np.unique(indices)
    renumber = np.zeros(count, np.uint32)
    renumber[used] = np.arange(len(used))
    size = np.array([texture.shape[1], texture.shape[0]], np.float64)
    if size.max() > MAX_TEXTURE:
        raise SystemExit(
            f"The mesh's texture would be {texture.shape[1]}×{texture.shape[0]}:"
            f" over {MAX_TEXTURE}. Build with a coarser --atlas-step."
        )
    return (
        points[used].astype(np.float32),
        (uv[used] / size).astype(np.float32),
        renumber[indices],
        texture,
    )


def write_glb(path: Path, mesh: Mesh, quality: int = 88) -> int:
    """Write an unlit textured mesh as binary glTF; returns the file's size in bytes.

    The layout `src/app/glb.ts` reads: float positions, texture coordinates as
    normalised 16-bit numbers, the picture embedded as a JPEG, and the
    triangles in primitives small enough for 16-bit indices, which halves what
    they weigh.
    """
    positions, uv, indices, texture = mesh
    chunks: list[bytes] = []
    views: list[dict] = []
    accessors: list[dict] = []
    primitives: list[dict] = []

    def add(data: bytes, target: int | None = None) -> int:
        offset = sum(len(c) for c in chunks)
        chunks.append(data + b"\0" * (-len(data) % 4))
        view = {"buffer": 0, "byteOffset": offset, "byteLength": len(data)}
        views.append({**view, "target": target} if target else view)
        return len(views) - 1

    float32, uint16, vertices, elements = 5126, 5123, 34962, 34963
    packed_uv = np.round(np.clip(uv, 0, 1) * 65535).astype(np.uint16)
    # Neighbours together, so a primitive's triangles share their corners.
    indices = indices[np.argsort(indices.min(axis=1), kind="stable")]
    for start in range(0, len(indices), BATCH):
        used, corners = np.unique(indices[start : start + BATCH], return_inverse=True)
        points = positions[used]
        accessors += [
            {
                "bufferView": add(points.tobytes(), vertices),
                "componentType": float32,
                "count": len(used),
                "type": "VEC3",
                "min": points.min(axis=0).tolist(),
                "max": points.max(axis=0).tolist(),
            },
            {
                "bufferView": add(packed_uv[used].tobytes(), vertices),
                "componentType": uint16,
                "normalized": True,
                "count": len(used),
                "type": "VEC2",
            },
            {
                "bufferView": add(corners.astype(np.uint16).tobytes(), elements),
                "componentType": uint16,
                "count": corners.size,
                "type": "SCALAR",
            },
        ]
        first = len(accessors) - 3
        primitives.append(
            {
                "attributes": {"POSITION": first, "TEXCOORD_0": first + 1},
                "indices": first + 2,
                "material": 0,
            }
        )
    bgr = cv2.cvtColor(texture, cv2.COLOR_RGB2BGR)
    jpeg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])[1]
    image = {"bufferView": add(jpeg.tobytes()), "mimeType": "image/jpeg"}
    binary = b"".join(chunks)
    linear, mipmapped, clamp = 9729, 9987, 33071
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
        "meshes": [{"primitives": primitives}],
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


def build(
    scene: dict,
    name: str,
    views: list[View],
    out: Path,
    splats: int = 0,
    mesh_step: float = 0.3,
    atlas_step: float = 0.045,
    outdoors: bool = False,
) -> dict:
    """Build the room into `out`; returns its entry for a `worlds.json`."""
    start = time.monotonic()
    out.mkdir(parents=True, exist_ok=True)
    turn = None
    if scene.get("bounds"):
        right, left = scene["bounds"]
        turn = (np.radians(right - DOLLY_MARGIN), np.radians(left + DOLLY_MARGIN))
    reach = TILT + MAX_HALF_FOV
    tilt = (
        np.radians(max(scene["pitch"] - reach, -85)),
        np.radians(min(scene["pitch"] + reach, 85)),
    )
    atlas, behind = merge(views, float(np.radians(atlas_step)), turn, tilt, outdoors)
    painted = np.count_nonzero(atlas.distance)
    rows = np.flatnonzero((atlas.distance > 0).mean(axis=1) > 0.25)
    band = (atlas.lat_top - rows[-1] * atlas.step, atlas.lat_top - rows[0] * atlas.step)
    filled = atlas.continued()
    picture = cv2.cvtColor((atlas.colour * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    cv2.imwrite(str(out / f"{name}-atlas.jpg"), picture)

    mib = 2**20
    shrink = min(1.0, MAX_TEXTURE / max(atlas.distance.shape[1], 1))
    mesh = mesh_for(atlas, behind, float(np.radians(mesh_step)), shrink, band)
    mesh_bytes = write_glb(out / f"{name}-mesh.glb", mesh)
    light = mesh_for(atlas, behind, float(np.radians(3 * mesh_step)), shrink / 2, band)
    light_bytes = write_glb(out / f"{name}-mesh-light.glb", light, quality=80)
    print(
        f"{name}: mesh {len(mesh[2]):,} triangles {mesh_bytes / mib:.1f} MiB,"
        f" light {len(light[2]):,} triangles {light_bytes / mib:.1f} MiB"
    )

    keys = ("fovY", "pitch", "crop", "aspect", "bounds", "hotspots")
    room = {key: scene[key] for key in keys if scene.get(key) is not None}
    room["anchors"] = anchors_for(atlas, views[0], scene)
    kinds = [("mesh", f"{name}-mesh.glb", f"{name}-room.json")]
    if splats:
        cloud = splats_for(atlas, behind, splats)
        splat_bytes = spz.write(out / f"{name}-splats.spz", cloud)
        kinds.append(("splats", f"{name}-splats.spz", f"{name}-room-splats.json"))
        print(f"  {len(cloud):,} splats {splat_bytes / mib:.1f} MiB")
    for kind, file, described in kinds:
        text = {"name": f"{name} ({kind})", kind: file, **room}
        (out / described).write_text(json.dumps(text, indent=1, ensure_ascii=False))
    lon = np.degrees(atlas.grid()[0][atlas.distance > 0])
    print(f"  in {out}")
    print(
        f"  covers {lon.min():.0f}° to {lon.max():.0f}° (right negative);"
        f" {filled / max(painted + filled, 1):.1%} of it no view reached and was"
        f" continued; built in {time.monotonic() - start:.0f} s"
    )
    kept = ("crop", "fovY", "pitch", "bounds", "dolly")
    entry = {key: scene[key] for key in kept if key in scene}
    return {"mesh": f"worlds/{name}-mesh.glb", **entry}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("views", type=Path, nargs="+")
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--splats", type=int, default=0)
    parser.add_argument("--mesh-step", type=float, default=0.3)
    parser.add_argument("--atlas-step", type=float, default=0.045)
    parser.add_argument("--outdoors", action="store_true")
    args = parser.parse_args()
    entry = build(
        json.loads(args.scene.read_text()),
        args.name,
        [View.read(p) for p in args.views],
        args.out or folders.room_dir(args.name),
        args.splats,
        args.mesh_step,
        args.atlas_step,
        args.outdoors,
    )
    if not args.out:
        print(f"  recorded in {folders.record(args.name, entry)}")


if __name__ == "__main__":
    main()
