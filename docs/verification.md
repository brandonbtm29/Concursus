# What has been checked

There are three different questions, and a yes to one is not a yes to the next.

1. **Are the equations solved correctly?** This is what the verification suite tests, by comparing with known solutions.
2. **Do the equations describe the real thing?** Only a comparison with a measurement can tell, and there are few of those.
3. **Is your model right?** The mesh, the properties and the conditions are yours to check, with [`concursus refine`](results.md#is-the-mesh-fine-enough),
   [the balance](results.md#the-balance) and an estimate by hand.

## Run the checks yourself

```sh
concursus verify --fast
concursus verify kirsch --detail
concursus verify --report report.md
concursus crosscheck
```

The suite has [134 cases](reference/verification.md): 743 comparisons with closed-form or published values and 44 conservation checks. Every
case names the book, paper or program its answer comes from, and the list is at the end of that page. None of them is a measurement. The full suite takes about 10 minutes. `--fast` leaves out the slowest four. `crosscheck` solves 11 problems that have no closed-form answer a second
time with another program, scikit-fem. All 33 numbers agree within 0.15 %.

To find out what the suite would miss, an independent audit broke the code on purpose in 50 places. The suite noticed 31 of them at first and
47 after it was extended. A 48th, the wrong viscous stress where the viscosity varies, is caught by the case `power_law_couette`. The light, radiation and wave modules went through similar tests. The column cases have not.

The suite mostly uses order 3 and tight time tolerances. At the default settings the same cases are typically within 1 %, and a few are worse on
coarse meshes. The lift on a cylinder in a flow is off by 5 %.

## Module by module

| Module | Compared with known solutions | Compared with measurements |
|---|---|---|
| `heat` | yes, also in 3D and with radiation to a room | heat carried by air in a closed cube |
| `flow` | yes, laminar: channels, pipes, a cylinder at Reynolds number 20, a cylinder with a bar behind it at 100, a driven cavity at 1000, natural convection | air in a closed cube: seven of nine points within 2 % |
| `darcy`, `species` | yes | salt water pushing into a sand tank: two of three steady states agree |
| `state`, `pde` | yes | no |
| `packed_bed`, `porous_bed` | yes, and with CADET-Core and the EPA's column model | **no measured column** |
| isotherm fitting | yes, NIST reference data and R | does not apply |
| `solid`, elastic | yes, small and large deflection, stress at a hole, vibration, up to Poisson's ratio 0.5 | a bent steel strip |
| `solid`, viscoelastic | yes: creep, relaxation, oscillation, and cooling through the glass transition | relaxation of two polyurethanes: nine of ten conditions. Not the stiffness |
| relaxation and DMA fitting | made-up data with known constants | bending data of the same two polyurethanes |
| `currents`, `electrostatics` | yes | radio-frequency heating of flour, one experiment |
| `magnetic` | yes, also with a permeability that falls with the field | no |
| `beam`, `diffuse_light` | yes | three experiments on light-cured resin |
| `surface_radiation` (infrared) | yes, with even and mirror reflection | heat flux under quartz lamps, two reports. No temperature |
| `waves` (microwaves, thin films) | yes | a block heated in a waveguide, one paper, matched in part |

One example, the cure of a laminate, agrees with a COMSOL model within 5 %. The laminate's thickness was fitted for that.

## The few measurements

These comparisons were made outside the repository, and their data are not in it.

- **A steel strip bent by its own weight and a hanging load** (Beléndez et al. 2003, 2005): six measured tip deflections, up to 0.28 m on a 0.4 m strip,
  within 1.9 %. The stiffness came from the strip's own weight alone, not from the six loads. The strip is 1000 times longer than it is thick, and the
  solver did not converge on it. A thicker, softer strip with the same bending stiffness was solved in its place.
- **Two polyurethanes squeezed and then held for ten minutes** ([Commins and Siviour 2023](https://doi.org/10.1098/rspa.2022.0830)), at five
  temperatures from -60 to 20 °C, with constants that `concursus relaxation` fitted to the authors' bending tests. The fraction of the peak
  stress that is left was compared after 10, 100 and 550 s. In nine of ten conditions it is within 0.035 of the measured mean. The tenth misses
  badly: **0.37 left after 550 s, measured 0.54**. That polymer is in the middle of its glass transition there, where 2 K move the result by about
  0.04. The calculated strain at the peak is 12 to 34 % lower than the measured one, which the authors put down to the grease on the ends, so the stiffness is not
  confirmed. Two errors in the published files had to be corrected first: some relaxation times and some temperature labels contradict
  the paper's own figures.
- **Air in a closed cube with one hot and one cold face** ([Leong et al. 1999](https://doi.org/10.1016/S0017-9310(98)00299-3)), in 3D with nothing
  fitted. The heat flow was compared at Rayleigh numbers from 10⁴ to 10⁶ with the cube heated from the side, from below and at 45°. Seven of nine
  points are within 2 %. Heated from below at 10⁴ it is **3.7 % too low**, and heated from the side at 10⁶ it is **2.6 % too high**. Only four
  of the nine lie within the 95 % limits of the measurement. The other three points of the paper have no settled answer.
- **Salt water pushing under fresh water in a sand tank** (Goswami and Clement 2007), with the permeability the authors measured. In two of three steady
  states the foot of the wedge is within 1 cm and the flow within 3 %. In the third the foot is **3.4 cm too far** (41.0 cm against 37.6). That state is
  sensitive: half a millimetre in the water level moves the foot by 5 to 7 cm.
- **Cure height of a thiol-ene resin** (Vitale et al. 2015): within 0.04 mm rms over 17 doses. The authors had fitted the material values to the
  same experiment.
- **Temperature in a 6 mm acrylate layer during cure** (Ericson et al. 2026): within 8 to 9 K rms at two depths. Near the surface the calculated
  peak is about 20 K too high, which the authors put down to evaporation.
- **Peak temperature of dental resin** (Mucci et al. 2009): 6 to 8 K too high, with the contact to the lamp not described.
- **Flour heated at 27 MHz** (Tiwari et al. 2011): layer averages within 2.3 K after 3 minutes. The authors had chosen the voltage to fit, and it
  only fits when read as a peak value.
- **Block heated in a 2.45 GHz waveguide** ([Curet et al. 2008](https://doi.org/10.1016/j.cep.2007.09.011)). Thawed: 32 of 33 temperatures
  lie within the uncertainty with nothing fitted. That uncertainty is large, because 2 mm in the depth of a sensor is worth up to 7 K. Frozen: only
  83 % and 90 % of them in two tests, because the block warms about 10 % too slowly.
- **Heat flux under one quartz lamp** ([Turner and Ash 1994](https://ntrs.nasa.gov/citations/19940023156), NASA TP-3387), with nothing fitted.
  Bare lamp: within 4 % at three points. Lamp under a polished titanium plate: within 6 % at ten points and 8 % too high straight below the
  lamp, where the lamp shades its own mirror image. The real length of the lamp was allowed for outside the program.
- **Heat flux under a bank of 45 quartz lamps** ([Ash 1972](https://ntrs.nasa.gov/citations/19940012069), NASA CR-191551): with 12 or 15 lamps
  taken away the flux falls as measured, within 1.1 %. Along the bank the difference is 7 % rms with one common scale. Only ratios could be
  compared, because the printed unit of the flux cannot be right.

## Not checked, so take care

- **3D flow** with strong inertia or species. Ducts, pipes, conduction and bending are checked in 3D, and slow air currents in a cube
  are compared with a measurement above.
- **Flow in time**, beyond the start-up of a channel and one published test of vortices that leave a cylinder (benchmark 2D-3 at Reynolds number up
  to 100, John 2004). That test needed `tol: 1e-5` and a fine mesh: then the largest drag is within 0.1 %, the largest lift within 0.5 % and the pressure
  difference at the end within 0.3 %. The lift still moved by 4 % between the two finest meshes. With `tol: 1e-3` the time steps damped the vortices and the lift came out at less than half. **There was no warning.**
  It takes 18 minutes, so it is not in the suite.
- **Flow above a Reynolds number of a few hundred.** There is no turbulence model. Flows that had to be raised in steps can be wrong on a coarse mesh.
  A pipe bend at Reynolds number 400 gave an inlet pressure of 0.60 Pa with 4,500 unknowns, 1.47 with 16,900 and 1.53 with 27,700.
- **Slip on curved walls**, ions carried by a flow, and eddy currents in saturating materials.
- **Packed columns in 2D** have only been compared with the 1D model.
- **Heat released by porous particles**, and the correlations for film and dispersion in `adsorption_column`.
- **The examples.** They run and they conserve. Apart from the cylinder benchmark and the laminate their numbers have not been compared with anything.

The limits of each module are at the end of its chapter.
