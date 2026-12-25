"""Windows: give the app its own taskbar identity, and shortcuts that carry the same ID."""
from __future__ import annotations

import sys
from pathlib import Path


def set_app_user_model_id(app_id: str) -> None:
    """Call before the first window is created. No spaces, at most 128 characters."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)


def make_shortcut(lnk: Path, *, target: Path, arguments: str, workdir: Path, icon: Path,
                  app_id: str, description: str) -> None:
    """Create or overwrite a .lnk whose System.AppUserModel.ID matches the running app's."""
    import pythoncom
    from win32com.propsys import propsys, pscon
    from win32com.shell import shell

    link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                      shell.IID_IShellLink)
    link.SetPath(str(target))            # <venv>\Scripts\pythonw.exe
    link.SetArguments(arguments)         # e.g. '-m mypackage' or '"C:\...\main.py"'
    link.SetWorkingDirectory(str(workdir))
    link.SetIconLocation(str(icon), 0)   # multi-size app.ico
    link.SetDescription(description)
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(app_id, pythoncom.VT_LPWSTR))
    store.Commit()
    lnk.parent.mkdir(parents=True, exist_ok=True)
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(lnk), 0)


def shortcut_app_id(lnk: Path) -> str | None:
    """Read the ID back, to check make_shortcut() worked."""
    from win32com.propsys import propsys, pscon
    return propsys.SHGetPropertyStoreFromParsingName(str(lnk)).GetValue(pscon.PKEY_AppUserModel_ID).GetValue()
