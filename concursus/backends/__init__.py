"""Solver backends. Each offers the same ``System`` interface to ``solver``."""


def get_backend(name="ngsolve"):
    if name in ("ngsolve", "ng"):
        from .ng import NGSystem
        return NGSystem
    if name in ("scikit-fem", "skfem"):
        from .skf import SKSystem
        return SKSystem
    raise ValueError(f"no backend '{name}' (use ngsolve or scikit-fem)")
