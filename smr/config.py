"""Case configuration: geometry, feed, heating mode, pellet, numerical settings."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Geometry:
    d_tube: float          # m, inner diameter
    length: float          # m, catalyst bed length
    eps: float             # bed void fraction
    dp: float              # m, particle diameter
    rho_bed: float         # kg/m3, bed (bulk) density of catalyst

    @property
    def area(self) -> float:
        return 3.141592653589793 * self.d_tube**2 / 4.0

    @property
    def catalyst_mass(self) -> float:
        return self.rho_bed * self.area * self.length


@dataclass(frozen=True)
class Feed:
    t_in: float            # K
    p_in: float            # bar
    f_ch4: float           # kmol/h
    steam_to_carbon: float
    f_n2: float = 0.0      # kmol/h
    f_h2: float = 0.0      # kmol/h

    @property
    def f_h2o(self) -> float:
        return self.steam_to_carbon * self.f_ch4

    def flows(self) -> dict[str, float]:
        return {
            "CH4": self.f_ch4,
            "H2O": self.f_h2o,
            "CO": 0.0,
            "CO2": 0.0,
            "H2": self.f_h2,
            "N2": self.f_n2,
        }


@dataclass(frozen=True)
class Heating:
    mode: str = "wall"      # "wall" or "flux"
    t_wall: float = 1150.0  # K, furnace wall temperature
    h_wall: float = 300.0   # W/(m2*K), inside film coefficient
    q_flux: float = 25_000.0  # W/m2, used when mode == "flux"

    def wall_heat_per_m(self, T: float, d_tube: float) -> float:
        """Heat entering through the tube wall, W per metre of length."""
        if self.mode == "flux":
            return 3.141592653589793 * d_tube * self.q_flux
        return 3.141592653589793 * d_tube * self.h_wall * (self.t_wall - T)


@dataclass(frozen=True)
class Pellet:
    """Intraparticle diffusion parameters for the effectiveness factor."""

    enabled: bool = True
    eps_p: float = 0.40     # pellet porosity
    tau: float = 3.0        # tortuosity
    r_pore: float = 10e-9   # m, mean pore radius
    species: str = "CH4"    # key diffusing species for the molecular pair


@dataclass(frozen=True)
class Numerics:
    rtol: float = 1e-8
    atol: float = 1e-12
    method: str = "BDF"
    n_sections: int = 51

    @property
    def section_index(self) -> list[int]:
        return list(range(self.n_sections))


@dataclass(frozen=True)
class Case:
    name: str
    geometry: Geometry
    feed: Feed
    heating: Heating
    numerics: Numerics = field(default_factory=Numerics)
    pellet: Pellet = field(default_factory=Pellet)
    notes: str = ""

    def fingerprint(self) -> str:
        payload = json.dumps(
            {
                "name": self.name,
                "geometry": self.geometry.__dict__,
                "feed": {**self.feed.__dict__, "f_h2o": self.feed.f_h2o},
                "heating": self.heating.__dict__,
                "pellet": self.pellet.__dict__,
            },
            sort_keys=True,
            default=float,
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:12]


def load_case(path: str | Path) -> Case:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Case(
        name=raw["name"],
        geometry=Geometry(**raw["geometry"]),
        feed=Feed(**raw["feed"]),
        heating=Heating(**raw.get("heating", {})),
        numerics=Numerics(**raw.get("numerics", {})),
        pellet=Pellet(**raw.get("pellet", {})),
        notes=raw.get("notes", ""),
    )
