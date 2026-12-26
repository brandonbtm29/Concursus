# Adsorption columns and isotherms

This chapter covers a liquid flowing through a bed of particles that take a solute out of it, and fitting an isotherm to
measurements. The bed stands still and the liquid moves through it. A moving bed is not modelled.

![Outlet concentration over the feed, the example adsorption_column](images/breakthrough.png)

## Which bed model

| | `packed_bed` | `porous_bed` |
|---|---|---|
| Uptake | one rate constant `k` toward equilibrium | film around the particle, then diffusion in its pores and along their walls |
| Needs | `k`, usually from a fit | particle size, film coefficient `k_f`, diffusivities `D_p` and `D_s` |
| Use it when | you have a breakthrough curve to fit | particle size or diffusion is known or is the question |
| Cost | low | several times higher |

Both share the [isotherms](reference/isotherms.md), and in both the velocity is superficial: flow over the empty cross section.

### The simple one

$$\varepsilon\frac{\partial c}{\partial t} + \rho_b\frac{\partial q}{\partial t} + \mathbf{u}\cdot\nabla c
= \nabla\cdot(\varepsilon D_L\nabla c), \qquad \frac{\partial q}{\partial t} = k\,(q^*(c) - q)$$

```yaml
name: Column with a Langmuir isotherm
geometry: {template: line, params: {L: "100[mm]"}}
parameters: {u_sup: "1[mm/s]", c_feed: "0.5[mM]", rho_bulk: 500}
mesh: {h: "1[mm]"}
physics:
  - type: packed_bed
    velocity: [u_sup]
    eps: 0.4
    rho_b: rho_bulk
    D_L: "3e-7"
    isotherm: langmuir
    qm: 0.4
    b: 8
    k: "2e-3[1/s]"
    initial: {c: 0}
    boundaries:
      left: {type: inflow, c_in: c_feed}
study: {type: transient, t_end: "20[h]", n_out: 40}
outputs:
  breakthrough: {kind: point, expr: "c/c_feed", at: ["100[mm]"]}
  loading: {kind: average, expr: q_c}
plots:
  - {kind: history, names: [breakthrough], file: breakthrough}
```

```text
Outputs at the last time:
  breakthrough = 1
  loading = 0.32
```

The bed ends up at $0.4 \cdot 8 \cdot 0.5/(1 + 8 \cdot 0.5) = 0.32$ mol/kg, as the isotherm says. The curve itself is in
`history.csv` in the result folder and in the picture.

### Porous particles

Inside every particle the program solves

$$\varepsilon_p\frac{\partial c_p}{\partial t} + \rho_p\frac{\partial q}{\partial t}
= \frac{1}{r^2}\frac{\partial}{\partial r}\left[r^2\left(D_p\frac{\partial c_p}{\partial r}
+ \rho_p D_s\frac{\partial q}{\partial r}\right)\right], \qquad q = q^*(c_p)$$

and couples it to the liquid through the film coefficient `k_f`. Start from the example `adsorption_column`. It asks for what you
know at the bench, namely column size, dry mass, flow rate, particle size and feed, and works out the rest:

```sh
concursus new adsorption_column -o column.yaml
concursus run column.yaml -o out
concursus sweep column.yaml --param "d_p=0.15[mm],0.3[mm],0.6[mm]" -o sizes
```

Get these definitions right before you type in numbers:

- `rho_p` is dry mass per volume of particle, pores included. The void fraction of the bed is 1 - mass/(`rho_p` × bed volume).
- `D_p` is per area of particle: porosity times the diffusivity in free liquid, divided by the tortuosity. Some programs, CADET
  among them, divide by the pore area. Their value is `D_p/eps_p`.
- `D_s` acts on the slope of the loading `q`.
- Concentrations are in mol/m³ and loadings in mol/kg. You can use g/m³ and g/kg instead, as long as you do it everywhere.
  1 mg/L is 1 g/m³, and 1 mg/g is 1 g/kg.

`n_r` is the number of points along the radius, 5 unless you change it. A steep isotherm makes a sharp front inside the particle.
With `b` times the feed concentration at 50, five points were off by up to 0.014 of the feed and ten by 0.003. Raise it to 10
and compare.

**Several solutes** get one entry each. They compete when each has `isotherm: custom` and a `q_star` that names the others.
For Langmuir that is `qa*ba*a/(1 + ba*a + bb*b)`. For Freundlich isotherms that share one exponent `n`, ideal adsorbed solution theory
gives `Ka*a*((a + r*b)^2 + 1e-8)^((n - 1)/2)` for `a` and `Kb*b*((a + r*b)^2 + 1e-8)^((n - 1)/2)` for `b`, with `r = Kb/Ka`. The `1e-8` is the
square of a ten-thousandth of the feed, for feeds near 1. Scale it with yours. Without the square, the sum can dip slightly below zero, and the
solver stops because the time step collapses. Freundlich isotherms with different exponents have no such formula.

A weakly held solute can leave the column above its feed concentration, because a stronger one pushes it off. The case
`porous_column_displacement` compares the height of that plateau with theory.

**The ports and end spaces** of a real column need a 2D model with a solved flow. See the examples `porous_column_2d` and
`packed_column`. On a laptop they took about half a minute and one minute.

**A stirred jar** is the same module with `velocity: none`, any short line as the shape, `eps` set to the liquid share of the volume,
and a starting concentration. The example `adsorption_jar` is a batch test to fill in: volume, dry mass, grain size and starting
concentration. Its steep isotherms are rounded near zero in proportion to the concentration the jar starts with. Once nothing moves any more, the
balance divides rounding by rounding and its gap means nothing. Compare the loading with what the liquid has lost instead.

### Useful quantities

`q_c` is the loading averaged over the particle, `qstar_c` the loading in equilibrium with the liquid, and `held_c` everything held per
volume of bed. If your solute has another name, it replaces the `c`.

## Fitting an isotherm

Write the measurements as a CSV file with units in the headings. Numbers here are made up:

```csv
Ce [mg/L],q [mg/g]
1.0,12.4
2.1,22.9
5.2,41.8
9.8,57.5
20.5,74.6
41,86.1
83,93.0
```

```sh
concursus isotherm jars.csv -o fit
```

```text
Langmuir                               0.0     0.83     0.9 %   qm = 100.6 (99.08 to 102.2) mg/g
                                                                b = 0.1394 (0.1354 to 0.1436) 1/(mg/L)
...
Langmuir describes these data best for the number of constants it has.
Weaker but not ruled out: Sips (Langmuir-Freundlich), Toth.
```

![The fits that are still possible, on plain and logarithmic axes](images/isotherms.png)

If you have the starting concentration, volume and mass of each jar, give the columns `C0`, `Ce`, `V` and `m` instead of `q`. The
loading is then worked out from them, and the measuring error lands where it belongs.

How to read the answer:

- The ranking charges for every extra constant. Forms within 2 of the best cannot be told apart, and up to 7 they are not
  ruled out.
- The range behind each constant is its 95 % interval. **"No limit" on `qm` means that the samples never came near saturation. The
  capacity is then not a result.**
- The fit needs at least three samples at different concentrations, and more than that before it can rank the forms. Jars that all start at the same concentration end up
  close together and say nothing about the shape of the isotherm.
- A good fit does not show that the jars had reached equilibrium.

To put the best form straight into a column model:

```sh
concursus isotherm jars.csv --into column.yaml --molar-mass 180
```

The molar mass in g/mol converts the constants to mol. Without it they stay in grams, and then every concentration in the model has to be
in g/m³. `--use freundlich` picks another form, and `--errors absolute` assumes the same error on every sample instead of the same
percentage.

## Limits

- **No breakthrough curve from a real column has been compared yet.** The solver agrees with Crank's solution, an exact transfer
  function, CADET-Core and the EPA's column model. That shows that the equations are solved correctly, not that they describe
  your column.
- The film coefficient and the dispersion in `adsorption_column` come from published correlations. Expect tens of percent. The
  dispersion formula was not checked against its paper.
- The heat of adsorption `dH` is available as `Q_ads` and has been checked for `packed_bed` only.
- A coat on a particle can be put into `k_f` as a resistance in series, $1/k_f = 1/k_{film} + \text{thickness}/D_{coat}$. This is an estimate
  that nothing has been compared with.

## Examples to start from

`adsorption_jar` is a batch test and `adsorption_column` a column on the bench. `packed_column` and `porous_column_2d` add the ports and end spaces.
`coated_particle` is a single adsorbent particle inside a coating.
