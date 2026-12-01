"""R3: cell frame with inlet port channel, distribution channel, six feeder
channels and the active area (laminar).

    inlet (x = 0) -> port channel -> distribution channel (along z)
    -> 6 feeders (along x) -> active area -> outlet (x = end)

Depth H everywhere (floor y = 0, ceiling y = H). The features are typical
marks of an injection-moulded or milled frame. Wall positions are multiples
of H/10 (background mesh).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from geometry.realcases.common import RFeature, make_mesh, parse_features, regions_of  # noqa: F401


@dataclass(frozen=True)
class R3Params:
    H: float = 0.001  # depth [m]
    port_len: float = 4.0  # / H
    port_w: float = 2.0
    dist_w: float = 2.0
    width: float = 12.0  # z extent of distribution channel and active area / H
    n_feed: int = 6
    feed_w: float = 0.8
    feed_len: float = 4.0
    active_len: float = 8.0

    def _x(self):
        H = self.H
        a = self.port_len * H
        b = a + self.dist_w * H
        c = b + self.feed_len * H
        return a, b, c, c + self.active_len * H

    @property
    def L(self) -> float:
        return self._x()[3]

    @property
    def Z(self) -> float:
        return self.width * self.H

    def feeder_z(self, i: int) -> float:
        return (i + 0.5) * self.width / self.n_feed * self.H

    def boxes(self) -> list[list[float]]:
        H = self.H
        a, b, c, e = self._x()
        zc = 0.5 * self.Z
        out = [[0.0, a + 0.5 * H, 0.0, H, zc - 0.5 * self.port_w * H, zc + 0.5 * self.port_w * H],
               [a, b, 0.0, H, 0.0, self.Z],
               [c, e, 0.0, H, 0.0, self.Z]]
        for i in range(self.n_feed):
            z = self.feeder_z(i)
            out.append([b - 0.5 * H, c + 0.5 * H, 0.0, H, z - 0.5 * self.feed_w * H, z + 0.5 * self.feed_w * H])
        return out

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
        return 0.25 * self.port_len * self.H, 0.5 * self.H, 0.5 * self.Z + 0.3 * self.H

    def to_dict(self) -> dict:
        return asdict(self)


def features(p: R3Params) -> list[RFeature]:
    H = p.H
    a, b, c, e = p._x()
    F = lambda name, kind, x, z, wx, wz, h: RFeature(name, kind, x, z, wx * H, wz * H, h * H, H)  # noqa: E731
    return [
        F("Angussmarke", "boss", 0.5 * a, 0.5 * p.Z, 0.4, 0.4, 0.1),
        F("Auswerferstift", "hole", 0.5 * (a + b), 2.0 * H, 0.5, 0.5, 0.3),
        F("Kleberaupe", "rib_part", 0.5 * (a + b), 9.0 * H, 0.3, 1.5, 0.2),
        F("Dichtlippe", "rib_part", b + 2.0 * H, p.feeder_z(2), 0.2, 0.6, 0.3),
        F("Fügespalt", "groove_part", b + 1.0 * H, p.feeder_z(4), 0.3, 0.6, 0.2),
        F("Stützpin 1", "boss", c + 2.0 * H, 4.0 * H, 0.6, 0.6, 0.4),
        F("Stützpin 2", "boss", c + 4.0 * H, 8.0 * H, 0.6, 0.6, 0.4),
        F("Markierung", "groove_part", c + 6.0 * H, 6.0 * H, 1.0, 0.6, 0.1),
    ]


def build(p: R3Params, feats: list[RFeature], z0: float = 0.0, z1: float = 0.0):
    mesh = make_mesh(p.boxes(), feats, p.H)
    regions = regions_of(mesh, p.inlet, p.outlet, feats, 1e-9)
    meta = {"family": "R3", "params": p.to_dict(), "features": [f.to_dict() for f in feats],
            "wetted_area": float(regions["topWall"].area + regions["bottomWall"].area),
            "fluid_volume": float(mesh.volume), "bounds": mesh.bounds.tolist()}
    return mesh, regions, meta


Params = R3Params
