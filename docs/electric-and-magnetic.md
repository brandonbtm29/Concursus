# Electric and magnetic fields

| Module | Solves | Use it for |
|---|---|---|
| `currents` | $\nabla\cdot(\sigma\nabla V) = 0$ | current in conductors and the heat it makes |
| `electrostatics` | $-\nabla\cdot(\varepsilon_0\varepsilon_r\nabla V) = \rho_e$ | fields in insulators, and radio-frequency heating |
| `magnetic` | $\nabla\times(\mu^{-1}\nabla\times A) + \sigma\,\partial A/\partial t = J$ | fields of wires and coils, eddy currents |

## Currents and Joule heat

```yaml
name: Nichrome strip heated by its current
geometry: {template: line, params: {L: "200[mm]", area: "1[mm^2]"}}
parameters: {V_app: "2[V]", P_edge: "4.4[mm]", h_air: "30[W/(m^2*K)]"}
materials: {domain: {sigma: "9.1e5/(1 + 1.7e-4*(T - 293.15))", k: 11.3, rho: 8400, cp: 450}}
physics:
  - type: currents
    boundaries:
      left: {type: potential, V: V_app}
      right: {type: ground}
  - type: heat
    Q: "Q_joule - h_air*P_edge/area*(T - 293.15)"
    boundaries:
      left: {type: temperature, T: "20[degC]"}
      right: {type: temperature, T: "20[degC]"}
outputs:
  current_A: {kind: inflow, expr: V, on: left}
  T_max_C: {kind: max, expr: "T - 273.15"}
```

```text
Outputs:
  current_A = 8.2929008
  T_max_C = 654.21782
```

`Q_joule` hands the heat to the other module. The second term is the loss from the sides to the air, which a 1D model has no
boundary for.

In a steady model the program solves the current by itself first and then everything together, so a conductivity that changes with
temperature needs no special care. Equations like these can have a second solution that makes no physical sense. If the solver lands on
one, the result carries a warning.

A boundary takes a `potential`, `ground`, or a `current` density. The current density may depend on `V`, which is how an electrode
reaction is written. Quantities are `Ex`, `Jx` and so on, and `Q_joule`.

## Electrostatics and radio-frequency heating

The same conditions apply, with `charge` in place of `current`. When the voltage alternates, give a `frequency`, and the material its loss
factor `eps_loss`. The heat, averaged over a cycle, is then `Q_dielectric`.

$$Q = \tfrac{1}{2}\,2\pi f\,\varepsilon_0\varepsilon''\,|E|^2$$

```yaml
name: Slab between radio-frequency electrodes
geometry: {template: line, params: {L: "20[mm]"}}
materials: {domain: {k: 0.25, rho: 1200, cp: 1500, eps_r: 3.2, eps_loss: 0.08}}
physics:
  - type: electrostatics
    frequency: "27.12[MHz]"
    boundaries:
      left: {type: ground}
      right: {type: potential, V: "3[kV]"}
  - type: heat
    Q: Q_dielectric
    initial: {T: "25[degC]"}
    boundaries:
      left: {type: temperature, T: "25[degC]"}
      right: {type: temperature, T: "25[degC]"}
study: {type: transient, t_end: "10[min]"}
outputs:
  heating_W_m3: {kind: average, expr: Q_dielectric}
  T_middle_C: {kind: point, expr: "T - 273.15", at: ["10[mm]"]}
```

```text
Outputs at the last time:
  heating_W_m3 = 1357878.1
  T_middle_C = 260.8579
```

- Voltages are peak values unless you set `voltage: rms`. A mix-up changes the heat by a factor of two.
- The part has to be small against the wavelength, which is 11 m in air at 27 MHz. The program warns above a tenth of it. For microwaves
  use [waves](radiation-and-waves.md#microwaves-and-thin-films).
- The loss factor should be well below `eps_r` when several materials share the voltage. The program warns above a fifth.
- If the loss rises with temperature the part can run away. Above a certain voltage there is no steady state, and a steady study fails.

One measurement has been compared, flour heated at 27 MHz. The layer averages after 3 minutes agreed within 2.3 K, but the authors of
that experiment had chosen the voltage to fit it.

## Magnetic fields

`magnetic` works in planar 2D, with the current running into the page, and in axisymmetric models, with the current running around the
axis. That covers straight conductors and coils.

```yaml
physics:
  - type: magnetic
    per_domain:
      coil: {J: "300*2[A]/(4[mm]*30[mm])"}        # turns × current over the cross section of the winding
    boundaries:
      outer: {type: insulation}
```

`Bnorm` is the size of the flux density, `Bx` and `By` or `Br` and `Bz` its components, and `wm` the energy density. Twice the integral of
`wm` over the current squared is the inductance, as in the example `solenoid`.

Put the outer boundary several coil sizes away, because the field is forced to stay inside it. Eddy currents need a `sigma` in this
module's own settings and a time-dependent study. The conductivity in the material is not used by itself.

Limits: there are no 3D magnetic fields, no permanent magnets, and no forces as a ready-made output. A permeability that depends on
`Bnorm` is accepted, and saturation is checked for the field around a straight wire (`saturating_wire`).
