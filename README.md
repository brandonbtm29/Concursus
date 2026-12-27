# Concursus

Coupled physics on parametric shapes, with every physics checked against known solutions.

Concursus is a free multiphysics tool in the spirit of COMSOL. A model is one YAML file: a shape
from a template (or your own shapes, or a STEP file), materials, one or more physics, a study and
the numbers and pictures you want. Physics in the same file are solved together. It is driven from
the command line, which is built so that scripts and AI agents can use it, and it runs on macOS,
Windows and Linux from pip wheels. The finite element work is done by
[NGSolve/Netgen](https://ngsolve.org).

The [manual](docs/README.md) starts with installing and a first model, and has a chapter for every kind of
physics with its equations, assumptions and limits.

## Install

    git clone https://github.com/brandonbtm29/Concursus.git
    cd Concursus
    python3.12 -m venv .venv
    .venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
    .venv/bin/concursus verify --fast

Python 3.10 to 3.13.

## First run

    concursus list examples
    concursus run heat_sink -o out/
    concursus query out/ --outputs --balance
    concursus plot out/ --expr T -o T.png
    concursus sweep heat_sink --param n=4,8,12 -o sweep/
    concursus guide                     # the full guide for scripts and agents

## Sweeps and the campaign of runs

A sweep runs the model once for each row of values and writes a table of the named outputs to
`sweep.csv`. Lists can be combined in two ways: `all` runs every combination, `paired` takes the
lists together row by row, so they must be equally long.

    concursus new heat_sink -o sink.yaml
    concursus sweep sink.yaml --param n=4,8,12 --param Hf=10[mm],20[mm] -o sweep/        # 6 runs
    concursus sweep sink.yaml --param n=4,8,12 --param Hf=10[mm],15[mm],20[mm] --combine paired   # 3 runs

A sweep can be saved in the model file under `sweeps:` and run again by name. `--save-as` writes
it there and leaves your comments alone:

    concursus sweep sink.yaml --param n=4,8,12 --param Hf=10[mm],15[mm],20[mm] --combine paired --save-as fins --keep
    concursus sweep sink.yaml --name fins

Runs can be kept. `--keep` stores a run in the campaign: the folder `sink.runs/` beside the model
file, with one numbered result folder per run and a small `run.json` that records what was changed
and how the run ended.

    concursus run sink.yaml --keep --label "more power" --set P_chip=30[W]
    concursus runs sink.yaml                          # list the campaign
    concursus runs sink.yaml --table -o runs.csv      # values and outputs of every run, one row each
    concursus runs sink.yaml --rename 1 "baseline"
    concursus runs sink.yaml --delete 2
    concursus query sink.runs/0001-baseline --outputs

There is also a desktop window. A model tree and one settings form on the left, the shape or the results on
the right, and problems, the log, progress and the commands that were run along the bottom. Every node of the
tree is one key of the model file, every action shows the command an agent would type for it, and each run is
kept in the campaign so that runs can be compared side by side.

    .venv/bin/pip install -e ".[gui]"     # the window with flat pictures
    .venv/bin/pip install -e ".[gui3d]"   # the same, plus a 3D view that can be rotated
    concursus gui                         # open the window
    concursus gui model.yaml              # open it on a model
    concursus gui --shortcut              # make an app icon: a macOS app or a Windows shortcut
    python -m concursus.gui.try3d --check # prove that the 3D view draws on this system

Large 3D models have an iterative linear solver. With `solver: {linear: auto}`, the default, a 3D model
above about 150 000 unknowns uses it, and a 3D model with flow already above 50 000. Everything smaller,
and every model with a light beam, keeps the direct solver. An installation made before this was added needs `pip install -e .` once more,
for the pyamg package. `concursus run model.yaml
--linear iterative` forces it; see "Large 3D models" in `concursus guide`.

## What is in it

Physics: heat transfer, laminar flow (Navier-Stokes, Stokes, Brinkman porous flow, non-Newtonian
viscosity), Darcy flow, dilute species with reactions and electromigration, packed-bed adsorption
(a linear driving force, or porous particles with film, pore and surface diffusion; linear, Langmuir,
Freundlich, Sips, Toth, Redlich-Peterson, two-site Langmuir or custom isotherms, also for competing
solutes), solid mechanics
(linear, thermal strain, large displacement, nearly incompressible, creep and relaxation of polymers with a
time-temperature shift, vibration modes), electric currents, electrostatics with
the heat a lossy material takes from a radio-frequency field, magnetic fields (2D and
axisymmetric), light beams absorbed along their path (Beer-Lambert) or at an opaque surface, with
the heat and the absorbed photons they leave behind, heat radiation between surfaces that see each
other in planar 2D models (shadows, reflection, openings, and an emissivity that may depend on
wavelength in bands, for infrared lamps), light and microwaves as waves in flat layers (standing waves,
interference, thin films at any angle, 1D models), diffuse light in scattering media (the P1
model, which is also thermal radiation in a medium that absorbs and emits), local rate equations
(cure, bleaching, degradation) and a general equation you write yourself.

Geometry: 31 parametric templates in 1D, 2D, axisymmetric and 3D (channels, pipes, packed column,
coated sphere, heat sinks, brackets, mixers, coils ...), a shape list with add, cut and repeat, and
STEP import. Every domain and boundary has a stable name.

Studies: steady, time-dependent with automatic step size, vibration modes, multi-step studies,
parameter sweeps (every combination or chosen rows, saved in the model file) and mesh-refinement
studies. Runs can be kept in a campaign beside the model file and listed later.

Results: heat maps with contours, streamlines and arrows, deformed shapes, line profiles, time
histories, 3D surfaces and slices, GIF animations, VTK export for ParaView, and a conservation
balance for every solve.

Isotherm fitting: `concursus isotherm data.csv` fits seven isotherms to batch data, gives every constant
with its 95 % interval, says when the data cannot tell two isotherms apart, and can write the best
one into a column model.

Polymer data: `concursus relaxation data.csv` fits DMA or stress relaxation data, slides the curves of several
temperatures onto one, says when storage and loss modulus contradict each other, and can write the material into a model.

Examples: `concursus list examples` shows the complete models that come with it. `infrared_heating` puts a
plastic sheet under lamps, and `microwave_heating` a polymer slab in front of a metal wall. Four more use light: `uv_cure_coating`, `laser_spot_heating`, `laser_welding` and `turbid_slab`. Four are about adsorption:
`adsorption_jar` (a batch test in a stirred bottle), `adsorption_column` (from bench numbers, in seconds), `porous_column_2d` and `packed_column`.

## What has been verified, and what has not

`concursus verify` runs 134 cases: 743 comparisons with closed-form solutions or published benchmark
values, and 44 conservation identities, which are counted apart because they hold on any mesh.
`concursus verify --report report.md` writes the table. Every case names its source, and the manual lists
all of them in `docs/reference/verification.md`. 37 cases came with the first build, 25 with
light and radio-frequency heating, 7 with radiation between surfaces, 4 with waves in flat layers, 10 with porous particles and isotherm fitting, 6 with polymers, 1 with strong natural convection, 9 from published test problems and exact solutions (a cavity driven by its
lid, a flag behind a cylinder, four NAFEMS tests and others), and the rest from an
independent audit, which also broke the code on purpose in
50 places to see which errors the suite would catch: 31 of 50 at first, 48 of 50 now. The full suite
takes about 10 minutes; `concursus verify --fast` skips the slowest cases.

The light cases came after that audit and were checked in a similar way. They compare with closed
forms and with separate scipy solves of the same equations, and their formulas were set against
reference sheets written by workers who never saw the code. A stress test then planted 29
single-line errors in the beam module. The cases of that moment caught 25, and after the gaps were
closed they catch 43 of a longer list of 45. The later additions (heat given directly to the solid,
opaque surfaces, radio-frequency heating) went through the same test: 17 of 17 planted errors are caught.

Radiation between surfaces is compared with the textbook formulas for concentric cylinders with
conduction, a free-hanging shield, facing plates open to the room, a view past an obstacle, two
wavelength bands, and a rod cooling in time. For grey facing plates the reference is a separate solve
of the integral equations. Of 19 planted errors, the cases and tests caught 16 at first and all 19 after
the gaps were closed. Mirror reflection is compared with a right-angled mirror groove, a strip seen in a mirror, a
polished tube round a rod and an elliptical mirror. Of 15 planted errors the cases and tests catch 13, and the
other two change no result. Outside this repository the heat flux was compared with two NASA
reports on quartz lamps (see [docs/verification.md](docs/verification.md)). No temperature was measured there.

Waves in flat layers are compared with Airy's formula, the characteristic matrices of thin-film optics
at 50 degrees in both polarisations (a stack with a silver layer among them), light tunnelling through a gap, the
standing wave in a slab against metal with its temperature, and a slab whose loss grows with temperature, solved
separately with scipy. The tests add numbers from the tmm program for another stack. Of 33 planted errors 31 were
caught, and all 33 once two more checks were written. Compared with one microwave experiment outside this
repository (Curet et al. 2008), it matched a thawed block and warmed a frozen one about 10 % too slowly.

The column cases compare porous particles with Crank's solution for a stirred jar, a separate scipy
solve of a jar at trace level with a Freundlich isotherm and of one with a steep isotherm and surface diffusion only, the exact transfer function for a linear isotherm, CADET-Core 5.2 (Langmuir, and two competing solutes) and the pore and
surface diffusion model of the US EPA (Freundlich). Outlet curves agree within 0.0015 of the feed.
The isotherm fits reproduce the certified values of a NIST reference data set and the intervals of
R. In 750 made-up data sets the 95 % intervals held the true constant 92 to 96 % of the time. These
cases have not been through an audit like the one above.

The polymer cases compare with exact answers from the correspondence principle: a tube that creeps, a bar that is
held, a bar that is stretched back and forth, and a clamped film cooled through its glass transition. They
have not been through an audit either. One published experiment was compared outside this repository: two polyurethanes
squeezed and held for ten minutes at five temperatures (Commins and Siviour 2023). The fraction of stress left is within 0.035 of the
measured mean in nine of ten conditions. In the tenth, inside the glass transition, 0.37 is left and 0.54 was measured. The stiffness was not confirmed.

`concursus crosscheck` solves 11 problems with no closed-form answer a second time with
scikit-fem, sharing nothing but the problem statement. All 33 numbers agree within 0.15 %.

Coupled problems with a check behind them: solved flow carrying heat (natural convection cavity,
pipe with a conducting wall, viscous heating) and species (Graetz with solved flow, Darcy flow
with reaction), reaction with heat, currents with heat, heat with stress, species with the
electric field, absorbed light heating a solid in steady state and in time, radiation across a gap with conduction on both sides, light passing one part
to heat the surface of the next, a radio-frequency field heating a lossy layer, a microwave heating a slab
that absorbs more as it warms, light bleaching its
own absorber, cure started by light with its heat release, a beam feeding diffuse light.

Accuracy at default settings: the suite mostly runs at element order 3 and tightened time
tolerances. At the defaults (order 2, tol 1e-4) the same cases are typically within 1 %, with a
few worse on coarse meshes (lift on the cylinder benchmark is off by 5 %). Use `concursus refine`.

Not verified, so treat with care:

- 3D beyond simple cases (conduction, duct and pipe flow, bending) and slow air currents in a heated cube. 3D flow with strong
  inertia or species has not been compared with anything.
- Time-dependent flow beyond the start-up of channel flow at Reynolds number 150. A time-dependent
  run driven by a pressure inlet fails near Reynolds number 500 (use a velocity inlet, or the
  `stabilise_inflow` option, which sets the total pressure instead). Vortices leaving a cylinder (benchmark 2D-3, John 2004)
  were checked once, outside the suite: with `tol: 1e-5` and a fine mesh the largest drag, the largest lift and the last
  pressure difference agree within 0.5 %. With `tol: 1e-3` the lift came out at less than half, without a warning.
- Flow at Reynolds numbers beyond a few hundred. There is no turbulence model. When a steady flow does not
  converge, Concursus raises its inertia and buoyancy in steps by itself. That reaches flows that failed
  before, but it can also return an answer on a mesh that is too coarse: a pipe bend at Reynolds number
  400 gave an inlet pressure of 0.60 Pa with 4,500 unknowns, 1.47 with 16,900 and 1.53 with 27,700. A result
  that needed steps carries a warning, also in the window and in the `--json` output. Compare such a result with a finer mesh (`concursus refine`).
- Slip on curved walls, charged species with flow, eddy currents in saturating magnetic materials.
- Any column against measured data. Packed columns in 2D have only been compared with the 1D model:
  the same curve in even flow, and the same arrival time within 1 % with ports and end spaces.
- Heat released by porous particles, and the correlations for the film coefficient and the dispersion
  in `adsorption_column`, which are estimates: expect tens of percent. The dispersion formula (Chung and Wen 1968)
  has not been checked against the paper itself.
- Light beyond straight beams in simple shapes. Rays are straight and must come from outside the
  model. Light that leaves the beam's domains and would enter again further on, across a notch or
  a gap, comes back at full strength unless the gap is meshed and given absorption 0. There is no
  reflection at inner interfaces, no refraction and no interference. For flat layers `waves` has all three.
- Radiation between surfaces outside planar 2D. It is refused in axisymmetric and 3D models. Lamps and
  sheets count as endless in the third direction, and the gas between them neither absorbs nor emits.
  The quartz tube round a lamp's filament is not described. A polished reflector is (`specular`).
- Shadows and the edges of strongly absorbing bodies. Over two to four elements next to such an
  edge the irradiance can be off by tens of percent. Totals stay within about 0.1 %.
- Absorbed light on a coarse mesh when the heat is passed on as `Q_light`. Elements where the light
  enters must then be smaller than about 2/mu_a, or the heat is under-counted: by about 0.2 % at
  five times that size and about 15 % at fifteen times in a test with second-order elements. With
  `heats: true` on the beam the total heat is right on any mesh, and only its spread over the
  first element is coarse. The tool warns when even the smallest element is too coarse, and the
  quantity `tau_cell` shows the number.
- Radio-frequency heating of parts that are not small against the wavelength, or of very lossy parts
  beside less lossy ones. The field is solved as a static one. The tool warns in both cases.
- Waves in anything but flat, parallel layers at one frequency: no microwave cavity, waveguide, grating or
  particle. A real oven or lamp is not a plane wave, so take the results as those of an ideal set-up.
- A light source switched on or off in an instant. It loses part of its energy in the time
  stepping, as any abrupt heat source does: 6 % at the default `tol` of 1e-4, 1.5 % at 1e-5 and
  0.1 % at 1e-6 for a two second pulse, or 0.5 % at the default with a small `dt_max`.
- Diffuse light where the P1 approximation is poor. Its cases show that the P1 equations are solved
  correctly, not that P1 is right. Against exact radiative transfer P1 is up to 3 % high for the
  heat flow between parallel plates, 7 to 15 % high for an absorber without scattering that faces
  a cold wall or is lit diffusely, 12 to 54 % high across thin gaps between cylinders or spheres, and
  can be tens of percent off in the light scattered back near a collimated source.
- Light against measurements, beyond three published experiments on light-cured resin that were run
  outside this repository. Cure heights of a thiol-ene (Vitale et al. 2015) agree within 0.04 mm rms
  over 17 doses, with material values fitted by the authors to the same experiment. For the
  temperature of a 6 mm acrylate layer (Ericson et al. 2026), the authors' own calculation is
  reproduced within 1 to 3 K rms with one cooling coefficient they do not state, and the
  measurement within about 8 to 9 K rms at two depths; near the surface the calculated peak is
  about 20 K too high, which the authors put down to evaporation. The peak temperature of 1 to 2 mm
  dental resin on glass (Mucci et al. 2009) comes out 6 to 8 K too high, with the thermal contact to
  the lamp not described. No other example has been compared with an experiment.
- RF heating against measurements, beyond one case: wheat flour between the plates of a 27 MHz heater
  (Tiwari et al. 2011). The averages of four layers after 3 minutes agree with the measured ones
  within 2.3 K and with the authors' FEMLAB model within 1 K. Two cautions: the authors had
  chosen the voltage to match this experiment, and it only fits when read as a peak value.
- Solids, flow and porous flow against measurements, beyond the polyurethanes above and three published experiments run outside this repository. A steel strip bent
  far by a hanging load (Beléndez et al. 2003, 2005) agrees within 1.9 %, solved as a thicker strip of the same bending stiffness
  because the real one, 1000 times longer than thick, did not converge. Salt water pushing into a sand tank (Goswami and
  Clement 2007) agrees in two of three steady states. In the third the foot of the wedge is 3.4 cm too far, at 41.0 cm.
  The heat carried by air in a closed cube (Leong et al. 1999) agrees within 2 % at seven of nine points and misses by 3.7 and 2.6 % at two.
- The example models. They run and conserve, but apart from the cylinder benchmark and the
  laminate cure (compared with a COMSOL model, within 5 %) their numbers have no outside answer.
- Large models. The direct solver needs a lot of memory for 3D flow (4.8 GB for a pipe bend with 171,000
  unknowns). The iterative solver takes over above the sizes given earlier. All of this was measured on
  one 4-core machine:

  | model | unknowns | direct | iterative |
  |---|---|---|---|
  | conduction | 283,000 | 33 s, 3.4 GB | 7.4 s, 0.9 GB |
  | conduction | 1.0 million | not run | 22 s, 2.7 GB |
  | pipe bend, Reynolds number 50 | 171,000 | 134 s, 4.8 GB | 35 s, 1.7 GB |
  | pipe bend, Reynolds number 50 | 938,000 | not run | 254 s, 7.6 GB |

  Flow gets slower with the Reynolds number: the 171,000 bend took 73 s at 150, 158 s at 300 and 473 s at
  600, where it needed steps. At 1000 it also converged, in about 24 minutes with other work running. Solids work for bulky and beam-like parts (tested to 500,000 unknowns)
  and fail on thin plates. With the iterative solver forced on, the 109 fast verify cases pass, 9 of
  them with the direct solver finishing at least one linear system.
- Anything else against experiments. The comparisons named here and in [docs/verification.md](docs/verification.md) are all there are.
- Other Python versions. It is tested on Linux, macOS (Apple silicon) and Windows with Python 3.12 only.

A source that switches on or off abruptly in time is stepped over, not hit exactly: a 2 second heat pulse
lost 6 % of its energy at the default tolerance. Ramp such a source over a short time or tighten `tol`.

The time step control is per step: the default tolerance of 1e-4 gives accumulated errors of
roughly 0.1 to 0.75 percent in the transport checks. Tighten `tol` when a number matters.

## Layout

    concursus/physics/       one file per physics, each a class with its weak form
    concursus/geometry.py    templates, shape list, meshing
    concursus/backends/      the solver backend (NGSolve)
    concursus/verification/  the verification cases
    concursus/examples/      example models
    docs/                    the manual, with reference pages written by docs/generate.py
    tests/                   pytest: verification, examples, command line, manual

After changing a setting, a shape, a command, an example or a verification case, run `python docs/generate.py`.
`tests/test_manual.py` checks the manual against the program.

Research data does not belong in this repository.

## Licence

Concursus is free software under the GNU General Public License, version 3 or later (see `LICENSE`).
You may use, change and share it. If you distribute a changed version, you must share its source
under the same licence.
