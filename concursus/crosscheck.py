"""Independent cross-check: the same problems solved a second time with scikit-fem.

Nothing is shared with the main solver except the statement of each problem. The scikit-fem side
has its own meshes (structured, where Concursus uses Netgen's unstructured ones), its own weak
forms written out here by hand, and SciPy's linear algebra. The problems are chosen to have no
closed-form answer, so this complements ``concursus verify`` rather than repeating it.
Agreement within 2 % is the pass mark; with these meshes it is usually far closer.

    concursus crosscheck            (needs: pip install scikit-fem)
"""
from __future__ import annotations

import numpy as np

from .verification import Check

TOL = 0.02
CHECKS = {}


def cross(name, title):
    def deco(fn):
        CHECKS[name] = (title, fn)
        return fn
    return deco


def _c(spec):
    from .model import Model
    from .solver import solve
    return solve(Model(spec))


def _sq(n, W=1.0, H=1.0):
    from skfem import MeshTri
    m = MeshTri.init_tensor(np.linspace(0, W, n + 1), np.linspace(0, H, n + 1))
    return m.with_boundaries({"left": lambda x: np.isclose(x[0], 0), "right": lambda x: np.isclose(x[0], W),
                              "bottom": lambda x: np.isclose(x[1], 0), "top": lambda x: np.isclose(x[1], H)})


def _at(basis, x, pts):
    return basis.interpolator(x)(np.atleast_2d(np.asarray(pts, float)).T)


# ---------------------------------------------------------------- 1
@cross("heat_lshape", "Conduction with a source and convective cooling in an L-shaped plate")
def heat_lshape():
    from skfem import Basis, BilinearForm, ElementTriP2, FacetBasis, LinearForm, MeshTri, condense, solve
    from skfem.helpers import dot, grad
    k, Q, h, Te = 15.0, 2e5, 40.0, 300.0
    r = _c({"geometry": {"dim": 2, "shapes": [{"kind": "rectangle", "w": 1, "h": 1, "domain": "plate"},
                                               {"kind": "rectangle", "x": 0.5, "y": 0.5, "w": 0.5, "h": 0.5, "op": "cut"}]},
            "mesh": {"h": 0.03}, "materials": {"plate": {"k": k, "rho": 1, "cp": 1}},
            "physics": [{"type": "heat", "Q": Q, "boundaries": {
                "left": {"type": "temperature", "T": 350}, "interface": {"type": "convection", "h": h, "T_ext": Te}}}]})
    n = 48
    m = MeshTri.init_tensor(np.linspace(0, 1, n + 1), np.linspace(0, 1, n + 1))
    mid = m.p[:, m.t].mean(axis=1)
    m = m.remove_elements(np.nonzero((mid[0] > 0.5) & (mid[1] > 0.5))[0])
    m = m.with_boundaries({"left": lambda x: np.isclose(x[0], 0),
                           "notch": lambda x: (np.isclose(x[0], 0.5) & (x[1] > 0.5 - 1e-9)) | (np.isclose(x[1], 0.5) & (x[0] > 0.5 - 1e-9))})
    b = Basis(m, ElementTriP2())
    fb = FacetBasis(m, ElementTriP2(), facets=m.boundaries["notch"])
    A = BilinearForm(lambda u, v, w: k * dot(grad(u), grad(v))).assemble(b) + BilinearForm(lambda u, v, w: h * u * v).assemble(fb)
    f = LinearForm(lambda v, w: Q * v).assemble(b) + LinearForm(lambda v, w: h * Te * v).assemble(fb)
    x = b.zeros()
    D = b.get_dofs("left")
    x[D] = 350.0
    x = solve(*condense(A, f, x=x, D=D))
    area = 0.75
    yield Check("temperature at (0.75, 0.25) (K)", r.value("T", [0.75, 0.25]), float(_at(b, x, [0.75, 0.25])[0]), TOL)
    yield Check("mean temperature (K)", r.average("T"), float(LinearForm(lambda v, w: v).assemble(b) @ x) / area, TOL)
    yield Check("hottest point (K)", r.maximum("T"), float(x.max()), TOL)


# ---------------------------------------------------------------- 2
@cross("dielectric_step", "Capacitor half filled with a dielectric, field energy")
def dielectric_step():
    from skfem import Basis, BilinearForm, ElementTriP2, condense, solve
    from skfem.helpers import dot, grad
    e0 = 8.8541878128e-12
    r = _c({"geometry": {"dim": 2, "shapes": [{"kind": "rectangle", "w": 1, "h": 1, "domain": "air"},
                                               {"kind": "rectangle", "x": 0.0, "y": 0.0, "w": 0.5, "h": 0.5, "op": "embed", "domain": "slab"}]},
            "mesh": {"h": 0.03}, "materials": {"air": {"eps_r": 1}, "slab": {"eps_r": 6}},
            "physics": [{"type": "electrostatics", "boundaries": {"bottom": {"type": "ground"}, "top": {"type": "potential", "V": 100}}}]})
    m = _sq(48)
    b = Basis(m, ElementTriP2())

    def a(u, v, w):
        er = 1.0 + 5.0 * ((w.x[0] < 0.5) & (w.x[1] < 0.5))
        return e0 * er * dot(grad(u), grad(v))
    A = BilinearForm(a).assemble(b)
    x = b.zeros()
    top, bot = b.get_dofs("top"), b.get_dofs("bottom")
    x[top] = 100.0
    x = solve(*condense(A, b.zeros(), x=x, D=np.concatenate([top.all(), bot.all()])))
    yield Check("field energy per metre (J/m)", r.integral("we"), 0.5 * float(x @ (A @ x)), TOL)
    yield Check("potential at (0.25, 0.5), the top of the slab (V)", r.value("V", [0.25, 0.5]), float(_at(b, x, [0.25, 0.5])[0]), TOL)
    yield Check("potential at (0.75, 0.25) (V)", r.value("V", [0.75, 0.25]), float(_at(b, x, [0.75, 0.25])[0]), TOL)


# ---------------------------------------------------------------- 3
@cross("short_beam", "Short clamped beam under shear on its end (plane stress)")
def short_beam():
    from skfem import Basis, BilinearForm, ElementTriP2, ElementVector, FacetBasis, LinearForm, condense, solve
    from skfem.helpers import ddot, sym_grad, trace
    E, nu, L, H, tau = 70e9, 0.33, 0.3, 0.1, 2e6
    r = _c({"geometry": {"template": "rectangle", "params": {"W": L, "H": H}}, "mesh": {"h": 0.01},
            "materials": {"domain": {"E": E, "nu": nu}},
            "physics": [{"type": "solid", "plane": "stress", "boundaries": {
                "left": {"type": "fixed"}, "right": {"type": "traction", "f": ["0", f"{-tau}"]}}}]})
    mu, lam = E / (2 * (1 + nu)), E * nu / (1 - nu * nu)          # plane stress: lambda* = E nu/(1 - nu^2)
    from skfem import MeshTri
    m = MeshTri.init_tensor(np.linspace(0, L, 61), np.linspace(0, H, 21)).with_boundaries(
        {"left": lambda x: np.isclose(x[0], 0), "right": lambda x: np.isclose(x[0], L)})
    el = ElementVector(ElementTriP2())
    b, fb = Basis(m, el), FacetBasis(m, el, facets=m.boundaries["right"])

    def a(u, v, w):
        return 2 * mu * ddot(sym_grad(u), sym_grad(v)) + lam * trace(sym_grad(u)) * trace(sym_grad(v))
    A = BilinearForm(a).assemble(b)
    f = LinearForm(lambda v, w: -tau * v[1]).assemble(fb)
    x = solve(*condense(A, f, D=b.get_dofs("left")))
    uy = _at(b, x, [L, H / 2])
    yield Check("deflection of the end, mid height (m)", r.value("uy", [L, H / 2]), float(np.ravel(uy)[1]), TOL)
    ux = _at(b, x, [L, H])
    yield Check("horizontal shift of the top corner (m)", r.value("ux", [L, H]), float(np.ravel(ux)[0]), TOL)


# ---------------------------------------------------------------- 4
@cross("stokes_cavity", "Creeping flow in a cavity driven by its lid")
def stokes_cavity():
    from scipy.sparse import bmat
    from skfem import Basis, BilinearForm, ElementTriP1, ElementTriP2, ElementVector, condense, solve
    from skfem.helpers import ddot, div, grad
    mu, U = 0.5, 1.0
    lid = "16*x^2*(1-x)^2"            # a lid speed that falls to zero at the corners
    r = _c({"geometry": {"template": "rectangle"}, "mesh": {"h": 0.04}, "materials": {"domain": {"rho": 1, "mu": mu}},
            "physics": [{"type": "flow", "inertia": False, "boundaries": {
                "left": {"type": "wall"}, "right": {"type": "wall"}, "bottom": {"type": "wall"},
                "top": {"type": "velocity", "u": [lid, "0"]}}}]})
    m = _sq(40)
    bu, bp = Basis(m, ElementVector(ElementTriP2()), intorder=4), Basis(m, ElementTriP1(), intorder=4)
    A = BilinearForm(lambda u, v, w: mu * ddot(grad(u), grad(v))).assemble(bu)
    B = BilinearForm(lambda u, q, w: -div(u) * q).assemble(bu, bp)
    K = bmat([[A, B.T], [B, None]], "csr")
    x = np.zeros(K.shape[0])
    top = bu.get_dofs("top")
    xt = bu.doflocs[0, top.all()]
    ux_top = bu.get_dofs("top").all()[::1]
    walls = np.unique(np.concatenate([bu.get_dofs(n).all() for n in ("left", "right", "bottom", "top")]))
    # x-components on the lid: every vector dof whose component index is 0
    comp = np.zeros(bu.N, int)
    comp[bu.nodal_dofs[1]] = 1
    comp[bu.facet_dofs[1]] = 1
    for d in ux_top:
        if comp[d] == 0:
            xx = bu.doflocs[0, d]
            x[d] = 16 * xx ** 2 * (1 - xx) ** 2 * U
    D = np.concatenate([walls, [bu.N]])           # all wall velocities and one pressure
    x = solve(*condense(K, np.zeros(K.shape[0]), x=x, D=D))
    u = x[:bu.N]
    for pt in ([0.5, 0.5], [0.5, 0.8], [0.25, 0.6]):
        got = np.ravel(_at(bu, u, pt))
        yield Check(f"u at ({pt[0]}, {pt[1]}) (m/s)", r.value("u", pt), float(got[0]), TOL)
    got = np.ravel(_at(bu, u, [0.25, 0.6]))
    yield Check("v at (0.25, 0.6) (m/s)", r.value("v", [0.25, 0.6]), float(got[1]), TOL)


# ---------------------------------------------------------------- 5
@cross("darcy_variable", "Porous flow through a block whose permeability varies in space")
def darcy_variable():
    from skfem import Basis, BilinearForm, ElementTriP2, condense, solve
    from skfem.helpers import dot, grad
    mu, k0 = 1e-3, 1e-11
    r = _c({"geometry": {"template": "rectangle"}, "mesh": {"h": 0.03},
            "physics": [{"type": "darcy", "permeability": f"{k0}*(1+4*x)*(1+3*sin(pi*y)^2)", "mu": mu, "boundaries": {
                "left": {"type": "pressure", "p": 1e5}, "right": {"type": "pressure", "p": 0}}}]})
    m = _sq(48)
    b = Basis(m, ElementTriP2(), intorder=6)

    def a(u, v, w):
        return k0 * (1 + 4 * w.x[0]) * (1 + 3 * np.sin(np.pi * w.x[1]) ** 2) / mu * dot(grad(u), grad(v))
    A = BilinearForm(a).assemble(b)
    x = b.zeros()
    L_, R_ = b.get_dofs("left").all(), b.get_dofs("right").all()
    x[L_] = 1e5
    x = solve(*condense(A, b.zeros(), x=x, D=np.concatenate([L_, R_])))
    yield Check("flow through the block per metre (m2/s)", r.inflow("pd", "left"), float(x @ (A @ x)) / 1e5, TOL)
    yield Check("pressure at the centre (Pa)", r.value("pd", [0.5, 0.5]), float(_at(b, x, [0.5, 0.5])[0]), TOL)
    yield Check("pressure at (0.25, 0.1) (Pa)", r.value("pd", [0.25, 0.1]), float(_at(b, x, [0.25, 0.1])[0]), TOL)


# ---------------------------------------------------------------- 6
@cross("swirl_transport", "A species carried by a swirling flow with a first-order reaction")
def swirl_transport():
    from skfem import Basis, BilinearForm, ElementTriP2, condense, solve
    from skfem.helpers import dot, grad
    D, kr, U = 0.02, 0.5, 1.0
    vel = [f"{U}*sin(pi*x)*cos(pi*y)", f"{-U}*cos(pi*x)*sin(pi*y)"]
    r = _c({"geometry": {"template": "rectangle"}, "mesh": {"h": 0.025},
            "physics": [{"type": "species", "species": {"c": {"D": D, "R": f"-{kr}*c"}}, "velocity": vel, "boundaries": {
                "left": {"type": "concentration", "c": 1.0}, "right": {"type": "concentration", "c": 0.0}}}]})
    m = _sq(80)
    b = Basis(m, ElementTriP2(), intorder=6)

    def a(u, v, w):
        ux = U * np.sin(np.pi * w.x[0]) * np.cos(np.pi * w.x[1])
        uy = -U * np.cos(np.pi * w.x[0]) * np.sin(np.pi * w.x[1])
        return D * dot(grad(u), grad(v)) + (ux * grad(u)[0] + uy * grad(u)[1]) * v + kr * u * v
    A = BilinearForm(a).assemble(b)
    x = b.zeros()
    L_, R_ = b.get_dofs("left").all(), b.get_dofs("right").all()
    x[L_] = 1.0
    x = solve(*condense(A, b.zeros(), x=x, D=np.concatenate([L_, R_])))
    for pt in ([0.5, 0.5], [0.5, 0.9], [0.8, 0.2]):
        yield Check(f"concentration at ({pt[0]}, {pt[1]})", r.value("c", pt), float(_at(b, x, pt)[0]), TOL)


# ---------------------------------------------------------------- 7
@cross("quench", "A hot square plate cooled from two sides, temperature history")
def quench():
    from scipy.sparse.linalg import splu
    from skfem import Basis, BilinearForm, ElementTriP2, FacetBasis, LinearForm
    from skfem.helpers import dot, grad
    k, rho, cp, h, Te, T0, W = 20.0, 7800.0, 500.0, 500.0, 300.0, 900.0, 0.1
    tend = 120.0
    r = _c({"geometry": {"template": "rectangle", "params": {"W": W, "H": W}}, "mesh": {"h": W / 20},
            "materials": {"domain": {"k": k, "rho": rho, "cp": cp}},
            "physics": [{"type": "heat", "initial": {"T": T0}, "boundaries": {
                "right": {"type": "convection", "h": h, "T_ext": Te}, "top": {"type": "convection", "h": h, "T_ext": Te}}}],
            "study": {"type": "transient", "times": [tend], "tol": 1e-5}})
    m = _sq(32, W, W)
    b = Basis(m, ElementTriP2())
    fb = FacetBasis(m, ElementTriP2(), facets=np.concatenate([m.boundaries["right"], m.boundaries["top"]]))
    K = BilinearForm(lambda u, v, w: k * dot(grad(u), grad(v))).assemble(b) + BilinearForm(lambda u, v, w: h * u * v).assemble(fb)
    M = BilinearForm(lambda u, v, w: rho * cp * u * v).assemble(b)
    f = LinearForm(lambda v, w: h * Te * v).assemble(fb)
    n = 1200
    dt = tend / n
    lu = splu((M / dt + 0.5 * K).tocsc())          # Crank-Nicolson, 1200 steps
    x = np.full(b.N, T0)
    for _ in range(n):
        x = lu.solve((M / dt - 0.5 * K) @ x + f)
    for pt in ([0.0, 0.0], [W / 2, W / 2], [W, W]):
        yield Check(f"temperature at ({pt[0]:g}, {pt[1]:g}) after 120 s (K)", r.value("T", pt), float(_at(b, x, pt)[0]), TOL)


# ---------------------------------------------------------------- 8
@cross("plate_modes", "Vibration of a short clamped plate strip (plane stress)")
def plate_modes():
    from scipy.sparse.linalg import eigsh
    from skfem import Basis, BilinearForm, ElementTriP2, ElementVector, MeshTri
    from skfem.helpers import ddot, dot, sym_grad, trace
    E, nu, rho, L, H = 200e9, 0.3, 7850.0, 0.2, 0.08
    r = _c({"geometry": {"template": "rectangle", "params": {"W": L, "H": H}}, "mesh": {"h": 0.008}, "order": 3,
            "materials": {"domain": {"E": E, "nu": nu, "rho": rho}},
            "physics": [{"type": "solid", "plane": "stress", "boundaries": {"left": {"type": "fixed"}}}],
            "study": {"type": "modes", "n": 3}})
    mu, lam = E / (2 * (1 + nu)), E * nu / (1 - nu * nu)
    m = MeshTri.init_tensor(np.linspace(0, L, 51), np.linspace(0, H, 21)).with_boundaries({"left": lambda x: np.isclose(x[0], 0)})
    b = Basis(m, ElementVector(ElementTriP2()))
    A = BilinearForm(lambda u, v, w: 2 * mu * ddot(sym_grad(u), sym_grad(v)) + lam * trace(sym_grad(u)) * trace(sym_grad(v))).assemble(b)
    M = BilinearForm(lambda u, v, w: rho * dot(u, v)).assemble(b)
    I = b.complement_dofs(b.get_dofs("left"))
    vals = eigsh(A[I][:, I].tocsc(), k=3, M=M[I][:, I].tocsc(), sigma=0, which="LM")[0]
    for i, f in enumerate(np.sqrt(np.sort(vals)) / (2 * np.pi)):
        yield Check(f"mode {i + 1} (Hz)", r.frequencies[i], float(f), TOL)


# ---------------------------------------------------------------- 9
@cross("second_order_reaction", "Diffusion with a second-order reaction (nonlinear)")
def second_order_reaction():
    from skfem import Basis, BilinearForm, ElementTriP2, LinearForm, condense, solve
    from skfem.helpers import dot, grad
    D, kr = 1e-9, 5e-3
    W = 1e-3
    r = _c({"geometry": {"template": "rectangle", "params": {"W": W, "H": W}}, "mesh": {"h": W / 25},
            "physics": [{"type": "species", "velocity": "none", "species": {"c": {"D": D, "R": f"-{kr}*c^2"}}, "boundaries": {
                "left": {"type": "concentration", "c": 10.0}, "bottom": {"type": "concentration", "c": 10.0}}}]})
    m = _sq(40, W, W)
    b = Basis(m, ElementTriP2(), intorder=6)
    Dd = np.concatenate([b.get_dofs("left").all(), b.get_dofs("bottom").all()])
    x = b.zeros()
    x[Dd] = 10.0
    for _ in range(30):                               # Newton, written out
        c = b.interpolate(x)
        J = BilinearForm(lambda u, v, w: D * dot(grad(u), grad(v)) + 2 * kr * w["c"] * u * v).assemble(b, c=c)
        F = LinearForm(lambda v, w: D * dot(grad(w["c"]), grad(v)) + kr * w["c"] ** 2 * v).assemble(b, c=c)
        dx = solve(*condense(J, -F, D=Dd))
        x = x + dx
        if np.abs(dx).max() < 1e-10:
            break
    for pt in ([W, W], [W / 2, W / 2]):
        yield Check(f"concentration at ({pt[0]:g}, {pt[1]:g}) (mol/m3)", r.value("c", pt), float(_at(b, x, pt)[0]), TOL)
    yield Check("mean concentration (mol/m3)", r.average("c"), float(LinearForm(lambda v, w: v).assemble(b) @ x) / W ** 2, TOL)


# ---------------------------------------------------------------- 10
@cross("rod_axisymmetric", "A heated rod cooled on its side and end (axisymmetric)")
def rod_axisymmetric():
    from skfem import Basis, BilinearForm, ElementTriP2, FacetBasis, LinearForm, MeshTri, condense, solve
    from skfem.helpers import dot, grad
    k, h, Te, R, L, Q = 5.0, 80.0, 300.0, 0.01, 0.05, 4e5
    r = _c({"geometry": {"template": "cylinder_axi", "params": {"R": R, "L": L}}, "mesh": {"h": R / 8},
            "materials": {"domain": {"k": k, "rho": 1, "cp": 1}},
            "physics": [{"type": "heat", "velocity": "none", "Q": Q, "boundaries": {
                "inlet": {"type": "temperature", "T": 400}, "wall": {"type": "convection", "h": h, "T_ext": Te},
                "outlet": {"type": "convection", "h": h, "T_ext": Te}}}]})
    m = MeshTri.init_tensor(np.linspace(0, R, 17), np.linspace(0, L, 81)).with_boundaries(
        {"base": lambda x: np.isclose(x[1], 0), "side": lambda x: np.isclose(x[0], R), "end": lambda x: np.isclose(x[1], L)})
    b = Basis(m, ElementTriP2(), intorder=4)
    fb = FacetBasis(m, ElementTriP2(), facets=np.concatenate([m.boundaries["side"], m.boundaries["end"]]), intorder=4)
    A = BilinearForm(lambda u, v, w: k * dot(grad(u), grad(v)) * w.x[0]).assemble(b) + BilinearForm(lambda u, v, w: h * u * v * w.x[0]).assemble(fb)
    f = LinearForm(lambda v, w: Q * v * w.x[0]).assemble(b) + LinearForm(lambda v, w: h * Te * v * w.x[0]).assemble(fb)
    x = b.zeros()
    Dd = b.get_dofs("base")
    x[Dd] = 400.0
    x = solve(*condense(A, f, x=x, D=Dd))
    yield Check("temperature at the centre of the free end (K)", r.value("T", [0, L]), float(_at(b, x, [0, L])[0]), TOL)
    yield Check("temperature on the axis at mid length (K)", r.value("T", [0, L / 2]), float(_at(b, x, [0, L / 2])[0]), TOL)
    yield Check("heat conducted in at the base (W)", r.inflow("T", "inlet"),
                2 * np.pi * float((A @ x - f)[Dd.all()].sum()), TOL)


# ---------------------------------------------------------------- 11
@cross("block_3d", "Conduction in a 3D block with a source, two cold faces and a cooled top")
def block_3d():
    from skfem import Basis, BilinearForm, ElementTetP2, FacetBasis, LinearForm, MeshTet, condense, solve
    from skfem.helpers import dot, grad
    k, Q, h, Te = 2.0, 5e4, 25.0, 290.0
    Lx, Ly, Lz = 0.2, 0.1, 0.05
    r = _c({"geometry": {"template": "box", "params": {"Lx": Lx, "Ly": Ly, "Lz": Lz}}, "mesh": {"h": 0.012},
            "materials": {"domain": {"k": k, "rho": 1, "cp": 1}},
            "physics": [{"type": "heat", "Q": Q, "boundaries": {
                "left": {"type": "temperature", "T": 300}, "front": {"type": "temperature", "T": 320},
                "top": {"type": "convection", "h": h, "T_ext": Te}}}]})
    m = MeshTet.init_tensor(np.linspace(0, Lx, 21), np.linspace(0, Ly, 11), np.linspace(0, Lz, 7))
    names = {}
    # find which coordinate planes Concursus calls left, front and top
    from .model import Model
    return_names = Model({"geometry": {"template": "box", "params": {"Lx": Lx, "Ly": Ly, "Lz": Lz}}, "mesh": {"h": 0.05}})
    for nm in ("left", "front", "top"):
        pts = return_names._boundary_facts(nm)["points"]
        P = np.concatenate([np.atleast_2d(p) for p in pts]) * return_names.geometry.unit
        ax = int(np.argmin(P.std(axis=0)))
        names[nm] = (ax, float(P[:, ax].mean()))
    m = m.with_boundaries({nm: (lambda x, a=a, v=v: np.isclose(x[a], v)) for nm, (a, v) in names.items()})
    b = Basis(m, ElementTetP2())
    fb = FacetBasis(m, ElementTetP2(), facets=m.boundaries["top"])
    A = BilinearForm(lambda u, v, w: k * dot(grad(u), grad(v))).assemble(b) + BilinearForm(lambda u, v, w: h * u * v).assemble(fb)
    f = LinearForm(lambda v, w: Q * v).assemble(b) + LinearForm(lambda v, w: h * Te * v).assemble(fb)
    x = b.zeros()
    dl, df = b.get_dofs("left").all(), b.get_dofs("front").all()
    x[df] = 320.0
    x[dl] = 300.0
    x = solve(*condense(A, f, x=x, D=np.unique(np.concatenate([dl, df]))))
    for pt in ([Lx / 2, Ly / 2, Lz / 2], [0.15, 0.08, 0.01]):
        yield Check(f"temperature at ({pt[0]:g}, {pt[1]:g}, {pt[2]:g}) (K)", r.value("T", pt), float(_at(b, x, pt)[0]), TOL)
    yield Check("hottest point (K)", r.maximum("T"), float(x.max()), TOL)


def run(names=None, echo=None):
    out = []
    for name, (title, fn) in CHECKS.items():
        if names and name not in names:
            continue
        try:
            checks, err = list(fn()), ""
        except ImportError as e:
            raise
        except Exception as e:                                  # noqa: BLE001
            checks, err = [], f"{type(e).__name__}: {e}"
        out.append((name, title, checks, err))
        if echo:
            echo(out[-1])
    return out
