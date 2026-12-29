"""What a picture must not show: contour lines of rounding noise, or a colour bar over the name of an axis."""
import os
import pickle

import numpy as np
import pytest

from concursus import Model, plots, solve


@pytest.fixture(scope="module", autouse=True)
def without_a_screen():
    """These tests draw without a screen. As in test_core_support.py, a window test later in the same run needs a
    Qt application to be there. Matplotlib is set up here and not while the tests are collected, because a window
    test collected beside these may run without them."""
    import matplotlib
    matplotlib.use("Agg")
    yield
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        without_a_screen.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    except Exception:                                           # noqa: BLE001
        pass


HEATED = {"materials": "aluminum",
          "physics": [{"type": "heat", "initial": {"T": "25[degC]"},
                       "boundaries": {"left": {"type": "temperature", "T": "80[degC]"}}}]}


@pytest.fixture(scope="module")
def warming():
    """A flat plate that starts at 25 degC everywhere and is heated from the left, with four stored times."""
    return solve(Model(HEATED | {"geometry": {"template": "rectangle", "params": {"W": 1, "H": 1}}, "mesh": {"h": 0.1},
                                 "study": {"type": "transient", "t_end": 30, "n_out": 3}}))


def lines(fig):
    """The contour lines of a picture: how many corners the line at each level has."""
    from matplotlib import pyplot as plt
    from matplotlib.contour import ContourSet
    out = {}
    for c in fig.axes[0].collections:
        if isinstance(c, ContourSet):
            for q, path in zip(c.levels, c.get_paths()):
                out[round(float(q), 9)] = out.get(round(float(q), 9), 0) + len(path.vertices)
    plt.close(fig)
    return out


def squares(nx, ny):
    """The corners of the cells between nx times ny points in rows."""
    k = np.arange(nx * ny).reshape(ny, nx)
    return np.stack([k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]], axis=-1).reshape(-1, 4)


def test_an_even_field_has_no_contour_lines(warming):
    lo, hi = plots.field_range(warming, "T-273.15")
    v = 25 + 1e-13 * np.sin(1e3 * np.arange(500))               # equal but for the last digits, as solvers leave it
    assert 0 < np.ptp(v) < 1e-10
    for limits in ((None, None), (lo, hi)):
        assert plots.contour_levels(v, 12, *limits) == []
        assert plots.contour_levels(v, [25.0, 30.0], *limits) == []
    assert plots.contour_levels(v - 25, 12, lo, hi) == []       # around zero only the colour range tells
    assert plots.contour_levels(25 + 1e-5 * np.sin(np.arange(500)), 12, lo, hi) == []       # one colour all over
    assert plots.contour_levels(np.full(5, np.nan), 12) == []
    view = {"expr": "T-273.15", "levels": 12, "vmin": lo, "vmax": hi}
    start, later = (plots.make(warming, view | {"time": k}) for k in (0, 2))
    assert start.axes[0].get_xlim() == pytest.approx(later.axes[0].get_xlim())      # the frame stays put while it plays
    assert start.axes[0].get_ylim() == pytest.approx(later.axes[0].get_ylim())
    assert lines(start) == {} and len(lines(later)) >= 5


def test_no_tangle_where_the_field_still_rests(warming):
    """25 is a round number, so Matplotlib puts a line there, through all of the plate that is still at 25. What the
    solver leaves there is not rounding but ripples of a hundredth of a degree and less."""
    lo, hi = plots.field_range(warming, "T-273.15")
    assert lo < 24.9                                            # so the end of the range is not at 25
    view = {"expr": "T-273.15", "levels": 12, "vmin": lo, "vmax": hi}
    first, second = (lines(plots.make(warming, view | {"time": k})) for k in (1, 2))
    assert first[30.0] > 50 and first.get(25.0, 0) < 5 * first[30.0]        # it was 18 times as long
    assert second[30.0] > 50 and second.get(25.0, 0) == 0
    asked = lines(plots.make(warming, view | {"levels": [25.0, 30.0], "time": 1}))
    assert asked[25.0] > 10 * asked[30.0]                       # who names 25 gets it as it is


def test_a_line_is_left_out_only_where_the_field_rests():
    x, y = np.meshgrid(np.linspace(0, 1, 101), np.linspace(0, 1, 51))
    cells, noise = squares(101, 51), 1e-6 * np.sin(1e4 * x * (y + 1))
    v = np.where(x < 0.4, noise, 10 * (x - 0.4) * (y - 0.5)).ravel()        # rests at 0, then crosses it along y = 0.5
    parts = dict((tuple(at), out) for at, out in plots.contour_parts(v, 6, cells))
    assert set(parts) == {(-2.0, -1.0, 1.0, 2.0), (0.0,)} and parts[(-2.0, -1.0, 1.0, 2.0)] is None
    out = parts[(0.0,)].reshape(x.shape)
    assert out[:, :40].all() and not out[:, 45:].any()
    assert plots.contour_parts(v, [0.0, 1.0], cells) == [([0.0, 1.0], None)]                # asked for
    v = np.where(x < 0.4, noise, 10 * (x - 0.4)).ravel()        # rests at 0 and only leaves it: no line at 0 at all
    v[0] = -1.0
    assert [at for at, _ in plots.contour_parts(v, 6, cells)] == [[1.0, 2.0, 3.0, 4.0, 5.0]]


def test_lines_of_real_differences_stay():
    line = np.linspace(0, 1, 50)
    assert len(plots.contour_levels(300 + 1e-4 * line, 8)) >= 4                     # a tenth of a millikelvin
    assert len(plots.contour_levels(1e-12 * line, 8)) >= 4
    assert plots.contour_levels([0.0, 1.0], [0.5, 0.2, 0.2, 7.0]) == [0.2, 0.5]
    x, y = np.meshgrid(np.linspace(0, 1, 21), np.linspace(0, 1, 21))
    for v in (300 + 100 * x, 300 + 100 * x * y, 350 + 40 * (x - 0.5) * (y - 0.5)):  # corners exactly on a level
        for levels in (9, [350.0]):
            assert all(out is None for _, out in plots.contour_parts(v.ravel(), levels, squares(21, 21)))
    decay = 1e5 * 10.0 ** (-12 * x)                             # light in an absorbing body: each decade that is
    at = [1e-6, 1e-4, 1e-2, 1.0, 100.0]                         # asked for is drawn
    assert plots.contour_parts(decay.ravel(), at, squares(21, 21)) == [(at, None)]


def test_a_true_line_through_a_weak_field_stays():
    """Beside a strong spot the rest of a field is small, and still has a line where it changes its direction."""
    x, y = np.meshgrid(np.linspace(0, 1, 101), np.linspace(0, 1, 51))
    cells, spot = squares(101, 51), np.where(x > 0.9, 1e6 * (x - 0.9), 0)
    smooth = spot + (y - 0.5) - 0.3 * np.sin(6 * x)
    assert np.mean(np.abs(smooth) < 1e-4 * np.ptp(smooth)) > 0.8
    for levels in (6, [0.0]):
        parts = plots.contour_parts((smooth - 10 * (x + y < 0.05)).ravel(), levels, cells)
        assert any(0.0 in at for at, _ in parts) and all(out is None for _, out in parts)
    rough = spot + np.sin(1e4 * x * (y + 1))
    assert not any(0.0 in at and out is None for at, out in plots.contour_parts(rough.ravel(), 6, cells))


def test_the_zero_line_of_a_solenoid_is_whole():
    """The field turns back outside the coil, where it is thousands of times weaker than inside."""
    from concursus.examples import example
    r = solve(Model(example("solenoid")))
    X, C, V, _ = r.grid(["Bz"], None, n=3)
    v = V["Bz"]
    assert np.mean((np.abs(v) < 1e-4 * np.ptp(v))[C].all(axis=1)) > 0.05            # it rests by the measure for ripples
    assert [out for at, out in plots.contour_parts(v, 10, C, X[:, :2]) if 0.0 in at] == [None]


def ripples(x0, x1):
    """Triangles over a square from x0 to x1, each with three points of its own, and ripples around zero."""
    x, y = np.meshgrid(np.linspace(x0, x1, 21), np.linspace(0, 1, 21))
    corners = squares(21, 21)
    cells = np.concatenate([corners[:, [0, 1, 2]], corners[:, [0, 2, 3]]])
    P = np.c_[x.ravel(), y.ravel()][cells].reshape(-1, 2)
    return P, 1e-6 * np.sin(1e4 * P[:, 0] * (P[:, 1] + 1))


def test_only_a_large_connected_part_counts_as_at_rest():
    quiet, v = ripples(0, 1)
    many = np.concatenate([[[2 + k, 0], [2.9 + k, 0], [2 + k, 0.9]] for k in range(20)])       # cells that do not touch
    def zero(P, v):
        parts = plots.contour_parts(v, 3, np.arange(len(P)).reshape(-1, 3), P)
        assert any(0.0 in at for at in [plots.contour_levels(v, 3)])
        return [out is None for at, out in parts if 0.0 in at]
    loud = np.tile([-1.0, 1.0, 0.5], 20)
    assert zero(np.concatenate([quiet, many]), np.concatenate([v, loud])) == [False]            # a ninth of the picture
    small = np.concatenate([quiet * 0.5, many])
    assert zero(small, np.concatenate([v, loud])) == [True]                                     # a fortieth
    four = np.concatenate([quiet * 0.5 + [0, 10 * k] for k in range(4)] + [many])               # four of these apart
    assert zero(four, np.concatenate([np.tile(v, 4), loud])) == [True]


def test_cells_beside_the_body_are_not_part_of_the_picture():
    """A slice is drawn on a grid over the whole box around the body, with nothing where there is no body."""
    x, y = np.meshgrid(np.arange(41), np.arange(41))
    v = np.where(x < 9, 1e-6 * np.sin(1e4 * x * (y + 1)), x - 8.0)      # rests in a fifth of the body
    v[4, 40] = -9.0
    v[y > 8] = np.nan                                                   # which is a fifth of the grid
    assert not any(0.0 in at and out is None for at, out in plots.contour_parts(v.ravel(), 4, squares(41, 41)))


def test_one_infinite_value_does_not_take_all_lines_away():
    x, y = np.meshgrid(np.linspace(0, 1, 21), np.linspace(0, 1, 21))
    for bad in (np.inf, -np.inf, np.nan):
        v = np.where(x > 0.2, 10 * x, bad)
        assert plots.contour_parts(v.ravel(), 6, squares(21, 21)) == [([3.0, 4.5, 6.0, 7.5, 9.0], None)]


def test_asked_values_are_drawn_at_the_ends_and_on_a_plateau():
    x, _ = np.meshgrid(np.linspace(0, 1, 101), np.linspace(0, 1, 21))
    cells = squares(101, 21)
    capped = np.minimum(100 * x, 60.0).ravel()
    assert plots.contour_parts(capped, [40, 60], cells) == [([40.0, 60.0], None)]
    assert plots.contour_parts(capped, ["40", "60"], cells) == [([40.0, 60.0], None)]           # as text in a file
    assert plots.contour_parts(np.maximum(x - 0.5, 0).ravel(), [0.0], cells) == [([0.0], None)] # the edge of the zeros


@pytest.fixture(scope="module")
def block():
    return solve(Model(HEATED | {"geometry": {"template": "box", "params": {"Lx": 1, "Ly": 1, "Lz": 1}}, "mesh": {"h": 0.25},
                                 "study": {"type": "transient", "t_end": 200, "n_out": 2}}))


def test_a_slice_of_a_body_has_no_lines_of_noise_either(block):
    cut = {"expr": "T-273.15", "kind": "slice", "normal": "y", "levels": 12}
    assert lines(plots.make(block, cut | {"time": 0})) == {}
    later = lines(plots.make(block, cut | {"time": 1}))
    assert later[40.0] > 10 and later.get(25.0, 0) < 5 * later[40.0]


@pytest.mark.parametrize("sides", [(0.03, 0.03, 0.019), (0.1, 0.1, 0.002), (1.0, 0.05, 0.05)])
def test_the_colour_bar_leaves_the_z_axis_free(sides):
    from matplotlib import pyplot as plt
    r = solve(Model({"geometry": {"template": "box", "params": dict(zip(("Lx", "Ly", "Lz"), sides))}, "mesh": {"h": 1},
                     "materials": "aluminum",
                     "physics": [{"type": "heat", "boundaries": {"left": {"type": "temperature", "T": 300},
                                                                 "right": {"type": "temperature", "T": 400}}}]}))
    for size, tight in (((7, 5.5), False), ((6.5, 5), True), ((4, 6), True), ((4, 3), True)):   # a file, and panes
        fig = plots.make(r, {"expr": "T", "kind": "surface"})
        fig.set_size_inches(size)
        if tight:
            fig.set_layout_engine("tight")
        fig.canvas.draw()
        fig.canvas.draw()
        ink = fig.canvas.get_renderer()
        ax, bar = fig.axes
        text = max(ax.zaxis.get_tightbbox(ink).x1, ax.zaxis.label.get_window_extent(ink).x1)
        assert text < bar.get_window_extent(ink).x0, size
        assert bar.get_tightbbox(ink).x1 <= fig.bbox.x1 + 1
        plt.close(fig)


def test_a_surface_goes_into_any_figure(block):
    from matplotlib import pyplot as plt
    fig = plt.figure(figsize=(10, 5))
    left, _ = fig.subfigures(1, 2)
    plots.surface3d(block, "T", ax=left.add_subplot(projection="3d"))
    fig.canvas.draw()
    single = plots.surface3d(block, "T")
    single.canvas.draw()
    again = pickle.loads(pickle.dumps(single))                  # kept for later, or sent to another process
    again.canvas.draw()
    assert np.allclose(again.axes[0].get_position().bounds, single.axes[0].get_position().bounds)
    plt.close("all")
