# Results, sweeps and kept runs

`concursus run model.yaml -o out` writes a result folder:

| File | Holds |
|---|---|
| `summary.json` | the outputs, the balance, warnings |
| `history.csv` | the outputs at every time step, for time-dependent runs |
| `states.npz`, `model.yaml` | the solution and the model that made it, so that you can ask for more later |
| `log.txt` | what the solver printed |
| `*.png` | the pictures listed under `plots` |

You can query and plot a result folder at any time without solving again. The mesh is rebuilt from the model file for that, so a result may not
open with another version of the mesher.

## Outputs

Outputs are the numbers that you want from every run. They end up in sweeps and comparisons, so give the important ones a name in the file.

```yaml
outputs:
  T_max: {kind: max, expr: T, on: chip}
  T_there: {kind: point, expr: T, at: ["1[mm]", 0]}
  heat_W: {kind: inflow, expr: T, on: left}
  dp: {kind: average, expr: p, on: inlet}
  resistance: {kind: formula, expr: "(T_max - 293.15)/heat_W"}
```

| Kind | Gives |
|---|---|
| `average`, `integral` | over a domain or a boundary, or over everything without `on` |
| `max`, `min` | the largest or smallest value among many sample points, so a sharp peak may be cut a little |
| `point` | the value at one place |
| `inflow` | what enters through a boundary: W for `T`, mol/s for a species, A for `V` |
| `formula` | a calculation with the outputs above it |

Three things to know about `inflow`:

- It counts into the model. At an outlet it is negative.
- Where the field is held fixed it is the conducted or diffused part. On other boundaries it includes what the flow carries. Carried heat is
  counted from `T_ref`, 20 °C unless you change it.
- Do not add up several touching boundaries with fixed values. Their common corner is counted in each. The balance counts it once.

In a planar 2D model totals are per metre of depth unless you set `thickness`.

## Asking a saved result

```sh
concursus query out --outputs --balance
concursus query out --value T --at 0.01,0.002
concursus query out --max T --on chip
concursus query out --average "T - 273.15" --on right
concursus query out --integral Q_joule --all-times
concursus query out --inflow T --on left
concursus query out --line T --start 0,0 --end 0.05,0 -n 201
```

Bare numbers are metres, and units work too, as in `--at "10[mm],2[mm]"`. Add `--json` for output that a script can read, and `--time 3` for the fourth stored time.

## The balance

Every run ends with a line such as `Balance of T: gap 3.5e-13 of the largest term`. It adds up what enters, what is made and what is
stored. A gap near zero means that nothing was lost. **A gap of a percent or more means something is wrong**, usually a mesh too coarse for the
flow. Above 10 % the run also prints a warning. One exception: where the flow both enters and leaves through the same boundary, the gap is
divided by the small net amount and can look large. The warning allows for that.

A small gap does not show that the answer is accurate. A coarse mesh can conserve heat perfectly and still have the wrong temperature.
Flow, Darcy flow, solids and charged species have no balance. For a flow, compare the amounts through inlet and outlet.

## Is the mesh fine enough

```sh
concursus refine model.yaml
```

This solves the model three times, halving the element size each time, and shows how far each output still moves. Do it before you believe a number
from a new model. Outputs at a sharp inner corner, such as the peak stress, may never settle, because the exact value there is
infinite.

## Pictures

```yaml
plots:
  - {expr: "T - 273.15", levels: 10}
  - {expr: speed, streamlines: [u, v]}
  - {kind: profile, expr: T, start: [0, "1[mm]"], end: ["50[mm]", "1[mm]"]}
  - {kind: history, names: [T_max]}
  - {expr: T, animate: true}
```

| Kind | Draws |
|---|---|
| `field` | a heat map in 2D, with contour lines, streamlines, arrows or the deformed shape if you ask |
| `profile` | values along a line |
| `history` | outputs over time |
| `slice` | a cut through a 3D model, `normal: x` and `position` |
| `surface` | the outside of a 3D model |
| `geometry` | the shape with its names |

`levels` asks for about that many contour lines, at round numbers. A field that is the same everywhere gets none. Where a large
part of the picture rests at a round number, such as a plate that is still at 25 degC, the line at that number would break up
into many small pieces that only follow the last digits of the solver, so it is left out in that part. A list, such as
`levels: [25, 40]`, draws the lines at those values.

Leave out `kind` and the program picks one that fits the model. From a saved result:

```sh
concursus plot out --expr T -o T.png
concursus plot out --expr speed --option streamlines=u+v -o flow.png
concursus plot out --expr T --animate -o T.gif
```

For ParaView, add `--vtk` to `concursus run`.

![Water heated between two plates, coloured by temperature](images/convection.png)

## Sweeps

A sweep solves the model once for each value of a parameter, a dimension of the shape, or any setting written as a path such as `mesh.h`.

```sh
concursus sweep fin.yaml --param "W=0.02:0.08:4" --param "h_air=25,50" -o fins
```

```text
             W           h_air          heat_W         T_tip_C      efficiency        elements
          0.02              25         7.37715         98.1634         0.98362             408
          0.02              50         14.5181         96.4004        0.967871             408
          0.04              25         14.0735         93.0782        0.938231             642
...
          0.08              50         40.4311          64.217        0.673852            1362
Table saved to fins/sweep.csv
```

- `first:last:count` spreads values evenly, `log:first:last:count` evenly on a logarithmic scale, and `2,4,6` is a list. A list can have
  units, as in `10[mm],20[mm]`.
- Two parameters give every combination. Add `--combine paired` to take the lists row by row.
- `--dry-run` lists the runs and solves nothing.
- A run that fails gets its message in the table, and the sweep goes on.

To keep a sweep in the model file, add `--save-as sizes`, or write it yourself:

```yaml
sweeps:
  sizes:
    parameters: {W: "20[mm],40[mm],80[mm]", h_air: "25,50,100"}
    combine: paired
    keep: true
```

```sh
concursus sweep fin.yaml --name sizes
```

## Kept runs

`--keep` stores a run beside the model file, so that you can compare it with later ones:

```sh
concursus run fin.yaml --keep --label "first try"
concursus run fin.yaml --keep --label "more air" --set "h_air=100[W/(m^2*K)]"
concursus runs fin.yaml
```

```text
   1  done          0.3 s  first try   heat_W = 31.2442, T_tip_C = 81.4296, efficiency = 0.833179
   2  done          0.3 s  more air  [h_air = 100[W/(m^2*K)]]   heat_W = 54.1208, T_tip_C = 69.3066, efficiency = 0.721611
2 runs in fin.runs/
```

Every run is an ordinary result folder in `fin.runs/`, so `query` and `plot` work on it. The [window](window.md) lists the same runs under Results.

```sh
concursus runs fin.yaml --table -o runs.csv
concursus runs fin.yaml --rename 2 "double air"
concursus runs fin.yaml --delete 1
```

When you edit the model file between two runs, the later one is listed with the settings that differ from the run before it, and the
table has them in a column `changed`. Values given with `--set` have columns of their own.

`--delete` removes the folder for good. Nothing about a run is stored anywhere else.

## Driving it from a script

Every command takes `--json`. The exit code is 0 when all went well, 1 when a verification case failed, 2 for an error, and 3 when a run was
stopped early. With `--progress` a run prints lines that start with `@progress`, and it stops cleanly when it reads the line `stop`.
`concursus guide` prints a short text on all of this, written for scripts and AI agents.
