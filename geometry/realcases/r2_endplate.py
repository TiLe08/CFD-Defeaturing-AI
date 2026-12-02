"""R2: end plate with media port. A square feed duct (H x H) ends in a flat
distribution chamber (height H, 5 H x 5 H), turbulent (k-omega SST).

    inlet (x = 0) -> feed duct (3 H) -> chamber -> outlet (x = 8 H, whole face)

The duct sits at one side wall of the chamber (flush), so the jet attaches
to that wall and recirculates on the other side. A centred duct gave a
bistable, flapping jet (residuals stalled at 3e-4 in the first sandbox run).
The case of F3 in 3D. Target as F3: total pressure loss with bulk
velocities. The features are typical marks of a machined end plate.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from geometry.realcases.common import RFeature, make_mesh, parse_features, regions_of  # noqa: F401


@dataclass(frozen=True)
class R2Params:
    H: float = 0.002  # duct and chamber height [m]
    duct_len: float = 3.0  # / H
    duct_w: float = 1.0
    chamber_len: float = 5.0
    chamber_w: float = 5.0

    @property
    def L(self) -> float:
        return (self.duct_len + self.chamber_len) * self.H

    @property
    def Z(self) -> float:
        return self.chamber_w * self.H

    @property
    def area_ratio(self) -> float:
        """Inlet / outlet area = outlet / inlet bulk velocity."""
        return self.duct_w / self.chamber_w

    def boxes(self) -> list[list[float]]:
        H, a = self.H, self.duct_len * self.H
        return [[0.0, a + 0.5 * H, 0.0, H, 0.0, self.duct_w * H],
                [a, self.L, 0.0, H, 0.0, self.Z]]

    @property
    def bounds(self):
        return (0.0, 0.0, 0.0), (self.L, self.H, self.Z)

    @property
    def inlet(self):
        return (0, 0.0, -1, (-1.0, 1.0))

    @property
    def outlet(self):
        return (0, self.L, +1, (-1.0, 1.0))

    @property
    def loc(self) -> tuple[float, float, float]:
        return 0.3 * self.duct_len * self.H, 0.5 * self.H, 0.5 * self.duct_w * self.H + 0.13 * self.H

    def to_dict(self) -> dict:
        return asdict(self)


def features(p: R2Params) -> list[RFeature]:
    H = p.H
    a = p.duct_len * H
    zc = 0.5 * p.duct_w * H  # duct centre line
    F = lambda name, kind, x, z, wx, wz, h: RFeature(name, kind, x, z, wx * H, wz * H, h * H, H)  # noqa: E731
    return [
        F("Sensorbohrung", "hole", 1.5 * H, zc, 0.3, 0.3, 0.3),
        F("Schweißwulst", "rib_part", 2.0 * H, zc, 0.1, 0.8, 0.08),
        F("Gewindeauslauf-Nut", "groove_part", 2.6 * H, zc, 0.15, 0.8, 0.1),
        F("Zuganker-Kopf 1", "boss", a + 1.5 * H, 2.5 * H, 0.6, 0.6, 0.3),
        F("Zuganker-Kopf 2", "boss", a + 1.5 * H, 4.0 * H, 0.6, 0.6, 0.3),
        F("Stützrippe", "rib_part", a + 2.0 * H, zc, 0.2, 0.6, 0.2),
        F("Schriftzug", "groove_part", a + 3.5 * H, 1.5 * H, 1.0, 0.3, 0.05),
        F("Ablaufbohrung", "hole", a + 4.0 * H, 4.2 * H, 0.4, 0.4, 0.4),
    ]


def build(p: R2Params, feats: list[RFeature], z0: float = 0.0, z1: float = 0.0):
    mesh = make_mesh(p.boxes(), feats, p.H)
    regions = regions_of(mesh, p.inlet, p.outlet, feats, 1e-9)
    meta = {"family": "R2", "params": p.to_dict(), "features": [f.to_dict() for f in feats],
            "wetted_area": float(regions["topWall"].area + regions["bottomWall"].area),
            "fluid_volume": float(mesh.volume), "bounds": mesh.bounds.tolist()}
    return mesh, regions, meta


Params = R2Params
