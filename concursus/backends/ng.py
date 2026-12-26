"""NGSolve backend (LGPL). Residuals are differentiated symbolically by NGSolve, so every coupling,
however nonlinear, enters a full Newton Jacobian."""
from __future__ import annotations

import ngsolve as ng
import numpy as np
from ngsolve.comp import IntegrationRuleSpace

from .. import linear
from ..expr import ExprError
from ..physics.base import Context, add, is_zero
from .exchange import RULE, Exchange, coupled


class NGMath:
    """Function names of the expression language, on NGSolve coefficient functions."""

    @staticmethod
    def call(name, *a):
        if name == "where" and isinstance(a[0], float):
            return a[1] if a[0] > 0 else a[2]       # a condition on constants: compare() gave its sign
        if all(isinstance(v, float) for v in a):
            from ..expr import PyMath
            return float(PyMath.call(name, *a))
        if name == "where":
            return ng.IfPos(a[0], a[1], a[2])
        if name == "step":
            return ng.IfPos(a[0], 1.0, 0.0)
        if name == "smoothstep":
            z = a[0] / a[1]
            return 1.0 / (1.0 + ng.exp(-2.0 * z))
        if name == "abs":
            return ng.IfPos(a[0], a[0], -a[0])
        if name == "min":
            return ng.IfPos(a[0] - a[1], a[1], a[0])
        if name == "max":
            return ng.IfPos(a[0] - a[1], a[0], a[1])
        if name == "log10":
            return ng.log(a[0]) / 2.302585092994046
        if name == "tanh":
            return 2.0 / (1.0 + ng.exp(-2.0 * a[0])) - 1.0
        return getattr(ng, name)(*a)

    @staticmethod
    def compare(op, a, b):
        return (b - a) if op == "<" else (a - b)

    @staticmethod
    def both(a, b):
        return ng.IfPos(a, b, -1.0) if not isinstance(a, float) else (b if a > 0 else -1.0)


class _Base:
    M = NGMath

    def __init__(self, system, boundary=None, sign=None):
        self.s, self.L, self.bnd = system, system.model.geometry.unit, boundary
        self.sign = sign

    def coord(self, i):
        return (ng.x, ng.y, ng.z)[i] * self.L if self.L != 1.0 else (ng.x, ng.y, ng.z)[i]

    def normal(self, i):
        if self.s.model.dim == 1:
            return self.sign
        return self.sign * ng.specialcf.normal(self.s.model.dim)[i]

    def h(self):
        return ng.specialcf.mesh_size * self.L

    def incident(self, ph):
        """Radiation arriving at a surface from the others, for the module ``ph`` (see exchange.py)."""
        return self.s.incident[id(ph)]

    def time(self):
        return self.s.t

    def dt(self, name):
        if not self.s.transient or name in self.s.frozen:
            return 0.0
        return self.s.a0 * self.value(name) + self.s.hist.components[self.s.index[name]]


    def past(self, name):
        s, i = self.s, self.s.index[name]
        if not s.transient:
            return 0.0, 0.0, 0.0, 0.0
        return s.a0, s.hist.components[i], s.still, s.gf.components[i]


class FormProvider(_Base):
    """Trial and test functions: used to build the residual."""

    @property
    def ease(self):
        return self.s.ease

    @property
    def push(self):
        return self.s.push

    def value(self, name):
        i = self.s.index[name]
        if name in self.s.follow:
            raise ExprError(f"'{name}' is worked out after each time step, so an equation cannot use it")
        return self.s.gf.components[i] if name in self.s.frozen else self.s.trial[i]

    def deriv(self, name, i):
        if self.bnd:
            self.s.needs_skeleton = True      # a gradient on a boundary is taken from the element behind it
        return ng.grad(self.value(name))[i] / self.L

    def laplacian(self, name):
        H = self.value(name).Operator("hesse")
        d = self.s.model.dim
        return sum(H[i * d + i] if d > 1 else H for i in range(d)) / self.L ** 2

    def test(self, name):
        return self.s.testf[self.s.index[name]] if name not in self.s.frozen else 0.0

    def test_deriv(self, name, i):
        return ng.grad(self.test(name))[i] / self.L

    def dtt(self, name):
        return self.value(name) if self.s.mass_only else 0.0


class EvalProvider(_Base):
    """The solution itself: used for initial values, essential conditions and results."""

    def value(self, name):
        v = self.s.shown(name) if name in self.s.follow else self.s.gf.components[self.s.index[name]]
        if self.bnd and name in self.s.local and self.s.model.dim > 1:
            return ng.BoundaryFromVolumeCF(v)
        return v

    def deriv(self, name, i):
        g = ng.grad(self.s.gf.components[self.s.index[name]])[i]
        if self.bnd and self.s.model.dim > 1:
            g = ng.BoundaryFromVolumeCF(g)
        return g / self.L

    def laplacian(self, name):
        return 0.0

    def dtt(self, name):
        return 0.0

    def past(self, name):           # a stored state holds the value itself
        return 0.0, 0.0, 1.0, self.value(name)

    def test(self, name):           # a test function of one: turns a residual into a total
        return 1.0

    def test_deriv(self, name, i):
        return 0.0


class StepProvider(EvalProvider):
    """The solution at the end of a time step, before the fields that follow it have been brought up to date."""
    past = _Base.past


class NGSystem:
    name = "NGSolve"

    def __init__(self, model, active=None, transient=False, mass_only=False):
        self.model, self.mesh = model, model.mesh
        self.transient, self.mass_only = transient, mass_only
        self.t = ng.Parameter(0.0)
        self.a0 = ng.Parameter(0.0)
        self.still = ng.Parameter(1.0 if transient else 0.0)    # 1 until the first time step: see Context.past
        self.ease, self.push = ng.Parameter(1.0), ng.Parameter(1.0)     # see Context.ease and Context.push
        self.fields = sorted(model.fields.values(), key=lambda f: f.follows)    # the unknowns first
        self.index = {f.name: i for i, f in enumerate(self.fields)}
        if active is None:
            self.frozen = set()
        else:
            keep = {id(p) for p in model.physics if p.name in active or p.type in active}
            unknown = set(active) - {p.name for p in model.physics} - {p.type for p in model.physics}
            if unknown:
                raise ExprError(f"the study names physics that is not in the model: {', '.join(unknown)}")
            self.frozen = {f.name for f in self.fields if id(f.physics) not in keep}
        self.local = {f.name for f in self.fields if f.local}
        self.follow = {f.name for f in self.fields if f.follows}
        solved = self.local - self.follow
        self.condense = bool(solved) and not solved & self.frozen
        # Fields that follow the others are kept as numbers at the integration points, where the equations need them:
        # nothing is lost there by a projection. NGSolve has no such space on a line, and there it makes no difference.
        self.extra = 2 if model.axisymmetric or len(self.fields) > 1 else 1
        self.at_points = bool(self.follow) and model.dim > 1
        rule = max(f.order for f in self.fields) + (self.extra + 1) // 2

        def space(f):
            where = self.mesh.Materials("|".join(f.domains))
            if f.follows and self.at_points:
                return IntegrationRuleSpace(self.mesh, order=rule, definedon=where)
            return (ng.L2 if f.local else ng.H1)(self.mesh, order=f.order, definedon=where)
        spaces = [space(f) for f in self.fields]
        self.space = ng.FESpace(spaces)
        solved = [sp for sp, f in zip(spaces, self.fields) if not f.follows]
        self.core = ng.FESpace(solved) if self.follow else self.space       # the space of the unknowns
        self.gf, self.hist = ng.GridFunction(self.space), ng.GridFunction(self.space)
        self.head = self.gf.vec.Range(0, self.core.ndof)
        self.rules = spaces[-1].GetIntegrationRules() if self.at_points else None
        self._shown = None
        self.trial, self.testf = self.core.TnT()
        if len(solved) == 1:
            self.trial, self.testf = [self._one(self.trial)], [self._one(self.testf)]
        self.slices = [slice(r.start, r.stop) for r in (self.space.Range(i) for i in range(len(self.fields)))]
        self._find_dirichlet()
        if self.condense:
            self._keep_shared()
        self.inv, self.inv_key, self.tangents = None, None, []
        self.solver = "pardiso" if _has_pardiso() else "umfpack"
        self.exchanges = [Exchange(self, p) for p in model.physics if p.type == "surface_radiation"]
        self.incident = {id(e.ph): e.G for e in self.exchanges}
        self.radiating = {b for e in self.exchanges for b in e.ph.conditions}
        self.form, self.volume_form = self._assemble_form(True), None
        self.linear, self.log, self._mode = linear.settings(model.spec.get("solver")), None, None
        self._told, self.fallbacks, self._followers = False, 0, None
        self.loads = None                   # the largest residual of each group so far, where the solver keeps count
        self._r, self._dx = self.head.CreateVector(), self.head.CreateVector()

    @staticmethod
    def _one(p):
        return p[0] if isinstance(p, (list, tuple)) else p

    # ---- setup
    def _side(self, boundary, domain):
        """(sign, mask) for the part of ``boundary`` that touches ``domain``: sign * (mesh normal) points
        out of the domain, and mask is None when the whole boundary touches it, else a 0/1 function."""
        key = (boundary, domain)
        cache = self.__dict__.setdefault("_sides", {})
        if key in cache:
            return cache[key]
        sides = self.model._boundary_facts(boundary)["normals"]
        d = self.model.dim
        touch = np.array([any(dm == domain for dm, _ in e) for e in sides])
        want = np.array([next((n for dm, n in e if dm == domain), np.zeros(d)) for e in sides])
        if d == 1:
            cache[key] = (float(want[touch][0][0]), None)
            return cache[key]
        reg = self.mesh.Boundaries(boundary)
        ir = ng.IntegrationRule([(1 / 3, 1 / 3)] if d == 3 else [(0.5,)], [1.0])
        have = ng.specialcf.normal(d)(self.mesh.MapToAllElements(ir, reg)).reshape(-1, d)
        sg = np.sign(np.sum(have * want, axis=1))

        def per_element(values):
            gf = ng.GridFunction(ng.SurfaceL2(self.mesh, order=0))
            for el, v in zip(reg.Elements(), values):
                for dof in gf.space.GetDofNrs(el):
                    gf.vec[dof] = v
            return gf
        uniform = touch.all() and sg.min() == sg.max()
        cache[key] = (float(sg[0]) if uniform else per_element(sg), None if touch.all() else per_element(touch * 1.0))
        return cache[key]

    def context(self, kind, domain=None, boundary=None):
        if kind == "eval":
            self._irradiate()
        return self.raw_context(kind, domain, boundary)

    def _irradiate(self):
        """Radiation between surfaces follows the temperatures at once: bring it up to date with the solution."""
        for e in self.exchanges:
            e.update()

    @staticmethod
    def provider(system, boundary, sign):
        return FormProvider(system, boundary, sign)

    def raw_context(self, kind, domain=None, boundary=None):
        sign = self._side(boundary, domain)[0] if boundary else None
        P = (FormProvider if kind == "form" else EvalProvider)(self, boundary, sign)
        return Context(self.model, P, domain, boundary)

    def _find_dirichlet(self):
        """Essential conditions as (boundary, field, value, domain). Conditions on named boundaries win
        over automatic ones."""
        m = self.model
        self.dirichlet = []
        for ph in m.physics:
            for b, items in ph.conditions.items():
                for bc in items:
                    for f, val in ph.dirichlet(bc, b).items():
                        self.dirichlet.append((b, f, val, m.side_domain(b, ph.domains)))
            for b, f, val in ph.auto_conditions():
                if b in m.geometry.boundaries() and any(d in ph.domains for d in m.boundary_domains(b)):
                    self.dirichlet.append((b, f, val, m.side_domain(b, ph.domains)))
        free = ng.BitArray(self.space.FreeDofs())
        fixed = ng.BitArray(self.space.ndof)
        fixed.Clear()
        self._dofs = []
        for b, f, val, dom in self.dirichlet:
            i = self.index[f]
            local = self.space.components[i].GetDofs(self.mesh.Boundaries(b))
            idx = np.flatnonzero(np.fromiter((local[k] for k in range(len(local))), bool, len(local)))
            self._dofs.append(idx)
            start = self.slices[i].start
            for k in idx:
                fixed.Set(int(start + k))
        for ph in m.physics:
            if ph.type == "flow" and ph.needs_pressure_pin():
                i = self.index["p"]
                loc = self.space.components[i].FreeDofs()
                dom = self.space.components[i].GetDofs(self.mesh.Materials("|".join(ph.domains)))
                k = next(k for k in range(self.mesh.nv) if loc[k] and dom[k])
                fixed.Set(int(self.slices[i].start + k))
        for f in self.frozen | self.follow:
            for k in range(self.slices[self.index[f]].start, self.slices[self.index[f]].stop):
                fixed.Set(k)
        free &= ~fixed
        self.free_mask = np.fromiter((free[k] for k in range(len(free))), bool, len(free))
        self.free = free
        if self.follow:                                     # the same for the unknowns alone
            self.free = ng.BitArray(self.core.ndof)
            for k in range(self.core.ndof):
                self.free[k] = bool(self.free_mask[k])
        self.fixed_mask = np.fromiter((fixed[k] for k in range(len(fixed))), bool, len(fixed))
        self.vertex_mask = np.zeros(len(free), bool)        # the linear part of each field's hierarchical basis
        for sl in self.slices:
            self.vertex_mask[sl.start:min(sl.stop, sl.start + self.mesh.nv)] = True

    def _keep_shared(self):
        """Only the local fields are eliminated element by element. Everything else stays in the global system."""
        self.shared = ng.BitArray(self.free)
        for f, s in zip(self.fields, self.slices):
            if f.follows:
                continue
            if f.local:
                self.shared[s] = False
            else:
                self.core.SetCouplingType(ng.IntRange(s.start, s.stop), ng.COUPLING_TYPE.WIREBASKET_DOF)

    def _active_physics(self):
        return [p for p in self.model.physics if any(
            n not in self.frozen for n in [f.name for f in p.fields()] + list(p.drives()))]

    def _solved(self, ph):
        return any(f.name not in self.frozen for f in ph.fields())

    def _assemble_form(self, boundaries):
        m, L = self.model, self.model.geometry.unit
        form = ng.BilinearForm(self.core, check_unused=False, condense=self.condense)
        extra, remembers = self.extra, {d for f in self.fields if f.follows and self.at_points for d in f.domains}
        for ph in self._active_physics():
            for d in ph.domains:
                ctx = self.context("form", d)
                r = ph.residual(ctx) if self._solved(ph) else 0.0
                more = [ph.drive(ctx, n) for n in ph.drives() if n not in self.frozen]
                for r in r + more if isinstance(r, list) else [add(r, *more)]:
                    r, up = r if isinstance(r, tuple) else (r, 0)       # (term, extra quadrature order)
                    if not is_zero(r):
                        rule = {"intrules": self.rules} if d in remembers else {"bonus_intorder": extra + up}
                        form += (L ** m.dim * ctx.weight() * r).Compile() * ng.dx(definedon=self.mesh.Materials(d), **rule)
            for b, items in ph.boundary_items().items() if boundaries else ():
                for d in m.sides(b, ph.domains):
                    ctx = self.context("form", d, b)
                    mask = self._side(b, d)[1]
                    rule = {"intrules": RULE} if id(ph) in self.incident else {"bonus_intorder": extra}
                    for bc in items:
                        self.needs_skeleton = False
                        r = add(ph.boundary_residual(ctx, bc) if self._solved(ph) else 0.0,
                                *(ph.drive_boundary(ctx, bc, n) for n in ph.drives() if n not in self.frozen))
                        if not is_zero(r):
                            r = r if mask is None else mask * r
                            form += (L ** (m.dim - 1) * ctx.weight() * r).Compile() * ng.ds(
                                definedon=self.mesh.Boundaries(b), skeleton=self.needs_skeleton, **rule)
        return form

    # ---- the interface used by the solver
    @property
    def x(self):
        return self.gf.vec.FV().NumPy()

    @property
    def ndof(self):
        return int(self.free_mask.sum())

    def set_time(self, t, a0=0.0, hist=None):
        self.t.Set(float(t))
        self.a0.Set(float(a0))
        self.still.Set(1.0 if self.transient and a0 == 0 else 0.0)
        if hist is not None:
            self.hist.vec.FV().NumPy()[:] = hist

    def set_initial(self, values):
        for f in self.fields:
            if f.name not in values or f.follows:
                continue
            comp = self.gf.components[self.index[f.name]]
            cf = {d: _cf(self.context("eval", d).ev(values[f.name])) for d in f.domains}
            comp.Set(self.mesh.MaterialCF(cf, default=0), definedon=self.mesh.Materials("|".join(f.domains)))

    def apply_dirichlet(self):
        for (b, f, val, dom), idx in zip(self.dirichlet, self._dofs):
            if f in self.frozen:
                continue
            i = self.index[f]
            ctx = self.context_cached(dom, b)
            v = val(ctx) if callable(val) else ctx.ev(val)
            target = self.gf.components[i].vec.FV().NumPy()
            if isinstance(v, float):
                target[idx] = 0.0
                target[idx[idx < self.mesh.nv]] = v
                continue
            tmp = ng.GridFunction(self.space.components[i])
            tmp.Set(_cf(v), definedon=self.mesh.Boundaries(b))
            target[idx] = tmp.vec.FV().NumPy()[idx]

    def context_cached(self, dom, b):
        c = self.__dict__.setdefault("_ctxs", {})
        if (dom, b) not in c:
            c[dom, b] = self.context("eval", dom, b)
        return c[dom, b]

    def bring_along(self):
        """Give the fields that follow the others their values at the end of the step just solved."""
        if not self.follow - self.frozen:
            return
        if self._followers is None:
            self._followers = []
            for ph in self._active_physics():
                for d in ph.domains if self._solved(ph) else ():
                    for name, v in ph.follow(Context(self.model, StepProvider(self), d)).items():
                        i = self.index[name]
                        self._followers.append((ng.GridFunction(self.space.components[i]), _cf(v).Compile(),
                                                self.mesh.Materials(d), self.slices[i], self._numbers(i, d)))
        new = []
        for gf, cf, where, sl, rows in self._followers:
            if self.at_points:
                gf.Interpolate(cf, definedon=where)
            else:
                gf.Set(cf, definedon=where)
            new.append((sl.start + rows, gf.vec.FV().NumPy()[rows].copy()))
        for rows, v in new:                             # at the end, because each formula reads the old values
            self.x[rows] = v

    def _numbers(self, i, domain):
        """The numbers of field ``i`` in one domain, counted from its first."""
        space = self.space.components[i]
        return np.concatenate([np.fromiter(k, int) for k in (space.GetDofNrs(el) for el in self.mesh.Materials(domain).Elements())])

    def shown(self, name):
        """A field that follows the others, as a function that can be evaluated anywhere."""
        if not self.at_points:
            return self.gf.components[self.index[name]]
        if self._shown is None:
            # one order more than the strain has: stresses are small differences of strain and what has relaxed of it
            space = ng.L2(self.mesh, order=max(self.model.fields[n].order for n in self.follow) + 1)
            p, v, u = self.space.components[self.index[name]].TrialFunction(), space.TestFunction(), space.TrialFunction()
            onto, mass = ng.BilinearForm(trialspace=p.space, testspace=space), ng.BilinearForm(space)
            onto += p * v * ng.dx(intrules=self.rules)
            mass += u * v * ng.dx(intrules=self.rules)
            onto.Assemble(), mass.Assemble()
            self._shown = onto.mat, mass.mat.Inverse(inverse="sparsecholesky"), space, {}
        onto, inverse, space, cache = self._shown
        if name not in cache:
            cache[name] = ng.GridFunction(space), None
        gf, of = cache[name]
        now = self.gf.components[self.index[name]].vec
        if of is None or not np.array_equal(of, now.FV().NumPy()):
            gf.vec.data = inverse * (onto * now).Evaluate()
            cache[name] = gf, now.FV().NumPy().copy()
        return gf

    def residual(self):
        self._irradiate()
        self.form.Apply(self.head, self._r)
        return self._all(self._r)

    def _all(self, vec):
        """A vector of the unknowns as numbers for every field: those that follow the unknowns get zero."""
        v = vec.FV().NumPy()
        return np.concatenate([v, np.zeros(self.space.ndof - len(v))]) if self.follow else v

    @property
    def iterative(self):
        """True when the linear systems of this model go to the iterative solver (decided once)."""
        if self._mode is None:
            flow = any(p.type == "flow" and self._solved(p) for p in self._active_physics())
            self._mode = linear.choose(self.linear, self.model.dim, self.ndof, self.say,
                                       linear.FLOW_UNKNOWNS / linear.AUTO_UNKNOWNS if flow else 1.0)
            keep = sorted({p.type for p in self._active_physics() if self._solved(p)} & set(linear.AUTO_DIRECT))
            if self._mode == "iterative" and linear.mode(self.linear) == "auto" and keep:
                self.say(f"  {self.ndof} unknowns: the direct solver is kept because the iterative one is not yet "
                         f"faster for {' and '.join(keep)}. solver: {{linear: iterative}} uses it anyway and needs less memory")
                self._mode = "direct"
            if self._mode == "iterative" and self.exchanges:
                self.say("  the direct solver is used: the iterative one does not know radiation between surfaces")
                self._mode = "direct"
            if self._mode == "iterative" and any(p.saddle and self._solved(p) for p in self._active_physics()):
                self.say("  the direct solver is used: the iterative one cannot solve for the mean stress of a nearly "
                         "incompressible solid yet")
                self._mode = "direct"
            if self._mode == "iterative" and self.local - self.follow - self.frozen:
                self.say("  the direct solver is used: the unknowns inside porous particles are eliminated element by "
                         "element, which the iterative one cannot do yet")
                self._mode = "direct"
            if self._mode == "iterative":
                self.say(f"  iterative linear solver: {self.ndof} unknowns, tolerance {self.linear.tol:g}")
        return self._mode == "iterative"

    @property
    def inertial(self):
        """True when a flow with inertia is being solved for."""
        return any(p.type == "flow" and p.get("inertia") and self._solved(p) for p in self._active_physics())

    @property
    def buoyant(self):
        """True when a flow is being solved for that is driven by a force which follows another field."""
        return any(p.type == "flow" and p.buoyant and self._solved(p) for p in self._active_physics())

    def creep(self):
        """A first guess for a flow at rest: the velocity and pressure without inertia. Starting from rest,
        the first Newton matrix is taken at a velocity that jumps from the inlet value to zero within one
        element, which is far harder for the iterative solver than anything that follows. It is solved closely,
        because a flow in which inertia does nothing is then finished. True when a guess was made."""
        flow = [i for i, f in enumerate(self.fields) if f.physics.type == "flow" and f.name not in self.frozen]
        if not flow or not self.iterative or not self.fields[flow[0]].physics.get("inertia"):
            return False
        part = np.zeros(len(self.free_mask), bool)
        for i in flow:
            part[self.slices[i]] = True
        part &= self.free_mask
        if self.x[part].any():
            return False
        full = self.ease.Get()
        if not full:
            return False
        self.ease.Set(0.0)
        try:
            r = self.residual().copy()
            self.factorise()
            self.x[part] -= self.backsolve(r, tol=1e-10)[part]
            self.say("  first guess: the flow without inertia" + self.linear_note())
            return True
        finally:
            self.ease.Set(full)

    def say(self, text):
        if self.log:
            self.log(text)

    def factorise(self):
        """A new Jacobian, and what is needed to solve with it. The direct solver factorises it. The
        iterative solver takes the new matrix and keeps its preconditioner while that still works well;
        ``inv = None`` throws the preconditioner away as well."""
        self._irradiate()
        self.form.AssembleLinearization(self.head)
        if self.iterative:
            if isinstance(self.inv, linear.Iterative):
                self.inv.release()                  # let go of the old matrix before the new one is made
                self.inv.refresh(self._csr())
            else:
                self.inv = linear.Iterative(self, self._csr(), self.linear)
                if not self._told:
                    self.say(f"  preconditioner: {self.inv.describe()}")
                    self._told = True
            return
        self.inv = None
        self.inv = self.form.mat.Inverse(self.shared if self.condense else self.free, inverse=self.solver)
        self.tangents = [(e, t) for e in self.exchanges if (t := e.tangent()) is not None]

    def backsolve(self, r, rough=False, floor=None, tol=None):
        """The Newton correction for the residual ``r``. ``rough`` and ``floor`` only matter to the
        iterative solver: a rough solve is used to compare sizes, and ``floor`` is the residual of
        each field group below which nothing more can be gained."""
        if isinstance(self.inv, linear.Iterative):
            x = self.inv.solve(r[self.free_mask], rough, floor, tol)
            if x is not None:
                out = np.zeros(len(r))
                out[self.free_mask] = x
                return out
            if self.inv.negligible and self.ndof > self.linear.limit:
                self.say(f"  what is left is below {linear.NEGLIGIBLE:g} of the load and was not reduced further")
                return np.zeros(len(r))
            self._give_up(self.inv.reason)
        if self.tangents:
            return coupled(self._direct, r, self.tangents, rough)
        return self._direct(r)

    def _direct(self, r):
        self._r.FV().NumPy()[:] = r[:self.core.ndof]
        if self.condense:
            self._r.data += self.form.harmonic_extension_trans * self._r
            self._dx.data = self.inv * self._r
            self._dx.data += self.form.harmonic_extension * self._dx
            self._dx.data += self.form.inner_solve * self._r
        else:
            self._dx.data = self.inv * self._r
        return self._all(self._dx).copy()

    def _give_up(self, reason):
        """The iterative solver failed: a small system goes to the direct solver for the rest of the
        run, a large one stops with the reason."""
        if self.ndof > self.linear.limit:
            from ..solver import NotConverged
            raise NotConverged(f"the iterative linear solver did not converge ({reason}). If a field lacks a "
                             "fixed value or a support the system is singular. Otherwise the preconditioner is "
                             "not good enough for this model: a coarser mesh with solver: {linear: direct} "
                             "still works.")
        self.say(f"  the iterative solver did not converge ({reason}): using the direct solver instead")
        self._mode, self.fallbacks = "direct", self.fallbacks + 1
        self.inv = self.form.mat.Inverse(self.free, inverse=self.solver)

    def linear_note(self):
        """Iterations of the iterative solver since the last call, as text for a log line."""
        n = self.inv.count["recent"] if isinstance(self.inv, linear.Iterative) else 0
        if n:
            self.inv.count["recent"] = 0
        return f", {n} linear iterations" if n else ""

    def matrix(self):
        """The assembled Jacobian on free unknowns, as a scipy matrix."""
        self.form.AssembleLinearization(self.head)
        return self._csr()

    def _csr(self):
        import scipy.sparse as sp
        v, c, ptr = self.form.mat.CSR()
        c = np.asarray(c)
        # a view of NGSolve's own arrays: only the cut to the free unknowns below makes a copy
        A = sp.csr_matrix((np.asarray(v), c, np.asarray(ptr).astype(c.dtype)), shape=(self.core.ndof,) * 2)
        free = self.free_mask[:self.core.ndof]
        return A[free][:, free]

    def parallel(self):
        """Worker threads for the duration of a solve. They spin while idle, so they are not kept
        alive between solves, and small problems run faster without them."""
        import contextlib
        return ng.TaskManager() if self.space.ndof > 20000 else contextlib.nullcontext()

    def fingerprint(self):
        """A few numbers that identify the mesh and the unknowns, to recognise a rebuilt mesh."""
        pts = np.array([v.point for v in self.mesh.vertices], float)
        return np.array([self.mesh.nv, self.mesh.ne, self.space.ndof, pts.sum(), np.abs(pts).sum(), (pts ** 2).sum()])

    def mesh_size(self):
        return self.mesh.ne

    def rate_state(self):
        """What is needed to evaluate time derivatives of a stored state later."""
        return (self.a0.Get(), self.hist.vec.FV().NumPy().copy()) if self.transient else None

    def restore_rate(self, t, state):
        if state is None:
            self.t.Set(float(t))
        else:
            self.set_time(t, *state)

    # ---- results
    def integrate_fn(self, fn, domains):
        """Volume integral of a function of the context (used by the balance check)."""
        L, m, tot = self.model.geometry.unit, self.model, 0.0
        for d in domains:
            ctx = self.context("eval", d)
            f = fn(ctx)
            if not is_zero(f):
                tot += ng.Integrate(_cf(f * L ** m.dim * ctx.weight())
                                    * ng.dx(definedon=self.mesh.Materials(d), bonus_intorder=4), self.mesh)
        return tot

    def integrate(self, text, region=None, average=False):
        L, m = self.model.geometry.unit, self.model
        tot = vol = 0.0
        bnds = m.geometry.boundaries()
        for reg in _regions(m, region):
            if reg in bnds:
                doms = m.boundary_domains(reg)
                val, meas = self._boundary_integral(text, reg, doms)
            else:
                ctx = self.context("eval", reg)
                w, dx = L ** m.dim * ctx.weight(), ng.dx(definedon=self.mesh.Materials(reg), bonus_intorder=4)
                val = ng.Integrate(_cf(ctx.ev(text) * w) * dx, self.mesh)
                meas = ng.Integrate(_cf(w) * dx, self.mesh) if average else 0.0
            tot, vol = tot + val, vol + meas
        return tot / vol if average else tot

    def _boundary_integral(self, text, b, doms):
        """Integral and measure over a boundary. Each part of it is evaluated from the domain it touches;
        on an interface between two domains the first one where the quantity exists is used."""
        m, L, err, tot, meas, done = self.model, self.model.geometry.unit, None, 0.0, 0.0, False
        outer = b in m.outer_boundaries(m.geometry.domains())
        for d in doms:
            ctx = self.context("eval", d, b)
            try:
                f = text(ctx) if callable(text) else ctx.ev(text)
            except ExprError as exc:
                err = exc
                continue
            if m.dim == 1:
                x = float(m._boundary_facts(b)["points"][0][0][0]) - 1e-10 * ctx.P.sign * m.geometry.size / L
                w = ctx.weight()
                return (f if isinstance(f, float) else _cf(f)(self.mesh(x))) * w, w
            mask = self._side(b, d)[1]
            w = L ** (m.dim - 1) * ctx.weight() * (1.0 if mask is None else mask)
            ds = ng.ds(definedon=self.mesh.Boundaries(b), bonus_intorder=4)
            tot += ng.Integrate(_cf(f * w) * ds, self.mesh)
            meas += ng.Integrate(_cf(w) * ds, self.mesh)
            done = True
            if not outer or mask is None:
                break
        if not done:
            raise err
        return tot, meas

    def reaction(self, field, boundary):
        """Total entering through a boundary with a fixed value, from the residual itself. This is far more
        accurate than integrating the gradient, and exactly consistent with the discrete balance."""
        return self.reactions(field, [boundary])[boundary]

    def reactions(self, field, boundaries):
        """As ``reaction`` for several boundaries, with a shared corner counted once (first one wins)."""
        full = self._full_residual()
        sl = self.slices[self.index[field]]
        comp, seen, out = self.space.components[self.index[field]], set(), {}
        for b in boundaries:
            loc = comp.GetDofs(self.mesh.Boundaries(b))
            ks = [k for k in range(self.mesh.nv) if loc[k] and k not in seen]
            seen.update(ks)
            out[b] = float(sum(full[sl.start + k] for k in ks))
        return out

    def _full_residual(self):
        self._irradiate()
        r = self.head.CreateVector()
        self.form.Apply(self.head, r)
        return self._all(r)

    def points(self, text, pts):
        """Values at physical points; NaN outside the shape or where the quantity does not exist."""
        P = np.atleast_2d(np.asarray(pts, float)) / self.model.geometry.unit
        out = np.full(len(P), np.nan)
        cfs = {}
        nudge = 1e-5 * self.model.geometry.size / self.model.geometry.unit
        tries = [np.zeros(P.shape[1])] + [sg * nudge * e for e in np.eye(P.shape[1]) for sg in (1, -1)]
        for i, p in enumerate(P):
            for off in tries:       # a point on a curved edge can fall just outside the mesh
                mp = self.mesh(*(p + off))
                if mp.nr >= 0:
                    break
            else:
                continue
            d = self.mesh[ng.ElementId(ng.VOL, mp.nr)].mat
            if d not in cfs:
                try:
                    cfs[d] = _cf(self.context("eval", d).ev(text))
                except ExprError:
                    cfs[d] = None
            if cfs[d] is not None:
                out[i] = cfs[d](mp)
        return out

    def boundary_values(self, text, boundary, n=4):
        """Values of a quantity at points spread over a boundary (for extremes there)."""
        m, d = self.model, self.model.dim
        if d == 1:
            raise ExprError("in a 1D model a boundary is a point: use a point output")
        if d == 2:
            ref = [(i / n,) for i in range(n + 1)]
        else:
            ref = [(i / n, j / n) for i in range(n + 1) for j in range(n + 1 - i)]
        ir = ng.IntegrationRule(ref, [1.0] * len(ref))
        mp = self.mesh.MapToAllElements(ir, self.mesh.Boundaries(boundary))
        err = None
        for dom in m.boundary_domains(boundary):        # from the first side where the quantity exists
            try:
                v = self.context("eval", dom, boundary if boundary in self.radiating else None).ev(text)
                return np.asarray(_cf(v)(mp)).reshape(-1)
            except ExprError as exc:
                err = err or exc
        raise err

    def sample(self, texts, region=None, n=2):
        """Values on a refined copy of every element, for plots and extremes: points in metres,
        linear cells, {text: values}, domain index per cell. Values are NaN where undefined."""
        m, d = self.model, self.model.dim
        ref, cells = _lattice(d, n)
        ir = ng.IntegrationRule([tuple(p) for p in ref], [1.0] * len(ref))
        X, C, D, vals, off = [], [], [], {t: [] for t in texts}, 0
        coords = ng.CF((ng.x, ng.y, ng.z)[:d])
        doms = m.geometry.domains()
        for k, dom in enumerate(doms):
            if region is not None and dom not in _regions(m, region):
                continue
            mp = self.mesh.MapToAllElements(ir, self.mesh.Materials(dom))
            pts = np.asarray(coords(mp)).reshape(-1, d) * m.geometry.unit
            ne = len(pts) // len(ref)
            ctx = self.context("eval", dom)
            for t in texts:
                try:
                    v = ctx.ev(t)
                    v = np.full(len(pts), v) if isinstance(v, float) else np.asarray(_cf(v)(mp)).reshape(-1)
                except ExprError:
                    if len(doms) == 1:
                        raise
                    v = np.full(len(pts), np.nan)
                vals[t].append(v)
            C.append((cells[None] + (np.arange(ne) * len(ref))[:, None, None]).reshape(-1, d + 1) + off)
            D.append(np.full(ne * len(cells), k))
            X.append(pts)
            off += len(pts)
        for t in texts:
            vals[t] = np.concatenate(vals[t])
            if np.all(np.isnan(vals[t])):
                self.context("eval", doms[0]).ev(t)      # raise the reason
        return np.concatenate(X), np.concatenate(C), vals, np.concatenate(D)


def _surface(system, texts, boundaries=None):
    """Values on the outer surface of a 3D model: points (m), triangles, {text: values}."""
    m = system.model
    ir = ng.IntegrationRule([(1, 0), (0, 1), (0, 0)], [1.0] * 3)
    coords = ng.CF((ng.x, ng.y, ng.z))
    X, vals, off, C = [], {t: [] for t in texts}, 0, []
    for b in boundaries or m.outer_boundaries(m.geometry.domains()):
        d = m.boundary_domains(b)[0]
        mp = system.mesh.MapToAllElements(ir, system.mesh.Boundaries(b))
        pts = np.asarray(coords(mp)).reshape(-1, 3) * m.geometry.unit
        ctx = system.context("eval", d, b)
        for t in texts:
            v = ctx.ev(t)
            vals[t].append(np.full(len(pts), v) if isinstance(v, float) else np.asarray(_cf(v)(mp)).reshape(-1))
        C.append(np.arange(len(pts)).reshape(-1, 3) + off)
        X.append(pts)
        off += len(pts)
    return np.concatenate(X), np.concatenate(C), {t: np.concatenate(v) for t, v in vals.items()}


NGSystem.surface = _surface


def _cf(v):
    return ng.CF(v) if isinstance(v, (int, float)) else v


def _regions(model, region):
    if region in (None, "", "all"):
        return model.geometry.domains()
    names = region if isinstance(region, (list, tuple)) else [region]
    known = model.geometry.domains() + model.geometry.boundaries()
    for r in names:
        if r not in known:
            raise ExprError(f"'{r}' is not a domain or boundary ({', '.join(known)})")
    return list(names)


def _has_pardiso():
    try:
        return bool(ng.config.USE_PARDISO or ng.config.USE_MKL)
    except AttributeError:
        return False


def _lattice(d, n):
    """Reference points and linear cells of a simplex cut into n^d pieces."""
    if d == 1:
        return np.linspace(0, 1, n + 1)[:, None], np.array([[i, i + 1] for i in range(n)])
    if d == 2:
        idx, pts = {}, []
        for i in range(n + 1):
            for j in range(n + 1 - i):
                idx[i, j] = len(pts)
                pts.append((i / n, j / n))
        cells = []
        for i in range(n):
            for j in range(n - i):
                cells.append((idx[i, j], idx[i + 1, j], idx[i, j + 1]))
                if i + j < n - 1:
                    cells.append((idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1]))
        return np.array(pts, float), np.array(cells)
    if n == 1:
        return np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]], float), np.array([[0, 1, 2, 3]])
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
    e = [(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)]
    pts = np.concatenate([v, [(v[a] + v[b]) / 2 for a, b in e]])
    return pts, np.array([[0, 4, 6, 7], [4, 1, 5, 8], [6, 5, 2, 9], [7, 8, 9, 3],
                          [4, 5, 6, 8], [4, 6, 7, 8], [6, 5, 9, 8], [6, 9, 7, 8]])
