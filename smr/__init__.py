"""SMR (steam methane reforming) plug-flow reactor model.

Reference kinetics: Xu, J. and Froment, G.F., "Methane steam reforming,
methanation and water-gas shift: I. Intrinsic kinetics",
AIChE J. 35 (1989) 88-96, DOI 10.1002/aic.690350109.
"""

from .config import Case, Feed, Geometry, Heating, Numerics, load_case
from .reactor import ReactorResult, simulate

__all__ = [
    "Case",
    "Feed",
    "Geometry",
    "Heating",
    "Numerics",
    "ReactorResult",
    "load_case",
    "simulate",
]
