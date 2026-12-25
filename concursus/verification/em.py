import math

import numpy as np

from . import Check, case, quiet

MU0 = 1.25663706127e-6
EPS0 = 8.8541878188e-12


@case("kohlrausch", "Bar heated by its own current", ["currents", "heat"],
      "Constant properties: T_max - T0 = sigma V^2/(8 k). With sigma = s0/(1 + a (T - T0)): "
      "theta + a theta^2/2 = s0 V^2/(8 k) (Kohlrausch)")
def kohlrausch():
    k, s0, V, L = 400.0, 5.96e7, 0.05, 0.1
    bcs = [{"type": "currents", "boundaries": {"left": {"type": "potential", "V": V}, "right": {"type": "ground"}}},
           {"type": "heat", "Q": "Q_joule", "boundaries": {"left": {"type": "temperature", "T": 300},
                                                             "right": {"type": "temperature", "T": 300}}}]
    base = {"geometry": {"template": "line", "params": {"L": L}}, "T_ref": 300, "physics": bcs}
    r = quiet({**base, "materials": {"domain": {"k": k, "sigma": s0}}})
    yield Check("constant properties: peak temperature rise (K)", r.value("T", L / 2) - 300, s0 * V * V / (8 * k), 1e-8)
    a = 0.004
    r = quiet({**base, "materials": {"domain": {"k": k, "sigma": f"{s0}/(1+{a}*(T-300))"}}})
    th = (-1 + math.sqrt(1 + 2 * a * s0 * V * V / (8 * k))) / a
    yield Check("conductivity falling with temperature: peak rise (K)", r.value("T", L / 2) - 300, th, 1e-6)
    yield Check("heat leaving = electrical power", -(r.inflow("T", "left") + r.inflow("T", "right")),
                V * r.inflow("V", "left"), 1e-8)


@case("coax_capacitance", "Capacitance of a coaxial cable", ["electrostatics"], "C per length = 2 pi eps0 eps_r / ln(b/a)")
def coax_capacitance():
    a, b, er = 0.001, 0.004, 2.3
    r = quiet({"geometry": {"template": "annulus", "params": {"Ri": a, "Ro": b}}, "order": 3,
               "materials": {"domain": {"eps_r": er}},
               "physics": [{"type": "electrostatics", "boundaries": {"inner": {"type": "potential", "V": 1.0},
                                                                       "outer": {"type": "ground"}}}]})
    C = 2 * math.pi * 8.8541878188e-12 * er / math.log(b / a)
    yield Check("from stored energy (F/m)", 2 * r.integral("we"), C, 1e-4)
    yield Check("from charge on the inner conductor (F/m)", r.inflow("V", "inner"), C, 1e-4)


@case("wire_field", "Magnetic field of a straight wire", ["magnetic"],
      "Ampere: B = mu0 I r/(2 pi R^2) inside, mu0 I/(2 pi r) outside")
def wire_field():
    R, Rb, I = 0.001, 0.03, 10.0
    r = quiet({"geometry": {"template": "wire_in_box", "params": {"R": R, "Rb": Rb}}, "order": 3,
               "mesh": {"h": 0.002, "refine": {"conductor": R / 4}}, "materials": {"all": {"mu_r": 1.0}},
               "physics": [{"type": "magnetic", "per_domain": {"conductor": {"J": I / (math.pi * R * R)}},
                            "boundaries": {"outer": {"type": "insulation"}}}]})
    yield Check("inside at R/2 (T)", r.value("Bnorm", [R / 2, 0]), MU0 * I / (4 * math.pi * R), 2e-3)
    for rr in (0.003, 0.01):
        yield Check(f"outside at r = {rr * 1e3:g} mm (T)", r.value("Bnorm", [0, rr]), MU0 * I / (2 * math.pi * rr), 1e-3)
    yield Check("energy inside the wire (J/m)", r.integral("wm", "conductor"), MU0 * I * I / (16 * math.pi), 2e-3)


@case("solenoid_field", "Field at the centre of a thick coil", ["magnetic"],
      "Biot-Savart for a finite coil: B = mu0 J (L/2) ln((Ro + sqrt(Ro^2 + L^2/4))/(Ri + sqrt(Ri^2 + L^2/4)))")
def solenoid_field():
    Rc, gap, tw, Lw, J = 0.005, 0.001, 0.004, 0.03, 2e6
    r = quiet({"geometry": {"template": "solenoid", "params": {"Rc": Rc, "Lc": 0.04, "gap": gap, "tw": tw, "Lw": Lw,
                                                                 "Rb": 0.5}},
               "order": 3, "mesh": {"refine": {"coil": 0.001, "core": 0.001}}, "materials": {"all": {"mu_r": 1.0}},
               "physics": [{"type": "magnetic", "per_domain": {"coil": {"J": J}},
                            "boundaries": {"outer": {"type": "insulation"}}}]})
    Ri, Ro, hl = Rc + gap, Rc + gap + tw, Lw / 2
    B = MU0 * J * hl * math.log((Ro + math.hypot(Ro, hl)) / (Ri + math.hypot(Ri, hl)))
    yield Check("axial field at the centre (T)", r.value("Bz", [0, 0]), B, 2e-3)


@case("rf_heating", "Radio-frequency heating of a lossy slab between electrodes", ["electrostatics", "heat"],
      "Q = omega eps0 eps'' E_rms^2 averaged over a cycle. Slab with faces held cold: rise Q L^2/(8 k). Loss that "
      "grows with temperature, eps'' = e0 (1 + b theta): theta = (cos(m (x - L/2))/cos(m L/2) - 1)/b, m^2 = b Q0/k. "
      "Two layers in series from the complex voltage divider; coaxial cable from E = V/(r ln(b/a))")
def rf_heating():
    f, V, L, er, ei, k = 27.12e6, 3000.0, 0.02, 3.2, 0.08, 0.25
    Q0 = 0.5 * 2 * math.pi * f * EPS0 * ei * (V / L) ** 2

    def slab(loss=ei, **es):
        return quiet({"geometry": {"template": "line", "params": {"L": L}}, "mesh": {"h": 5e-4}, "order": 3, "T_ref": 300,
                      "materials": {"domain": {"k": k, "eps_r": er, "eps_loss": loss}},
                      "physics": [{"type": "electrostatics", "frequency": f, **es, "boundaries": {
                          "left": {"type": "ground"}, "right": {"type": "potential", "V": V}}},
                          {"type": "heat", "Q": "Q_dielectric", "boundaries": {
                              b: {"type": "temperature", "T": 300} for b in ("left", "right")}}]})
    r = slab()
    yield Check("heating, 3 kV peak (W/m3)", r.value("Q_dielectric", L / 3), Q0, 1e-9)
    yield Check("rise in the middle (K)", r.value("T", L / 2) - 300, Q0 * L * L / (8 * k), 1e-9)
    yield Check("heating, 3 kV rms (W/m3)", slab(voltage="rms").value("Q_dielectric", L / 3), 2 * Q0, 1e-9)
    b = 0.5 * k * (math.pi / L) ** 2 / Q0           # half the value at which the slab runs away
    m = math.sqrt(b * Q0 / k)
    r = slab(loss=f"{ei}*(1 + {b!r}*(T - 300))")
    for x in (L / 2, L / 5):
        yield Check(f"loss that grows with temperature: rise at {x * 1e3:g} mm (K)", r.value("T", x) - 300,
                    (math.cos(m * (x - L / 2)) / math.cos(m * L / 2) - 1) / b, 1e-7)
    # two layers in series: the voltage splits by the complex permittivities
    d, e = (0.004, 0.012), (4.0 - 0.04j, 2.2 - 0.002j)
    r = quiet({"geometry": {"template": "layered_wall", "params": {"L1": d[0], "L2": d[1] / 2, "L3": d[1] / 2}},
               "mesh": {"h": 5e-4}, "materials": {
                   "layer1": {"eps_r": 4.0, "eps_loss": 0.04}, "layer2": {"eps_r": 2.2, "eps_loss": 0.002},
                   "layer3": {"eps_r": 2.2, "eps_loss": 0.002}},
               "physics": [{"type": "electrostatics", "frequency": f, "boundaries": {
                   "left": {"type": "ground"}, "right": {"type": "potential", "V": V}}}]})
    D = V / (d[0] / e[0] + d[1] / e[1])
    for i, x in ((0, 0.002), (1, 0.01)):
        yield Check(f"two layers: heating in layer {i + 1} (W/m3)", r.value("Q_dielectric", x),
                    math.pi * f * EPS0 * -e[i].imag * abs(D / e[i]) ** 2, 2e-4)
    a, bb = 1e-3, 5e-3
    r = quiet({"geometry": {"template": "hollow_cylinder", "params": {"Ri": a, "Ro": bb, "H": 0.01}}, "mesh": {"h": 2.5e-4},
               "order": 3, "materials": {"all": {"eps_r": er, "eps_loss": ei}},
               "physics": [{"type": "electrostatics", "frequency": f, "boundaries": {
                   "inner": {"type": "potential", "V": V}, "outer": {"type": "ground"}}}]})
    yield Check("coaxial cable: heating in all (W)", r.integral("Q_dielectric"),
                math.pi * f * EPS0 * ei * 2 * math.pi * 0.01 * V * V / math.log(bb / a), 1e-6)
