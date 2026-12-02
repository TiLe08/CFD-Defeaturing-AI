"""Shared parts of the real cases R1-R3 (electrolyzer components, 3D).

A real case is a fluid domain made of axis-aligned boxes (channels, headers,
chambers) with a flat floor at y = 0 and many small features on that floor.
Unlike the training families, the features are known by name, sit at
arbitrary positions and are removed or kept individually.

All lengths in metres. Features use the four 3D kinds of F5.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import trimesh

from geometry.families.f5_duct import CONCAVE, F5_KINDS, ROUND

REGIONS = ("inlet", "outlet", "topWall", "bottomWall")


@dataclass(frozen=True)
class RFeature:
    name: str  # what it is on the real part, e.g. "Positionierbohrung"
    kind: str  # hole, boss, groove_part, rib_part
    x: float  # centre on the floor [m]
    z: float
    wx: float  # size along x and z [m] (round kinds: wx = wz = diameter)
    wz: float
    h: float  # depth / height [m]
    L_loc: float  # local channel height at the feature (reference length) [m]

    def __post_init__(self):
        if self.kind not in F5_KINDS:
            raise ValueError(f"unknown kind {self.kind}")
        if self.kind in ROUND and abs(self.wx - self.wz) > 1e-12:
            raise ValueError("round features need wx = wz")

    @property
    def category(self) -> str:
        return "concave" if self.kind in CONCAVE else "convex"

    def footprint_area(self) -> float:
        return np.pi / 4 * self.wx ** 2 if self.kind in ROUND else self.wx * self.wz

    def volume(self) -> float:
        return self.footprint_area() * self.h

    def y_range(self, eps: float = 0.0) -> tuple[float, float]:
        return (-self.h, eps) if self.category == "concave" else (-eps, self.h)

    def bbox(self, margin: float = 0.0) -> list[float]:
        """[x0, x1, y0, y1, z0, z1] of the feature, grown by margin."""
        y0, y1 = self.y_range()
        return [self.x - self.wx / 2 - margin, self.x + self.wx / 2 + margin,
                y0 - margin, y1 + margin,
                self.z - self.wz / 2 - margin, self.z + self.wz / 2 + margin]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "RFeature":
        return cls(**d)


def parse_features(dicts: list[dict]) -> list[RFeature]:
    return [RFeature.from_dict(d) for d in dicts]


def box_mesh(b) -> trimesh.Trimesh:
    x0, x1, y0, y1, z0, z1 = b
    m = trimesh.creation.box(extents=[x1 - x0, y1 - y0, z1 - z0])
    m.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return m


def feature_solid(f: RFeature, eps: float) -> trimesh.Trimesh:
    """Feature volume; concave ones reach below the floor, convex ones above."""
    y0, y1 = f.y_range(eps)
    if f.kind in ROUND:
        # unit size, then scaled: at mm size trimesh merges close vertices
        m = trimesh.creation.cylinder(radius=0.5, height=1.0, sections=48)
        m.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
        m.apply_scale([f.wx, y1 - y0, f.wz])
        m.apply_translation([f.x, 0.5 * (y0 + y1), f.z])
        return m
    return box_mesh([f.x - f.wx / 2, f.x + f.wx / 2, y0, y1, f.z - f.wz / 2, f.z + f.wz / 2])


def contains_floor_footprint(boxes, f: RFeature, clearance: float) -> bool:
    """The footprint (grown by clearance) lies on the floor of one box."""
    x0, x1, _, _, z0, z1 = f.bbox(clearance)
    return any(b[2] <= 0 + 1e-12 and b[0] <= x0 and x1 <= b[1] and b[4] <= z0 and z1 <= b[5]
               for b in boxes)


def make_mesh(boxes, features: list[RFeature], H: float) -> trimesh.Trimesh:
    body = trimesh.boolean.union([box_mesh(b) for b in boxes], engine="manifold")
    eps = 0.05 * H
    for f in features:
        if not contains_floor_footprint(boxes, f, 0.05 * H):
            raise ValueError(f"feature {f.name} does not sit on one floor")
        if f.category == "convex" and f.h >= 0.6 * f.L_loc:
            raise ValueError(f"feature {f.name} would block the channel")
        op = trimesh.boolean.union if f.category == "concave" else trimesh.boolean.difference
        body = op([body, feature_solid(f, eps)], engine="manifold")
    if not body.is_watertight or body.body_count != 1:
        raise ValueError("features split or break the fluid domain")
    return body


def regions_of(mesh: trimesh.Trimesh, inlet, outlet, features: list[RFeature],
               tol: float) -> dict[str, trimesh.Trimesh]:
    """inlet/outlet: (axis, value, sign of the outward normal, x range).

    bottomWall = floor (y = 0) plus every face of a feature, topWall = all
    other walls (ceilings, side walls, headers).
    """
    n, c = mesh.face_normals, mesh.triangles_center
    reg = np.full(len(mesh.faces), "topWall", dtype=object)
    floor = (np.abs(c[:, 1]) < tol) & (n[:, 1] < -0.5)
    on_feat = np.zeros(len(c), bool)
    for f in features:
        x0, x1, y0, y1, z0, z1 = f.bbox(tol * 10)
        on_feat |= ((c[:, 0] > x0) & (c[:, 0] < x1) & (c[:, 1] > y0) & (c[:, 1] < y1)
                    & (c[:, 2] > z0) & (c[:, 2] < z1))
    reg[floor | on_feat] = "bottomWall"
    for name, (ax, val, sign, (xa, xb)) in (("inlet", inlet), ("outlet", outlet)):
        reg[(np.abs(c[:, ax] - val) < tol) & (n[:, ax] * sign > 0.5)
            & (c[:, 0] > xa) & (c[:, 0] < xb)] = name
    out = {}
    for name in REGIONS:
        idx = np.flatnonzero(reg == name)
        if len(idx):
            out[name] = mesh.submesh([idx], append=True, repair=False)
    return out
