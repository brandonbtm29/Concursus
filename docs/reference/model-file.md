<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Model file settings

Every section of a model file apart from the physics modules, which have [their own page](physics.md). The chapter [The model file](../model-file.md) explains how they fit together.

Sections: `T_ref`, `backend`, `geometry`, `materials`, `mesh`, `name`, `notes`, `order`, `outputs`, `parameters`, `physics`, `plots`, `solver`, `study`, `sweeps`, `thickness`.

## Top level

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `name` | Model name | `Untitled model` |  | shown in the window title and in saved results |
| `notes` | Notes |  |  | what the model is for, in your own words |
| `order` | Element order | `2` |  | 2, or 3 for more accuracy on the same mesh at a higher cost |
| `T_ref` | Reference temperature | `293.15` | K | the temperature wherever heat transfer is not solved, and the starting temperature where it is |
| `thickness` | Thickness | `1` | m | depth of a 2D model that is not axisymmetric (totals are per metre when left out), or the cross-section area of a 1D model in m2 |

## geometry

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `template` | Shape template | `rectangle` |  | a ready-made shape with named dimensions |
| `dim` | Dimensions of a shape list | `2` |  | 2 or 3, for a shape drawn from a list of shapes |
| `axisymmetric` | Axisymmetric | `false` |  | a shape list drawn in the r-z half plane, with the axis at r = 0 |
| `step` | STEP file |  |  | path of a CAD file to use as the shape |
| `scale` | STEP file unit | `1e-3` | m | metres per unit of length in the STEP file |

## mesh

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `h` | Largest element size |  | m | leave blank to have a size picked from the shape |
| `refine` | Finer size in regions |  | m | element size per domain or boundary name |
| `grading` | Grading | `0.25` |  | between 0 and 1: smaller lets elements grow more slowly away from fine regions |
| `uniform_refinements` | Uniform refinements | `0` |  | split every element this many times after meshing |

## materials

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `base` | Library material |  |  | start from this material and change single properties below |
| `k` | Thermal conductivity |  | W/(m K) | used in expressions as mat.k; may depend on T |
| `rho` | Density |  | kg/m3 | used in expressions as mat.rho; may depend on T |
| `cp` | Heat capacity |  | J/(kg K) | used in expressions as mat.cp; may depend on T |
| `mu` | Viscosity |  | Pa s | used in expressions as mat.mu; may depend on T |
| `sigma` | Electrical conductivity |  | S/m | used in expressions as mat.sigma; may depend on T |
| `eps_r` | Relative permittivity |  |  | used in expressions as mat.eps_r; may depend on T |
| `eps_loss` | Loss factor eps'' at the working frequency |  |  | used in expressions as mat.eps_loss; may depend on T |
| `mu_r` | Relative permeability |  |  | used in expressions as mat.mu_r; may depend on T |
| `E` | Young's modulus |  | Pa | used in expressions as mat.E; may depend on T |
| `nu` | Poisson's ratio |  |  | used in expressions as mat.nu; may depend on T |
| `alpha` | Thermal expansion, linear |  | 1/K | used in expressions as mat.alpha; may depend on T |
| `beta` | Thermal expansion of a fluid, by volume |  | 1/K | used in expressions as mat.beta; may depend on T |
| `mu_a` | Absorption of light, base e |  | 1/m | used in expressions as mat.mu_a; may depend on T |
| `mu_s` | Reduced scattering of light |  | 1/m | used in expressions as mat.mu_s; may depend on T |

## study: stationary

Steady state.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `type` | Study type | `stationary` |  | what is solved for. One of `stationary`, `transient`, `modes` |
| `physics` | Physics solved |  |  | names or types of the physics solved in this step, all of them when blank; the others stay as the step before left them |
| `ramp` | Ramp of a parameter |  |  | one parameter with a list of values to walk through before its own value, for a hard problem |

## study: transient

Time-dependent.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `type` | Study type | `stationary` |  | what is solved for. One of `stationary`, `transient`, `modes` |
| `t_end` | End time | `1` | s | units are allowed, e.g. 2[h] |
| `n_out` | Stored times | `20` |  | how many evenly spaced times are stored for plots and outputs |
| `times` | Stored times, listed |  | s | the times to store, in place of an end time and a count |
| `tol` | Error allowed per step | `0.0001` |  | relative to the size of each field; halve it and compare when a number matters |
| `dt_max` | Largest time step |  | s | blank allows a twentieth of the end time |
| `dt` | Fixed time step |  | s | switches the automatic step size off |
| `dt_first` | First time step |  | s | blank starts at a hundred-thousandth of the end time, or earlier when a material relaxes |
| `smooth_start` | Apply boundary values before the first step | `false` |  | for boundary values that do not match the starting values |
| `physics` | Physics solved |  |  | names or types of the physics solved in this step, all of them when blank; the others stay as the step before left them |

## study: modes

Vibration modes.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `type` | Study type | `stationary` |  | what is solved for. One of `stationary`, `transient`, `modes` |
| `n` | Number of modes | `6` |  | the lowest natural frequencies of the solid mechanics module |

## solver

`linear` is one of `auto`, `direct`, `iterative`. `tol`, `maxit` and `memory` belong to the iterative solver. See [Studies and solvers](../solving.md).

## output: average

Average.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T-273.15 |
| `on` | Where |  |  | a domain or boundary; the whole model when blank |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## output: integral

Integral.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T-273.15 |
| `on` | Where |  |  | a domain or boundary; the whole model when blank |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## output: max

Largest value.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T-273.15 |
| `on` | Where |  |  | a domain or boundary; the whole model when blank |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## output: min

Smallest value.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T-273.15 |
| `on` | Where |  |  | a domain or boundary; the whole model when blank |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## output: point

Value at a point.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T-273.15 |
| `at` | Point |  | m | one coordinate in 1D, two in 2D, three in 3D |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## output: inflow

Total entering through a boundary.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Field |  |  | a solved field: T gives W, a species mol/s, V gives A, a velocity or displacement the force in N |
| `on` | Where |  |  | the boundary the total crosses |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## output: formula

Formula of other outputs.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of output | `average` |  | how one number is taken from the solution. One of `average`, `integral`, `max`, `min`, `point`, `inflow`, `formula` |
| `expr` | Formula |  |  | a formula of earlier outputs and parameters, e.g. heat_W/T_max |
| `history` | Follow over time | `true` |  | record the value at every time step of a time-dependent run |

## plot: auto

Automatic for the model.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T or sqrt(u^2+v^2) |
| `levels` | Contour lines | `0` |  | how many contour lines to draw; 0 for none |
| `streamlines` | Streamlines |  |  | two expressions for the direction, e.g. [u, v] |
| `arrows` | Arrows |  |  | two expressions for the direction, e.g. [u, v] |
| `deform` | Deformed shape |  |  | displacement names and a scale, e.g. [ux, uy, 50]; no scale picks one |
| `mesh` | Draw the mesh | `false` |  | lines of the mesh over the colours |
| `mirror` | Show both halves | `true` |  | an axisymmetric section mirrored across its axis |
| `region` | Region |  |  | one domain to show; all of them when blank |
| `cmap` | Colour map |  |  | a Matplotlib name such as viridis, inferno or coolwarm |
| `vmin` | Lowest colour value |  |  | blank fits the values shown |
| `vmax` | Highest colour value |  |  | blank fits the values shown |
| `start` | Line start |  | m | coordinates of the first point; blank uses a corner of the bounding box |
| `end` | Line end |  | m | coordinates of the last point; blank uses the opposite corner |
| `times` | Stored times |  |  | numbers of the stored times to draw, counted from 0 |
| `time` | Stored time |  |  | number of the stored time, counted from 0; blank is the last one, and a profile then shows a spread of times |
| `animate` | Save as an animation | `false` |  | a run then saves a GIF over all stored times |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: field

Heat map (2D).

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T or sqrt(u^2+v^2) |
| `levels` | Contour lines | `0` |  | how many contour lines to draw; 0 for none |
| `streamlines` | Streamlines |  |  | two expressions for the direction, e.g. [u, v] |
| `arrows` | Arrows |  |  | two expressions for the direction, e.g. [u, v] |
| `deform` | Deformed shape |  |  | displacement names and a scale, e.g. [ux, uy, 50]; no scale picks one |
| `mesh` | Draw the mesh | `false` |  | lines of the mesh over the colours |
| `mirror` | Show both halves | `true` |  | an axisymmetric section mirrored across its axis |
| `region` | Region |  |  | one domain to show; all of them when blank |
| `cmap` | Colour map |  |  | a Matplotlib name such as viridis, inferno or coolwarm |
| `vmin` | Lowest colour value |  |  | blank fits the values shown |
| `vmax` | Highest colour value |  |  | blank fits the values shown |
| `time` | Stored time |  |  | number of the stored time, counted from 0; blank is the last one, and a profile then shows a spread of times |
| `animate` | Save as an animation | `false` |  | a run then saves a GIF over all stored times |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: profile

Profile along a line.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T or sqrt(u^2+v^2) |
| `start` | Line start |  | m | coordinates of the first point; blank uses a corner of the bounding box |
| `end` | Line end |  | m | coordinates of the last point; blank uses the opposite corner |
| `times` | Stored times |  |  | numbers of the stored times to draw, counted from 0 |
| `time` | Stored time |  |  | number of the stored time, counted from 0; blank is the last one, and a profile then shows a spread of times |
| `animate` | Save as an animation | `false` |  | a run then saves a GIF over all stored times |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: history

Outputs over time.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `names` | Outputs |  |  | names of the outputs to draw; all of them when blank |
| `expr` | One output |  |  | one output name, in place of a list |
| `normalise` | Scale each curve to 1 | `false` |  | divides each curve by its largest value |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: slice

Slice (3D).

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T or sqrt(u^2+v^2) |
| `normal` | Perpendicular to | `z` |  | the axis the cut is perpendicular to. One of `x`, `y`, `z` |
| `position` | Position |  | m | where the cut sits along that axis; blank is the middle |
| `levels` | Contour lines | `0` |  | how many contour lines to draw; 0 for none |
| `cmap` | Colour map |  |  | a Matplotlib name such as viridis, inferno or coolwarm |
| `vmin` | Lowest colour value |  |  | blank fits the values shown |
| `vmax` | Highest colour value |  |  | blank fits the values shown |
| `time` | Stored time |  |  | number of the stored time, counted from 0; blank is the last one, and a profile then shows a spread of times |
| `animate` | Save as an animation | `false` |  | a run then saves a GIF over all stored times |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: surface

Surface (3D).

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T or sqrt(u^2+v^2) |
| `deform` | Deformed shape |  |  | displacement names and a scale, e.g. [ux, uy, uz, 50] |
| `cmap` | Colour map |  |  | a Matplotlib name such as viridis, inferno or coolwarm |
| `vmin` | Lowest colour value |  |  | blank fits the values shown |
| `vmax` | Highest colour value |  |  | blank fits the values shown |
| `time` | Stored time |  |  | number of the stored time, counted from 0; blank is the last one, and a profile then shows a spread of times |
| `animate` | Save as an animation | `false` |  | a run then saves a GIF over all stored times |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: geometry

Shape with its names.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | not used for a picture of the shape |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## plot: point

Value at a point over time.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `kind` | Kind of plot | `auto` |  | automatic gives a profile in 1D, a heat map in 2D, a surface in 3D. One of `auto`, `field`, `profile`, `history`, `slice`, `surface`, `geometry`, `point` |
| `expr` | Quantity |  |  | a field or any expression of fields, e.g. T or sqrt(u^2+v^2) |
| `at` | Point |  | m | one coordinate in 1D, two in 2D, three in 3D |
| `title` | Title |  |  | replaces the title written above the picture |
| `file` | File name |  |  | name of the picture a run saves, without the ending |
| `show` | Show in the window | `true` |  | untick to keep the view in the file without drawing it |

## sweeps

Each entry has a name of its own, a table `parameters` and these settings.

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `combine` | Combine the values | `all` |  | all runs every combination; paired takes the lists together row by row, so they need equal lengths. One of `all`, `paired` |
| `keep` | Keep every run | `false` |  | keep each run's full result in the campaign, not only its outputs |
