"""Radiation between surfaces: view factors, set-up mistakes, and what other parts of the program see of it."""
import copy

import numpy as np
import pytest

from concursus.expr import ExprError, numeric
from concursus.model import Model
from concursus.results import Result
from concursus.solver import solve
from concursus.validate import validate
from concursus.viewfactors import Trapped, exchange_areas


def wall(a, b, n, normal):
    p = np.array(a, float) + np.linspace(0, 1, n + 1)[:, None] * (np.array(b, float) - np.array(a, float))
    return np.stack([p[:-1], p[1:]], 1), np.tile(np.array(normal, float), (n, 1))


def pieces(*walls):
    return (np.concatenate([w[0] for w in walls]), np.concatenate([w[1] for w in walls]),
            np.concatenate([[i] * len(w[0]) for i, w in enumerate(walls)]))


def gap(tamb=None, **kw):
    """Two slabs of width 1, half a metre apart."""
    rad = {"type": "surface_radiation", "boundaries": {"f1": {"type": "surface", "emissivity": 0.8},
                                                       "f2": {"type": "surface", "emissivity": 0.6}}, **kw}
    if tamb is not None:
        rad["T_amb"] = tamb
    return {"geometry": {"dim": 2, "shapes": [{"kind": "rectangle", "w": 1, "h": 0.1, "y": -0.1, "domain": "a"},
                                               {"kind": "rectangle", "w": 1, "h": 0.1, "y": 0.5, "domain": "b"}],
                         "select": {"f1": "abs(y) < 1e-6", "f2": "abs(y-0.5) < 1e-6", "bottom": "abs(y+0.1)<1e-6",
                                    "top": "abs(y-0.6)<1e-6"}},
            "mesh": {"h": 0.1}, "materials": {"all": {"k": 2.0, "rho": 1000, "cp": 1000}},
            "physics": [{"type": "heat", "boundaries": {"bottom": {"type": "temperature", "T": 900},
                                                          "top": {"type": "temperature", "T": 350}}}, rad]}


def test_a_square_room_seen_whole_halved_and_quartered():
    P, n, w = pieces(wall((0, 0), (1, 0), 6, (0, 1)), wall((1, 0), (1, 1), 6, (-1, 0)), wall((1, 1), (0, 1), 6, (0, -1)),
                     wall((0, 1), (0, 0), 6, (1, 0)))
    S, lost, opening = exchange_areas(P, n, np.ones(24, bool))
    assert np.allclose(S.sum(1), 1 / 6, atol=1e-13) and lost.max() == 0 and opening.max() < 1e-13
    assert S[w == 0][:, w == 1].sum() == pytest.approx(1 - 2 ** 0.5 / 2, abs=1e-13)
    P, n, w = pieces(wall((0.5, 0), (1, 0), 3, (0, 1)), wall((1, 0), (1, 1), 6, (-1, 0)), wall((1, 1), (0.5, 1), 3, (0, -1)))
    half, _, _ = exchange_areas(P, n, np.ones(12, bool), [(0, 0.5)])
    assert np.allclose(half.sum(1), 1 / 6, atol=1e-13)
    P, n, w = pieces(wall((1, 0.5), (1, 1), 3, (-1, 0)), wall((1, 1), (0.5, 1), 3, (0, -1)))
    quarter, _, _ = exchange_areas(P, n, np.ones(6, bool), [(0, 0.5), (1, 0.5)])
    assert np.allclose(quarter.sum(1), 1 / 6, atol=1e-13)


def test_a_wall_round_the_corner_is_partly_hidden():
    # L-shaped room, bottom wall to the inner wall beyond the corner: crossed strings with one bent round the corner
    corners = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
    walls = []
    for a, b in zip(corners, corners[1:] + corners[:1]):
        d = np.subtract(b, a) / np.linalg.norm(np.subtract(b, a))
        walls.append(wall(a, b, 6, (-d[1], d[0])))
    P, n, w = pieces(*walls)
    S, lost, opening = exchange_areas(P, n, np.ones(len(P), bool))
    # A and B end the bottom wall, C = (1, 1) and D = (1, 2) the hidden one. The string from B to C is common to both
    # pairs, so what is left is (AC + CD - AD)/2
    assert S[w == 0][:, w == 3].sum() == pytest.approx((2 ** 0.5 + 1 - 5 ** 0.5) / 2, abs=1e-9)
    assert opening.max() < 1e-12


def test_a_piece_that_does_not_take_part_still_hides_what_is_behind_it():
    low, high = wall((0, 0), (1, 0), 4, (0, 1)), wall((0, 1), (1, 1), 4, (0, -1))
    under, over = wall((0, 0.5), (1, 0.5), 4, (0, -1)), wall((0, 0.51), (1, 0.51), 4, (0, 1))
    P, n, w = pieces(low, high, under, over)
    S, lost, opening = exchange_areas(P, n, w < 2)
    q = w[w < 2]
    assert S[q == 0][:, q == 1].sum() < 1e-3 and lost.sum() > 0.8
    assert np.allclose(S.sum(1) + lost + opening, 0.25, atol=2e-3)


def test_an_open_cavity_must_say_what_is_seen_through_the_opening():
    with pytest.raises(ExprError, match="not closed.*T_amb"):
        solve(gap())
    r = solve(gap(300))
    assert abs(r.balance()["T"]["gap"]) < 1e-9
    assert r.integral("q_rad", "f1") > 0 > r.integral("q_rad", "f2")


def test_everything_at_one_temperature_exchanges_nothing():
    m = gap(500)
    for b in m["physics"][0]["boundaries"].values():
        b["T"] = 500
    m["T_ref"] = 500
    r = solve(m)
    assert max(abs(r.minimum("q_rad", "f1")), abs(r.maximum("q_rad", "f2"))) < 1e-7
    assert r.average("G_rad", "f1") == pytest.approx(5.670374419e-8 * 500 ** 4, rel=1e-9)


def test_set_up_mistakes_are_named():
    bad = gap(300)
    bad["physics"][1]["boundaries"]["f1"]["emissivity"] = 1.4
    with pytest.raises(ExprError, match="between 0 and 1"):
        solve(bad)
    with pytest.raises(ExprError, match="planar 2D"):
        Model({"geometry": {"template": "line"}, "physics": [{"type": "surface_radiation", "boundaries": {
            "left": {"type": "surface"}}}]})
    with pytest.raises(ExprError, match="own mirror plane"):
        solve(gap(300, mirror_x=0.5))
    twice = gap(300)
    twice["physics"].append(copy.deepcopy(twice["physics"][1]))
    with pytest.raises(ExprError, match="different names"):
        Model(twice)
    air = {"geometry": {"dim": 2, "shapes": [{"kind": "circle", "r": 2, "domain": "wall"},
                                               {"kind": "circle", "r": 1, "op": "embed", "domain": "air", "boundary": "side"}]},
           "materials": {"all": {"k": 1.0}}, "physics": [{"type": "heat"}, {"type": "surface_radiation", "boundaries": {
               "side": {"type": "surface"}}}]}
    with pytest.raises(ExprError, match="both sides.*opaque bodies"):
        solve(air)


def test_bands_are_checked_for_gaps_and_overlap():
    m = gap(300, tag="short", below="3[um]")
    assert any("do not cover" in w for w in Model(m).warnings())
    long = copy.deepcopy(m["physics"][1])
    long.pop("below")
    m["physics"].append({**long, "tag": "long", "above": "3[um]"})
    assert not Model(m).warnings()
    m["physics"][2]["above"] = "2[um]"
    assert any("overlap" in w for w in Model(m).warnings())
    m["physics"][0]["boundaries"]["f1"] = {"type": "radiation"}
    assert any("counted twice" in w for w in Model(m).warnings())


def test_two_grey_bands_equal_one_grey_surface():
    m = gap(300, tag="short", below="4[um]")
    m["physics"].append({**copy.deepcopy(m["physics"][1]), "tag": "long", "above": "4[um]"})
    m["physics"][2].pop("below")
    a, b = solve(gap(300)), solve(m)
    assert b.inflow("T", "bottom") == pytest.approx(a.inflow("T", "bottom"), rel=1e-10)
    assert b.integral("q_rad_short + q_rad_long", "f1") == pytest.approx(a.integral("q_rad", "f1"), rel=1e-10)


def test_newton_converges_quadratically_and_a_ramp_and_a_reload_agree(tmp_path):
    lines = []
    m = gap(300)
    m["physics"][1]["boundaries"]["f1"]["emissivity"] = "0.2 + 5e-4*T"
    r = solve(m, log=lines.append)
    steps = [float(s.split("update ")[1].split(",")[0]) for s in lines if "largest relative update" in s]
    assert len(steps) <= 8 and steps[-1] < 1e-8 or steps[-1] < 20 * steps[-2] ** 2
    m["parameters"] = {"hot": 900}
    m["physics"][0]["boundaries"]["bottom"]["T"] = "hot"
    m["study"] = {"type": "stationary", "ramp": {"hot": [400, 700]}}
    walked = solve(m)
    assert walked.inflow("T", "bottom") == pytest.approx(r.inflow("T", "bottom"), rel=1e-9)
    r.save(tmp_path / "out")
    again = Result.load(tmp_path / "out")
    for expr in ("q_rad", "G_rad", "J_rad"):
        assert again.integral(expr, "f2") == pytest.approx(r.integral(expr, "f2"), rel=1e-12)


def test_every_stored_time_has_its_own_radiation():
    m = gap(300)
    m["physics"][0]["initial"] = {"T": 300}
    m["study"] = {"type": "transient", "t_end": 2000, "n_out": 4}
    m["outputs"] = {"q": {"kind": "integral", "expr": "q_rad", "on": "f1"}}
    r = solve(m)
    by_time = [r.at(i).integral("q_rad", "f1") for i in range(len(r.times))]
    assert by_time[0] == pytest.approx(0, abs=1e-6) and by_time[-1] > by_time[1] > 0
    assert [r.at(i).outputs()["q"] for i in range(len(r.times))] == pytest.approx(by_time)


def test_quantities_belong_to_surfaces():
    r = solve(gap(300))
    with pytest.raises(ExprError, match="only on the radiating surfaces"):
        r.integral("q_rad", "bottom")
    with pytest.raises(ExprError, match="only on the radiating surfaces"):
        r.average("G_rad")
    m = gap(300)
    m["outputs"] = {"ok": {"kind": "integral", "expr": "q_rad", "on": "f1"}, "bad": {"kind": "integral", "expr": "q_rad", "on": "top"}}
    assert [tuple(p.path) for p in validate(m)] == [("outputs", "bad", "expr")]


def test_the_iterative_solver_steps_aside():
    lines = []
    m = gap(300)
    m["solver"] = {"linear": "iterative"}
    r = solve(m, log=lines.append)
    assert any("does not know radiation" in s for s in lines)
    assert r.inflow("T", "bottom") == pytest.approx(solve(gap(300)).inflow("T", "bottom"), rel=1e-9)


def test_blackbody_share_at_its_limits():
    assert numeric("blackbody_below(0)") < 1e-300
    assert numeric("blackbody_below(1000)") == pytest.approx(1, abs=1e-9)
    # the two series meet at c2/2
    a, b = (numeric(f"blackbody_below({1.438776877e-2 / 2 * f!r})") for f in (1 - 1e-9, 1 + 1e-9))
    assert 0 < b - a < 2e-8


def test_what_leaves_a_surface_is_emitted_plus_reflected():
    r = solve(gap(300))
    for face, e in (("f1", 0.8), ("f2", 0.6)):
        out = r.average(f"{e}*sigma_sb*T^4 + (1 - {e})*G_rad", face)
        assert r.average("J_rad", face) == pytest.approx(out, rel=1e-9)
        assert r.average("J_rad - G_rad - q_rad", face) == pytest.approx(0, abs=1e-6)


def test_surroundings_that_change_while_the_bodies_do_not():
    m = gap("300 + t")
    m["physics"][0]["boundaries"] = {b: {"type": "temperature", "T": 300} for b in ("f1", "f2", "bottom", "top")}
    m["physics"][0]["initial"] = {"T": 300}
    m["materials"]["all"]["k"] = 1e9
    for b in m["physics"][1]["boundaries"].values():
        b["emissivity"] = 1.0
    m["study"] = {"type": "transient", "t_end": 100, "n_out": 2}
    r = solve(m)
    past = 1 - (1.25 ** 0.5 - 0.5)              # the part of each face's view that is not the other face
    for i, t in enumerate(r.times):
        G = 5.670374419e-8 * ((1 - past) * 300 ** 4 + past * (300 + t) ** 4)
        assert r.at(i).average("G_rad", "f1") == pytest.approx(G, rel=1e-6)
    r.system.set_time(50.0)                     # the time alone moves, not the solution
    assert r.average("G_rad", "f1") == pytest.approx(5.670374419e-8 * ((1 - past) * 300 ** 4 + past * 350 ** 4), rel=1e-6)


def test_heat_balance_closes_on_a_coarse_mesh_with_curved_surfaces():
    from concursus.verification.radiation import _rings
    r = solve(_rings([(0.5, 1.0), (1.5, 2.0)], {"all": {"k": 10.0}},
                     {"boundaries": {"in0": {"type": "temperature", "T": 1000}, "out1": {"type": "temperature", "T": 300}}},
                     [{"out0": 0.8, "in1": 0.6}], h=0.4))
    assert abs(r.balance()["T"]["gap"]) < 1e-11


def test_the_newton_step_is_right_beside_porous_particles():
    # the unknowns inside the particles are eliminated element by element, and the exchange of radiation is added on top
    s = gap(298.0)
    s["physics"][0]["initial"] = {"T": 350}
    s["physics"].append({"type": "porous_bed", "domains": ["a"], "velocity": "none", "rho_p": 800, "D_p": "1e-10*T/350",
                         "isotherm": "linear", "KH": "0.02*exp(500*(1/T-1/350))", "n_r": 3, "initial": {"c": 1.0}})
    s["study"] = {"type": "transient", "times": [50.0, 400.0], "tol": 1e-4}
    r = solve(s)
    assert r.balance()["T"]["gap"] < 1e-10 and r.balance()["c"]["gap"] < 1e-10
    y = r.system
    assert y.condense and y.tangents
    x, free = y.x.copy(), y.free_mask
    y.factorise()
    step = np.where(free, 1e-4 * x * np.cos(np.arange(len(x))), 0.0)

    def res(k):
        y.x[:] = x + k * step
        return y.residual().copy()
    slope = (res(1) - res(-1)) / 2          # what the step changes, by differences: the solver must give the step back
    y.x[:] = x
    slope[~free] = 0.0
    y.factorise()
    back = y.backsolve(slope)
    for f, sl in zip(y.fields, y.slices):
        assert np.linalg.norm(back[sl] - step[sl]) < 1e-5 * np.linalg.norm(step[sl]), f.name


def test_mirrors_keep_reciprocity_and_lose_nothing(monkeypatch):
    # a closed L-shaped room with polished walls of different reflectivity, whole and as one half of a symmetric room
    corners = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
    walls = []
    for a, b in zip(corners, corners[1:] + corners[:1]):
        d = np.subtract(b, a) / np.linalg.norm(np.subtract(b, a))
        walls.append(wall(a, b, 4, (-d[1], d[0])))
    P, n, w = pieces(*walls)
    rho = np.array([0.9, 0, 0.5, 0.3, 0, 0.7])[w]
    S, lost, opening = exchange_areas(P, n, np.ones(len(P), bool), specular=rho)
    length = np.linalg.norm(P[:, 1] - P[:, 0], axis=1)
    assert np.allclose(S, S.T) and lost.max() == 0 and opening.max() < 1e-10
    assert np.allclose(S @ (1 - rho), length, rtol=2e-3)
    # what is cut off a beam that has bounced often goes to the last mirror it met, so cutting early loses nothing either
    monkeypatch.setattr("concursus.viewfactors.LITTLE", 0.2)
    S, _, _ = exchange_areas(P, n, np.ones(len(P), bool), specular=np.full(len(P), 0.8))
    assert 0.2 * S.sum() == pytest.approx(length.sum(), rel=1e-3)
    monkeypatch.undo()
    keep = w != 5                                                      # the wall at x = 0 becomes a symmetry line
    S, lost, opening = exchange_areas(P[keep], n[keep], np.ones(keep.sum(), bool), [(0, 0.0)], rho[keep])
    assert np.allclose(S @ (1 - rho[keep]), length[keep], rtol=2e-3) and opening.max() < 1e-10


def test_what_leans_over_a_mirror_from_behind_is_not_seen_in_it():
    # Floor and ceiling mirror, 1 apart. One long slanted piece passes the end of the mirror and leans over its back, facing
    # up. The image of the floor lies above it, so without care the piece would stand between the image and the mirror
    floor, mirror = wall((0, 0), (1, 0), 10, (0, 1)), wall((0, 1), (1, 1), 10, (0, -1))
    P, n, w = pieces(floor, mirror, wall((1.25, 0.7), (0.6, 1.675), 1, (0.832, 0.555)))
    S, _, opening = exchange_areas(P, n, np.ones(len(P), bool), specular=0.5 * (w == 1))
    P, n, w2 = pieces(floor, mirror)
    alone, _, _ = exchange_areas(P, n, np.ones(len(P), bool), specular=0.5 * (w2 == 1))
    assert S[w == 0][:, w == 2].max() == 0
    assert np.allclose(S[w < 2][:, w < 2], alone, atol=1e-12)


def test_no_mirror_share_changes_nothing():
    P, n, w = pieces(wall((0, 0), (1, 0), 4, (0, 1)), wall((0, 0.5), (1, 0.5), 4, (0, -1)))
    for a, b in zip(exchange_areas(P, n, w < 2), exchange_areas(P, n, w < 2, specular=np.zeros(8))):
        assert np.array_equal(a, b)


def test_light_between_perfect_mirrors_is_refused_not_followed_for_ever(monkeypatch):
    monkeypatch.setattr("concursus.viewfactors.BOUNCES", 50)
    P, n, w = pieces(wall((0, 0), (1, 0), 4, (0, 1)), wall((0, 0.5), (1, 0.5), 4, (0, -1)))
    with pytest.raises(Trapped):
        exchange_areas(P, n, w < 2, specular=np.ones(8))


def test_mirror_reflectivity_is_checked():
    for spec, e, message in ((1.2, 0.8, "between 0 and 1"), (0.3, 0.8, "more than 1"), (0.7, "0.2 + 2e-4*T", "more than 1")):
        s = gap(tamb=300)
        s["physics"][1]["boundaries"]["f1"].update(specular=spec, emissivity=e)
        with pytest.raises(ExprError, match=message):
            solve(Model(s))


def test_a_polygon_drawn_clockwise_is_meshed():
    # Netgen refused such a face, or never came back from it when the corner was a notch
    m = Model({"geometry": {"dim": 2, "shapes": [{"kind": "polygon", "points": [[-1, 1], [0, 0], [1, 1], [1, -1], [-1, -1]],
                                                  "domain": "a"}]},
               "mesh": {"h": 0.5}, "materials": {"all": {"k": 1}}, "physics": [{"type": "heat"}]})
    assert m.mesh.ne > 0
