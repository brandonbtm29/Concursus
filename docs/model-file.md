# The model file

A model is a YAML text file. Only `geometry` and `physics` are needed for something to solve. Everything else has a default.

```yaml
name: Water heated in a pipe wall
notes: What the model is for, in your own words.
geometry: {template: pipe_with_wall}
parameters: {T_in: "20[degC]", U: "10[mm/s]"}
materials: {fluid: water, wall: copper}
physics:
  - type: flow
    domains: [fluid]
    boundaries:
      inlet: {type: inlet, U_mean: U}
      outlet: {type: pressure}
      interface: {type: wall}
  - type: heat
    boundaries:
      inlet: {type: temperature, T: T_in}
      outside: {type: temperature, T: "60[degC]"}
study: {type: stationary}
outputs:
  T_out_C: {kind: average, expr: "T - 273.15", on: outlet}
```

```text
Outputs:
  T_out_C = 39.757826
```

| Section | What it holds | More |
|---|---|---|
| `name`, `notes` | a title and free text | |
| `geometry` | the shape | [Shapes and meshes](shapes-and-meshes.md) |
| `mesh` | element sizes | [Shapes and meshes](shapes-and-meshes.md#the-mesh) |
| `parameters` | your own names and values | [Expressions and units](expressions.md) |
| `materials` | a material for each domain | below |
| `physics` | a list of modules, solved together | the physics chapters |
| `study` | steady, in time, or vibration | [Studies and solvers](solving.md) |
| `outputs` | named numbers | [Results](results.md#outputs) |
| `plots` | pictures a run should save | [Results](results.md#pictures) |
| `sweeps` | saved parameter sweeps | [Results](results.md#sweeps) |
| `solver` | settings for large 3D models | [Studies and solvers](solving.md#large-3d-models) |
| `order` | 2 by default, 3 for more accuracy on the same mesh | |
| `thickness` | depth of a 2D model, or cross-section area of a 1D model | below |
| `T_ref` | temperature where no heat is solved, and the starting temperature where it is | |

Every setting with its default is in the [reference](reference/model-file.md).

## Domains and boundaries

A **domain** is a region with one material. A **boundary** is a named edge or face, or an end point in 1D. Materials, sources,
conditions and outputs all refer to these names. `concursus check` prints the ones your shape has.

## Materials

```yaml
materials:
  sink: aluminum                                  # from the library
  chip: {k: 120, rho: 2329, cp: 700}              # your own numbers, SI units
  bar: {base: copper, sigma: "5.96e7/(1 + 0.0039*(T - 293.15))"}   # the library with one property changed
```

`all` stands for every domain that has no entry of its own. A property may depend on any solved field. In formulas the
material of the place is `mat`, so `mat.k` is its conductivity. The [library](reference/materials.md) holds nominal values at
room temperature, apart from water and air, which vary with temperature.

## Physics

Each entry has a `type`, its own settings, and conditions under `boundaries`. Modules in one file are solved together, and they
are coupled by naming each other's quantities. A heat source `Q: Q_joule` ties heat to electric currents. A viscosity written
with `T` ties the flow to the temperature. Heat and species pick up a solved velocity by themselves.

```yaml
physics:
  - type: heat
    domains: [sink, chip]                         # leave out for every domain
    initial: {T: "20[degC]"}                      # the start of a time-dependent run
    per_domain:
      chip: {Q: "2e6[W/m^3]"}                     # a setting that differs in one domain
    boundaries:
      surface: {type: convection, h: 35, T_ext: "25[degC]"}
```

A boundary without a condition is closed: no heat, no matter and no current crosses it. Two modules differ. In `flow` a
boundary without a condition lets fluid leave freely, so give walls the condition `wall`. In the light module it lets light
through. `concursus check` lists the boundaries without a condition.

One boundary can carry several conditions of the same module, written as a list. This is how each species gets its own:

```yaml
physics:
  - type: species
    velocity: ["1[mm/s]"]
    species: {A: {D: 1e-9}, B: {D: 1e-9}}
    boundaries:
      left:
        - {type: inflow, species: A, c_in: 1}
        - {type: inflow, species: B, c_in: 0}
```

## Totals in 1D and 2D models

A 2D model in x and y is a slice through something deep. Totals, such as watts, are per metre of depth until you set
`thickness`. A 1D model works the same way with a cross-section area in m². The templates `line` and `layered_wall` also have a
dimension `area` for this. An axisymmetric model is a real body of revolution, so its totals are already complete.

## Traps in YAML

- Put quotes around anything with a square bracket, such as `"50[mm]"`. Inside braces YAML would otherwise read the bracket
  as its own and refuse the file.
- Numbers like `1e-9` work with or without a decimal point.
- Do not name a parameter `t`, `x`, `y`, `z` or `r`. Those are time and the coordinates.
