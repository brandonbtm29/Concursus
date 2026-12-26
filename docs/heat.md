# Heat

The module `heat` solves for the temperature `T` in kelvin.

$$\rho c_p\left(\frac{\partial T}{\partial t} + \mathbf{u}\cdot\nabla T\right) = \nabla\cdot(k\,\nabla T) + Q$$

Conductivity, density and heat capacity come from the material. Any of them may depend on temperature. A material that
conducts differently along each axis takes a list, such as `k: [20, 0.7]`.

## A model that runs

A steel plate, 20 mm thick, leaves a furnace at 800 °C and cools in moving air. Only half the thickness is modelled. The left
end is the middle of the plate and needs no condition, because no heat crosses it.

```yaml
name: Steel plate cooling in air
geometry: {template: line, params: {L: "10[mm]"}}
parameters: {h_air: "100[W/(m^2*K)]", T_air: "20[degC]"}
materials: {domain: steel}
physics:
  - type: heat
    initial: {T: "800[degC]"}
    boundaries:
      right: {type: convection, h: h_air, T_ext: T_air}
study: {type: transient, t_end: "10[min]", n_out: 20}
outputs:
  T_middle_C: {kind: point, expr: "T - 273.15", at: [0]}
  T_face_C: {kind: point, expr: "T - 273.15", at: ["10[mm]"]}
```

```text
Outputs at the last time:
  T_middle_C = 177.99003
  T_face_C = 176.25071
```

## Conditions

| Condition | Use it for |
|---|---|
| `temperature` | a face held at a temperature |
| `flux` | a known heat flux into the model, in W/m² |
| `convection` | exchange with air or liquid through a heat transfer coefficient |
| `radiation` | radiation to a large room at one temperature |
| `insulated` | no conducted heat. This is what a face does if you say nothing |

Fluid that leaves through an `insulated` face still carries its heat out, so it is the right condition for an outlet.

For hot surfaces that see each other, such as a lamp above a sheet, see [Heat radiation](radiation-and-waves.md).

## Sources and moving fluid

`Q` is a source in W/m³. It is often a quantity from another module: `Q_joule` from [currents](electric-and-magnetic.md),
`Q_viscous` from [flow](flow.md), `Q_dielectric` from a radio-frequency field, `Q_rad` from diffuse light, or
`mat.rho*H*rate_cure` from a [reaction](species.md).

If the file also has a flow on the same domain, the heat moves with it. `velocity: none` turns that off, and a list such as
`velocity: ["10[mm/s]", 0]` gives a velocity of your own.

## Quantities

`qx`, `qy`, `qz` are the conducted heat flux. An output `{kind: inflow, expr: T, on: left}` gives the watts that enter through a
boundary. On a boundary where fluid enters or leaves, the heat it carries is counted from the reference temperature `T_ref`,
20 °C unless you set it. Compare such totals only with each other, or set `T_ref` to the inlet temperature.

## Limits

- There is no phase change. A melting range can be approximated with a heat capacity that rises over it, which has not been
  checked against a known solution.
- Contact between two parts is perfect. Model a contact resistance as a thin layer.
- Heat transfer coefficients are yours to supply. The alternative is to solve the flow next to the wall.

Conduction, convection, radiation to a room, and heat carried by a solved flow have all been compared with known solutions. See
[What has been checked](verification.md).

## Examples to start from

`heat_sink` cools a chip with fins, and `pin_fin_3d` does it with pins in 3D. In `pipe_insulation` hot water flows through an insulated pipe.
