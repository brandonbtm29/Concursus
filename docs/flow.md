# Flow

There are two modules. `flow` solves for the velocity of a fluid in open channels and, if you like, in porous regions. `darcy`
is for slow flow through a porous body alone.

## Laminar flow

`flow` solves for the velocity `u`, `v`, `w` and the pressure `p` of an incompressible fluid. In an axisymmetric model the
velocities are `u` along r and `w` along z.

$$\rho\left(\frac{\partial \mathbf{u}}{\partial t} + \mathbf{u}\cdot\nabla\mathbf{u}\right) = -\nabla p
+ \nabla\cdot(\mu\nabla\mathbf{u}) - \frac{\mu}{\kappa}\mathbf{u} + \mathbf{F}, \qquad \nabla\cdot\mathbf{u} = 0$$

```yaml
name: Water in a flat channel
geometry: {template: channel, params: {L: "20[mm]", H: "1[mm]"}}
parameters: {U: "50[mm/s]"}
materials:
  fluid: {rho: 998, mu: "1.0e-3"}
physics:
  - type: flow
    boundaries:
      inlet: {type: inlet, U_mean: U}
      outlet: {type: pressure, p: 0}
      wall_bottom: {type: wall}
      wall_top: {type: wall}
outputs:
  pressure_drop_Pa: {kind: average, expr: p, on: inlet}
  u_max: {kind: max, expr: u}
plots:
  - {expr: speed, streamlines: [u, v]}
```

```text
Outputs:
  pressure_drop_Pa = 12
  u_max = 0.075
```

The textbook gives $12\mu L U/H^2 = 12$ Pa and a peak of 1.5 times the mean.

### Conditions

| Condition | Use it for |
|---|---|
| `wall` | a solid wall, no slip |
| `inlet` | a fully developed profile with the mean velocity `U_mean` |
| `velocity` | a velocity you give, component by component |
| `pressure` | an outlet, or an inlet driven by pressure |
| `slip` | a symmetry plane or a frictionless wall |

`inlet` needs a straight opening in 2D, one that runs from the axis to the wall in an axisymmetric model, or a round flat one
in 3D. **Fluid leaks out of a boundary without a condition**, and `concursus check` warns about it. An outlet behind an obstacle,
where the flow is still turning, wants `normal_flow: false`.

![Flow past a cylinder, the example cylinder_flow](images/cylinder.png)

### Viscosity, buoyancy, porous regions

A viscosity may depend on the temperature or on `shear_rate`. A shear-thinning melt is written as

```yaml
physics:
  - type: flow
    inertia: false
    mu: "8000*exp(-0.02*(T - T_melt))*max(shear_rate, 0.1)^(0.4 - 1)"
```

The `max` keeps the viscosity finite where nothing shears. `inertia: false` gives creeping flow, which is easier to solve and right
for melts and microchannels.

Warm fluid rises when you give it a body force. With y pointing up:

```yaml
physics:
  - type: flow
    force: [0, "mat.rho*g_const*mat.beta*(T - T_m)"]
```

![Natural convection between a warm and a cool wall, the example natural_convection](images/convection.png)

`permeability` in one domain makes it porous while the rest stays open: `per_domain: {bed: {permeability: 1e-10}}`. The velocity
there is superficial, meaning flow per whole cross section.

### Quantities

`speed`, `shear_rate`, `Q_viscous` for the heat of shearing, and `vorticity` in planar 2D. The force of the fluid on a body is minus
the inflow of `u` on its surface. For the drag in a pipe use the pressure drop instead, because a wall that meets the inlet
converges slowly.

### Limits

- The flow is laminar and incompressible. There is no turbulence model and no free surface.
- Steady flow has been compared with known solutions up to a Reynolds number of 100 around a cylinder with a bar
  behind it and 1000 in a driven cavity, and natural convection up to a Rayleigh number of 10⁶.
- Time-dependent flow has been checked for the start-up of a channel at Reynolds number 150 and for vortices that leave a cylinder at up
  to 100. **Vortices need a small `tol`.** At 1e-3 the time steps damped them and the lift came out at less than half, without a warning.
  At 1e-5 it was right within 0.5 %. A run driven by a pressure inlet
  fails near 500. Use a velocity inlet, or `stabilise_inflow: true` on the pressure.
- A steady flow that does not converge at once is raised in steps, and the result then carries a warning. **On a coarse mesh such
  an answer can be wrong and look fine.** A pipe bend at Reynolds number 400 gave 0.60 Pa on a coarse mesh and 1.53 Pa on a
  fine one. Always follow the warning with `concursus refine`.
- 3D flow has been checked in a straight duct and a pipe, and against measured heat flow through air in a closed cube
  ([results](verification.md#the-few-measurements)). With strong inertia or species in 3D it has not.
- Read a heat flow through a face of fixed temperature with an output of `kind: inflow`. In that cube the average of `qx` over the face was still
  5 % higher at a Rayleigh number of 10⁶ on a mesh where `inflow` had almost settled.

## Porous flow

`darcy` solves for the pore pressure `pd`. The velocity `ud_x`, `ud_y`, `ud_z` is superficial.

$$\nabla\cdot\left(-\frac{\kappa}{\mu}(\nabla p - \rho\mathbf{g})\right) = Q_m$$

```yaml
name: Water through a sand filter
geometry: {template: rectangle, params: {W: "50[mm]", H: "100[mm]"}}
materials: {domain: {mu: "1.0e-3"}}
physics:
  - type: darcy
    permeability: "1e-11"
    boundaries:
      top: {type: pressure, p: "10[kPa]"}
      bottom: {type: pressure, p: 0}
outputs:
  superficial_velocity: {kind: average, expr: "-ud_y"}
```

```text
Outputs:
  superficial_velocity = 0.001
```

Gravity goes into `rho_g`, for example `rho_g: [0, "-998*g_const"]`. Darcy's law holds for creeping flow in the pores. It does not
know about walls, so use `flow` with a `permeability` when the layer next to a wall matters.

## Examples to start from

`cylinder_flow` is a published benchmark, `natural_convection` is air between a warm and a cool wall, and `polymer_die` pushes a
shear-thinning melt through a die and heats it by its own friction.
