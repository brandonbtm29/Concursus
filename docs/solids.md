# Solids

The module `solid` solves for the displacement `ux`, `uy`, `uz` of an elastic or viscoelastic body, or `ur` and `uz` in an axisymmetric model.

$$\nabla\cdot\boldsymbol\sigma + \mathbf{F} = 0, \qquad
\boldsymbol\sigma = \mathbf{C} : \left(\boldsymbol\varepsilon - \alpha(T - T_0)\mathbf{I}\right)$$

```yaml
name: Steel cantilever with a load at its end
geometry: {template: rectangle, params: {W: "200[mm]", H: "10[mm]"}}
parameters: {F: "100[N]", depth: "20[mm]"}
thickness: depth
materials: {domain: steel}
physics:
  - type: solid
    plane: stress
    boundaries:
      left: {type: fixed}
      right: {type: traction, f: [0, "-F/(H*depth)"]}
outputs:
  tip_mm: {kind: average, expr: "uy*1e3", on: right}
  stress_middle_MPa: {kind: point, expr: "sxx/1e6", at: ["W/2", H]}
plots:
  - {expr: mises, deform: [ux, uy]}
```

```text
Outputs:
  tip_mm = -0.80067118
  stress_middle_MPa = 30.001239
```

Beam theory gives 0.8 mm and 30 MPa.

## Choose the right 2D model

- `plane: strain`, the default, is a slice of something long that cannot stretch along its depth, such as a pipe wall or a dam.
- `plane: stress` is a thin plate loaded in its plane, such as a bracket cut from sheet.
- An axisymmetric model needs no choice.

The two differ by $1/(1-\nu^2)$ in the bending stiffness of a strip, about 9 % for steel.

## Conditions

| Condition | Use it for |
|---|---|
| `fixed` | clamped |
| `roller` | a symmetry plane, or a face that may slide but not lift. The face has to be flat and along an axis |
| `displacement` | a displacement you give. Leave a component blank to let it move: `u: [0, ""]` |
| `pressure` | a pressure pushing on the surface |
| `traction` | a force per area with components |
| `spring` | an elastic support |
| `free` | nothing. This is what a face does if you say nothing |

Something has to hold the part, or the solve fails.

![Stress in a bracket with its bending exaggerated, the example bracket_stress](images/bracket.png)

## Thermal stress and shrinkage

Thermal expansion is off until you ask for it with `alpha: mat.alpha`. `T_strain_ref` is the temperature without stress, 20 °C by
default. `swelling` adds a strain of your own that is the same in all directions, for example a cure shrinkage of
`"-0.02*cure"`.

```yaml
physics:
  - type: heat
    boundaries: {left: {type: temperature, T: "120[degC]"}, right: {type: temperature, T: "20[degC]"}}
  - type: solid
    alpha: mat.alpha
    boundaries: {left: {type: fixed}}
```

## Large displacements and vibration

`large: true` follows large rotations. The material stays elastic with the same constants, so it suits slender parts that bend far
and not rubber that stretches far. In 2D it needs plane strain.

The stresses are then true stresses, force over the area the part has now. `volume_ratio` is the volume now over the volume before. Stretched
or squeezed far, this material gives way instead of getting stiffer. When some part ends below half its volume, the result carries a warning
and its numbers are of no use.

Natural frequencies come from a study of the type `modes`. The density then matters:

```yaml
name: Vibration of the same cantilever
geometry: {template: rectangle, params: {W: "200[mm]", H: "10[mm]"}}
materials: {domain: steel}
physics:
  - type: solid
    plane: stress
    boundaries:
      left: {type: fixed}
study: {type: modes, n: 3}
```

The first three are 203.6, 1262 and 3471 Hz. Beam theory gives 203.8 Hz for the first.

## Nearly incompressible materials

Rubber, gels and hot polymers keep their volume, with Poisson's ratio close to 0.5. The displacement is then still right, but the ordinary
equations get the stress wrong: at 0.499 the radial stress in a tube under pressure was off by 70 % of the pressure. `incompressible: true`
solves for the mean stress `s_mean` as well. In the same tube the stress is then right within 0.3 % of the pressure, up to and including 0.5.

```yaml
physics:
  - type: solid
    incompressible: true
    E: 2e6
    nu: 0.499
    boundaries: {bottom: {type: fixed}, top: {type: pressure, p: "10[kPa]"}}
```

`concursus check` says so when Poisson's ratio is above 0.48 without it. Use more than one element across every part, and order 2 or higher,
which is the default. Plane stress does not need it.

## Creep and relaxation of polymers

A polymer held at a fixed stretch loses stress, and one under a fixed load goes on stretching. `relax_g` and `relax_tau` describe this as a
sum of exponentials, a Prony series. Each share in `relax_g` is the part of the shear stiffness that is lost with the relaxation time beside it.

$$G(t) = G_0\left(1 - \sum_k g_k + \sum_k g_k\, e^{-t/\tau_k}\right)$$

`E` and `nu` are the values under a **sudden** load, before anything has relaxed. The bulk modulus stays constant, so a polymer gets closer to
incompressible as it relaxes. The mean stress is therefore always solved for.

```yaml
name: Polymer sleeve pressed on a steel pin
geometry: {template: hollow_cylinder, params: {Ri: "10[mm]", Ro: "16[mm]", H: "4[mm]"}}
mesh: {h: "1[mm]"}
parameters: {warm: "60[degC]"}
T_ref: warm
materials: {domain: {E: 2.4e9, nu: 0.38}}
physics:
  - type: solid
    relax_g: [0.25, 0.25, 0.2]
    relax_tau: ["1[min]", "1[h]", "1[day]"]
    shift: wlf
    T_shift: "60[degC]"
    C1: 10
    C2: 55
    boundaries:
      inner: {type: displacement, u: ["0.05[mm]", ""]}
      bottom: {type: roller}
      top: {type: roller}
outputs:
  grip_MPa: {kind: average, expr: "-srr/1e6", on: inner}
study: {type: transient, times: ["1[min]", "1[h]", "1[day]", "7[day]"]}
```

```text
Outputs:
  grip_MPa = 1.53865
```

The sleeve is stretched over the pin at time zero and grips it with 4.8 MPa. After an hour at 60 °C about 2.9 MPa are left, and
after a week 1.5 MPa. `history.csv` in the run folder holds the whole curve.

- A load that is there at time zero is put on at once, and the first stored state is the elastic answer to it.
- Relaxation needs a time-dependent study. A steady one gives the state after a very long time, when all of it is over, and the check says so.
- Several polymers in one part get their own constants under `per_domain`.
- `Q_visc` is the heat that relaxation makes, in W/m³. Write `Q: Q_visc` under `heat` to have a part warm itself when it is flexed.

### Temperature

Relaxation runs faster when it is warm. All relaxation times are multiplied by one factor $a_T$, chosen with `shift`:

| `shift` | Factor | Settings |
|---|---|---|
| `none` | 1 | |
| `wlf` | $\log_{10} a_T = -C_1 (T - T_r)/(C_2 + T - T_r)$ | `T_shift` for $T_r$, `C1`, `C2` |
| `arrhenius` | $\ln a_T = (E_a/R)(1/T - 1/T_r)$ | `T_shift`, `Ea` |
| `custom` | whatever you write | `aT` |

The temperature is `T_ref`, or the field `T` when `heat` is in the model. In the model above, `--set warm=70[degC]` brings the final
grip forward: about five hours do what takes a week at 60 °C. The constants of `wlf` belong to one reference temperature. The preset
17.44 and 51.6 are averages over many polymers, meant for $T_r$ at the glass transition. They can be far off for yours, so use
measured ones when you can.

## Fitting relaxation or DMA data

`concursus relaxation` turns measurements into these settings. The table is a CSV with units in the headings. Numbers here are made up:

```csv
T [degC],f [Hz],E' [MPa],E'' [MPa]
80,0.1,2429,17.66
80,1,2405,6.19
80,10,2388,1.799
80,100,2351,0.438
90,0.1,1930,197.4
90,1,2180,121
90,10,2298,64.15
90,100,2341,28.66
100,0.1,1127,273.8
100,1,1545,259.5
100,10,1882,209
100,100,2145,135.5
110,0.1,545.3,210.8
110,1,920.6,261.4
110,10,1310,276.5
110,100,1688,238
120,0.1,265.7,132.2
120,1,507.9,202.6
120,10,829.2,260.1
120,100,1248,270.6
130,0.1,135.3,79.4
130,1,289.1,139.3
130,10,549.3,210.2
130,100,919.4,264.4
```

```sh
concursus relaxation dma.csv --ref 100[degC] --nu 0.38 -o fit
```

```text
24 readings, DMA in tension, 6 temperatures slid onto 100 degC
17 exponentials. E falls from 2413.3 MPa to 81.21 MPa
Misfit (rms): storage modulus 1.1 %, loss modulus 0.8 %
...
WLF: C1 = 10.276, C2 = 56.616 K, within 0.046 decades (rms)
```

![Storage and loss modulus slid onto one curve, and the shift factors with their uncertainty](images/relaxation.png)

The data were made with $C_1 = 10$ and $C_2 = 55$ K, and 1 % noise.

- **Columns.** `t` and `E` for stress relaxation, or `f`, `E'` and `E''` for DMA. `omega [rad/s]` can stand in for `f`, and `G` in place of `E`
  means shear. `T` is only needed with several temperatures. Capital `T` is the temperature and small `t` the time.
- **Tension.** Data in tension are converted to shear, exactly, with the bulk modulus that follows from `--nu`, Poisson's ratio under a
  sudden load.
- **Several temperatures** are slid along the time axis until they fall on one another. A shift comes with its standard deviation. It is
  large where the curves are flat, as at 80 °C here. WLF or Arrhenius is used when it follows the shifts within 0.15 decades. Otherwise the
  shifts themselves are used, with straight lines between them.
- **"Contradict each other"** means that no viscoelastic material can have both the storage and the loss modulus of the table. This is a
  statement about the measurement. Give in the clamps and a sample that changed during the test are common reasons.
- **The single terms have no meaning.** Other sets of terms fit as well. Only the curve they add up to was measured, and only over
  the times it covers.

To put the result straight into a model:

```sh
concursus relaxation dma.csv --ref 100[degC] --nu 0.38 --into sleeve.yaml
```

`--domain` writes it for one domain only. Data at a single temperature leave the `shift` of the model as it is.

## Quantities

`mises`, `disp` for the length of the displacement, the stresses `sxx`, `syy`, `szz`, `sxy` and the strains `exx`, `eyy`, `exy`. In an
axisymmetric model they are `srr`, `szz`, `stt` for the hoop direction, and `srz`. With `large: true` the strains are Green-Lagrange
strains. A viscoelastic solid adds `aT_shift` and `Q_visc`.

## Limits

- There is no yielding and no contact. When `mises` passes the yield strength the result says that the part
  yields, not how.
- A time-dependent study leaves out inertia. The part is in balance at every moment, so there are no waves or impacts.
- At a sharp inner corner the stress has no limit, and it grows with every refinement. Give the corner its real radius.
- `large: true` cannot be combined with relaxation or with `incompressible: true` yet. Viscoelastic parts are therefore for small strains,
  a few percent.
- Relaxation is linear: twice the strain gives twice the stress at every moment. Real polymers leave this at strains of about 1 %, or
  less near the yield stress.
- Near the glass transition a few kelvin change the answer a lot. In a comparison with published tests on two polyurethanes
  ([what has been checked](verification.md#the-few-measurements)) the relaxation was right except there.
- Only the shear stiffness relaxes. The volume answers at once and elastically. Physical aging and drying are not included.
- Cure shrinkage in a polymer whose stiffness grows during cure needs another material law and is not built.

## Examples to start from

`bracket_stress` shows how the radius of an inner corner sets the peak stress. `busbar` puts current, heat and thermal stress into one model.
