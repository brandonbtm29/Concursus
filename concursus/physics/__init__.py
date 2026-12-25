"""Physics modules. To add one: subclass ``Physics`` in a new file and list it here. The model
file, both solver backends, the command line and the desktop window pick it up from its metadata."""
from .adsorption import PackedBed, PorousBed
from .base import BC, PARAM_KINDS, Context, FieldSpec, Param, Physics
from .diffuse import DiffuseLight
from .electromagnetic import Currents, Electrostatics, Magnetic
from .flow import Darcy, Flow
from .general import PDE, State
from .heat import Heat
from .light import Beam
from .radiation import SurfaceRadiation
from .solid import Solid
from .species import Species
from .waves import Waves

PHYSICS = {c.type: c for c in (Heat, Flow, Darcy, Species, PackedBed, PorousBed, Solid, Currents, Electrostatics,
                               Magnetic, Beam, DiffuseLight, SurfaceRadiation, Waves, State, PDE)}

__all__ = ["PHYSICS", "BC", "PARAM_KINDS", "Context", "FieldSpec", "Param", "Physics"]
