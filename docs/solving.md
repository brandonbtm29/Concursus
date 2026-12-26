# Studies and solvers

The section `study` says what is solved for. Leave it out for a steady state.

## Steady state

```yaml
study: {type: stationary}
```

The program solves all physics of the model together with Newton's method. The log prints one line per iteration. A linear problem
needs one.

## Changes over time

```yaml
name: Steel plate cooling in oil
geometry: {template: line, params: {L: "10[mm]"}}
materials: {domain: {k: 40, rho: 7800, cp: 480}}
physics:
  - type: heat
    initial: {T: "800[degC]"}
    boundaries:
      right: {type: convection, h: 1500, T_ext: "60[degC]"}
study: {type: transient, t_end: "60[s]", n_out: 30}
outputs:
  T_middle_C: {kind: point, expr: "T - 273.15", at: [0]}
  T_surface_C: {kind: average, expr: "T - 273.15", on: right}
plots:
  - {kind: history, names: [T_middle_C, T_surface_C], file: cooling}
```

```text
Outputs at the last time:
  T_middle_C = 152.36037
  T_surface_C = 137.42677
```

- `initial` in each physics gives the starting values.
- `n_out` is how many times are stored for pictures. The outputs are recorded at every step the solver takes and go to `history.csv`.
- The solver chooses its steps. The first is a hundred-thousandth of `t_end`, and the longest a twentieth. Set `dt_max` when something short
  happens in the middle of a run, because a long step can jump over it.
- `dt` switches to a fixed step.

**`tol` is the error allowed in each step, not in the answer.** The errors add up, typically to 10 to 50 times `tol`. For this
plate there is an exact series, and it gives 152.64 °C in the middle:

| `tol` | T_middle_C | Off by |
|---|---|---|
| 1e-4, the default | 152.36 | 0.28 K |
| 1e-5 | 152.57 | 0.07 K |
| 1e-6 | 152.62 | 0.02 K |

`concursus refine` changes only the mesh, so test `tol` yourself:

```sh
concursus run cooling.yaml -o finer --set study.tol=1e-5
```

## Several steps

A study can run in steps, each starting from the result of the one before. A step solves only the physics it names, and the others stay as
they are. A common use is a steady flow that carries a pulse, a front or heat over time:

```yaml
study:
  steps:
    - {type: stationary, physics: [flow]}
    - {type: transient, physics: [species], t_end: "30[min]"}
```

This is right when the flow does not depend on what it carries, and it saves a lot of time. The example `packed_column` works this way.
Only the result of the last step is saved. Physics that stood still in it have no line in the balance.

Steps can also give a hard problem a better start: solve one part of the physics first, then all of it.

## Hard problems and ramps

When a steady flow does not converge at once, the program raises its inertia in steps by itself. The log shows lines such as
`inertia = 43.6 %`, and the result carries a warning. **Such a result can look converged and be wrong on a coarse mesh.** Always
[refine](results.md#is-the-mesh-fine-enough) it.

For any other hard problem, walk one parameter up. The value from `parameters` comes last:

```yaml
parameters: {U: "20[mm/s]"}
study: {type: stationary, ramp: {U: ["1[mm/s]", "5[mm/s]"]}}
```

A ramp can also lead to a solution that makes no physical sense. The program warns when a temperature falls below 0 K or a
[balance](results.md#the-balance) stays far open. Look at the range of values yourself as well.

## Vibration

`{type: modes, n: 6}` finds the lowest natural frequencies of the solid. See [Solids](solids.md).

## Element order

`order: 2` is the default. `order: 3` is more accurate on the same mesh and slower. It pays off for smooth solutions, and less when a
sharp corner or a material edge sets the error.

## Large 3D models

Every iteration solves a linear system. There are two ways:

- `direct` factorises it. It is robust, but in 3D its time and memory grow much faster than the model.
- `iterative` approaches the answer step by step and needs far less memory.

`auto`, the default, uses the direct one in 1D and 2D. In 3D it changes to the iterative one above about 150,000 unknowns, or
50,000 with flow.

```yaml
solver: {linear: auto, tol: 1e-8, maxit: 300, memory: 16}
```

`memory` is what the solver may use, in GB, 8 unless you say otherwise. More memory lets `auto` keep the direct solver for larger
models. To choose for one run, use `concursus run model.yaml --linear iterative`.

Measured on one computer with four cores:

| Model | Unknowns | Direct | Iterative |
|---|---|---|---|
| conduction | 283,000 | 33 s, 3.4 GB | 7.4 s, 0.9 GB |
| conduction | 1.0 million | not run | 22 s, 2.7 GB |
| pipe bend, Reynolds number 50 | 171,000 | 134 s, 4.8 GB | 35 s, 1.7 GB |
| pipe bend, Reynolds number 50 | 938,000 | not run | 254 s, 7.6 GB |

The time for flow grows with the Reynolds number. The bend with 171,000 unknowns took 158 s at 300 and 473 s at 600.

The iterative solver does badly with thin plates, nearly incompressible solids, order 3 with strong flow, and ions coupled to their own
field. If it fails, a smaller model is solved directly and a larger one stops with an error. Under `auto`, models with a light beam, with
radiation between surfaces or with porous particles stay with the direct one.
