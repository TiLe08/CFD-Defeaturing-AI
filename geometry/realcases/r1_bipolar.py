"""R1: section of a bipolar plate with inlet header, four parallel channels
and outlet header (Z-type flow), laminar.

    inlet (z = 0)                       outlet (z = Z)
      |  header | 4 channels along x   | header |

Channel depth H everywhere (floor y = 0, ceiling y = H). The features are
typical manufacturing marks of a milled or stamped plate. Wall positions are
multiples of H/10 (background mesh, see F4).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from geometry.realcases.common import RFeature, make_mesh, parse_features, regions_of  # noqa: F401


@dataclass(frozen=True)
class R1Params:
    H: float = 0.001  # channel depth [m]
    n_ch: int = 4
    ch_w: float = 1.0  # channel width / H
    land: float = 1.0  # land (rib between channels) / H
    L_ch: float = 24.0  # channel length / H
    header: float = 3.0  # header width in x / H

    @property
    def Z(self) -> float:
        return (self.n_ch * (self.ch_w + self.land) + self.land) * self.H

    @property
    def L(self) -> float:
        return (2 * self.header + self.L_ch) * self.H

    def channel_z(self, i: int) -> tuple[float, float]:
        z0 = (self.land + i * (self.ch_w + self.land)) * self.H
        return z0, z0 + self.ch_w * self.H

    def boxes(self) -> list[list[float]]:
        H, a, b = self.H, self.header * self.H, self.L - self.header * self.H
        out = [[0.0, a, 0.0, H, 0.0, self.Z], [b, self.L, 0.0, H, 0.0, self.Z]]
        for i in range(self.n_ch):
            z0, z1 = self.channel_z(i)
            out.append([a - 0.5 * H, b + 0.5 * H, 0.0, H, z0, z1])  # overlap for the union
        return out

    @property
    def bounds(self):
        return (0.0, 0.0, 0.0), (self.L, self.H, self.Z)

    @property
    def inlet(self):
        return (2, 0.0, -1, (0.0, self.header * self.H))  # face z = 0 of the inlet header

    @property
    def outlet(self):
        return (2, self.Z, +1, (self.L - self.header * self.H, self.L))

    @property
    def loc(self) -> tuple[float, float, float]:
        """A point inside the fluid, away from features (inlet header)."""
        return 0.5 * self.header * self.H, 0.5 * self.H, 0.5 * self.H

    @property
    def U_ref_area(self) -> float:
        """Inlet area (U_ref is the inlet velocity)."""
        return self.header * self.H * self.H

    def to_dict(self) -> dict:
        return asdict(self)


def features(p: R1Params) -> list[RFeature]:
    """The marks on the plate (names as on a real part)."""
    H = p.H
    zc = [sum(p.channel_z(i)) / 2 for i in range(p.n_ch)]
    xa = p.header * H  # channel start
    F = lambda name, kind, x, z, wx, wz, h: RFeature(name, kind, x, z, wx * H, wz * H, h * H, H)  # noqa: E731
    return [
        F("Positionierbohrung", "hole", 1.5 * H, 6.0 * H, 0.8, 0.8, 0.5),
        F("Seriennummer-Gravur", "groove_part", p.L - 1.5 * H, 3.0 * H, 1.2, 0.4, 0.1),
        F("Prägemarke", "boss", xa + 7.0 * H, zc[0], 0.6, 0.6, 0.15),
        F("Schweißpunkt", "boss", xa + 15.0 * H, zc[2], 0.5, 0.5, 0.3),
        F("Grat quer", "rib_part", xa + 11.0 * H, zc[1], 0.2, 0.8, 0.1),
        F("Fräsriefe", "groove_part", xa + 17.0 * H, zc[0], 2.0, 0.6, 0.1),
        F("Auswerfer-Abdruck", "hole", xa + 19.0 * H, zc[1], 0.5, 0.5, 0.2),
        F("Stegrest", "rib_part", xa + 5.0 * H, zc[3], 0.5, 0.8, 0.4),
    ]


def build(p: R1Params, feats: list[RFeature], z0: float = 0.0, z1: float = 0.0):
    """z0, z1 ignored (3D); common build signature of run_case."""
    mesh = make_mesh(p.boxes(), feats, p.H)
    regions = regions_of(mesh, p.inlet, p.outlet, feats, 1e-9)
    meta = {"family": "R1", "params": p.to_dict(), "features": [f.to_dict() for f in feats],
            "wetted_area": float(regions["topWall"].area + regions["bottomWall"].area),
            "fluid_volume": float(mesh.volume), "bounds": mesh.bounds.tolist()}
    return mesh, regions, meta


Params = R1Params
