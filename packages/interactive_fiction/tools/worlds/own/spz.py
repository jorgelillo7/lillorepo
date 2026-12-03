"""Read and write Gaussian splats as SPZ version 2 without spherical harmonics.

That is the layout of the splat worlds the reader serves.

A file is gzip over a 16-byte header (magic, version, count, harmonics degree,
fractional bits, flags, reserved) and then one array per attribute: positions
(three signed 24-bit fixed-point numbers), opacity (a byte), colour (three
bytes), scale (three bytes, log-encoded) and rotation (the quaternion's x, y, z
as bytes, w taken positive).
"""

import gzip
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MAGIC = 0x5053474E
VERSION = 2
FRACTIONAL_BITS = 12
SH_C0 = 0.28209479177387814
COLOUR_SCALE = 0.15


@dataclass
class Splats:
    """Splats as arrays, one row each.

    Centres in metres, colours and opacity in 0–1, scales as standard
    deviations in metres, rotations as unit quaternions (x, y, z, w).
    """

    positions: np.ndarray
    colours: np.ndarray
    opacities: np.ndarray
    scales: np.ndarray
    rotations: np.ndarray

    def __len__(self) -> int:
        return len(self.positions)


def write(path: Path, splats: Splats) -> int:
    """Write `splats` to `path`; returns the file's size in bytes."""
    n = len(splats)
    fixed = np.round(
        splats.positions.astype(np.float64) * (1 << FRACTIONAL_BITS)
    ).astype(np.int32)
    if np.abs(fixed).max() >= 1 << 23:
        raise ValueError("A splat is too far from the origin for 24-bit positions.")
    unsigned = fixed.astype(np.uint32) & 0xFFFFFF
    positions = np.stack(
        [unsigned & 0xFF, (unsigned >> 8) & 0xFF, unsigned >> 16], axis=-1
    ).astype(np.uint8)
    byte = lambda a: np.clip(np.round(a), 0, 255).astype(np.uint8)  # noqa: E731
    colours = byte((((splats.colours - 0.5) / SH_C0) * COLOUR_SCALE + 0.5) * 255)
    q = splats.rotations / np.linalg.norm(splats.rotations, axis=1, keepdims=True)
    q = np.where(q[:, 3:] < 0, -q, q)
    body = b"".join(
        [
            struct.pack("<IIIBBBB", MAGIC, VERSION, n, 0, FRACTIONAL_BITS, 0, 0),
            positions.tobytes(),
            byte(splats.opacities * 255).tobytes(),
            colours.tobytes(),
            byte((np.log(splats.scales) + 10) * 16).tobytes(),
            byte(q[:, :3] * 127.5 + 127.5).tobytes(),
        ]
    )
    path.write_bytes(gzip.compress(body, compresslevel=9, mtime=0))
    return path.stat().st_size


def read(path: Path) -> Splats:
    """Read a version 2 file without harmonics, as `write` makes it."""
    raw = gzip.decompress(path.read_bytes())
    magic, version, n, sh_degree, bits, _flags, _reserved = struct.unpack(
        "<IIIBBBB", raw[:16]
    )
    if magic != MAGIC or version != VERSION or sh_degree != 0:
        raise ValueError(f"{path} is not SPZ version 2 without harmonics.")
    data = np.frombuffer(raw, np.uint8, offset=16)
    take = lambda start, width: data[start * n : (start + width) * n].reshape(n, width)  # noqa: E731
    p = take(0, 9).reshape(n, 3, 3).astype(np.int32)
    fixed = p[..., 0] | (p[..., 1] << 8) | (p[..., 2] << 16)
    fixed = np.where(fixed >= 1 << 23, fixed - (1 << 24), fixed)
    xyz = (take(16, 3).astype(np.float32) - 127.5) / 127.5
    w = np.sqrt(np.clip(1 - (xyz**2).sum(axis=1, keepdims=True), 0, 1))
    return Splats(
        positions=fixed.astype(np.float32) / (1 << bits),
        opacities=take(9, 1)[:, 0].astype(np.float32) / 255,
        colours=((take(10, 3).astype(np.float32) / 255 - 0.5) / COLOUR_SCALE) * SH_C0
        + 0.5,
        scales=np.exp(take(13, 3).astype(np.float32) / 16 - 10),
        rotations=np.concatenate([xyz, w], axis=1),
    )
