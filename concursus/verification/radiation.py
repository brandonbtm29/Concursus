import math

import numpy as np

from . import Check, case, quiet

SB = 5.670374419e-8
C2 = 1.438776877e-2         # second radiation constant (m K)


def _rings(radii, bodies, heat, surfaces, h=0.1, **kw):
    """Rings around each other with empty gaps: ``radii`` pairs (inside, outside) from the centre outward."""
    shapes = []
    for i in reversed(range(len(radii))):
        a, b = radii[i]
        shapes += [{"kind": "circle", "r": b, "domain": f"ring{i}", "boundary": f"out{i}"}]
        if a:
            shapes += [{"kind": "circle", "r": a, "op": "cut", "boundary": f"in{i}"}]
    rad = [{"type": "surface_radiation", "boundaries": {b: {"type": "surface", "emissivity": e} for b, e in s.items()}}
           for s in surfaces]
    return {"geometry": {"dim": 2, "shapes": shapes}, "mesh": {"h": h}, "materials": bodies,
            "physics": [{"type": "heat", **heat}, *rad], **kw}


def _root(f, lo, hi):
    from scipy.optimize import brentq
    return brentq(f, lo, hi, xtol=1e-12, rtol=1e-14)


@case("radiating_cylinders", "Radiation across the gap between two rings that also conduct", ["heat", "surface_radiation"],
      "Long concentric cylinders, grey and diffuse: Q = sigma 2 pi r1 (T1^4 - T2^4)/(1/e1 + (r1/r2)(1/e2 - 1)), in series "
      "with Q = 2 pi k dT/ln(ro/ri) in each ring (Incropera and DeWitt, Modest). With an emissivity that depends on "
      "temperature the same equations hold with its value at the surface")
def radiating_cylinders():
    r, k1, k2, Th, Tc = (0.5, 1.0, 1.5, 2.0), 20.0, 5.0, 1000.0, 300.0
    R1, R2 = math.log(r[1] / r[0]) / (2 * math.pi * k1), math.log(r[3] / r[2]) / (2 * math.pi * k2)
    for label, e1, f1 in (("constant emissivity", 0.8, lambda T: 0.8),
                          ("emissivity rising with T", "0.1 + 6e-4*T", lambda T: 0.1 + 6e-4 * T)):
        def exact(Q):
            T1, T2 = Th - Q * R1, Tc + Q * R2
            return Q - SB * 2 * math.pi * r[1] * (T1 ** 4 - T2 ** 4) / (1 / f1(T1) + r[1] / r[2] * (1 / 0.6 - 1))
        Q = _root(exact, 0.0, min((Th - 300) / R1, 2e5))
        res = quiet(_rings([(r[0], r[1]), (r[2], r[3])], {"ring0": {"k": k1}, "ring1": {"k": k2}},
                           {"boundaries": {"in0": {"type": "temperature", "T": Th}, "out1": {"type": "temperature", "T": Tc}}},
                           [{"out0": e1, "in1": 0.6}]))
        yield Check(f"{label}: heat across (W/m)", res.inflow("T", "in0"), Q, 1e-5)
        yield Check(f"{label}: hot surface (K)", res.average("T", "out0"), Th - Q * R1, 1e-5)
        yield Check(f"{label}: cold surface (K)", res.average("T", "in1"), Tc + Q * R2, 1e-5)
        yield Check(f"{label}: heat balance", res.balance()["T"]["gap"], 0, 1e-9)
    # the gap filled with still air, which conducts beside the radiation; the inner ring carries a heat source
    kg, power = 0.05, 2000.0
    res = quiet({"geometry": {"dim": 2, "shapes": [
        {"kind": "circle", "r": 1.6, "domain": "wall", "boundary": "rim"},
        {"kind": "circle", "r": 1.5, "op": "embed", "domain": "air", "boundary": "wall_side"},
        {"kind": "circle", "r": 1.0, "op": "embed", "domain": "rod", "boundary": "rod_side"}]},
        "mesh": {"h": 0.1}, "materials": {"wall": {"k": 1e6}, "air": {"k": kg}, "rod": {"k": 1e6}},
        "physics": [{"type": "heat", "per_domain": {"rod": {"Q": power / math.pi}},
                     "boundaries": {"rim": {"type": "temperature", "T": Tc}}},
                    {"type": "surface_radiation", "domains": ["wall", "rod"], "boundaries": {
                        "rod_side": {"type": "surface", "emissivity": 0.8}, "wall_side": {"type": "surface", "emissivity": 0.6}}}]})
    T1 = _root(lambda T: 2 * math.pi * kg * (T - Tc) / math.log(1.5) + SB * 2 * math.pi * (T ** 4 - Tc ** 4)
               / (1 / 0.8 + (1 / 0.6 - 1) / 1.5) - power, Tc, 2000)
    yield Check("rise of a heated rod, air conducting in the gap (K)", res.average("T", "rod") - Tc, T1 - Tc, 1e-4)


@case("radiation_shield", "A shield that hangs free between two rings", ["heat", "surface_radiation"],
      "Three concentric rings, the middle one held by radiation alone: the two gap formulas and the three conduction "
      "formulas in series. The inner ring cannot see the outer one")
def radiation_shield():
    r, k, Th, Tc, es = (0.5, 1.0, 1.2, 1.25, 1.5, 2.0), (20.0, 15.0, 5.0), 1000.0, 300.0, 0.1
    R = [math.log(r[2 * i + 1] / r[2 * i]) / (2 * math.pi * k[i]) for i in range(3)]

    def chain(Q):
        T = Th - Q * R[0]
        out = [T]
        for ri, ro, ei, eo, Rs in ((r[1], r[2], 0.8, es, R[1]), (r[3], r[4], es, 0.6, R[2])):
            T4 = T ** 4 - Q * (1 / ei + ri / ro * (1 / eo - 1)) / (SB * 2 * math.pi * ri)
            T = math.copysign(abs(T4) ** 0.25, T4)
            out.append(T)
            T = T - Q * Rs
            out.append(T)
        return out
    Q = _root(lambda q: chain(q)[-1] - Tc, 0.0, 3e4)
    res = quiet(_rings([(r[0], r[1]), (r[2], r[3]), (r[4], r[5])],
                       {f"ring{i}": {"k": k[i]} for i in range(3)},
                       {"boundaries": {"in0": {"type": "temperature", "T": Th}, "out2": {"type": "temperature", "T": Tc}}},
                       [{"out0": 0.8, "in1": es, "out1": es, "in2": 0.6}]))
    yield Check("heat across (W/m)", res.inflow("T", "in0"), Q, 2e-5)
    yield Check("inner face of the shield (K)", res.average("T", "in1"), chain(Q)[1], 2e-5)
    yield Check("outer face of the shield (K)", res.average("T", "out1"), chain(Q)[2], 2e-5)
    yield Check("heat balance", res.balance()["T"]["gap"], 0, 1e-9)


def _facing(e1, e2, h, gap=0.5, half=False, T=(1000.0, 400.0), surroundings=300.0, blocker=None):
    """Two plates of width 1 facing each other, their faces held at fixed temperatures."""
    x0 = 0.0 if half else -0.5
    slab = {"kind": "rectangle", "x": x0, "w": 0.5 - x0, "h": 0.1}
    shapes = [{**slab, "y": -0.1, "domain": "low"}, {**slab, "y": gap, "domain": "high"}]
    pick = {"face1": f"abs(y) < 1e-6 and x > {x0} and x < 0.5", "face2": f"abs(y - {gap}) < 1e-6 and x > {x0} and x < 0.5"}
    faces, heat = {"face1": e1, "face2": e2}, {"face1": T[0], "face2": T[1]}
    if blocker:
        shapes.append({"kind": "rectangle", "x": -blocker / 2, "w": blocker, "y": gap / 2 - 5e-4, "h": 1e-3, "domain": "bar",
                       "boundary": "bar"})
        faces["bar"], heat["bar"] = 1.0, T[1]
    rad = {"type": "surface_radiation", "T_amb": surroundings, "boundaries": {
        b: {"type": "surface", "emissivity": e} for b, e in faces.items()}, **({"mirror_x": 0} if half else {})}
    return quiet({"geometry": {"dim": 2, "shapes": shapes, "select": pick}, "mesh": {"h": h}, "materials": {"all": {"k": 1.0}},
                  "physics": [{"type": "heat", "boundaries": {b: {"type": "temperature", "T": t} for b, t in heat.items()}},
                              rad]})


@case("radiating_plates", "Two facing plates open to the surroundings", ["heat", "surface_radiation"],
      "Black: Hottel's crossed strings, F12 = sqrt(1 + (H/W)^2) - H/W. Grey: the radiosity varies along the plates and "
      "follows from a pair of integral equations, solved here with 200 Gauss points. A plate half hidden by a bar: "
      "crossed strings through the two gaps beside it")
def radiating_plates():
    T1, T2, Ta, H = 1000.0, 400.0, 300.0, 0.5
    F = math.sqrt(1 + H * H) - H
    E1, E2, Ea = (SB * T ** 4 for T in (T1, T2, Ta))
    r = _facing(1.0, 1.0, 0.1)
    yield Check("black, heat leaving the hot face (W/m)", r.integral("q_rad", "face1"), E1 - F * E2 - (1 - F) * Ea, 1e-6)
    yield Check("black, heat leaving the cold face (W/m)", r.integral("q_rad", "face2"), E2 - F * E1 - (1 - F) * Ea, 1e-6)
    x, w = np.polynomial.legendre.leggauss(200)
    x, w = x / 2, w / 2
    K = 0.5 * H * H / (H * H + (x[:, None] - x) ** 2) ** 1.5 * w
    amb = (1 - K.sum(1)) * Ea
    for e1, e2 in ((0.8, 0.6), (0.3, 0.3)):
        A = np.block([[np.eye(200), -(1 - e1) * K], [-(1 - e2) * K, np.eye(200)]])
        J = np.linalg.solve(A, np.concatenate([e1 * E1 + (1 - e1) * amb, e2 * E2 + (1 - e2) * amb]))
        q1 = w @ (J[:200] - K @ J[200:] - amb)
        q2 = w @ (J[200:] - K @ J[:200] - amb)
        r = _facing(e1, e2, 0.04)
        yield Check(f"emissivities {e1} and {e2}: hot face (W/m)", r.integral("q_rad", "face1"), q1, 1e-4)
        yield Check(f"emissivities {e1} and {e2}: cold face (W/m)", r.integral("q_rad", "face2"), q2, 1e-4)
    r = _facing(0.8, 0.6, 0.04, half=True)
    r2 = _facing(0.8, 0.6, 0.04)
    yield Check("half the model with a mirror plane (W/m)", 2 * r.integral("q_rad", "face1"), r2.integral("q_rad", "face1"), 1e-5)
    # A bar over the middle half, half way up. Strings through one gap, bent round the end of the bar at P: the
    # crossed ones AP + PD and BP + PC, the others AC = 1 and BP + PD. Half the difference is AP - 1/2, for each gap
    r = _facing(1.0, 1.0, 0.05, gap=1.0, T=(1000.0, 1.0), surroundings=1.0, blocker=0.5)
    yield Check("share of the view that gets past a bar", r.integral("G_rad", "face2") / E1, 2 * (math.hypot(0.25, 0.5) - 0.5),
                2e-3)


@case("radiation_bands", "Surfaces whose emissivity depends on wavelength", ["heat", "surface_radiation"],
      "Share of black body radiation below a wavelength: tables in Incropera and DeWitt. Concentric cylinders with two "
      "wavelength bands: the gap formula in each band, with the band's share of sigma T^4 from Planck's law "
      "integrated numerically")
def radiation_bands():
    from scipy.integrate import quad

    from ..expr import numeric
    for lt, share in ((1000, 0.000321), (2000, 0.066728), (3000, 0.273232), (4000, 0.480877), (6000, 0.737818),
                      (10000, 0.914199)):
        yield Check(f"share below {lt} um K", numeric(f"blackbody_below({lt}[um])"), share, 2e-3 if lt == 1000 else 5e-5)

    def below(lam, T):
        z = C2 / (lam * T)
        return 15 / math.pi ** 4 * quad(lambda s: s ** 3 / math.expm1(s), z, z + 80, epsabs=0, epsrel=1e-11, limit=200)[0]
    r1, r2, T1, T2, split = 1.0, 1.5, 2400.0, 500.0, 3e-6
    e = {"short": (0.35, 0.15), "long": (0.2, 0.9)}
    Q = {}
    for b, (a1, a2) in e.items():
        f1, f2 = below(split, T1), below(split, T2)
        f1, f2 = (f1, f2) if b == "short" else (1 - f1, 1 - f2)
        Q[b] = SB * 2 * math.pi * r1 * (f1 * T1 ** 4 - f2 * T2 ** 4) / (1 / a1 + r1 / r2 * (1 / a2 - 1))
    spec = _rings([(0.9, r1), (r2, 1.6)], {"all": {"k": 10.0}},
                  {"boundaries": {"out0": {"type": "temperature", "T": T1}, "in1": {"type": "temperature", "T": T2}}}, [])
    for b, (a1, a2) in e.items():
        spec["physics"].append({"type": "surface_radiation", "tag": b, **({"below": split} if b == "short" else {"above": split}),
                                "boundaries": {"out0": {"type": "surface", "emissivity": a1},
                                               "in1": {"type": "surface", "emissivity": a2}}})
    r = quiet(spec)
    for b in e:
        yield Check(f"{b} waves: heat across (W/m)", r.integral(f"q_rad_{b}", "out0"), Q[b], 1e-5)


@case("mirror_groove", "Polished flat surfaces: a right-angled groove and a wall seen in a mirror", ["heat", "surface_radiation"],
      "Images in flat mirrors (Sparrow and Lin 1965, Int. J. Heat Mass Transfer 8, 769-779) with Hottel's crossed strings. "
      "A mirror groove of 90 degrees, as in Sparrow and Lin 1962 (Int. J. Heat Mass Transfer 5, 1111-1115): unfolded it is "
      "a square with the opening as one side, so light that enters is reflected once with probability 2 - sqrt(2) and twice "
      "with sqrt(2) - 1, and the opening emits 1 - (2 - sqrt(2)) r - (sqrt(2) - 1) r^2 of what a black one would")
def mirror_groove():
    T, Ta, c = 900.0, 300.0, math.sqrt(0.5)
    for r in (0.7, 0.95):
        for half in (False, True):
            pts = [[0, 0], [c, c], [c, -0.3], [0, -0.3]] if half else [[-c, c], [0, 0], [c, c], [c, -0.3], [-c, -0.3]]
            res = quiet({"geometry": {"dim": 2, "shapes": [{"kind": "polygon", "points": pts, "domain": "block"}],
                                      "select": {"groove": f"abs(y - abs(x)) < 1e-6 and y < {c}"}},
                         "mesh": {"h": 0.15}, "materials": {"all": {"k": 1.0}},
                         "physics": [{"type": "heat", "boundaries": {"groove": {"type": "temperature", "T": T}}},
                                     {"type": "surface_radiation", "T_amb": Ta, **({"mirror_x": 0} if half else {}),
                                      "boundaries": {"groove": {"type": "surface", "emissivity": 1 - r, "specular": r}}}]})
            share = 1 - (2 - math.sqrt(2)) * r - (math.sqrt(2) - 1) * r * r
            yield Check(f"mirror reflectivity {r}{', half the groove' if half else ''}: heat radiated (W/m)",
                        res.integral("q_rad", "groove") * (2 if half else 1), math.sqrt(2) * share * SB * (T ** 4 - Ta ** 4), 1e-8)
    # two black strips in one plane cannot see each other, except in the mirror above them
    r = 0.6
    slab = {"kind": "rectangle", "h": 0.1}
    res = quiet({"geometry": {"dim": 2, "shapes": [{**slab, "x": -1, "w": 0.5, "y": -0.1, "domain": "hot"},
                                                   {**slab, "x": 0.5, "w": 0.5, "y": -0.1, "domain": "cold"},
                                                   {**slab, "x": -1.5, "w": 3, "y": 0.5, "domain": "plate"}],
                              "select": {"hot_top": "abs(y) < 1e-6 and x < 0", "cold_top": "abs(y) < 1e-6 and x > 0",
                                         "polished": "abs(y - 0.5) < 1e-6"}},
                 "mesh": {"h": 0.1}, "materials": {"all": {"k": 1.0}},
                 "physics": [{"type": "heat", "boundaries": {b: {"type": "temperature", "T": t} for b, t in (
                                 ("hot_top", 1000.0), ("cold_top", 1.0), ("polished", 1.0))}},
                             {"type": "surface_radiation", "T_amb": 1.0, "boundaries": {
                                 "hot_top": {"type": "surface", "emissivity": 1}, "cold_top": {"type": "surface", "emissivity": 1},
                                 "polished": {"type": "surface", "emissivity": 1 - r, "specular": r}}}]})
    seen = (2 * math.hypot(1.5, 1) - math.hypot(1, 1) - math.hypot(2, 1)) / 2
    yield Check("strip seen in a mirror: radiation that arrives (W/m)", res.integral("G_rad", "cold_top"),
                r * abs(seen) * SB * 1000.0 ** 4, 1e-6)


@case("mirror_tube", "A hot rod inside a polished tube", ["heat", "surface_radiation"],
      "Long concentric cylinders, the outer one a mirror: what leaves the rod is always reflected back to the rod, so the "
      "outer radius drops out and Q = sigma 2 pi r1 (T1^4 - T2^4)/(1/e1 + 1/e2 - 1). With even reflection the last part is "
      "1/e1 + (r1/r2)(1/e2 - 1), which gives 31 % more here. Both are in Howell and Siegel 1969, Thermal Radiation Heat "
      "Transfer, volume 2, NASA SP-164, table 4-I and equation 4-1 (ntrs.nasa.gov/citations/19690020939)")
def mirror_tube():
    T1, T2, r1, r2, e1, e2 = 1000.0, 400.0, 1.0, 1.5, 0.6, 0.2
    spec = _rings([(0.9, r1), (r2, 1.6)], {"all": {"k": 10.0}},
                  {"boundaries": {"out0": {"type": "temperature", "T": T1}, "in1": {"type": "temperature", "T": T2}}},
                  [{"out0": e1, "in1": e2}])
    flux = SB * 2 * math.pi * r1 * (T1 ** 4 - T2 ** 4)
    spec["physics"][1]["boundaries"]["in1"]["specular"] = 1 - e2
    r = quiet(spec)
    yield Check("polished tube: heat across (W/m)", r.integral("q_rad", "out0"), flux / (1 / e1 + 1 / e2 - 1), 5e-4)
    yield Check("polished tube: heat balance", r.balance()["T"]["gap"], 0, 1e-9)
    del spec["physics"][1]["boundaries"]["in1"]["specular"]
    yield Check("the same tube, reflecting evenly (W/m)", quiet(spec).integral("q_rad", "out0"),
                flux / (1 / e1 + r1 / r2 * (1 / e2 - 1)), 1e-5)
    # an elliptical mirror sends what leaves one focus to the other: only the direct part misses the mirror
    a, b, rho, near, far = 1.0, 0.8, 0.9, 0.004, 0.1
    c = math.sqrt(a * a - b * b)
    res = quiet({"geometry": {"dim": 2, "shapes": [
        {"kind": "ellipse", "rx": 1.1, "ry": 0.9, "domain": "shell"}, {"kind": "ellipse", "rx": a, "ry": b, "op": "cut", "boundary": "mirror"},
        {"kind": "circle", "x": -c, "r": near, "domain": "lamp", "boundary": "lamp_side"},
        {"kind": "circle", "x": c, "r": far, "domain": "part", "boundary": "part_side"}]},
        "mesh": {"h": 0.1, "refine": {"lamp": 0.002, "part": 0.05}}, "materials": {"all": {"k": 1.0}},
        "physics": [{"type": "heat", "boundaries": {n: {"type": "temperature", "T": t} for n, t in (
                        ("lamp_side", 1000.0), ("part_side", 1.0), ("mirror", 1.0))}},
                    {"type": "surface_radiation", "boundaries": {
                        "lamp_side": {"type": "surface", "emissivity": 1}, "part_side": {"type": "surface", "emissivity": 1},
                        "mirror": {"type": "surface", "emissivity": 1 - rho, "specular": rho}}}]})
    direct = math.asin(far / (2 * c)) / math.pi
    yield Check("elliptical mirror: share of a small lamp's heat that reaches the other focus",
                -res.integral("q_rad", "part_side") / res.integral("q_rad", "lamp_side"), direct + rho * (1 - direct), 1e-2)


@case("radiation_cooling", "A hot rod cooling by radiation inside a cold tube", ["heat", "surface_radiation"],
      "Uniform rod: C dT/dt = -g (T^4 - Tw^4) with g = sigma 2 pi r1/(1/e1 + (r1/r2)(1/e2 - 1)), integrated in closed "
      "form: t = C/(4 g Tw^3) [ln((T + Tw)/(T - Tw)) + 2 atan(T/Tw)] from T0 to T")
def radiation_cooling():
    r1, r2, T0, Tw, rc = 0.01, 0.02, 900.0, 300.0, 2e6
    g = SB * 2 * math.pi * r1 / (1 / 0.7 + r1 / r2 * (1 / 0.4 - 1))
    C = rc * math.pi * r1 ** 2

    def clock(T):
        return C / (4 * g * Tw ** 3) * (math.log((T + Tw) / (T - Tw)) + 2 * math.atan(T / Tw))
    t_end = 1200.0
    T = _root(lambda q: clock(q) - clock(T0) - t_end, Tw + 1e-6, T0)
    spec = _rings([(0, r1), (r2, 0.022)], {"ring0": {"k": 1e5, "rho": 2000, "cp": rc / 2000}, "ring1": {"k": 1e5, "rho": 2000, "cp": 1000}},
                  {"initial": {"T": T0}, "boundaries": {"out1": {"type": "temperature", "T": Tw}, "in1": {"type": "temperature", "T": Tw}}},
                  [{"out0": 0.7, "in1": 0.4}], h=0.002, study={"type": "transient", "t_end": t_end, "tol": 1e-6})
    r = quiet(spec)
    yield Check(f"temperature after {t_end:g} s (K)", r.average("T", "ring0"), T, 2e-4)
    yield Check("heat balance while cooling", r.balance()["T"]["gap"], 0, 2e-5)
