# Solids

The module `solid` solves for the displacement `ux`, `uy`, `uz` of an elastic body, or `ur` and `uz` in an axisymmetric model.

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

## Quantities

`mises`, `disp` for the length of the displacement, the stresses `sxx`, `syy`, `szz`, `sxy` and the strains `exx`, `eyy`, `exy`. In an
axisymmetric model they are `srr`, `szz`, `stt` for the hoop direction, and `srz`.

## Limits

- Elastic only. There is no yielding, creep or contact. When `mises` passes the yield strength the result says that the part
  yields, not how.
- A time-dependent study leaves out inertia. The part is in balance at every moment, so there are no waves or impacts.
- At a sharp inner corner the stress has no limit, and it grows with every refinement. Give the corner its real radius.
- With `large: true` the stresses named above are second Piola-Kirchhoff stresses, not the true ones.
- Poisson's ratio has to stay below 0.5. At 0.4999 the bending of a strip with two elements of order 2 across its thickness was
  within 2 % of beam theory. Stresses in such materials have not been checked.

## Examples to start from

`bracket_stress` shows how the radius of an inner corner sets the peak stress. `busbar` puts current, heat and thermal stress into one model.
