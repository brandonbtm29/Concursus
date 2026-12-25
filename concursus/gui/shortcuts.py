"""Give the desktop window its own app icon: a .app on macOS, a shortcut on Windows.

Run with ``concursus gui --shortcut`` or the window's "Add app icon" button."""
from __future__ import annotations

import plistlib
import subprocess
import sys
from pathlib import Path

APP_NAME = "Concursus"
APP_ID = "io.github.brandonbtm29.concursus"
HERE = Path(__file__).parent
ARGS = ["-m", "concursus.gui.app"]
FOLDER = "Custom User Interfaces"          # used when it exists on the desktop, otherwise the desktop itself


def _version():
    from .. import __version__
    return __version__


def _mac(force):
    from . import macos_app
    python = Path(sys.executable)          # the environment's python, on purpose not resolved
    app = Path.home() / "Applications" / f"{APP_NAME}.app"
    if app.exists() and not force:
        try:
            with open(app / "Contents" / "Info.plist", "rb") as f:
                owner = plistlib.load(f).get("LauncherPython")
        except OSError:
            owner = None
        if owner and owner != str(python):
            return f"{app} belongs to another copy of Concursus ({owner}). It was left alone."
        if macos_app.bundle_is_current(app, python):
            return f"{app} is up to date."
    if not macos_app.can_build():
        return "The app icon needs the Xcode Command Line Tools (run: xcode-select --install)."
    macos_app.build_app(name=APP_NAME, bundle_id=APP_ID, python=python, arguments=ARGS, workdir=Path.home(),
                        version=_version(), icon_icns=HERE / "icon.icns")
    desk = Path.home() / "Desktop"
    spot = desk / FOLDER if (desk / FOLDER).is_dir() else desk
    try:
        js = ("ObjC.import('Foundation');function run(a){const o=1<<10;"
              "const b=$.NSURL.fileURLWithPath(a[0]).bookmarkDataWithOptionsIncludingResourceValuesForKeysRelativeToURLError(o,$(),$(),null);"
              "if(!b||b.isNil()||!$.NSURL.writeBookmarkDataToURLOptionsError(b,$.NSURL.fileURLWithPath(a[1]),o,null))throw 'alias failed'}")
        subprocess.run(["osascript", "-l", "JavaScript", "-e", js, str(app), str(spot / APP_NAME)], check=True, capture_output=True)
        return f"Made {app} and an alias in {spot}."
    except Exception:                                           # noqa: BLE001
        return f"Made {app}. The desktop alias could not be made."


def _windows(force):
    import os
    from . import windows_identity as wi
    target = Path(sys.executable).with_name("pythonw.exe")
    from win32com.shell import shell, shellcon
    desk = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, 0, 0))
    spots = [Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
             desk / FOLDER if (desk / FOLDER).is_dir() else desk]
    made = []
    for spot in spots:
        lnk = spot / f"{APP_NAME}.lnk"
        wi.make_shortcut(lnk, target=target, arguments=" ".join(ARGS), workdir=Path.home(), icon=HERE / "icon.ico",
                         app_id=APP_ID, description="Multiphysics modelling")
        made.append(str(lnk))
    return "Made " + " and ".join(made) + "."


def ensure(force=False):
    """Create or refresh the app icon. Returns one sentence saying what happened."""
    if sys.platform == "darwin":
        return _mac(force)
    if sys.platform == "win32":
        return _windows(force)
    return "App icons are made on macOS and Windows only. Start the window with: concursus gui"
