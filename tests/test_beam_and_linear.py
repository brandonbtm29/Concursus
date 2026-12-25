"""Where the light modules and the choice of linear solver meet."""
from concursus import Model, linear
from concursus.backends import get_backend


def test_a_beam_solved_earlier_does_not_keep_heat_on_the_direct_solver(monkeypatch):
    monkeypatch.setattr(linear, "choose", lambda *a, **k: "iterative")
    monkeypatch.setattr(linear, "mode", lambda *a, **k: "auto")
    spec = {"geometry": {"template": "box"}, "mesh": {"h": 0.5},
            "materials": {"all": {"k": 1.0, "rho": 1.0, "cp": 1.0, "mu_a": 1.0}},
            "physics": [{"type": "beam", "direction": [0, 0, -1], "I0": 1.0, "heats": True},
                        {"type": "heat"}]}
    System, m = get_backend("ngsolve"), Model(spec)
    names = [p.name for p in m.physics]
    assert System(m, names[1:]).iterative           # the beam is known, only heat is solved
    assert not System(m, names).iterative           # both solved together: the beam needs the direct one
