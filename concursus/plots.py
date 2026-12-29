"""Pictures of results, drawn with Matplotlib so they work with or without a screen.

Every function takes a ``Result`` and returns a Matplotlib figure. ``save_plot`` builds one from a
short description (the ``plots`` section of a model file, or the command line).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .expr import ExprError

CMAPS = {"T": "inferno", "p": "viridis", "pd": "viridis", "V": "plasma", "speed": "viridis", "mises": "magma"}


def _plt():
    import matplotlib
    import matplotlib.pyplot as plt
    return matplotlib, plt


def _label(result, expr):
    return result.model.derived_names().get(expr, expr)


def _fmt_time(t):
    if t == 0:
        return "0 s"
    for lim, unit, div in ((1e-3, "us", 1e-6), (1.0, "ms", 1e-3), (120, "s", 1.0), (7200, "min", 60.0),
                           (172800, "h", 3600.0), (float("inf"), "days", 86400.0)):
        if abs(t) < lim:
            return f"{t / div:.3g} {unit}"


def _length_unit(size):
    for lim, unit, f in ((1e-6, "nm", 1e9), (1e-3, "um", 1e6), (0.5, "mm", 1e3), (float("inf"), "m", 1.0)):
        if size < lim:
            return unit, f


def _time_axis(t_last):
    """Unit and divisor for a time axis that ends at ``t_last`` seconds."""
    return next((u, d) for lim, u, d in ((120, "s", 1.0), (7200, "min", 60.0), (172800, "h", 3600.0),
                                          (float("inf"), "days", 86400.0)) if t_last < lim)


def _title(result, expr, i):
    t = _label(result, expr)
    if result.frequencies:
        return f"Mode {i + 1}: {result.frequencies[i]:.5g} Hz"
    if len(result.times) > 1:
        t += f"   t = {_fmt_time(result.times[i])}"
    return t


def field(result, expr, index=-1, ax=None, cmap=None, levels=0, mesh=False, arrows=None, streamlines=None,
          deform=None, mirror=None, vmin=None, vmax=None, colorbar=True, region=None, title=None):
    """Heat map of a quantity on a 2D or axisymmetric model.

    ``arrows`` / ``streamlines``: two expressions such as ("u", "v"). ``deform``: displacement names and a
    scale, e.g. ("ux", "uy", 50) (scale None picks one). ``mirror`` shows both halves of an axisymmetric
    section (default on). ``levels`` adds contour lines."""
    from matplotlib.tri import Triangulation
    mpl, plt = _plt()
    m = result.model
    if m.dim != 2:
        raise ExprError("a heat map needs a 2D model; use 'profile' in 1D and 'slice' or 'surface' in 3D")
    index = index % len(result.times) if result.times else 0
    if result.times:
        result.at(index)
    wanted = list(dict.fromkeys([expr] + list(arrows or streamlines or []) + list((deform or [])[:2])))
    X, C, V, _ = result.grid(wanted, region, n=3)
    unit, f = _length_unit(m.geometry.size)
    x, y = X[:, 0] * f, X[:, 1] * f
    if deform:
        ux, uy = V[deform[0]], V[deform[1]]
        sc = deform[2] if len(deform) > 2 and deform[2] else 0.1 * m.geometry.size / max(np.nanmax(np.hypot(ux, uy)), 1e-300)
        x, y = x + sc * np.nan_to_num(ux) * f, y + sc * np.nan_to_num(uy) * f
    v = V[expr]
    bad = np.isnan(v)[C].any(axis=1)
    tri = Triangulation(x, y, C[~bad])
    fig = ax.figure if ax else plt.figure(figsize=_figsize(x, y, m.axisymmetric and mirror is not False))
    ax = ax or fig.add_subplot(111)
    cmap = cmap or CMAPS.get(expr, "viridis")
    kw = dict(cmap=cmap, vmin=vmin, vmax=vmax, shading="gouraud", rasterized=True)
    vv = np.nan_to_num(v)
    im = ax.tripcolor(tri, vv, **kw)
    sides = [1]
    if m.axisymmetric and mirror is not False:
        ax.tripcolor(Triangulation(-x, y, C[~bad]), vv, **kw)
        ax.axvline(0, color="0.4", lw=0.6, ls="-.")
        sides = [1, -1]
    if levels:
        cells = C[~bad]
        for at, out in contour_parts(v, levels, cells, np.c_[x, y], vmin, vmax):
            for sgn in sides:
                part = Triangulation(sgn * x, y, cells, None if out is None else out[cells].any(axis=1))
                _visible(ax.tricontour(part, vv, levels=at, colors="k", linewidths=0.4), im)
        ax.margins(0)                                           # with or without lines, so that the frame does not jump
    if mesh:
        Xm, Cm, _, _ = result.grid([], region, n=1) if False else result.system.sample([expr], region, n=1)[:4]
        ax.triplot(Triangulation(Xm[:, 0] * f, Xm[:, 1] * f, Cm), color="w", lw=0.25, alpha=0.5)
    if arrows or streamlines:
        a, b = arrows or streamlines
        _vectors(ax, result, a, b, f, bool(streamlines), region)
    ax.set_aspect("equal")
    ax.set_xlabel(f"{m.axes[0]} ({unit})")
    ax.set_ylabel(f"{m.axes[1]} ({unit})")
    ax.set_title(title or _title(result, expr, index), fontsize=10)
    if colorbar:
        fig.colorbar(im, ax=ax, shrink=0.85, pad=0.05)
    return fig


def contour_levels(v, levels, vmin=None, vmax=None, asked=None):
    """The values at which contour lines are drawn, as a sorted list. ``levels`` is a number of lines, for which
    Matplotlib's round numbers are taken, or a list of values. ``asked`` says that someone named the values
    themselves, which a list stands for unless told otherwise.

    There are none when the values are even but for rounding, compared with their size, or when the colour range
    ``vmin`` to ``vmax`` shows them all in one colour. A round number at an end of the values is left out."""
    from matplotlib.ticker import MaxNLocator
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    lo, hi = (float(v.min()), float(v.max())) if v.size else (0.0, 0.0)
    asked = np.ndim(levels) > 0 if asked is None else asked
    size, colours = max(abs(lo), abs(hi)), vmax - vmin if None not in (vmin, vmax) else 0.0
    if not hi - lo > max(1e-9 * size, (1e-9 if asked else 1e-5) * colours):
        return []
    if np.ndim(levels) == 0:
        levels = MaxNLocator(int(levels) + 1, min_n_ticks=1).tick_values(lo, hi)
    edge = 0.0 if asked else 1e-6 * (hi - lo)
    return sorted({q for q in map(float, levels) if (lo <= q <= hi if asked else lo + edge < q < hi - edge)})


def contour_parts(v, levels, cells, points=None, vmin=None, vmax=None, asked=None):
    """What to draw for ``contour_levels``: pairs of a list of levels and the points to leave out, or None.

    Large parts of a picture often rest at a round number: the plate that is still at 25 degC, the fluid nothing
    has reached yet. The solver leaves small ripples there, and a line at that value becomes a tangle over the
    whole part. So a level gets no line in a connected part that is more than a twentieth of the picture, stays
    within a ten-thousandth of the range of the level, and is cut to shreds by the line. A true line through a
    weak field, such as the one between two directions of a magnetic field, stays. So does the line outside such
    a part. For values someone asked for, only differences in the last digits count as rest. ``cells`` holds the
    corners of triangles, tetrahedra or, without ``points``, of squares that are all equally large. Cells with a
    value missing are not part of the picture."""
    v, cells = np.asarray(v, float), np.asarray(cells)
    v = np.where(np.isfinite(v), v, np.nan)
    asked = np.ndim(levels) > 0 if asked is None else asked
    levels = contour_levels(v, levels, vmin, vmax, asked)
    if not levels:
        return []
    cells = cells[np.isfinite(v)[cells].all(axis=1)]
    size = np.ones(len(cells))
    if points is not None:
        edges = np.asarray(points)[cells[:, 1:]] - np.asarray(points)[cells[:, :1]]
        size = np.sqrt(np.abs(np.linalg.det(edges @ edges.transpose(0, 2, 1))))
    still = 1e-12 * np.nanmax(np.abs(v)) if asked else 1e-4 * (np.nanmax(v) - np.nanmin(v))
    free, parts = [], []
    for q in levels:
        rest = (np.abs(v - q) <= still)[cells].all(axis=1)
        if size[rest].sum() > 0.05 * size.sum():
            tangled = _tangled(cells[rest], v > q, points, size[rest], 0.05 * size.sum())
            if tangled.any():
                out = np.zeros(len(v), bool)
                out[cells[rest][tangled]] = True
                left = v[cells[~out[cells].any(axis=1)]]
                if left.size and left.min() < q < left.max():
                    parts.append(([q], out))
                continue
        free.append(q)
    return ([(free, None)] if free else []) + parts


def _tangled(cells, above, points, size, least):
    """Which of these cells lie in a connected part larger than ``least`` that the line between the points
    ``above`` and the others cuts into more than ten pieces, or in more than half of its cells. A true line makes
    a few pieces and ripples make dozens, but in a coarse mesh there is no room for dozens, and in a body a surface
    through ripples leaves two pieces, like a sponge. Points at the same place count as one, because a field that
    jumps from element to element has its own points in each."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    used, corner = np.unique(cells, return_inverse=True)
    corner = corner.reshape(cells.shape)
    if points is not None:
        P = np.asarray(points)[used]
        P = np.rint((P - P.min(axis=0)) / np.where(np.ptp(P, axis=0) > 0, np.ptp(P, axis=0), 1) * 2 ** 20).astype(np.int64)
        corner = np.unique(P @ 2 ** (21 * np.arange(P.shape[1], dtype=np.int64)), return_inverse=True)[1].reshape(-1)[corner]
    up = above[cells]
    cut = up.any(axis=1) & ~up.all(axis=1)
    a, b = np.triu_indices(cells.shape[1], 1)
    if points is None:                                          # the sides of a square, without its diagonals
        a, b = np.arange(cells.shape[1]), np.roll(np.arange(cells.shape[1]), -1)

    def joined(k):              # the number of the connected piece each corner is in
        i, j = k[:, a].ravel(), k[:, b].ravel()
        same = (i ^ j) & 1 == 0
        n = k.max() + 1
        return connected_components(coo_matrix((np.ones(same.sum(), bool), (i[same], j[same])), (n, n)), directed=False)[1][k]

    part = joined(2 * corner)[:, 0]                             # one number for the whole cell
    _, first = np.unique(joined(2 * corner + up), return_index=True)
    pieces = np.bincount(part[first // cells.shape[1]], minlength=part.max() + 1)
    shreds = (pieces > 10) | (np.bincount(part, cut) > 0.5 * np.bincount(part))
    return (shreds & (np.bincount(part, size) > least))[part]


def _visible(lines, im):
    """Contour lines that show on every colour: dark lines on light colours and light lines on dark ones."""
    light = np.asarray(im.cmap(im.norm(np.asarray(lines.levels, float))))[:, :3] @ (0.299, 0.587, 0.114)
    if hasattr(lines, "set_edgecolor"):                         # one collection for all levels, Matplotlib 3.8 on
        lines.set_edgecolor([(0, 0, 0, 0.6) if q > 0.35 else (1, 1, 1, 0.7) for q in light])


def _figsize(x, y, mirrored):
    w = (np.ptp(x) or 1) * (2 if mirrored else 1)
    h = np.ptp(y) or 1
    r = min(max(w / h, 0.35), 4.0)
    return (min(11, 3.2 + 4.2 * r), min(8, 1.6 + 4.2 / max(r, 1) if r > 1 else 6.5))


def _vectors(ax, result, a, b, f, stream, region):
    m = result.model
    (x0, y0, _), (x1, y1, _) = m.geometry.bbox
    L = m.geometry.unit
    n = 220 if stream else 26
    nx = max(8, int(n * (x1 - x0) / max(x1 - x0, y1 - y0)))
    ny = max(8, int(n * (y1 - y0) / max(x1 - x0, y1 - y0)))
    gx, gy = np.linspace(x0, x1, nx) * L, np.linspace(y0, y1, ny) * L
    if not stream:      # keep arrows off the boundary itself
        gx, gy = gx[1:-1], gy[1:-1]
    P = np.array(np.meshgrid(gx, gy)).reshape(2, -1).T
    U = result.system.points(a, P).reshape(len(gy), len(gx))
    W = result.system.points(b, P).reshape(len(gy), len(gx))
    if stream:
        ax.streamplot(gx * f, gy * f, np.nan_to_num(U), np.nan_to_num(W), color="w", linewidth=0.6, density=1.3,
                      arrowsize=0.6)
    else:
        ax.quiver(gx * f, gy * f, U, W, color="w", width=0.0025)


def profile(result, expr, start=None, end=None, indices=None, n=300, ax=None):
    """A quantity along a straight line (the whole length in 1D), one curve per stored time."""
    mpl, plt = _plt()
    m = result.model
    (a, b) = m.geometry.bbox
    L = m.geometry.unit
    start = np.atleast_1d(start if start is not None else np.array(a[: m.dim]) * L).astype(float)
    end = np.atleast_1d(end if end is not None else np.array(b[: m.dim]) * L).astype(float)
    fig = ax.figure if ax else plt.figure(figsize=(6.4, 4.2))
    ax = ax or fig.add_subplot(111)
    idx = indices if indices is not None else _spread(len(result.times), 8)
    unit, f = _length_unit(np.linalg.norm(end - start))
    cm = mpl.colormaps["viridis"]
    for k, i in enumerate(idx):
        result.at(i)
        s, v = result.line(expr, start, end, n)
        ax.plot(s * f, v, color=cm(k / max(len(idx) - 1, 1)) if len(idx) > 1 else "C0",
                label=_fmt_time(result.times[i]) if len(result.times) > 1 else None)
    if len(idx) > 1:
        ax.legend(fontsize=8, title="time")
    elif len(idx) == 1 and len(result.times) > 1:
        ax.set_title(_title(result, expr, idx[0] % len(result.times)), fontsize=10)
    ax.set_xlabel(f"distance ({unit})" if m.dim > 1 else f"x ({unit})")
    ax.set_ylabel(_label(result, expr))
    ax.grid(alpha=0.3)
    return fig


def _spread(n, k):
    return [0] if n <= 1 else sorted(set(np.linspace(0, n - 1, min(n, k)).round().astype(int).tolist()))


def history(result, names=None, ax=None, normalise=False):
    """Named outputs against time, from every time step taken (not only the stored ones)."""
    mpl, plt = _plt()
    h = result.history
    names = names or [k for k in h if k != "t"]
    if not names or len(h["t"]) < 2:
        raise ExprError("there is no history: add 'outputs' to a time-dependent model")
    fig = ax.figure if ax else plt.figure(figsize=(6.4, 4.2))
    ax = ax or fig.add_subplot(111)
    t = np.array(h["t"])
    unit, div = _time_axis(t[-1])
    for nme in names:
        if nme not in h:
            raise ExprError(f"no output '{nme}' in the history ({', '.join(k for k in h if k != 't')})")
        y = np.array(h[nme])
        ax.plot(t / div, y / np.nanmax(np.abs(y)) if normalise else y, label=nme)
    ax.set_xlabel(f"time ({unit})")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    return fig


def point(result, expr, at, ax=None):
    """A quantity at one point (metres) against every stored time."""
    mpl, plt = _plt()
    m = result.model
    if result.frequencies:
        raise ExprError("a point plot follows a value over time, and this result holds vibration modes")
    at = np.atleast_1d(np.asarray(at, float))
    if len(at) != m.dim:
        raise ExprError(f"'at' needs {m.dim} coordinate{'s' if m.dim > 1 else ''} ({', '.join(m.axes)}), not {len(at)}")
    keep, vals = result.index, []
    for i in range(len(result.times)):
        result.at(i)
        vals.append(result.value(expr, at))
    if keep is not None:
        result.at(keep)
    if np.all(np.isnan(vals)):
        raise ExprError(f"'{expr}' has no value at that point: it is outside the shape, or the quantity does not exist there")
    fig = ax.figure if ax else plt.figure(figsize=(6.4, 4.2))
    ax = ax or fig.add_subplot(111)
    t = np.array(result.times)
    unit, div = _time_axis(t[-1])
    ax.plot(t / div, vals, marker="o" if len(t) <= 40 else None, ms=3)
    lu, f = _length_unit(m.geometry.size)
    ax.set_title("at " + ", ".join(f"{a} = {v * f:.4g} {lu}" for a, v in zip(m.axes, at)), fontsize=10)
    ax.set_xlabel(f"time ({unit})")
    ax.set_ylabel(_label(result, expr))
    ax.grid(alpha=0.3)
    return fig


def field_range(result, expr, region=None):
    """Smallest and largest value of a quantity over every stored time (or mode), so that pictures of
    different times can share one colour scale. ``region`` is a domain, a list of domains or a boundary."""
    keep, lo, hi = result.index, [], []
    for i in range(len(result.times)):
        result.at(i)
        a, b = result.span(expr, region)
        lo.append(a)
        hi.append(b)
    if keep is not None:
        result.at(keep)
    if not lo or np.all(np.isnan(lo)):
        raise ExprError(f"'{expr}' has no values to take a range from")
    return float(np.nanmin(lo)), float(np.nanmax(hi))


def slice3d(result, expr, normal="z", position=None, index=-1, n=160, ax=None, cmap=None, levels=0, vmin=None,
            vmax=None):
    """A flat cut through a 3D model, perpendicular to an axis."""
    mpl, plt = _plt()
    m = result.model
    if m.dim != 3:
        raise ExprError("a slice needs a 3D model")
    if result.times:
        result.at(index % len(result.times))
    if normal not in ("x", "y", "z"):
        raise ExprError(f"a slice is perpendicular to x, y or z, not '{normal}'")
    k = "xyz".index(normal)
    i, j = [q for q in range(3) if q != k]
    lo, hi = np.array(m.geometry.bbox[0]) * m.geometry.unit, np.array(m.geometry.bbox[1]) * m.geometry.unit
    pos = (lo[k] + hi[k]) / 2 if position is None else position
    ni = n
    nj = max(8, int(n * (hi[j] - lo[j]) / (hi[i] - lo[i])))
    gi, gj = np.linspace(lo[i], hi[i], ni), np.linspace(lo[j], hi[j], nj)
    P = np.zeros((ni * nj, 3))
    A, B = np.meshgrid(gi, gj)
    P[:, i], P[:, j], P[:, k] = A.ravel(), B.ravel(), pos
    v = result.system.points(expr, P).reshape(nj, ni)
    unit, f = _length_unit(m.geometry.size)
    fig = ax.figure if ax else plt.figure(figsize=(6.4, 4.8))
    ax = ax or fig.add_subplot(111)
    im = ax.pcolormesh(gi * f, gj * f, np.ma.masked_invalid(v), cmap=cmap or CMAPS.get(expr, "viridis"), shading="auto",
                       rasterized=True, vmin=vmin, vmax=vmax)
    if levels:
        at = np.arange(ni * nj).reshape(nj, ni)
        squares = np.stack([at[:-1, :-1], at[:-1, 1:], at[1:, 1:], at[1:, :-1]], axis=-1).reshape(-1, 4)
        for at, out in contour_parts(v.ravel(), levels, squares, None, vmin, vmax):
            w = np.ma.masked_invalid(v if out is None else np.where(out.reshape(v.shape), np.nan, v))
            _visible(ax.contour(gi * f, gj * f, w, levels=at, colors="k", linewidths=0.4), im)
    ax.set_aspect("equal")
    ax.set_xlabel(f"{'xyz'[i]} ({unit})")
    ax.set_ylabel(f"{'xyz'[j]} ({unit})")
    when = f"   t = {_fmt_time(result.times[index % len(result.times)])}" if len(result.times) > 1 and not result.frequencies else ""
    ax.set_title(f"{_label(result, expr)}   {normal} = {pos * f:.4g} {unit}{when}", fontsize=10)
    fig.colorbar(im, ax=ax, shrink=0.85)
    return fig


class _RoomBeside:
    """Keeps a strip on the right of a 3D picture free for the numbers and the name of the z axis, which stand
    outside the space Matplotlib gives the picture. It is as wide as the text whatever the size of the figure."""

    def __init__(self, ax, points=45):
        self.ax, self.points = ax, points
        ax.set_axes_locator(self)

    def __call__(self, ax, renderer):
        from matplotlib.transforms import Bbox
        p, inches = ax.get_position(original=True), ax.figure.bbox.width / ax.figure.dpi
        return Bbox.from_extents(p.x0, p.y0, p.x1 - min(self.points / 72 / inches, 0.5 * p.width), p.y1)

    def get_subplotspec(self):                                  # the tight layout asks for it
        return self.ax.get_subplotspec()


def surface3d(result, expr, index=-1, ax=None, cmap=None, elev=24, azim=-58, deform=None, vmin=None, vmax=None):
    """The outside of a 3D model, coloured by a quantity."""
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    mpl, plt = _plt()
    m = result.model
    if m.dim != 3:
        raise ExprError("a surface view needs a 3D model")
    if result.times:
        result.at(index % len(result.times))
    X, C, V = result.system.surface(list(dict.fromkeys([expr] + list((deform or [])[:3]))))
    unit, f = _length_unit(m.geometry.size)
    X = X * f
    if deform:
        U = np.c_[[V[d] for d in deform[:3]]].T
        sc = deform[3] if len(deform) > 3 and deform[3] else 0.1 * m.geometry.size / max(np.abs(U).max(), 1e-300)
        X = X + sc * U * f
    v = V[expr][C].mean(axis=1)
    fig = ax.figure if ax else plt.figure(figsize=(7, 5.5))
    ax = ax or fig.add_subplot(111, projection="3d")
    norm = mpl.colors.Normalize(np.nanmin(v) if vmin is None else vmin, np.nanmax(v) if vmax is None else vmax)
    cm = mpl.colormaps[cmap or CMAPS.get(expr, "viridis")]
    # simple shading from the face normals makes the shape readable
    nrm = np.cross(X[C[:, 1]] - X[C[:, 0]], X[C[:, 2]] - X[C[:, 0]])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-300)[:, None]
    light = 0.72 + 0.28 * np.abs(nrm @ np.array([0.35, -0.45, 0.82]))
    cols = cm(norm(v))
    cols[:, :3] *= light[:, None]
    ax.add_collection3d(Poly3DCollection(X[C], facecolors=cols, edgecolors="none", rasterized=True))
    lo, hi = X.min(0), X.max(0)
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1]); ax.set_zlim(lo[2], hi[2])
    ax.set_box_aspect(np.maximum(hi - lo, 1e-12))
    ax.view_init(elev, azim)
    for s, l in zip((ax.set_xlabel, ax.set_ylabel, ax.set_zlabel), "xyz"):
        s(f"{l} ({unit})")
    ax.set_title(_title(result, expr, index % max(len(result.times), 1)), fontsize=10)
    fig.colorbar(mpl.cm.ScalarMappable(norm, cm), ax=ax, shrink=0.6, pad=0.08)
    _RoomBeside(ax)                                             # or the colour bar covers the name of the z axis
    return fig


def geometry(model, ax=None, mesh=True):
    """The shape with its domain and boundary names, before anything is solved."""
    from matplotlib.tri import Triangulation
    import ngsolve as ng
    mpl, plt = _plt()
    m, msh = model, model.mesh
    L = m.geometry.unit
    unit, f = _length_unit(m.geometry.size)
    doms = m.geometry.domains()
    fig = ax.figure if ax else plt.figure(figsize=(7.5, 5.5))
    if m.dim == 3:
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        ax = ax or fig.add_subplot(111, projection="3d")
        bn = m.geometry.boundaries()
        cm = mpl.colormaps["tab20"]
        allp = []
        for k, b in enumerate(bn):
            tris = np.array([[msh[v].point for v in el.vertices] for el in msh.Boundaries(b).Elements()]) * L * f
            if len(tris):
                ax.add_collection3d(Poly3DCollection(tris, facecolors=cm(k % 20), edgecolors="k" if mesh else "none",
                                                     linewidths=0.15, alpha=0.75, label=b))
                allp.append(tris.reshape(-1, 3))
        P = np.concatenate(allp)
        lo, hi = P.min(0), P.max(0)
        ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1]); ax.set_zlim(lo[2], hi[2])
        ax.set_box_aspect(np.maximum(hi - lo, 1e-12))
        ax.legend(handles=[mpl.patches.Patch(color=cm(k % 20), label=b) for k, b in enumerate(bn)], fontsize=7,
                  loc="upper left", bbox_to_anchor=(1.0, 1.0), title="boundaries")
        ax.set_title(f"{m.geometry.label}: {msh.ne} elements", fontsize=10)
        return fig
    ax = ax or fig.add_subplot(111)
    if m.dim == 1:
        x = 0.0
        for k, (length, nme) in enumerate(m.geometry.segments):
            ax.barh(0, length * f, left=x * f, height=0.3, color=f"C{doms.index(nme)}", alpha=0.6)
            ax.text((x + length / 2) * f, 0, nme, ha="center", va="center", fontsize=9)
            x += length
        xs = np.cumsum([0] + [s[0] for s in m.geometry.segments]) * f
        for xb, b in zip(xs, m.geometry.boundaries()):
            ax.text(xb, 0.2, b, ha="center", fontsize=8, color="C3", rotation=30)
        ax.set_ylim(-0.4, 0.5); ax.set_yticks([]); ax.set_xlabel(f"x ({unit})")
        return fig
    pts = np.array([v.point for v in msh.vertices]) * L * f
    cells = np.array([[v.nr for v in el.vertices] for el in msh.Elements(ng.VOL)])
    mat = np.array([doms.index(el.mat) for el in msh.Elements(ng.VOL)])
    ax.tripcolor(Triangulation(pts[:, 0], pts[:, 1], cells), facecolors=mat, cmap="Pastel1", vmin=0, vmax=8,
                 edgecolors="0.6" if mesh else "none", linewidth=0.2)
    for d in doms:
        c = pts[cells[mat == doms.index(d)]].mean(axis=(0, 1))
        ax.text(c[0], c[1], d, ha="center", va="center", fontsize=9, weight="bold",
                bbox=dict(fc="w", ec="none", alpha=0.6, pad=1))
    cm = mpl.colormaps["tab10"]
    for k, b in enumerate(m.geometry.boundaries()):
        segs = np.array([[msh[v].point for v in el.vertices] for el in msh.Boundaries(b).Elements()]) * L * f
        if not len(segs):
            continue
        ax.add_collection(mpl.collections.LineCollection(segs, colors=[cm(k % 10)], linewidths=2.2, label=b))
    ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0), title="boundaries")
    ax.set_aspect("equal")
    ax.autoscale()
    ax.set_xlabel(f"{m.axes[0]} ({unit})"); ax.set_ylabel(f"{m.axes[1]} ({unit})")
    ax.set_title(f"{m.geometry.label}: {msh.ne} elements", fontsize=10)
    return fig


KINDS = ("auto", "field", "profile", "history", "slice", "surface", "geometry", "point")
FIELD_KEYS = ("cmap", "levels", "mesh", "arrows", "streamlines", "deform", "mirror", "vmin", "vmax", "region")


def make(result, spec):
    """Build a figure from a description such as
    ``{"expr": "T", "kind": "field", "streamlines": ["u", "v"], "time": -1}``.

    ``time`` is the index of one stored time (the last one when it is left out; a profile then shows
    a spread of times). ``title`` replaces the figure title. ``show`` belongs to the window and is ignored."""
    spec = dict(spec)
    title = spec.pop("title", None)
    spec.pop("show", None)
    fig = _make(result, spec)
    if title not in (None, "") and fig.axes:
        fig.axes[0].set_title(str(title), fontsize=10)
    return fig


def _index(result, i):
    n = len(result.times)
    try:
        i = int(i)
    except (TypeError, ValueError):
        raise ExprError(f"a time is given as the number of a stored time, counted from 0, not '{i}'") from None
    if not -n <= i < n:
        raise ExprError(f"there is no stored time {i}: this result holds "
                        + (f"{n}, numbered from 0 to {n - 1}" if n > 1 else "one, number 0"))
    return i


def _limits(result, spec):
    """vmin and vmax as plain numbers; either may be missing."""
    return {k: result.model.number(spec[k]) for k in ("vmin", "vmax") if spec.get(k) not in (None, "")}


def _make(result, spec):
    kind, expr = spec.pop("kind", "auto"), spec.pop("expr", None)
    time = spec.pop("time", None)
    index = -1 if time is None else _index(result, time)
    spec.pop("file", None)
    spec.pop("animate", None)
    dim = result.model.dim
    if kind == "auto":
        kind = {1: "profile", 2: "field", 3: "surface"}[dim]
    if kind == "geometry":
        return geometry(result.model)
    if kind == "history":
        return history(result, spec.get("names") or ([expr] if expr else None), normalise=spec.get("normalise", False))
    if kind not in KINDS:
        raise ExprError(f"unknown plot kind '{kind}' (use {', '.join(KINDS)})")
    if expr is None:
        raise ExprError("a plot needs 'expr', the quantity to show")
    num = result.model.number
    if kind == "profile":
        pts = {k: [num(v) for v in spec[k]] for k in ("start", "end") if k in spec}
        if spec.get("times") is not None:           # these stored times
            idx = [_index(result, i) for i in spec["times"]]
        else:                                       # one time when it was asked for, else a spread of times
            idx = None if time is None else [index]
        return profile(result, expr, pts.get("start"), pts.get("end"), indices=idx)
    if kind == "point":
        if "at" not in spec:
            raise ExprError("a point plot needs 'at', the coordinates of the point")
        at = spec["at"] if isinstance(spec["at"], (list, tuple)) else [spec["at"]]
        return point(result, expr, [num(v) for v in at])
    if kind == "field":
        return field(result, expr, index, **{**{k: spec[k] for k in FIELD_KEYS if k in spec}, **_limits(result, spec)})
    more = {**({"cmap": spec["cmap"]} if spec.get("cmap") else {}), **_limits(result, spec)}
    if kind == "slice":
        pos = num(spec["position"]) if spec.get("position") not in (None, "") else None
        return slice3d(result, expr, spec.get("normal", "z"), pos, index, levels=spec.get("levels", 0), **more)
    return surface3d(result, expr, index, deform=spec.get("deform"), **more)


def save_plot(result, spec, path, dpi=140):
    _, plt = _plt()
    fig = make(result, spec)
    fig.savefig(path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return Path(path)


def animate(result, spec, path, fps=8, dpi=100):
    """A GIF of a field, slice or surface over the stored times (or over the vibration modes), with one
    colour scale throughout."""
    from matplotlib.animation import FuncAnimation, PillowWriter
    _, plt = _plt()
    spec = dict(spec)
    n = len(result.times)
    if n < 2:
        raise ExprError("an animation needs a time-dependent result")
    expr, kind = spec["expr"], spec.get("kind", "auto")
    if kind == "auto":
        kind = {1: "profile", 2: "field", 3: "surface"}[result.model.dim]
    if kind not in ("profile", "field", "slice", "surface"):
        raise ExprError(f"a '{kind}' plot cannot be animated (use field, profile, slice or surface)")
    for k in ("title", "show"):
        spec.pop(k, None)
    if kind in ("field", "slice", "surface"):
        spec.update(_limits(result, spec))
        if spec.get("vmin") is None or spec.get("vmax") is None:
            lo, hi = field_range(result, expr, spec.get("region") if kind == "field" else None)
            spec["vmin"], spec["vmax"] = (lo if spec.get("vmin") is None else spec["vmin"],
                                          hi if spec.get("vmax") is None else spec["vmax"])
    fig = make(result, {**spec, "time": 0})

    def frame(i):
        fig.clear()
        s = {**spec, "time": i}
        more = {k: s[k] for k in ("cmap", "vmin", "vmax") if s.get(k) is not None}
        if kind == "profile":
            num = result.model.number
            ends = {k: [num(v) for v in s[k]] for k in ("start", "end") if s.get(k)}
            profile(result, expr, ends.get("start"), ends.get("end"), indices=[i], ax=fig.add_subplot(111))
            fig.axes[0].set_title(_title(result, expr, i), fontsize=10)
            if "vmin" in s:
                fig.axes[0].set_ylim(s["vmin"], s["vmax"])
        elif kind == "field":
            field(result, expr, i, ax=fig.add_subplot(111), **{k: s[k] for k in FIELD_KEYS if k in s})
        elif kind == "slice":
            pos = result.model.number(s["position"]) if s.get("position") not in (None, "") else None
            slice3d(result, expr, s.get("normal", "z"), pos, i, ax=fig.add_subplot(111), levels=s.get("levels", 0),
                    **more)
        else:
            surface3d(result, expr, i, ax=fig.add_subplot(111, projection="3d"), deform=s.get("deform"), **more)
    if result.model.dim == 1 and "vmin" not in spec:
        vals = []
        for i in range(n):
            result.at(i)
            vals.append(result.line(expr, *[np.array(b[:1]) * result.model.geometry.unit for b in result.model.geometry.bbox])[1])
        spec["vmin"], spec["vmax"] = float(np.nanmin(vals)), float(np.nanmax(vals)) * 1.05 + 1e-300
    anim = FuncAnimation(fig, frame, frames=n)
    anim.save(str(path), writer=PillowWriter(fps=fps), dpi=dpi)
    plt.close(fig)
    return Path(path)
