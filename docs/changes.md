# Changes in meaning

A model file can give another answer after an update, because a fault was fixed or a rule was made clearer. Those cases are listed here, newest
first. New features are not. If you have a result from before one of these changes and the model uses what it names, run it again.

| Since | What changed | Before |
|---|---|---|
| 29 Dec 2026 | A unit that cannot fit its setting is refused, such as `25[kg]` for a length or `100[W]` for a heat flux. If it only may be wrong, there is a warning. See [units](expressions.md#a-unit-has-to-fit). | Only the number was used, so 25 kg became **25 m without a message**. |
| 26 Dec 2026 | The solver takes further steps while one equation of a physics is solved to rounding and another is still far off. Jars with a steep isotherm and little or no pore diffusion now run. | They often stopped with "the time step collapsed" at the first step. |
| 26 Dec 2026 | With `large: true` the stresses `sxx`, `syy`, ... and `mises` are true stresses, force over the area the part has now. A part that ends below half its volume brings a warning. | They were second Piola-Kirchhoff stresses. For a bar stretched to 1.5 times its length with Poisson's ratio 0.3 the true stress is 2.4 times that. There was no warning. Displacements are the same. |
| 26 Dec 2026 | `concursus run` and `sweep` warn when the file has a setting that nothing reads, such as a misspelled one, and keep the warning with the result. | Only `concursus check` said so. A run **left the setting out without a word**. |
| 26 Dec 2026 | In a bed or jar without a feed concentration, steep isotherms (`freundlich`, `sips`, `toth`, `redlich_peterson`) are rounded near zero in proportion to the starting concentration. | The rounding was fixed at 1e-6 mol/m³. A jar that started near or below that gave **wrong uptake without a warning**. |
| 25 Dec 2026 | Steady models solve electric currents, and fields with a frequency, by themselves before everything together. | Joule heating with a conductivity that depends on temperature often stopped with an error. **With a ramp it could end at a wrong answer** without a warning. |
| 25 Dec 2026 | A result carries a warning when a temperature falls below 0 K or a balance is open by more than 10 %. | There was no warning. |
| 25 Dec 2026 | A steady flow that does not converge is raised in steps and carries a warning. | It stopped with an error. |
| 25 Dec 2026 | 3D flows above about 50,000 unknowns use the iterative solver. | They were solved directly. The answers agree within the solver's tolerance. |
| 25 Dec 2026 | A comparison can be used as a number in a formula, as in `180*(r < 5e-3)`. | On a mesh this gave **wrong values without a message**. |
| 25 Dec 2026 | `4 <= 4` and `4 >= 4` with plain numbers are true. | They were false. |
| 25 Dec 2026 | A unit belongs to the quantity right before it, so `1/5[mm]` is 1/(5 mm) = 200 1/m. | It was read as (1/5) mm = 0.0002 m. |
| 25 Dec 2026 | `2[mm]^2` is refused because it can be read in two ways. Write `2[mm^2]`. | It was accepted. |
| 25 Dec 2026 | 3D models above about 150,000 unknowns use the iterative solver. | They were solved directly. |
| 24 Dec 2026 | `inflow` on an open boundary such as an outlet counts what the flow carries. | It gave a number near zero there. |

The changes to comparisons and units deserve a search through your own files. Look for a comparison inside a formula, and for a division by a number
with a unit. For Joule heating, look at the balance of `T` in the old result.
