# Light

Two modules treat light as energy that is absorbed. `beam` follows light in straight lines and suits lamps and lasers on clear or
coloured materials. `diffuse_light` is for media that scatter light many times, such as tissue, filled resin or powder. For
interference and thin films see [waves](radiation-and-waves.md#microwaves-and-thin-films), and for infrared radiation between surfaces see
[heat radiation](radiation-and-waves.md).

## A beam

The beam weakens along its path by the Beer-Lambert law. The module solves for the optical depth `tau` along the direction $\mathbf{e}$:

$$\mathbf{e}\cdot\nabla\tau = \mu_a + \mu_s, \qquad I = (1 - R)\,I_0\,e^{-\tau}, \qquad Q = \mu_a I$$

```yaml
name: Light absorbed in a coating
geometry: {template: rectangle, params: {W: "2[mm]", H: "1[mm]"}}
materials: {domain: {k: 0.2, rho: 1200, cp: 1500, mu_a: "3[1/mm]"}}
physics:
  - type: beam
    direction: [0, -1]
    I0: "2000[W/m^2]"
    reflectance: 0.05
    heats: true
  - type: heat
    boundaries:
      bottom: {type: temperature, T: "25[degC]"}
outputs:
  transmitted: {kind: average, expr: "I/2000", on: bottom}
  T_top_C: {kind: average, expr: "T - 273.15", on: top}
```

```text
Outputs:
  transmitted = 0.047297715
  T_top_C = 31.490992
```

By hand, $0.95\,e^{-3} = 0.0473$.

- `direction` is where the light travels. `I0` is what would arrive with nothing in the way, and it may be a profile in the coordinates.
- `mu_a` is in base e, one over the depth at which 37 % is left. No library material has one, because it depends on the
  wavelength and the grade. From a molar absorptivity in base 10 it is `log(10)*eps*c`, with 1 L/(mol cm) being 0.1 m²/mol.
- `heats: true` puts the heat into the temperature equation directly. No energy is lost on a coarse mesh that way, so prefer it. Without
  it, use `Q_light` as the source `Q` in `heat`, and keep the elements where light enters smaller than about 2/`mu_a`.
- With `heats: true` a surface can be `opaque` and turn the arriving light into heat, as in laser welding through a clear part.

Boundaries need no conditions. Light enters at full strength wherever the beam points into the model. A mask is `blocked`, and a filter in front is
`attenuated`. A domain that is not listed under the beam's `domains` casts a shadow.

Set a `wavelength` to get `photons`, the absorbed photons in mol/(m³ s), for a photoreaction. The example `uv_cure_coating` uses them
with a `state` module for the cure and an initiator that bleaches. Other examples are `laser_spot_heating` and `laser_welding`.

## Light in a scattering medium

`diffuse_light` solves for the fluence rate `G` in the P1 approximation:

$$-\nabla\cdot\left(\frac{\nabla G}{3(\mu_a + \mu_s')}\right) + \mu_a G = S$$

Give the material `mu_a` and the reduced scattering coefficient `mu_s`. To feed it from a beam, let the beam lose what this field gains:

```yaml
materials: {domain: {k: 0.5, rho: 1050, cp: 3600, mu_a: "20[1/m]", mu_s: "1000[1/m]"}}
physics:
  - type: beam
    direction: [0, -1]
    I0: "2000[W/m^2]"
    scattering: mat.mu_s
  - type: diffuse_light
    source: "mat.mu_s*I"
    boundaries:
      top: {type: surface, A: 2.52}
      bottom: {type: surface, A: 2.52}
  - type: heat
    Q: "Q_light + Q_rad"
    boundaries: {bottom: {type: temperature, T: "37[degC]"}}
```

An open surface needs the condition `surface`. Without a condition it acts as a mirror. `A` accounts for light reflected back
inside, 2.52 for water against air. With `emission: true` the module also describes heat radiation inside a hot, cloudy medium. The example is
`turbid_slab`.

## Limits

- Rays are straight and must come from outside the model. There is no refraction, no reflection at inner interfaces and no
  interference.
- Light that leaves the beam's domains and would enter again further on comes back at full strength. Mesh the gap and give it
  absorption 0.
- Next to the edge of a shadow the irradiance can be off by tens of percent over two to four elements. Totals hardly notice.
- P1 is an approximation, and a poor one in thin or weakly scattering media and close to a surface or source. Its checks show that the P1
  equations are solved correctly. Against exact radiative transfer P1 was 3 to 54 % off in simple shapes.
- Three published experiments on light-cured resin have been compared. Cure heights agreed within 0.04 mm rms with constants fitted
  to the same experiment. Temperatures were 6 to 20 K too high near the peak. The numbers are in
  [What has been checked](verification.md).
