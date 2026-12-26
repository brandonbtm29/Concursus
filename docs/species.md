# Species and reactions

Three modules: `species` for dissolved matter that diffuses, flows and reacts, `state` for something that changes in place such
as a degree of cure, and `pde` for an equation of your own.

## Species

`species` solves for one concentration per species, in mol/m³.

$$\frac{\partial c}{\partial t} + \mathbf{u}\cdot\nabla c = \nabla\cdot\left(D\nabla c + \frac{zDF}{RT}\,c\nabla V\right) + R$$

```yaml
name: Tubular reactor with a first-order reaction
geometry: {template: line, params: {L: "1[m]"}}
parameters: {U: "1[mm/s]", k1: "2e-3[1/s]", D_ax: "1e-5[m^2/s]", c_feed: 1}
physics:
  - type: species
    velocity: [U]
    species:
      A: {D: D_ax, R: "-k1*A"}
      B: {D: D_ax, R: "k1*A"}
    boundaries:
      left:
        - {type: inflow, species: A, c_in: c_feed}
        - {type: inflow, species: B, c_in: 0}
outputs:
  A_out: {kind: point, expr: A, at: ["1[m]"]}
  B_out: {kind: point, expr: B, at: ["1[m]"]}
```

```text
Outputs:
  A_out = 0.14059181
  B_out = 0.85940819
```

Without dispersion the answer would be $e^{-2} = 0.135$. The dispersion `D_ax` lets a little more through.

`D` is the diffusivity and `R` the rate at which the species is made, negative when it is used up. The names of the species are
yours, and rates may use any of them and the temperature. Differences between domains go under `per_domain`:

```yaml
physics:
  - type: species
    species: {A: {D: 1e-9}}
    per_domain:
      core: {A: {D: 5e-11, R: "-0.01*A"}}
```

| Condition | Use it for |
|---|---|
| `concentration` | a fixed concentration |
| `inflow` | a feed: velocity times feed concentration enters, no matter what happens inside |
| `flux` | a known flux, or a reaction at a wall such as `N: "-k*A"` |
| `transfer` | exchange with a well mixed bulk through a coefficient |
| `no_flux` | a wall, or an outlet that fluid leaves through |

Each condition applies to all species unless it names one with `species:`.

For a feed use `inflow` rather than `concentration`. With `concentration`, matter also diffuses in from the inlet and the total is
larger than what you feed.

An `average` at an outlet is a plain area average. The concentration of the mixed effluent is minus the inflow divided by the volume
flow, as in the example `packed_column`.

**Charged species** get a charge number `z` and need an electric potential `V` from `electrostatics` or `currents` in the same
model. There is no conservation balance for them, and charged species in a flow have not been checked.

## Something that changes in place

`state` follows a quantity at every point that neither diffuses nor moves with a flow: cure, conversion, bleaching, dose, damage.

$$\frac{\partial s}{\partial t} = \text{rate}$$

```yaml
name: Resin curing in a mould
geometry: {template: line, params: {L: "5[mm]"}}
parameters: {A1: "2e5[1/s]", Ea: "60[kJ/mol]", H_cure: "3e5[J/kg]", T_mould: "80[degC]"}
materials: {domain: {k: 0.2, rho: 1150, cp: 1800}}
physics:
  - type: state
    field: cure
    rate: "A1*exp(-Ea/(R_gas*T))*max(1 - cure, 0)"
    initial: {cure: 0}
  - type: heat
    Q: "mat.rho*H_cure*rate_cure"
    initial: {T: "25[degC]"}
    boundaries:
      right: {type: temperature, T: T_mould}
study: {type: transient, t_end: "4[h]", n_out: 40}
outputs:
  T_centre_C: {kind: point, expr: "T - 273.15", at: [0]}
  cure_centre: {kind: point, expr: cure, at: [0]}
```

```text
Outputs at the last time:
  T_centre_C = 80.099238
  cure_centre = 0.98428702
```

The quantity `rate_cure` is the rate itself, which is how the heat of reaction gets into `Q`. Autocatalytic laws that start at zero
need a small seed, such as `(0.03 + cure)^0.6`, or nothing ever happens.

## An equation of your own

`pde` solves

$$d_a\frac{\partial f}{\partial t} + \mathbf{b}\cdot\nabla f = \nabla\cdot(D\nabla f) + S$$

for a field whose name you choose. Coefficients may use any field, so several `pde` entries can form a system.

```yaml
physics:
  - type: pde
    field: phi
    D: 1
    S: "exp(phi)"
    boundaries:
      left: {type: value, f: 0}
      right: {type: flux, g: 0}
```

It carries no units, so keeping them consistent is up to you.

## Examples to start from

In `t_mixer_reaction` two streams meet in a small channel and react. `antibody_tumor` follows binding inside a sphere. `composite_cure` and
`laminate_cure_im7` cure a laminate in an oven, with the heat that the reaction releases.
