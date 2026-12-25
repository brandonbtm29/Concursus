"""Concursus: coupled physics on parametric shapes, with every module checked against known solutions."""
from .expr import ExprError
from .model import Model, load_spec, with_values
from .solver import SolveError, solve

__version__ = "0.1.0"
__all__ = ["Model", "solve", "with_values", "load_spec", "ExprError", "SolveError", "__version__"]
