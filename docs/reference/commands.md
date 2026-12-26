<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Commands

Every command takes `--json` for output that a program can read. Errors go to stderr. The exit code is 0 when all went well, 1 when a verification case failed, 2 for an error and 3 when a run was stopped early.

## concursus list

List templates, physics, materials, examples or plot kinds.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `what` | one of `templates`, `physics`, `materials`, `examples`, `plots` |  |  |

## concursus describe

Details of one physics module, template or example.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `name` |  |  |  |

## concursus new

Write a starting model file from an example or a geometry template.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `source` |  |  |  |
| `-o, --output` | OUTPUT |  |  |

## concursus check

Build the shape and mesh, list names and warnings, solve nothing.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `model` |  |  |  |
| `--set` | SET |  | (repeatable) |
| `--picture` | PICTURE |  | save a labelled picture of the shape |

## concursus run

Solve a model and save the result folder, or keep the run in the campaign.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `model` |  |  |  |
| `-o, --output` | OUTPUT |  |  |
| `--set` | SET |  | name=value, repeatable |
| `--plot` | PLOT |  | e.g. T or speed,streamlines=u+v or T,animate=1 (repeatable) |
| `--no-plots` |  |  |  |
| `--vtk` |  |  | also write ParaView files |
| `--quiet` |  |  |  |
| `--linear` | one of `auto`, `direct`, `iterative` |  | linear solver, overrides the model file |
| `--keep` |  |  | keep the run in the campaign folder beside the model file |
| `--label` | LABEL |  | a few words that name the kept run |
| `--progress` |  |  | print '@progress <fraction> <text>' lines for a program that runs this as a child, and stop cleanly when a line 'stop' arrives on stdin |

## concursus query

Numbers from a saved result.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `result` |  |  |  |
| `--value` | VALUE |  |  |
| `--at` | AT |  |  |
| `--integral` | INTEGRAL |  |  |
| `--average` | AVERAGE |  |  |
| `--max` | MAX |  |  |
| `--min` | MIN |  |  |
| `--inflow` | INFLOW |  |  |
| `--line` | LINE |  |  |
| `--on` | ON |  | domain or boundary |
| `--start` | START |  |  |
| `--end` | END |  |  |
| `-n` | N | `101` |  |
| `--time` | TIME | `-1` | index of the stored time (default: last) |
| `--all-times` |  |  |  |
| `--outputs` |  |  |  |
| `--balance` |  |  |  |

## concursus plot

A picture or animation from a saved result.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `result` |  |  |  |
| `--expr` | EXPR |  |  |
| `--kind` | KIND |  |  |
| `-o, --output` | OUTPUT |  |  |
| `--time` | TIME |  |  |
| `--animate` |  |  |  |
| `--fps` | FPS | `8` |  |
| `--option` | OPTION |  | key=value, e.g. streamlines=u+v, levels=10, normal=x, position=0.01 (repeatable) |

## concursus sweep

Run the model for every combination of values, or for values taken together row by row.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `model` |  |  |  |
| `--param` | PARAM |  | D=0.05:0.15:5 \| k=log:1e-3:1:4 \| n=2,4,6 (repeatable) |
| `--name` | NAME |  | run the sweep saved under this name in the model file |
| `--combine` | one of `all`, `paired` |  | all: every combination (default). paired: the lists taken together row by row, so they must be equally long |
| `--save-as` | NAME |  | write the sweep given with --param into the model file, then run it |
| `--dry-run` |  |  | list the runs and solve nothing |
| `--set` | SET |  | (repeatable) |
| `-o, --output` | OUTPUT |  |  |
| `--plot` | PLOT |  | (repeatable) |
| `--keep` |  |  | keep every run's full result in the campaign folder |
| `--progress` |  |  | print '@progress <fraction> <text>' lines for a program that runs this as a child, and stop cleanly when a line 'stop' arrives on stdin |

## concursus refine

Mesh-refinement study of the named outputs.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `model` |  |  |  |
| `--levels` | LEVELS | `3` |  |
| `--set` | SET |  | (repeatable) |
| `--progress` |  |  | print '@progress <fraction> <text>' lines for a program that runs this as a child, and stop cleanly when a line 'stop' arrives on stdin |

## concursus runs

The campaign: the runs kept beside a model file.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `model` |  |  |  |
| `--table` |  |  | one flat row per run: values and outputs |
| `-o, --output` | OUTPUT |  | write that table as a CSV file |
| `--sweep` | SWEEP |  | only the runs of this saved sweep |
| `--delete` | ID |  | remove a run for good, repeatable |
| `--rename` | ID LABEL |  | give a run another label |

## concursus isotherm

Fit adsorption isotherms to measured data and say which ones the data can tell apart.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `data` |  |  | CSV with the columns Ce and q, or C0, Ce, V and m, with units such as Ce [mg/L] |
| `--only` | COLUMN=TEXT |  | keep only these rows, e.g. solute=PFOA (repeatable) |
| `--forms` | FORMS |  | comma list, default all: linear,langmuir,freundlich,sips,toth,redlich_peterson,dual_langmuir |
| `--errors` | one of `relative`, `absolute`, `given` |  | how the measuring error runs: the same percentage on every sample (default), the same amount, or the column sd |
| `--molar-mass` | G_PER_MOL |  | to give the parameters for a model in mol |
| `--into` | MODEL.yaml |  | write the isotherm into this model file |
| `--use` | USE |  | the isotherm to write there (default: the one ranked first) |
| `-o, --output` | OUTPUT |  | folder for a table, a picture and the JSON |

## concursus relaxation

Fit DMA or stress relaxation data with a sum of exponentials, for a viscoelastic solid.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `data` |  |  | CSV with t [s] and E [MPa], or f [Hz], E' [MPa] and E'' [MPa]; G for shear; T [degC] for several temperatures |
| `--nu` | NU |  | Poisson's ratio under a sudden load, to have the settings for a model file |
| `--ref` | T |  | reference temperature, such as 20[degC] (default: the middle one measured) |
| `--terms` | TERMS |  | number of exponentials to try with (default: as few as follow the data) |
| `--use` | one of `both`, `storage`, `loss` | `both` | the DMA curve to follow (default both) |
| `--into` | MODEL.yaml |  | write the material into the solid of this model file |
| `--domain` | DOMAIN |  | with --into: for this domain only |
| `-o, --output` | OUTPUT |  | folder for the tables, a picture and the JSON |

## concursus verify

Run the verification suite.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `names` |  |  |  |
| `--fast` |  |  | skip the slow cases |
| `--detail` |  |  |  |
| `--report` | REPORT |  | write a Markdown report here |
| `--linear` | one of `auto`, `direct`, `iterative` |  | run every case with this linear solver |

## concursus crosscheck

Solve 11 problems a second time with scikit-fem and compare.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `names` |  |  |  |

## concursus guide

How to drive this tool from a script or an AI agent.

## concursus gui

Open the desktop window.

| Argument | Takes | Default | Notes |
|---|---|---|---|
| `model` |  |  |  |
| `--shortcut` |  |  | make the app icon (macOS app or Windows shortcut) and exit |
