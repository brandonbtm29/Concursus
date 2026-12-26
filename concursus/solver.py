"""Studies: steady state, time-dependent and vibration modes, for any backend."""
from __future__ import annotations

import time as _time
from dataclasses import dataclass, field

import numpy as np

from .backends import get_backend
from .expr import ExprError
from .model import Model


class SolveError(RuntimeError):
    """The numbers did not converge."""


class NotConverged(SolveError):
    """Newton found no solution from where it started. A better starting point may still get there."""


@dataclass
class Log:
    lines: list = field(default_factory=list)
    echo: object = None
    warnings: list = field(default_factory=list)        # what the solver warns of, passed on with the result

    def __call__(self, text):
        self.lines.append(text)
        if self.echo:
            self.echo(text)

    def warn(self, text):
        """A doubt about the answer itself. It goes into the log and is kept with the result."""
        self("Warning: " + text)
        if text not in self.warnings:
            self.warnings.append(text)


class Cancelled(RuntimeError):
    """The stop flag turned true. ``result`` holds every time stored before that, or None."""
    result = None


class _Progress:
    """Passes progress on as one fraction from 0 to 1 that never goes backwards. Each study step
    reports its own 0 to 1, which ``share`` maps onto that step's part of the whole run."""

    def __init__(self, fn):
        self.fn, self.lo, self.hi, self.best, self.prefix = fn, 0.0, 1.0, 0.0, ""

    def share(self, k, n):
        self.lo, self.hi = k / n, (k + 1) / n
        self.prefix = f"step {k + 1} of {n}, " if n > 1 else ""

    def part(self, lo, hi, prefix=""):
        """A callable for one part of the current step, e.g. one value of a ramp."""
        return lambda fraction, text: self(lo + (hi - lo) * fraction, prefix + text)

    def __call__(self, fraction, text):
        if self.fn:
            f = self.lo + (self.hi - self.lo) * min(max(float(fraction), 0.0), 1.0)
            self.best = max(self.best, f)
            self.fn(self.best, self.prefix + text)


def _groups(system, follow=False):
    """{group: slices} of the solved fields, or of those that follow them without being solved for."""
    out = {}
    for f, s in zip(system.fields, system.slices):
        if f.name not in system.frozen and f.follows == follow:
            out.setdefault(f.group, []).append(s)
    return out


def newton(system, *args, **kw):
    """Solve for the current time or the steady state (see ``_newton``), and bring the fields along that
    follow the solution by a formula."""
    its = _newton(system, *args, **kw)
    system.bring_along()
    return its


def _newton(system, log=None, rtol=1e-8, maxit=30, stop=None, reuse=False, progress=None, hurry=False, easy=None):
    """Damped Newton on the full coupled system. Converged means every field's last update is below
    ``rtol`` of that field, or its residual has dropped to rounding level.

    With ``reuse`` (time stepping) an earlier factorisation is kept for as long as it still converges
    quickly; the error left is then estimated from the rate of convergence. ``progress(fraction, text)``
    is told how far the largest relative update has fallen toward ``rtol`` on a log scale. With ``hurry``
    it gives up after two very short steps in a row, for callers who know a better way. ``easy`` is the
    tolerance of the first linear solve when it goes to the iterative solver."""
    free, groups = system.free_mask, _groups(system)
    system.apply_dirichlet()
    if not free.any():
        return 0

    def norms(vec):
        return {g: float(np.sqrt(sum(np.sum(vec[s][free[s]] ** 2) for s in sl))) for g, sl in groups.items()}

    def linsolve(rhs, rough=False, tol=None):
        # an iterative solver stops where a field's residual is at rounding level, as the test below does
        return system.backsolve(rhs, rough=rough, floor={g: 1e-12 * v for g, v in biggest.items()}, tol=tol)

    r = system.residual().copy()
    biggest = norms(r)
    if system.loads is not None:            # small time steps under a constant load: rounding is judged by the whole load
        biggest = system.loads = {g: max(v, system.loads.get(g, 0.0)) for g, v in biggest.items()}
    noise = 1e-10 if system.iterative else 1e-11        # a residual this small against the largest one is rounding
    owner = {}
    for f, sl in zip(system.fields, system.slices):
        owner.setdefault(id(f.physics), set()).update(g for g, own in groups.items() if sl in own)
    partners = {g: next(v for v in owner.values() if g in v) for g in groups}
    guessed = not reuse and system.creep()
    if guessed:
        r = system.residual().copy()
        biggest = {g: max(biggest[g], v) for g, v in norms(r).items()}
    crawl, kept = 0, None
    prev, refresh, update, easy = None, not reuse, 0.0, 1e-2 if guessed else easy
    for it in range(1, maxit + 1):
        if stop and stop():
            raise Cancelled("stopped")
        # an iterative solver always gets the new Jacobian and keeps only its preconditioner
        fresh = system.inv is None or refresh or system.iterative
        if fresh:
            try:
                system.factorise()
            except (SolveError, ExprError):                     # already says what is wrong
                raise
            except Exception as e:                              # the direct solver gave up on the matrix
                raise SolveError("the linear system could not be factorised (" + str(e).strip().splitlines()[0][:120]
                                 + "). Check that every field has enough conditions, and that no formula "
                                 "has an infinite slope at the starting values (sqrt or a power below 1 "
                                 "of something that starts at zero).") from None
        dx = linsolve(r, tol=easy)
        if not np.all(np.isfinite(dx)):
            raise SolveError("the linear system is singular. Check that every field has enough conditions, "
                             "for example a fixed temperature or a support.")
        # Damping by the natural monotonicity test (Deuflhard): a step is taken only if the next Newton
        # correction, with the same factorisation, would be smaller than this one. Each field is measured
        # against its own size, so fields with different units can be compared.
        x0, r0, was, step, d0, scale, moving = system.x.copy(), r, norms(r), 1.0, None, None, list(groups)

        def measure(d):
            with np.errstate(all="ignore"):
                return float(np.sqrt(np.sum(np.square(np.array([d[g] / scale[g] for g in moving], float)))))
        for _ in range(14):
            if d0 is None:
                d0 = norms(dx)
                scale = {g: max(float(np.sqrt(sum(np.sum(x0[s] ** 2) for s in sl))), d0[g], 1e-300) for g, sl in groups.items()}
                # a field that is still exactly zero and is not asked to move has no size yet: leave it out
                scale = {g: (v if v > 1e-300 else np.inf) for g, v in scale.items()}
                settled = measure(d0) < 1e-9    # already converged: rounding decides the test, so take the step
            system.x[:] = x0 - step * dx
            r = system.residual().copy()
            now = norms(r)
            if all(np.isfinite(v) for v in now.values()):
                nxt = linsolve(r, rough=True)       # only its size matters
                # a physics whose equations are at rounding level before and after the step has no say: a
                # pressure that should be zero is nothing but noise, and noise does not get smaller
                moving = [g for g in groups if any(max(was[h], now[h]) > noise * biggest[h] for h in partners[g])] or list(groups)
                if np.all(np.isfinite(nxt)) and (settled or measure(norms(nxt)) <= (1 - step / 4) * measure(d0)
                                                 or all(now[g] <= noise * biggest[g] for g in groups)):
                    break
            if step < 0.1 and easy and easy > system.linear.tol:
                # no shorter step helps either: the loose solve may be the reason, so solve closer and start over
                closer, easy = max(system.linear.tol, 1e-3 * easy), None
                system.x[:] = x0
                dx, d0, step = linsolve(r0, tol=closer), None, 1.0
            else:
                step *= 0.5
        else:
            if not fresh:               # an old factorisation may be the reason: try again with a new one
                system.x[:] = x0
                r = system.residual().copy()
                refresh, prev = True, None
                continue
            if kept is not None:        # what is left of the other equation is rounding as well
                system.x[:] = x0
                return it - 1
            raise NotConverged("Newton steps keep failing. Try starting from a smaller load or flow (a ramp).")
        biggest = {g: max(biggest[g], now[g]) for g in groups}
        du = norms(step * dx)
        size = {g: float(np.sqrt(sum(np.sum(system.x[s] ** 2) for s in sl))) for g, sl in groups.items()}
        update = max(du[g] / size[g] if size[g] > 0 else 0.0 for g in groups)
        ratio = update / prev if prev else None
        # with an old factorisation the last update understates the error that is left
        left = 1.0 if fresh else (ratio / (1 - ratio) if ratio is not None and ratio < 1 else 100.0)
        # A field can sit still in one iteration and still be far from solved: its equation may only have
        # changed because another field moved (a source that is quadratic in a field that started at zero).
        # So the correction the new residual asks for must be small as well.
        ahead = norms(nxt)
        # The next correction is expected to be this large, and quadratic convergence leaves an error of about
        # its square. An iterative solver need not work much harder than that (Eisenstat and Walker).
        easy = None if reuse else max(system.linear.tol, 0.1 * min(0.1, max(
            ahead[g] / size[g] if size[g] > 0 else 0.0 for g in groups)))
        quiet = {g: ahead[g] <= 10 * max(du[g], rtol * size[g]) for g in groups}
        still = {g for g in groups if quiet[g] and (left * du[g] <= rtol * size[g] or size[g] == 0)}
        done = all(g in still or now[g] <= noise * biggest[g] for g in groups)
        # A residual at rounding level is not enough while another equation of the same physics is far from solved:
        # an error in the concentration in the pores shows in the isotherm, not in its own balance. Such a state
        # is kept, and further steps are taken for as long as they bring that other equation down.
        far = {h: now[h] for g in groups if g not in still for h in partners[g] if now[h] > max(noise, 10 * rtol) * biggest[h]}
        stuck = done and kept is not None and all(v > 0.5 * kept.get(h, np.inf) for h, v in far.items())
        if log:
            log(f"  iteration {it}: largest relative update {update:.1e}" + (f", damped {step:g}" if step < 1 else "")
                + system.linear_note())
        crawl = crawl + 1 if step < 0.07 else 0
        if hurry and crawl == 2:
            raise NotConverged("Newton steps are getting very short.")
        if progress:
            progress(min(0.95, float(np.log(max(update, rtol)) / np.log(rtol))) if update < 1 else 0.0, f"iteration {it}")
        if step == 1.0 and done and not far or stuck:
            return it
        kept = far if done and (step == 1.0 or kept is not None) else None
        if reuse and system.iterative and step == 1.0 and all(v <= 0.1 * rtol * size[g] for g, v in ahead.items()):
            return it       # time stepping: the next correction, estimated for the damping test, is negligible
        if fresh and ratio is not None and update < 1e-6 and ratio > 0.3:
            return it                                   # stagnated at rounding level
        refresh = not reuse or step < 1 or (not fresh and ratio is not None and ratio > 0.25) or it >= 6
        prev = update
    if kept is not None:
        return maxit
    raise NotConverged(f"no convergence in {maxit} iterations (last relative update {update:.1e}).")


def solve(model, backend=None, log=None, stop=None, initial=None, progress=None):
    """Run a model's study and return a ``Result``. ``model`` may be a Model, a dict or a file path.

    ``stop()`` turning true raises ``Cancelled``, whose ``result`` holds what was stored so far.
    ``progress(fraction, text)`` is called with a fraction from 0 to 1 that never goes backwards and
    a few plain words on where the solve is. The steps of a multi-step study share the range."""
    from .results import Result
    if not isinstance(model, Model):
        model = Model(model) if isinstance(model, dict) else Model.load(model)
    log = log if isinstance(log, Log) else Log(echo=log)
    log.warnings = []
    System = get_backend(backend or model.spec.get("backend", "ngsolve"))
    study = model.spec.get("study") or {"type": "stationary"}
    steps = study.get("steps") or [study]
    prog = _Progress(progress)
    t0 = _time.time()
    known = model.warnings()
    for w in known:
        log("Warning: " + w)
    for w in _ignored(model.spec, known):
        log.warn(w)
    x, result = initial, None
    try:
        for k, step in enumerate(steps):
            kind = step.get("type", "stationary")
            active = step.get("physics")
            prog.share(k, len(steps))
            prog(0.0, "building the mesh and the equations")
            if kind == "stationary":
                system = System(model, active)
                system.log = log
                _start(system, model, x)
                log(f"Steady state with {system.name}: {system.ndof} unknowns, {system.mesh_size()} elements")
                with system.parallel():
                    _stationary(system, model, step, log, stop, prog.part(0.05, 1.0))
                result = Result(model, system, log)
                result.store(0.0)
            elif kind == "transient":
                system = System(model, active, transient=True)
                system.log = log
                _start(system, model, x)
                log(f"Time-dependent with {system.name}: {system.ndof} unknowns, {system.mesh_size()} elements")
                with system.parallel():
                    result = _transient(system, model, step, log, stop, prog)
            elif kind == "modes":
                prog(0.3, "finding the vibration modes")
                result = _modes(System, model, step, log, x)
                system = result.system
            else:
                raise ExprError(f"unknown study '{kind}' (use stationary, transient or modes)")
            x = system.x.copy()
    except Cancelled as exc:
        # what the stopped step stored, or else the result of the last step that finished
        part = exc.result if exc.result is not None and exc.result.times else result
        if part is not None:
            part.at(len(part.times) - 1)
            part.stopped, part.seconds, part.warnings = True, _time.time() - t0, log.warnings
            log(f"Stopped. {len(part.times)} stored time{'s are' if len(part.times) > 1 else ' is'} kept.")
        else:
            log("Stopped before anything was stored.")
        exc.result = part
        raise
    _doubts(result, log)
    result.seconds, result.warnings = _time.time() - t0, log.warnings
    log(f"Done in {result.seconds:.1f} s")
    prog.share(0, 1)
    prog(1.0, "done")
    return result


def _ignored(spec, known):
    """What ``validate`` warns of beyond the model's own warnings: above all settings that nothing reads, such
    as a misspelled one or one from a newer version. The answer is then not that of the model as written."""
    from .validate import validate
    return [f"{p.message} (at {'.'.join(map(str, p.path)) or 'the model'})" for p in validate(spec)
            if p.level == "warning" and p.path[:1] not in (("plots",), ("sweeps",)) and p.message.rstrip(".") not in
            {w.rstrip(".") for w in known}]


def _start(system, model, x):
    if x is not None:
        if len(x) != len(system.x):
            raise ExprError("the starting solution belongs to a different mesh")
        system.x[:] = x
        return
    values = {}
    for ph in model.physics:
        values.update(ph.initial())
    unknown = set(values) - set(model.fields)
    if unknown:
        raise ExprError(f"initial values name unknown fields: {', '.join(unknown)}")
    system.set_initial(values)


def _doubts(result, log):
    """Two signs that an answer is wrong although the solver finished. Equations with a formula that is only
    meant for a certain range can have a second solution far outside it, and Newton may land there."""
    system = result.system
    if result.frequencies:
        return
    for ph in system.model.physics:
        if any(f.name not in system.frozen for f in ph.fields()):
            for text in ph.doubts(lambda expr, domains: _smallest(result, expr, domains)):
                log.warn(text)
    if any(p.type == "heat" for p in system.model.physics) and "T" not in system.frozen:
        sl = system.slices[system.index["T"]]
        # a state that was stopped by rounding just below zero is not worth a word
        T = np.array(result.states)[:, sl][:, system.vertex_mask[sl]]
        if T.min() < -1e-6 * max(np.abs(T).max(), 1e-300):
            log.warn(f"The temperature T goes down to {T.min():.4g} K, below absolute zero, so this answer cannot be "
                     "right. Check that temperatures are given in K or with a unit such as 20[degC], look for a "
                     "source that keeps taking heat out, and try a smaller load or a ramp with more steps.")
    for name, b in result.balance().items():
        if abs(b["gap"]) > GAP and not _only_rounding(system, name, b):
            # where a boundary lets the flow both in and out, its net flow says little about what passes through
            gross = max(abs(v) for v in (*b["flows"].values(), b["source"], b["stored"], 1e-300))
            gap = abs(b["gap"]) * min(1.0, gross / max(result.passing(name), 1e-300))
            if gap <= GAP:
                continue
            log.warn(f"The balance of {name} does not close: what enters, is produced and is stored differ by "
                     f"{100 * gap:.3g} % of the largest term. The mesh is too coarse, or this is not a real "
                     "solution. Compare with a finer mesh before using the numbers.")


def _smallest(result, expr, domains):
    """The smallest value of a quantity over all stored states."""
    where, low = result.index, np.inf
    for i in range(len(result.states)):
        low = min(low, result.at(i).minimum(expr, domains))
    result.at(where)
    return low


GAP = 0.1       # a balance this far open is reported (all verification cases and examples stay below it)


def _only_rounding(system, name, balance):
    """True when nothing really flows: every term of the balance is rounding against the numbers that
    cancel inside the equation. Their size follows from shaking the field a little."""
    sl, keep = system.slices[system.index[name]], system.x.copy()
    before = np.array(system._full_residual()[sl])
    system.x[sl] *= 1 + 1e-3 * np.random.default_rng(0).uniform(-1, 1, sl.stop - sl.start)
    with np.errstate(all="ignore"):
        size = 1e3 * float(np.abs(system._full_residual()[sl] - before).sum())
    system.x[:] = keep
    terms = [*balance["flows"].values(), balance["source"], balance["stored"]]
    return np.isfinite(size) and max(abs(v) for v in terms) < 1e-9 * size


def _steady(system, log=None, stop=None, progress=None):
    """A steady state from the current values. Physics that heats the rest without needing it, such as an
    electric current, is solved by itself first: from a potential of zero, Newton's first step would see no
    heating at all, and with properties that follow the temperature the next ones can go astray."""
    model = system.model
    active = [p for p in model.physics if any(f.name not in system.frozen for f in p.fields())]
    first = [p for p in active if p.leads()]
    if first and len(first) < len(active):
        sub = type(system)(model, [p.name for p in first])
        sub.x[:] = system.x
        try:
            newton(sub, stop=stop)
            system.x[:] = sub.x
        except SolveError:
            pass                    # only a starting point: the whole system is solved next, and says what is wrong
    x0 = system.x.copy()
    try:
        return _all_at_once_or_in_steps(system, log, stop, progress)
    except SolveError as exc:
        system.x[:] = x0
        loose = _loose(system)
        if loose:
            other = ", or convection or radiation there" if "T" in loose else ""
            raise SolveError(f"nothing fixes the level of {' and '.join(loose)}, so there is no single steady state. "
                             f"Give a fixed value on a boundary{other}. (The solver said: {exc})") from None
        raise


def _loose(system):
    """Fields that could be raised by a constant without any equation noticing."""
    if system.condense or not np.all(np.isfinite(system.x)):
        return []
    A, free, out = system.matrix(), system.free_mask, []
    shake = np.random.default_rng(0)
    for f, sl in zip(system.fields, system.slices):
        own = np.zeros(len(free), bool)
        own[sl] = system.vertex_mask[sl]
        if f.name in system.frozen or f.physics.type in ("flow", "solid") or (own & system.fixed_mask).any():
            continue
        one = (own & free)[free].astype(float)
        moved, rough = np.abs(A @ one).sum(), np.abs(A @ (one * shake.uniform(-1, 1, len(one)))).sum()
        if rough > 0 and moved < 1e-9 * rough:
            out.append(f.name)
    return out


def _all_at_once_or_in_steps(system, log=None, stop=None, progress=None):
    """Newton for a steady state. When it fails on a flow, the terms that make a flow hard are first left
    out and then raised in steps to their full size: the inertia, and a body force that follows another
    field, such as buoyancy. For the inertia that is the same as raising the Reynolds number. Each step
    starts from the line through the last two solutions, and the length of the steps follows from how
    easily they converge."""
    raised = [n for n, there in (("inertia", system.inertial), ("buoyancy", system.buoyant)) if there]
    x0 = system.x.copy()
    try:
        return newton(system, log, stop=stop, progress=progress, hurry=bool(raised))
    except NotConverged as exc:
        if not raised:
            raise
        failed = str(exc).split(". ")[0].rstrip(".")
    say = log or (lambda text: None)
    name, words = "+".join(raised), " and ".join(raised)
    say(f"  {failed}: raising the {words} of the flow in steps instead")

    def share(v):
        system.ease.Set(v)
        system.push.Set(v)
    system.x[:] = x0
    part, before, step = 0.0, None, FIRST_STEP      # share reached so far, (share, solution) before it
    reached, close = None, False
    try:
        while True:
            aim = 0.0 if reached is None else min(1.0, part + step)
            if aim > 0.9 and not close:         # nearly there: go for all of it, once
                aim = 1.0
            say(f" {name} = {100 * aim:.3g} %")
            share(aim)
            if before is not None:
                system.x[:] = reached + (reached - before[1]) * (aim - part) / (part - before[0])
            tell = progress and (lambda f, text, a=part, b=aim: progress(a + f * (b - a), f"{words} {100 * b:.3g} %, {text}"))
            try:
                its = newton(system, log, stop=stop, progress=tell, hurry=True, easy=1e-2, **({} if aim == 1.0 else ROUGHLY))
            except NotConverged:
                if reached is None:                 # these terms are not what makes it hard
                    say("  that does not help here: back to short steps")
                    share(1.0)
                    system.x[:] = x0
                    return newton(system, log, stop=stop, progress=progress)
                system.x[:] = reached
                close = close or aim == 1.0
                step = (aim - part) / 2
                if step < LAST_STEP * max(part, FIRST_STEP):
                    like = f", which is a Reynolds number {100 * part:.3g} % as large," if raised == ["inertia"] else ""
                    raise NotConverged(f"The steady flow was found with up to {100 * part:.3g} % of its {words}{like} and "
                                       "no further. In full the flow may have no steady state, or the mesh is too "
                                       "coarse for it. Try a finer mesh, a slower flow or a time-dependent study.") from None
                continue
            if aim == 1.0:
                getattr(log, "warn", say)(COARSE.format(words))
                return its
            before = None if reached is None else (part, reached)
            part, reached = aim, system.x.copy()
            if before is not None:
                step = (part - before[0]) * (2.0 if its <= 4 else 1.4 if its <= 6 else 1.0)
    finally:
        share(1.0)


COARSE = ("The flow did not converge at once, so its {} had to be raised in steps. On a mesh that is too coarse this can "
          "give a wrong answer that looks converged. Compare with a finer mesh before using the numbers (concursus refine).")
FIRST_STEP = 0.1            # share in the first step up from nothing
LAST_STEP = 0.04            # give up when steps get shorter than this share of what was reached
ROUGHLY = dict(rtol=1e-4, maxit=12)     # Newton for the steps on the way, which are only starting points


def _stationary(system, model, step, log, stop, progress=None):
    """``ramp: {parameter: [v1, v2, ...]}`` walks a hard problem up from an easy one."""
    ramp = step.get("ramp")
    if not ramp:
        _steady(system, log, stop, progress)
        return
    if not isinstance(ramp, dict) or len(ramp) != 1:
        raise ExprError("a ramp walks one parameter through a list of values, e.g. ramp: {U: [0.01, 0.1]}")
    (name, values), = ramp.items()
    if name not in model.parameters:
        raise ExprError(f"the ramp names '{name}', which is not a parameter")
    original = model.parameters[name]
    x = system.x.copy()
    walk = [*values, original]
    try:
        for k, v in enumerate(walk):
            log(f" {name} = {v}")
            model.parameters[name] = v
            sub = type(system)(model, [p.name for p in model.physics if any(
                f.name not in system.frozen for f in p.fields())])
            sub.x[:] = x
            sub.log = system.log
            part = progress and (lambda f, text, k=k: progress((k + f) / len(walk),
                                                               f"ramp step {k + 1} of {len(walk)}, {text}"))
            with sub.parallel():
                _steady(sub, log, stop, part)
            x = sub.x.copy()
    finally:
        model.parameters[name] = original       # also when a ramp step fails or the run is stopped
    system.x[:] = x
    system.apply_dirichlet()


def _seconds(t):
    return f"{t:.4g} s"


def _transient(system, model, step, log, stop, progress=None):
    """Variable-step BDF2 with the step chosen from the predictor-corrector difference. When the stop
    flag turns true the ``Cancelled`` that is raised carries the result with every time stored so far."""
    from .results import Result
    result = Result(model, system, log)
    try:
        return _march(result, system, model, step, log, stop, progress)
    except Cancelled as exc:
        exc.result = result
        raise


def _march(result, system, model, step, log, stop, progress):
    num = model.number
    t_end = num(step.get("t_end", 1.0))
    outs = step.get("times")
    if outs is None:
        n = int(step.get("n_out", 20))
        outs = [t_end * i / n for i in range(1, n + 1)]
    outs = sorted(num(v) for v in outs)
    t_end = outs[-1]
    tol = float(step.get("tol", 1e-4))
    dt_max = num(step.get("dt_max", t_end / 20))
    fixed = step.get("dt")
    first = t_end * 1e-5
    if _groups(system, follow=True):
        first = min(first, outs[0] * 1e-2)              # relaxation is asked for over many decades of time
    dt = num(fixed) if fixed else num(step.get("dt_first", first))
    probes = {o["name"]: o for o in result.output_specs() if o.get("history", True)}
    t = 0.0
    system.set_time(0.0)
    _settle_algebraic(system, model, log, stop)
    _settle_loads(system, model, log, stop)
    result.store(0.0)
    # Unknown rows without any initial value (e.g. pressure) simply follow from the first step.
    system.apply_dirichlet() if fixed is None and step.get("smooth_start") else None
    x1, x2, dt1, x3, dt2 = system.x.copy(), None, None, None, None
    result.record(0.0, probes)
    free, groups, memory = system.free_mask, _groups(system), _groups(system, follow=True)
    storing = _storing_groups(system, memory)
    if memory:                                          # what a material remembers steers the time step as well
        groups, free = {**groups, **memory}, free.copy()
        for sl in (s for own in memory.values() for s in own):
            free[sl] = True
    peak = {g: 0.0 for g in groups}
    nsteps = rejected = 0
    k_out, a0_fact, told = 0, 1.0, 0.0
    system.inv = None
    order1_left = 2
    while k_out < len(outs):
        if stop and stop():
            raise Cancelled("stopped")
        target = outs[k_out]
        dt_try = min(dt, dt_max)
        landing = t + dt_try * 1.0001 >= target
        if landing:
            dt_try = target - t
        elif t + 2 * dt_try > target:
            dt_try = (target - t) / 2
        if x2 is None or order1_left > 0:
            a0, hist, order = 1 / dt_try, -x1 / dt_try, 1
        else:
            w = dt_try / dt1
            a0 = (1 + 2 * w) / (1 + w) / dt_try
            hist = (-(1 + w) * x1 + w * w / (1 + w) * x2) / dt_try
            order = 2
        if x2 is None:
            pred = x1
        elif order == 1 or x3 is None:
            pred = x1 + (x1 - x2) * (dt_try / dt1)
        else:
            pred = _extrapolate(t + dt_try, (t, x1), (t - dt1, x2), (t - dt1 - dt2, x3))
        system.set_time(t + dt_try, a0, hist)
        system.x[free] = pred[free]
        try:
            if abs(a0 / a0_fact - 1) > 0.3:           # the factorisation belongs to a different step size
                system.inv = None
            if system.inv is None:
                a0_fact = a0
            newton(system, None, rtol=1e-7, maxit=12, stop=stop, reuse=True)
            err = 0.0
            if x2 is not None:
                # the predictor-corrector difference over-estimates the true error by these factors
                c = 0.5 if order == 1 else 0.25
                for g in storing:
                    worst = m = 0.0
                    for sl in groups[g]:
                        f = free[sl]
                        if f.any():
                            worst = max(worst, float(np.max(np.abs(system.x[sl][f] - pred[sl][f]))))
                        m = max(m, float(np.max(np.abs(system.x[sl]))))
                    if g in memory:                     # a part that only moves or swells has no strain but rounding
                        u = max(float(np.max(np.abs(system.x[sl]))) for sl in groups.get("displacement", ()))
                        m = max(m, 1e-5 * u / model.geometry.size)
                    peak[g] = max(peak[g], m)
                    err = max(err, c * worst / max(tol * peak[g], 1e-300))
            ok = err <= 1.0 or fixed is not None
        except SolveError:
            ok, err = False, 100.0
            if fixed is not None:
                raise
        if not ok:
            rejected += 1
            system.inv = None
            dt = dt_try * max(0.2, 0.85 * err ** (-1 / (order + 1)))
            if dt < 1e-14 * t_end:
                raise SolveError(f"the time step collapsed at t = {t:g} s")
            continue
        nsteps += 1
        result.steps = nsteps
        order1_left = max(0, order1_left - 1)
        x3, dt2 = x2, dt1
        x2, x1, dt1 = x1, system.x.copy(), dt_try
        t += dt_try
        grow = 2.0 if err == 0 else min(2.0, 0.85 * err ** (-1 / (order + 1)))
        if fixed is None:
            # small changes are not worth a new factorisation
            dt = dt_try * grow if (grow > 1.2 or grow < 0.9) and not landing else max(dt, dt_try) if landing else dt_try
        result.record(t, probes)
        if landing:
            t = target
            result.store(t)
            k_out += 1
            log(f"  t = {t:.6g} s ({nsteps} steps so far)")
        if progress and (landing or t - told >= 0.005 * t_end):
            told = t
            progress(t / t_end, f"t = {_seconds(t)} of {_seconds(t_end)}")
    result.steps = nsteps
    log(f"  {nsteps} time steps, {rejected} repeated with a smaller step")
    c = getattr(system.inv, "count", None)
    if c:
        log(f"  iterative solver: {c['iterations']} iterations in {c['solves']} solves, "
            f"preconditioner built {c['builds']} times")
    return result


def _extrapolate(t, *pts):
    out = 0.0
    for i, (ti, xi) in enumerate(pts):
        w = 1.0
        for j, (tj, _) in enumerate(pts):
            if i != j:
                w *= (t - tj) / (ti - tj)
        out = out + w * xi
    return out


def _settle_algebraic(system, model, log, stop):
    """Physics whose fields have no time derivative (light) follow the rest at once, so their starting
    values are solved for, with everything else held, before the first state is stored. Without this the
    state at t = 0 shows them at their initial guess and the first time steps are spent on the jump."""
    names = [p.name for p in model.physics if p.fields() and all(f.algebraic and f.name not in system.frozen
                                                                 for f in p.fields())]
    if not names:
        return
    sub = type(system)(model, names)
    sub.x[:] = system.x
    with sub.parallel():
        newton(sub, None, stop=stop)
    system.x[:] = sub.x
    log(f"  starting values of {', '.join(names)} solved for the initial state")


def _settle_loads(system, model, log, stop):
    """A material with a memory answers a load at once before it creeps. The balance at t = 0 is solved for with
    the memory held, so that the first stored state shows this answer and not a part without its load."""
    names = [p.name for p in model.physics if any(f.follows and f.name not in system.frozen for f in p.fields())]
    if not names:
        return
    sub = type(system)(model, names, transient=True)
    sub.x[:] = system.x
    sub.set_time(0.0)
    system.loads = sub.loads = {}
    with sub.parallel():
        newton(sub, None, stop=stop)
    system.x[:], system.loads = sub.x, dict(sub.loads)
    log(f"  the load at the start is carried at once by {', '.join(names)}")


def _storing_groups(system, memory=()):
    """Fields with a time derivative steer the time step; pressures, potentials and light do not."""
    skip = {"p", "pd", "V", "displacement"} | {f.group for f in system.fields if f.algebraic}
    g = [k for k in _groups(system) if k not in skip] + list(memory)
    return g or list(_groups(system))


def _modes(System, model, step, log, x):
    from scipy.sparse.linalg import eigsh

    from .results import Result
    n = int(step.get("n", 6))
    solid = [p for p in model.physics if p.type == "solid"]
    if not solid:
        raise ExprError("vibration modes need solid mechanics")
    if solid[0].saddle or any(solid[0].terms.values()):
        raise ExprError("vibration modes are available for elastic solids without relaxation or incompressible: true only")
    K = System(model, [solid[0].name])
    if x is not None:
        K.x[:] = x
    M = System(model, [solid[0].name], mass_only=True)
    M.x[:] = K.x
    log(f"Vibration modes with {K.name}: {K.ndof} unknowns")
    A, B = K.matrix(), M.matrix()
    B = B - A                                  # the mass form contains stiffness as well
    A, B = (A + A.T) / 2, (B + B.T) / 2
    shift = -1e-6 * abs(A.diagonal()).mean() / abs(B.diagonal()).mean()
    w, U = eigsh(A, k=n, M=B, sigma=shift, which="LM")
    order = np.argsort(w)
    res = Result(model, K, log)
    base = K.x.copy()
    for i in order:
        f = float(np.sqrt(max(w[i], 0)) / (2 * np.pi))
        full = base * 0
        full[K.free_mask] = U[:, i] / np.abs(U[:, i]).max()
        K.x[:] = full
        res.frequencies.append(f)
        res.store(f)
        log(f"  mode {len(res.frequencies)}: {f:.6g} Hz")
    res.at(0)
    return res
