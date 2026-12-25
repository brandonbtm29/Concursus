"""A small window with the 3D shape view, to prove that it draws on this system.

``python -m concursus.gui.try3d [model.yaml]`` opens it for an example or a model file. With ``--check`` it
closes itself two seconds after the shape is on screen and prints ``3D view OK`` when a frame was drawn."""
from __future__ import annotations

import argparse
import sys


def versions():
    """The versions of the four libraries the 3D view stands on, as text."""
    from importlib import metadata
    out = []
    for label, package in (("PySide6", "PySide6"), ("VTK", "vtk"), ("PyVista", "pyvista"), ("pyvistaqt", "pyvistaqt")):
        try:
            out.append(f"{label} {metadata.version(package)}")
        except metadata.PackageNotFoundError:
            out.append(f"{label} not installed")
    return ", ".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m concursus.gui.try3d", description="Show a model's shape in 3D")
    ap.add_argument("model", nargs="?", default="pin_fin_3d", help="an example name or a model file")
    ap.add_argument("--check", action="store_true", help="close after two seconds and say whether a frame was drawn")
    ap.add_argument("--wait", type=float, default=300.0, help="seconds to wait for the mesh before giving up")
    args = ap.parse_args(argv)
    print(versions(), flush=True)
    from PySide6 import QtCore, QtWidgets

    from . import style, view3d
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    if not view3d.available():
        print(f"3D view failed: {view3d.why_not()}")
        return 1
    try:
        from ..examples import EXAMPLES, example
        from ..model import Model, load_spec
        model = Model(example(args.model) if args.model in EXAMPLES else load_spec(args.model))
    except Exception as e:                                      # noqa: BLE001
        print(f"3D view failed: the model could not be read: {str(e).splitlines()[0]}")
        return 1
    app.setStyleSheet(style.SHEET)
    win = QtWidgets.QMainWindow()
    win.setWindowTitle(f"Concursus 3D view: {model.name}")
    split = QtWidgets.QSplitter()
    names = QtWidgets.QListWidget()
    view = view3d.ShapeView()
    split.addWidget(names)
    split.addWidget(view)
    split.setStretchFactor(1, 1)
    win.setCentralWidget(split)
    win.resize(1000, 680)
    names.addItems(model.geometry.boundaries())
    names.setToolTip("Select a boundary to light up its faces. A click on a face selects its name here.")
    names.currentTextChanged.connect(lambda name: view.highlight("boundary", [name] if name else []))
    view.picked.connect(lambda kind, name: [names.setCurrentRow(model.geometry.boundaries().index(name))
                                            if kind == "boundary" else None, print(f"picked {kind} {name}", flush=True)])
    state = {"code": 0 if not args.check else 1, "line": "3D view failed: the shape was not drawn in time"}

    def judge():
        frame = view.frame()
        share = view3d.filled(frame) if frame is not None else 0.0
        if 0.02 < share < 0.98:
            state.update(code=0, line="3D view OK")
        else:
            state.update(line=f"3D view failed: the frame came out blank, {share:.0%} of it is drawn")
        win.close()

    def failed(text):
        state.update(code=1, line=f"3D view failed: {text}")
        if args.check:
            win.close()

    view.failed.connect(failed)
    if args.check:
        view.built.connect(lambda: QtCore.QTimer.singleShot(2000, judge))
        QtCore.QTimer.singleShot(int(args.wait * 1000), win.close)
    win.show()
    view.set_model(model)
    app.exec()
    view.shutdown()
    if args.check or state["code"]:
        print(state["line"])
    return state["code"]


if __name__ == "__main__":
    sys.exit(main())
