# When something goes wrong

Start with `concursus check model.yaml`. It finds most mistakes in seconds, names the setting, and often suggests the word you meant. In the
window the same list is under Problems.

## The model is refused

| Message | What to do |
|---|---|
| `This shape has no boundary 'lefft', only ...` | Use one of the names listed. `--picture shape.png` draws them. |
| `The material of 'domain' has no property k` | Add the property to the material, or start from a [library material](reference/materials.md) with `base`. |
| `unknown name 'TT' in the domain 'domain'` | A formula uses a name that is not a field, a parameter or a constant. |
| `The condition 'flux' has no setting 'q0', so this has no effect` | A misspelled setting. `concursus describe heat` lists the right ones. |
| `25[kg] is a mass. Width takes a length in m.` | The unit does not fit the setting. If the unit is right, the value is probably in the wrong field. See [units](expressions.md#a-unit-has-to-fit). |
| a unit is ambiguous, as in `2[mm]^2` | Write `2[mm^2]` or `(2[mm])^2`. See [units](expressions.md). |

## "Nothing fixes the level of T"

A steady model needs something that holds each field at a level. For heat that is a fixed temperature, `convection` or `radiation` on some boundary.
With only fluxes and insulation there is no single answer.

## "Newton steps keep failing"

The solver found no solution from its starting point. Check in this order:

1. **Is there a solution at all?** A pressure needs a reference, and a solid needs a support. A reaction or a loss that grows with
   temperature may run away, and then there is no steady state.
2. **Give it a better start**, with values under `initial` or with a [ramp](solving.md#hard-problems-and-ramps).
3. **Run it in time.** Use a transient study that is long enough to settle.
4. **Refine the mesh** where the solution is steep.

## A flow does not converge

The program already raises the inertia in steps. When it gives up, the message says how far it came. The flow may have no steady state,
in which case use a transient study, or the mesh is too coarse. A transient flow driven by an inlet pressure fails near Reynolds number
500. Give the inlet a velocity instead, or set `stabilise_inflow` on the pressure condition.

## It runs, but the numbers look wrong

- **The run printed a warning.** Read it before the numbers. The program warns when a temperature falls below 0 K, when a balance is open by more
  than 10 %, when a flow had to be raised in steps, and when the file has a setting that nothing reads, such as a misspelled one. No warning does not mean that the answer is right.
- **The balance has a gap of a percent or more.** Something was lost. Refine the mesh, first where the flow enters and along walls.
- **Negative concentrations.** Small negative values beside a steep front come from the mesh. Large ones mean a wrong solution. Do not use it.
- **Off by a factor of 1000, or by 273.** The program works in SI units and kelvin. A bare `10` for a length is ten metres.
- **Heat is per metre.** A planar 2D model gives totals per metre of depth. Set `thickness`.
- **The result moves with the mesh.** Run [`concursus refine`](results.md#is-the-mesh-fine-enough) until it stops.
- **A pulse or a switch had less effect than expected.** The time steps jumped over part of it. Set `dt_max` to a fraction of its length and lower `tol`.
- **Too little heat from absorbed light.** Set `heats: true` on the beam. See [Light](light.md).
- **The answer differs from an older run.** See [Changes in meaning](changes.md).

## It is slow or runs out of memory

3D is what costs. Use symmetry, an axisymmetric model or a coarser mesh with `refine` only where needed. Then read about
[large 3D models](solving.md#large-3d-models). For time-dependent runs, solve a flow that does not change
[in a step of its own](solving.md#several-steps).

## Reporting a fault

Send the model file, the `log.txt` of the run and the version from `pip show concursus`. If the program is wrong and not the model, a small
model that shows it is worth the most.
