"""A view of a room: one picture, the pinhole camera that sees it, where its depth is.

Every view of a room shares the camera's position, the origin, and differs in
where it looks. A view is a JSON file beside its picture:

    {"picture": "front.png", "yaw": 0, "pitch": -9, "fovY": 47, "inset": 0.008,
     "depth": "front.npz",
     "behind": {"picture": "front-empty.png", "depth": "front-empty.npz"}}

`yaw` is degrees to the left of the scene's own picture and `pitch` degrees
up, as the reader's camera has them; `inset` is the fraction of the picture's
width, from every edge, not to trust (a dark frame). `depth` and `behind` are
added by depth.py and paint.py.

Directions are unit vectors in the axes of the reader's world files: upright,
x right, y down, z forward, the scene's picture straight ahead.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class View:
    path: Path
    picture: Path
    yaw: float
    pitch: float
    fov_y: float
    inset: float = 0.0
    depth: Path | None = None
    behind: "View | None" = None

    @classmethod
    def read(cls, path: Path) -> "View":
        data = json.loads(path.read_text())
        view = cls(
            path,
            path.parent / data["picture"],
            data["yaw"],
            data["pitch"],
            data["fovY"],
            data.get("inset", 0.0),
        )
        if "depth" in data:
            view.depth = path.parent / data["depth"]
        if "behind" in data:
            view.behind = cls(
                path,
                path.parent / data["behind"]["picture"],
                view.yaw,
                view.pitch,
                view.fov_y,
            )
            if "depth" in data["behind"]:
                view.behind.depth = path.parent / data["behind"]["depth"]
        return view

    def write(self) -> None:
        data: dict = {
            "picture": self.picture.name,
            "yaw": self.yaw,
            "pitch": self.pitch,
            "fovY": self.fov_y,
            "inset": self.inset,
        }
        if self.depth:
            data["depth"] = self.depth.name
        if self.behind:
            data["behind"] = {
                "picture": self.behind.picture.name,
                **({"depth": self.behind.depth.name} if self.behind.depth else {}),
            }
        self.path.write_text(json.dumps(data, indent=1) + "\n")

    def colour(self) -> np.ndarray:
        """The picture as RGB bytes."""
        return cv2.cvtColor(cv2.imread(str(self.picture)), cv2.COLOR_BGR2RGB)

    def rotation(self) -> np.ndarray:
        """The matrix that turns a direction in the camera's axes into the room's.

        The camera's axes are x right, y down, z forward.
        """
        yaw, pitch = np.radians(self.yaw), np.radians(self.pitch)
        cy, sy, cp, sp = np.cos(yaw), np.sin(yaw), np.cos(pitch), np.sin(pitch)
        turn = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        tilt = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
        flip = np.diag([1.0, -1.0, -1.0])
        return flip @ turn @ tilt @ flip

    def focal(self, height: int) -> float:
        """The focal length in pixels for a picture `height` pixels tall."""
        return height / 2 / np.tan(np.radians(self.fov_y) / 2)

    def project(
        self, directions: np.ndarray, size: tuple[int, int]
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Pixel coordinates of room directions, and which fall inside the picture.

        `size` is the picture's width and height.
        """
        w, h = size
        rays = directions @ self.rotation()
        ahead = rays[..., 2] > 1e-3
        z = np.where(ahead, rays[..., 2], 1)
        f = self.focal(h)
        u = (w - 1) / 2 + f * rays[..., 0] / z
        v = (h - 1) / 2 + f * rays[..., 1] / z
        return u, v, ahead & (u >= 0) & (u <= w - 1) & (v >= 0) & (v <= h - 1)

    def directions(
        self, u: np.ndarray, v: np.ndarray, size: tuple[int, int]
    ) -> np.ndarray:
        """Room directions through pixel coordinates of a picture of `size` (w, h)."""
        w, h = size
        f = self.focal(h)
        rays = np.stack(
            [
                (u - (w - 1) / 2) / f,
                (v - (h - 1) / 2) / f,
                np.ones_like(u, dtype=np.float64),
            ],
            axis=-1,
        )
        rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
        return rays @ self.rotation().T

    def trust(
        self, u: np.ndarray, v: np.ndarray, size: tuple[int, int], feather: float = 0.02
    ) -> np.ndarray:
        """How far to trust the picture at each pixel, 0–1.

        Nothing inside the inset, rising to full over `feather` of the width.
        """
        w, h = size
        edge = np.minimum(np.minimum(u, w - 1 - u), np.minimum(v, h - 1 - v)) / w
        return np.clip((edge - self.inset) / feather, 0, 1)


def direction(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Room directions for angles in radians: `lon` left of straight ahead, `lat` up."""
    return np.stack(
        [-np.sin(lon) * np.cos(lat), -np.sin(lat), np.cos(lon) * np.cos(lat)], axis=-1
    )


def angles(directions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The `lon` and `lat` of room directions, in radians."""
    x, y, z = directions[..., 0], directions[..., 1], directions[..., 2]
    return np.arctan2(-x, z), np.arctan2(-y, np.hypot(x, z))


def bilinear(picture: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """The picture's value at each (u, v), between pixels; `u`, `v` of any one shape."""
    width = 4096  # remap takes maps up to 32,767 wide: lay the points out in rows.
    flat_u, flat_v = u.ravel(), v.ravel()
    pad = -len(flat_u) % width
    grid = lambda a: np.pad(a, (0, pad)).astype(np.float32).reshape(-1, width)  # noqa: E731
    out = cv2.remap(
        picture,
        grid(flat_u),
        grid(flat_v),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return out.reshape(len(flat_u) + pad, -1)[: len(flat_u)].reshape(*u.shape, -1)
