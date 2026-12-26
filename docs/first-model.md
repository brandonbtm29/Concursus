# A first model

An aluminium fin sticks out of a wall at 100 °C into air at 25 °C. How much heat does it carry away, and how hot is its tip?
This has a textbook answer, so at the end you can see how far the program is off.

## Write the model

Save this as `fin.yaml`:

```yaml
name: Cooling fin
geometry:
  template: rectangle
  params: {W: "50[mm]", H: "2[mm]"}
parameters:
  T_base: "100[degC]"
  T_air: "25[degC]"
  h_air: "50[W/(m^2*K)]"
  depth: "100[mm]"
thickness: depth
materials:
  domain: {base: aluminum, k: 200}
physics:
  - type: heat
    boundaries:
      left: {type: temperature, T: T_base}
      top: {type: convection, h: h_air, T_ext: T_air}
      bottom: {type: convection, h: h_air, T_ext: T_air}
outputs:
  heat_W: {kind: inflow, expr: T, on: left}
  T_tip_C: {kind: average, expr: "T - 273.15", on: right}
  efficiency: {kind: formula, expr: "heat_W/(2*h_air*W*depth*(T_base - T_air))"}
plots:
  - {expr: "T - 273.15", levels: 10, file: temperature}
```

Reading from the top:

- **geometry** takes the ready-made shape `rectangle` and sets its width and height. The shape comes with names: one domain
  called `domain`, and the boundaries `left`, `right`, `top` and `bottom`.
- **parameters** are names of your own. They work in every formula of the file, and you can sweep them later.
- **thickness** is the depth of the fin into the page. Without it, every total is per metre of depth.
- **materials** starts from the library's aluminium and changes the conductivity.
- **physics** solves for heat. The wall side has a fixed temperature, and top and bottom lose heat to the air. Nothing is said
  about `right`, so no heat crosses it.
- **outputs** are the numbers you want. Inside the model temperatures are in kelvin, which is why 273.15 is subtracted.

## Check it

```sh
concursus check fin.yaml
```

This builds the shape and the mesh and solves nothing. It prints the names of the domains and boundaries, the outer
boundaries without a condition, and warnings. Run it whenever you are unsure what a boundary is called. Add
`--picture fin.png` to get a labelled drawing.

## Solve it

```sh
concursus run fin.yaml -o fin_out
```

```text
Steady state with NGSolve: 1736 unknowns, 772 elements
  iteration 1: largest relative update 1.9e-01
Done in 0.2 s
Outputs:
  heat_W = 31.244208
  T_tip_C = 81.429583
  efficiency = 0.83317887
Balance of T: gap 3.5e-13 of the largest term
Saved to fin_out/
```

The **balance** adds up all the heat that enters, leaves, is produced and is stored. A gap near zero means that no heat
got lost in the solve. It does not mean that the mesh is fine enough or that the model describes your fin.

The folder `fin_out` holds the result, the log and the picture you asked for:

![Temperature in the fin, from 100 degrees at the wall to 81 at the tip](images/fin.png)

## Ask for more

The result stays on disk, so new questions need no new solve:

```sh
concursus query fin_out --value "T - 273.15" --at "25[mm],1[mm]"
concursus query fin_out --max "abs(qx)"
concursus plot fin_out --expr "abs(qx)" -o flux.png
```

The first one answers 85.898, the temperature in °C in the middle of the fin.

## Is the mesh fine enough?

```sh
concursus refine fin.yaml
```

This halves the element size twice and shows how much each output still moves. Here they change in the eighth digit, so the
mesh is no concern.

## Compare with the textbook

For a thin fin with an insulated tip, with $m = \sqrt{2h/(kt)}$ and length $L$:

$$Q = \sqrt{2hd \cdot ktd}\,(T_b - T_a)\tanh(mL), \qquad T_{tip} = T_a + \frac{T_b - T_a}{\cosh(mL)}$$

| | Textbook | Concursus |
|---|---|---|
| Heat (W) | 31.246 | 31.244 |
| Tip temperature (°C) | 81.428 | 81.430 |

The small difference is real. The formula takes the temperature as constant across the thickness, and the 2D model does not.

## Change something

```sh
concursus run fin.yaml --set "h_air=100[W/(m^2*K)]" -o more_air
concursus sweep fin.yaml --param "W=20[mm],50[mm],100[mm]" -o lengths
```

`--set` changes a value for one run and leaves the file alone. The sweep solves the model three times and writes a table:

| W | heat_W | T_tip_C | efficiency |
|---|---|---|---|
| 20 mm | 14.52 | 96.40 | 0.968 |
| 50 mm | 31.24 | 81.43 | 0.833 |
| 100 mm | 43.58 | 54.61 | 0.581 |

Doubling the length from 50 to 100 mm adds only 40 % more heat.

## Where to go next

`concursus list examples` names [23 complete models](reference/examples.md). Copy the one closest to your problem with
`concursus new heat_sink -o mine.yaml` and change it. The same fin in the desktop window is in [the next chapter](window.md).
