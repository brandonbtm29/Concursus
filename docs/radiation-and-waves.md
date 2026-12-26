# Heat radiation and waves

## Which module for which radiation

| Situation | Module |
|---|---|
| A surface loses heat to a large room | the condition `radiation` in [`heat`](heat.md) |
| Hot surfaces see each other: lamps, ovens, shields | `surface_radiation` |
| Light goes into a material and is absorbed along the way | [`beam`](light.md) |
| Light in a cloudy medium, or heat radiation inside one | [`diffuse_light`](light.md) |
| Microwaves on a slab, or a film as thin as the wavelength | `waves` |
| Radio waves on a part much smaller than the wavelength | [`electrostatics`](electric-and-magnetic.md) with a `frequency` |

## Radiation between surfaces

`surface_radiation` works out what each surface sees, shadows included, and solves the exchange together with the heat equation:

$$q = \epsilon\,(\sigma T^4 - G)$$

Here $G$ is what arrives from the other surfaces, emitted and reflected, and from the surroundings.

```yaml
name: Hot plate facing a cooler one
geometry:
  dim: 2
  shapes:
    - {kind: rectangle, w: "200[mm]", h: "5[mm]", domain: hot, boundary: hot_side}
    - {kind: rectangle, y: "25[mm]", w: "200[mm]", h: "5[mm]", domain: cool, boundary: cool_side}
  select: {hot_face: "abs(y - 0.005) < 1e-6", cool_face: "abs(y - 0.025) < 1e-6", back: "y > 0.0299"}
materials: {all: aluminum}
physics:
  - type: heat
    boundaries:
      hot_side: {type: temperature, T: "400[degC]"}
      back: {type: convection, h: 20, T_ext: "25[degC]"}
  - type: surface_radiation
    T_amb: "25[degC]"
    boundaries:
      hot_face: {type: surface, emissivity: 0.8}
      cool_face: {type: surface, emissivity: 0.8}
outputs:
  T_cool_C: {kind: average, expr: "T - 273.15", on: cool}
  radiated: {kind: average, expr: q_rad, on: hot_face}
```

```text
Outputs:
  T_cool_C = 240.13188
  radiated = 5622.181
```

Two endless plates at these temperatures would exchange 5.1 kW/m². These radiate more, because part of the view past the edges is the
cold room.

- The gap between the bodies is left empty. If you mesh it as a gas, list the solid bodies under `domains`.
- `T_amb` is the temperature of everything else that is seen. Leave it out only for a closed cavity.
- A body hides what is behind it, whether its surface is listed or not.
- `q_rad`, `G_rad` and `J_rad` are the net, arriving and leaving radiation. They exist only on the listed surfaces.
- For plastics, which absorb long waves better than short ones, split the spectrum into bands: one entry per band with `below` or
  `above`, a `tag`, and its own emissivities. The example `infrared_heating` shows a sheet under lamps.
- A surface reflects evenly in all directions unless you give it `specular`, the share it reflects like a mirror. Polished metal with
  `{type: surface, emissivity: 0.26, specular: 0.6}` absorbs 0.26, mirrors 0.60 and scatters the other 0.14. It has to be a plain number.
  Flat mirrors are exact on any mesh. A curved mirror that focuses needs a fine mesh, on itself and where the light lands.

**Limits.** Planar 2D only, so lamps and sheets are endless in the third direction. Surfaces are opaque, and a
quartz tube round a lamp's filament is not described. The gas takes no part. Above about 1500 radiating elements it gets slow, and with a
curved mirror sooner. The checks are against textbook formulas. The heat flux under quartz lamps has been [compared with two sets of
measurements](verification.md#the-few-measurements). **No temperature has.**

## Microwaves and thin films

When a part is not small against the wavelength, the wave runs through it, comes back from the far side, and forms stripes of heat.
`waves` solves this for flat layers in a 1D model.

$$E'' + (k_0^2\,\varepsilon - k_x^2)\,E = 0, \qquad \varepsilon = \varepsilon' + i\varepsilon''$$

```yaml
name: Polymer slab in front of a metal wall
geometry: {template: layered_wall, params: {L1: "30[mm]", L2: "15[mm]", L3: 0}}
materials:
  layer1: {eps_r: 3.5, eps_loss: 0.15}
  layer2: {eps_r: 1, eps_loss: 0}
physics:
  - type: waves
    frequency: "2.45[GHz]"
    boundaries:
      left: {type: incident, I0: "10[kW/m^2]"}
      right: {type: conductor}
outputs:
  reflected: {kind: average, expr: wave_out, on: left}
  absorbed: {kind: integral, expr: Q_wave, on: layer1}
plots:
  - {expr: Q_wave}
```

```text
Outputs:
  reflected = 0.81511288
  absorbed = 1848.8712
```

What is not reflected is absorbed: 18.5 % of 10 kW/m² is 1.85 kW/m².

- Give the properties at the frequency in use. For light, set the refractive index with `n: mat.n` and `kappa: mat.kappa`.
- `Q_wave` is the heat source for [`heat`](heat.md). The example `microwave_heating` heats a slab this way and moves it away from the wall
  in a sweep.
- `angle` and `polarisation` describe a wave that comes in at an angle. Unpolarised light is two entries, one TE and one TM, with half
  the intensity each.
- An end is `open` unless you say otherwise. `conductor` is a metal wall and `symmetry` the middle of a stack lit from both sides.
- Leave the element size out. The mesh then follows the wavelength.

**Limits.** Flat, parallel layers and one frequency. A microwave oven or a particle is not a plane wave, so take the result as that of an ideal
set-up. A rectangular waveguide that the sample fills from wall to wall can be done one line at a time. A loss factor that rises with
temperature can run away, and then there is no steady state. The checks are against Airy's formula, thin-film optics and separate solves. It
has been compared with [one microwave experiment](verification.md#the-few-measurements), **which it matched only in part.**
