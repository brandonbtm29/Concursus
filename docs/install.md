# Install

You need Python 3.10 to 3.13 and about 2 GB of disk space. Everything comes as ready-made packages, so no compiler is
needed. The program is tested with Python 3.12 on Linux, macOS on Apple silicon, and Windows.

## Get it

Open a terminal in the folder where you want it, then fetch the program:

```sh
git clone https://github.com/brandonbtm29/Concursus.git
cd Concursus
```

On macOS and Linux:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[gui3d]"
```

On Windows, in PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[gui3d]"
```

The part in brackets chooses how much of the window you get.

| Command | What you get |
|---|---|
| `pip install -e .` | the command line only |
| `pip install -e ".[gui]"` | the window, with flat pictures |
| `pip install -e ".[gui3d]"` | the window, with a 3D view that turns with the mouse |

The `activate` line has to be repeated in every new terminal. Without it, call the program by its full path, such as
`.venv/bin/concursus`.

## Prove that it works

```sh
concursus verify --fast
```

This solves 121 problems with known answers and takes two to five minutes. The last line should say that 121 of 121 cases
pass. Leave out `--fast` for all 125, which takes about ten minutes.

To check that the 3D view can draw on this computer:

```sh
python -m concursus.gui.try3d --check
```

## Make an app icon

```sh
concursus gui --shortcut
```

This makes a Concursus app on macOS or shortcuts on Windows. After that you can open the window without a terminal.

## Update

In the window, choose File, then Update Concursus. In a terminal, `git pull` followed by the same `pip install` line as
before does the same. The second step matters when a new version needs another package.
