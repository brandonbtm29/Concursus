GUIDE = r"""
CONCURSUS: GUIDE FOR SCRIPTS AND AI AGENTS

A model is one YAML file. The loop is: write or copy a model file, check it, run it, ask the saved
result for numbers and pictures. Add --json to any command for machine-readable output. Errors come
back in plain words on stderr with exit code 2 (1 means a verification failure, 3 that a run was
stopped before its end).

  concursus list examples                  # complete models to start from
  concursus new packed_column -o m.yaml    # copy an example (or a bare geometry template)
  concursus describe heat                  # every setting and boundary condition of a physics module
  concursus describe packed_column         # parameters, domain and boundary names of a template
  concursus check m.yaml --json            # builds shape and mesh, lists names, warns, solves nothing
  concursus run m.yaml -o out/ --set U=0.02 --json
  concursus query out/ --outputs --balance --json
  concursus query out/ --value T --at 0.01,0.02
  concursus query out/ --max T --on chip          (also --min, --average, --integral, --inflow, --line)
  concursus plot out/ --expr T -o T.png           (--animate for a GIF of a time-dependent run)
  concursus run m.yaml --keep --label "wider gap"     # keep the run in the campaign beside m.yaml
  concursus runs m.yaml --json             # the kept runs: values, outputs, status, folder
  concursus sweep m.yaml --param D=0.05:0.15:5 --param n=2,4,6 -o sweep/     # sweep/sweep.csv of outputs
  concursus sweep m.yaml --name gap_study  # a sweep saved in the model file
  concursus refine m.yaml                  # halve the mesh size twice; how much do the outputs move?
  concursus isotherm data.csv --into m.yaml                 # fit adsorption isotherms, use the best in a model
  concursus verify --fast                  # the verification suite

MODEL FILE

  name: text
  geometry:   {template: <name>, params: {...}}  or  {dim: 2, shapes: [...]}  or  {step: part.step}
  parameters: {U: "0.02[m/s]", k1: 18.2}         # your own names, usable in every expression
  materials:  {<domain>: water | {k: 0.6, rho: 1000, cp: 4180} | {base: copper, sigma: "..."}}
  physics:    [ {type: heat, domains: [...], <settings>, per_domain: {...}, initial: {...},
                 boundaries: {<boundary>: {type: ..., ...}}} , ... ]
  study:      {type: stationary}  |  {type: transient, t_end: "2[h]", n_out: 24, tol: 1e-4}  |  {type: modes, n: 6}
              |  {steps: [{type: stationary, physics: [flow]}, {type: transient, physics: [species], ...}]}
  mesh:       {h: "1[mm]", refine: {<domain or boundary>: "0.2[mm]"}}
  order:      2 (default) or 3
  solver:     {linear: auto}                     # auto (default) | direct | iterative, see LARGE 3D MODELS
  outputs:    {name: {kind: point|average|integral|max|min|inflow|formula, expr: ..., on: ..., at: [...]}}
  plots:      [{expr: T}, {kind: history}, {expr: c, animate: true}]
  sweeps:     {name: {parameters: {D: "0.05:0.15:5", n: "2,4,6"}, combine: all|paired, keep: true}}

Inside a physics entry: `initial: {T: 300}` sets starting values (needed for time-dependent runs),
`velocity: none` switches off transport by flow, `per_domain: {name: {setting: value}}` overrides a
setting in one domain. Species are listed as `species: {c: {D: 1e-9, R: "-k*c", z: 0}}`; R and z are
optional.

Outputs, one of each kind:
  T_max:  {kind: max, expr: T, on: chip}              # also min, average, integral; "on" is a domain or boundary
  T_pt:   {kind: point, expr: T, at: ["1[mm]", 0]}    # one coordinate in 1D, two in 2D, three in 3D
  heat_W: {kind: inflow, expr: T, on: left}           # what enters through a boundary where T is fixed
  dp:     {kind: average, expr: p, on: inlet}         # pressure drop when the outlet is at p = 0
  ratio:  {kind: formula, expr: "heat_W/T_max"}       # combines earlier outputs
In a 2D model that is not axisymmetric, totals are per metre of depth unless `thickness` is set.

Run `concursus check` first: it prints the exact domain and boundary names of your geometry, and
those are the only names accepted under materials, per_domain, boundaries and "on". With --json it
also returns `problems`: every fault found in the file at once, each with the path of the setting
(["physics", 0, "boundaries", "inlet", "T"]), a message and a level (error or warning).
`concursus describe heat --json` adds, for every setting, its kind and whether it may be left out.

EXPRESSIONS

Numbers may carry units in brackets: 3[mm], 25[degC], 2[mL/min], 2[h]. Everything is converted
to SI. A unit belongs to the quantity right before it, so 1/5[mm] is 1/(5 mm). Write 2[mm^2] or
(2[mm])^2, never 2[mm]^2. A unit that cannot fit its setting is refused: 25[kg] for a length, or P: 100[W] for
a flux in W/m^2. A plain number is SI and is never refused. A step in temperature is 5[K], not 5[degC].
Use ^ for powers. Available: field names (T, p, u, v, w, c, V, ...), x y z (r z in
axisymmetric models), t for time, your parameters, the geometry's dimensions, material properties
as mat.k, mat.rho ..., derived quantities listed by `describe` (speed, shear_rate, Q_joule, mises,
...), constants R_gas F_const eps0 mu0 sigma_sb g_const pi, functions sin cos exp log sqrt abs min
max if(cond, a, b) step smoothstep pw(x, x0,y0, x1,y1, ...) for a piecewise-linear table,
blackbody_below(wavelength*T) for the share of black body radiation below a wavelength, and
d(f, x) for a spatial derivative. Do not name a parameter t, x, y, z or r.

COUPLING

Physics in one file are solved together. One physics uses another's fields simply by naming
them: a viscosity written with T, a heat source Q_joule, a reaction rate with c and T. Heat and
species pick up the velocity of a flow physics on the same domains automatically (velocity: none
turns that off).

SIGN CONVENTIONS

"inflow" of a field through a boundary is what enters the model: W for T, mol/s for a species, A
for V. Where the field is fixed it is the conducted or diffused part. On any other boundary (an
outlet, a flux or exchange condition) it is the full total including what the flow carries, so it
is negative at an outlet. An "average" of c on an outlet is a plain area average. For the
flow-weighted outlet concentration divide minus the inflow by the volume flow (see packed_column).
Do not add up the inflow of several touching boundaries where the field is fixed: a corner they share
is counted in each, which can be several percent on a coarse mesh. "balance" counts it once.
For a velocity component the inflow is the force the wall exerts on the fluid, so drag on a body is minus the inflow of u on its surface. "balance" compares what enters, what is
produced and what is stored; a gap near zero means the solve conserved. A gap of a percent or
more in a flow problem usually means the mesh is too coarse for the velocity field. There is a
balance for heat, species, adsorption, currents and electrostatics, none for flow alone: check a
flow by comparing the flow rate through inlet and outlet, and with `concursus refine`.
A force from "inflow" is exact to the mesh when the surface is a body inside the flow. Where the
surface meets another boundary with a fixed velocity (a pipe wall meeting the inlet), the shared
edge is counted once and the force converges slowly: use the pressure drop there instead.

TIME-DEPENDENT RUNS

The step size is chosen automatically. `tol` (default 1e-4) is the allowed error per step relative
to the field's size, so the accumulated error is larger, typically 10 to 50 times. Halve tol and
compare if a number matters. `concursus refine` changes the mesh only, so for a time-dependent
run lower `tol` as well.

FLOWS THAT DO NOT CONVERGE

A steady flow gets harder with its speed. When Newton fails from the starting values, Concursus leaves
out the inertia, and any body force that follows a field (buoyancy), and raises them in steps to 100 %.
The log shows each step as `inertia = 43.6 %`. Nothing has to be set in the model file. If it stops on
the way, the message says how far it came: at 40 % the Reynolds number is 40 % of yours. The flow may then
have no steady state (use a transient study), or the mesh is too coarse for it.

A flow that needed steps is often badly resolved, and a coarse mesh can give a wrong answer that looks
converged. Always compare it with a finer mesh (`concursus refine`). Such a run says so under "warnings"
in the --json output of run, query and runs, in summary.json, and as "warning" in the rows of sweep and
refine. The window shows it above the pictures. An empty "warnings" list means the solver has no doubt,
not that the mesh is fine enough.

To walk up any other hard problem, name a parameter and its values. The value under `parameters` comes last:

  study: {type: stationary, ramp: {U: ["1[mm/s]", "5[mm/s]"]}}

LARGE 3D MODELS

Every Newton step solves a linear system. `solver: {linear: direct}` factorises it: exact and
robust, but in 3D its memory and time grow much faster than the model. `linear: iterative` is
flexible GMRES with one preconditioner per physics. It needs far less memory. The default, `auto`,
keeps the direct solver in 1D and 2D and for every model with a light beam. It uses the iterative
one for 3D models above about 150 000 unknowns, and for 3D models with flow already above 50 000.

  solver: {linear: iterative, tol: 1e-8, maxit: 300, memory: 16}

`tol` is how far every field's residual is reduced in one linear solve, `maxit` the iteration
limit, `memory` the GB the solver may use (it moves the size where auto changes over).
`concursus run --linear iterative` and the environment variable CONCURSUS_LINEAR override the file.
The log shows the iterations of every step. If the iterative solver does not converge, a model
below about 150 000 unknowns is solved directly instead (the log says so) and a larger one stops
with an error. It never returns an unconverged answer.
What to expect, as measured on a 4-core machine:
- Conduction, diffusion and potentials: the iteration count does not grow with the model. One
  million unknowns took 22 s and 2.7 GB. The direct solver took 33 s and 3.4 GB for 283 000.
- Solids: bulky and beam-like parts work the same way, tested to 500 000 unknowns. Thin plates and
  nearly incompressible materials converge slowly or not at all.
- Flow: a pipe bend at Reynolds number 50 with 171 000 unknowns took 35 s and 1.7 GB, against
  134 s and 4.8 GB for the direct solver. With 938 000 unknowns it took 254 s and 7.6 GB. The time grows
  with the Reynolds number: the bend took 73 s at 150, 158 s at 300 and 473 s at 600. Closed boxes with natural
  convection and time-dependent flow work as well.
- A light beam: its optical depth is still solved directly inside the iterative solver, so there is
  little to gain (75 s against 22 s at 81 000 unknowns). auto keeps the direct solver here too.
- Transport dominated by convection at element order 3, and fields that depend strongly on each
  other both ways (charged species and their potential), may not converge.

LIGHT

Light is treated as energy travelling in straight lines, not as a wave. A `beam` is absorbed along
its path (Beer-Lambert). It solves for the optical depth tau and gives these names to any
expression: I irradiance in W/m2, Q_light heat source in W/m3, P_abs all the absorbed light in
W/m3, tau_cell the optical depth across one element, and when a `wavelength` is set also photons,
the absorbed photons in mol/(m3 s), and photon_flux in mol/(m2 s).

  materials: {domain: {k: 0.2, rho: 1200, cp: 1250, mu_a: "3[1/mm]"}}
  physics:
    - {type: beam, direction: [0, -1], I0: "2000[W/m^2]", reflectance: 0.05}
    - {type: heat, Q: Q_light, boundaries: {bottom: {type: temperature, T: "25[degC]"}}}

`direction` is where the light travels, any length. `I0` is the irradiance the beam would have at
each point with nothing absorbed, so a profile is written in the coordinates across the beam. A
round Gaussian spot of power P and 1/e^2 radius w0 on the axis of an axisymmetric model is
2*P/(pi*w0^2)*exp(-2*(r/w0)^2). Check which radius a source quotes: with the 1/e radius a the same
beam is P/(pi*a^2)*exp(-(r/a)^2), and a standard deviation is w0/2. In a planar 2D model a profile
in x is a strip of light, not a spot, and totals are per metre of depth.
`absorption` is the coefficient in base e, one over the penetration depth, by default the
material's mu_a in 1/m. From a molar absorptivity in base 10 it is log(10)*eps*c, with eps in
m2/mol (1 L/(mol cm) is 0.1 m2/mol). It may depend on T or on a solved concentration.
`reflectance` is the fraction lost on entry, taken off once. `scattering` weakens the beam without
heating, and `heat_fraction` is the share of absorbed light that becomes heat. For light coming
straight in from air a clear material of refractive index n reflects ((n-1)/(n+1))^2, which can be
written as the reflectance. Light has no time
lag: in a time-dependent run it follows the other fields at once, and I0 may depend on t.

Boundaries need no conditions. Where the beam points into the model through an outside boundary it
enters at full strength, and elsewhere it leaves freely: that is `open`. A domain the beam is not
given (`domains: [...]`) is opaque and casts a shadow, because its surface is `blocked` unless you
say otherwise. Set {type: blocked} on an outside boundary for a mask, and {type: attenuated,
tau: 0.7} for light that arrives already weakened, here by a filter of transmittance exp(-0.7).
`concursus check` lists the condition each boundary gets. For two beams in one model give each a
name, `beam: uv`, and its names become tau_uv, I_uv, Q_light_uv, P_abs_uv and so on.

`heats: true` on the beam is the safest way to heat a model. The beam then puts its heat into the
temperature equation by itself, and none is lost on a coarse mesh, however strongly the material
absorbs. Leave Q_light out of the heat source, or it would count twice (that is refused). Q_light
and I can still be plotted. It needs heat transfer in every domain of the beam, one I0 and
reflectance for the whole beam, and a constant heat_fraction. With it a surface can be opaque:

  physics:
    - {type: beam, domains: [clear], direction: [0, -1], I0: "2e5[W/m^2]", heats: true,
       boundaries: {joint: {type: opaque, absorptivity: 0.95}}}
    - {type: heat, boundaries: {bottom: {type: temperature, T: "25[degC]"}}}

Light that reaches `joint` through the clear layer turns into heat there. The part not absorbed is
lost, it is not sent back. See the example laser_welding.

Rules that matter:
- Mesh. When the heat comes from Q_light, elements where the light enters must be smaller than about
  2/mu_a, or the heat is under-counted: mesh: {h: "0.5[mm]", refine: {top: "0.05[mm]"}}. `concursus check` warns when a
  fixed mu_a is too large for even the smallest element, and `query --max tau_cell --on top`
  (the lit boundary) should stay below about 2. With heats: true the total is right on any mesh, and
  only the depth over which the heat is spread depends on it.
- Gaps. Rays are straight, and light that leaves the beam's domains is gone. If it would enter
  again further on, across a notch or a gap, it comes back at full strength, which is wrong: mesh
  the gap as a domain and give it absorption 0. A beam may spread from a point (direction
  [x - x0, y - y0], with I0 falling off to match) only if that point lies outside the model. In an
  axisymmetric model the light runs along the axis or spreads from a point on it.
- Balance. `query --balance` reports tau in W: what enters and leaves with the beam and what is
  lost on the way. Unlike the other balances it is not exact on a coarse mesh. A gap there, or in
  the balance of T, means the mesh is too coarse for the absorption depth, and the gap is smaller
  than the error it points to, so keep to the mesh rule. `query --inflow tau --on top` is the
  power entering through a boundary, and `--integral P_abs` is the power absorbed.
- Edges. Next to the edge of a shadow, and where rays that entered through two faces meet, I is
  off over two to four elements. Totals are hardly affected.

Chemistry driven by light is written with the `state` physics. A bleaching initiator has
rate: "-phi*photons" while the beam has absorption: "eps*c", and a cure rate can use photons or I.
If several things absorb, photons counts them all, and one absorber's share is eps*c*photon_flux
with eps in base e. Write sqrt(max(photons, 0) + 1e-9), never sqrt(photons): the slope of a square
root at zero is infinite and the solve fails once the lamp is off. See the example
uv_cure_coating. The dose in J/m2 is {type: state, field: dose, rate: I}. The depth cured to a
critical dose Ec in a resin that does not bleach is then the point output log(dose/Ec)/mat.mu_a at
the lit surface, or in any 1D model the integral of step(dose - Ec), which is good to a fraction of
an element.

`diffuse_light` is for media that scatter light many times before absorbing it (tissue, filled
resin, powder). It solves the fluence rate G in W/m2 by the P1 approximation from mat.mu_a and
mat.mu_s, the reduced scattering coefficient, with a `source` in W/m3 and `emission: true` for
heat radiation in a hot medium. An open surface needs {type: surface}, with `emissivity` for a
grey wall or `A` for a step in refractive index (2.52 for water against air), `T_wall` for a hot
wall and `incident` for diffuse light from outside. The other conditions are fluence, flux and
mirror, which is the default. Its heat source is Q_rad. To hand a scattered beam over, give the
beam `scattering: mat.mu_s` and the diffuse light `source: "mat.mu_s*I"`. P1 is poor in thin or
weakly scattering media and within 1/(mu_a + mu_s) of a source or a surface. See the example
turbid_slab.

RADIATION BETWEEN SURFACES AND INFRARED LAMPS

A surface that radiates to a large room needs only the heat condition {type: radiation, emissivity,
T_amb}. When hot surfaces see each other (lamps, ovens, furnace walls, shields), add
`surface_radiation`. It works out what each surface sees, shadows included, and solves the exchange
together with the heat equation. The space between the bodies is left empty, or meshed as a gas:

  physics:
    - {type: heat, boundaries: {core: {type: temperature, T: 1000}}}
    - type: surface_radiation
      T_amb: "25[degC]"
      boundaries:
        rod_side:  {type: surface, emissivity: 0.8}
        wall_side: {type: surface, emissivity: "0.4 + 2e-4*T"}

- Planar 2D models only. Everything is taken as very long in the third direction, so the ends of real
  lamps are not in the model, and totals are per metre.
- Closed or open. T_amb is the temperature of whatever is seen past the listed surfaces. Leave it out
  only for a closed cavity: if part of the view escapes, the solve stops and says from which surface.
- Bodies hide what is behind them, also with a surface that is not listed. Such a surface counts as
  part of the surroundings.
- Meshed gas. If the space between the bodies is a domain, give the opaque bodies as `domains`,
  because radiation starts at their side of the interface.
- `mirror_x: 0` or `mirror_y: 0` completes a model that is one half of a symmetric arrangement.
- Polished metal. Surfaces reflect evenly in all directions unless `specular` gives the share that is
  reflected as from a mirror: {type: surface, emissivity: 0.26, specular: 0.6} keeps 0.26, mirrors
  0.60 and scatters the other 0.14. It is a plain number. Flat mirrors are exact on any mesh. For a
  curved one that focuses, mesh the mirror and what it shines on finely, and check with a finer mesh.
- Names for outputs on a listed boundary: q_rad the net heat radiated away in W/m2 (negative where
  the surface is heated), G_rad what arrives, J_rad what leaves.
- Mesh. Each boundary element has one value of G, so refine surfaces that see a strong contrast, such
  as a sheet close under a lamp. More than about 1500 radiating elements become slow.

Wavelength. Most plastics absorb long infrared waves better than the short ones of a hot filament.
Split the spectrum into bands, one entry per band with its own emissivities and a tag:

    - {type: surface_radiation, tag: short, below: "2.5[um]", T_amb: 298, boundaries: {...}}
    - {type: surface_radiation, tag: long, above: "2.5[um]", T_amb: 298, boundaries: {...}}

The names are then q_rad_short, q_rad_long and so on. `concursus check` warns when the bands on a
surface overlap or leave a gap. Surfaces are opaque here: a sheet that lets radiation in needs a beam
per band instead, with I0 times blackbody_below(2.5[um]*T_lamp) as its short part. See the example
infrared_heating, where lamps of fixed electrical power find their own temperature.

RADIO-FREQUENCY HEATING

A lossy polymer between electrodes at some tens of MHz heats up inside. Give `electrostatics` a
`frequency` and the material its loss factor eps_loss (eps_r times the loss tangent, at that
frequency), and the heat source averaged over a cycle is Q_dielectric:

  materials: {domain: {k: 0.25, rho: 1200, cp: 1500, eps_r: 3.2, eps_loss: "0.08*(1 + 0.01*(T-300))"}}
  physics:
    - {type: electrostatics, frequency: "27.12[MHz]", boundaries: {left: {type: ground},
       right: {type: potential, V: "3[kV]"}}}
    - {type: heat, Q: Q_dielectric}

Voltages are peak values unless `voltage: rms`. This is for models much smaller than a wavelength
(11 m in air at 27 MHz) with eps_loss well below eps_r; `concursus check` warns when either fails.
At microwave frequencies it does not apply: see the next section. If the loss rises with temperature the slab can run
away: no steady state exists above a certain voltage, and the steady solve then fails.

MICROWAVES AND THIN FILMS

When a part is not small against the wavelength, the wave runs through it, is sent back by the far side
and forms stripes of heat, and a film as thin as the wavelength of light shows interference. `waves`
solves this for flat layers in a 1D model, lit at any angle:

  geometry: {template: layered_wall, params: {L1: "40[mm]", L2: "20[mm]", L3: 0}}
  materials: {layer1: {k: 0.25, eps_r: 3.5, eps_loss: "0.15*exp((T-298)/80)"}, layer2: {eps_r: 1, eps_loss: 0}}
  physics:
    - type: waves
      frequency: "2.45[GHz]"
      boundaries:
        left: {type: incident, I0: "10[kW/m^2]"}
        right: {type: conductor}
    - {type: heat, domains: [layer1], Q: Q_wave}

- Layers. `layered_wall` takes up to eight, L1 to L8, and leaves out those of thickness 0.
- Material. Give eps_r and eps_loss at the frequency in use, not the static values, or for light set
  n: mat.n and kappa: mat.kappa, the refractive index and its imaginary part. An absorption
  coefficient mu in base e is 4*pi*kappa/wavelength. All of them may depend on T.
- Boundaries. {type: incident, I0, n} lets a wave in from a clear medium of index n. {type: open, n,
  kappa} lets it out into an endless medium, and is what an end does unless told otherwise, with air
  outside. `conductor` is a metal wall and `symmetry` the middle of a stack lit alike from both sides.
- Angle and polarisation. angle: "30[deg]" is measured in the medium the wave comes from. I0 is measured
  across the wave, so the surface gets I0*cos(angle). TE has the electric field along the layers, TM the
  magnetic one. Unpolarised light is two entries, one TE and one TM with half of I0 each and a `tag` of
  their own, and the heat source is then Q_wave_<tag> of both added up.
- Outputs. {kind: average, expr: wave_out, on: left} is the reflected share of the incoming power where the
  wave comes in, and the transmitted share at the far side. E_amp is the peak electric field, S_wave the
  net power flow along x.
- Mesh. Leave the element size out: the layers then get twelve elements per wavelength of order 3.
  `concursus check` warns when a size you set is too coarse.
- One frequency and flat, parallel faces. A clear plate hundreds of wavelengths thick gives stripes that no
  real lamp shows: take such a substrate as the medium outside, or use `beam`, which leaves interference
  out. Once a slab is about five absorption depths thick the two agree within about 1 %.
- With a loss factor that grows with T a slab can run away, and then no steady state exists.

See the example microwave_heating, whose sweep moves the slab away from a metal wall.

ADSORPTION COLUMNS

Start from one of four examples. `adsorption_jar` is a batch test: a mass of adsorbent in a stirred
bottle, with what is left in the liquid over time. `adsorption_column` takes what is known at the bench (column size,
dry mass, flow, particle size, feed), solves along the length only and needs seconds.
`porous_column_2d` adds the ports, the end spaces and the flow through them. `packed_column` is the
same column with the simpler uptake law.

`porous_bed` follows the solute from the liquid through the film around each particle (k_f), into its
pores (D_p) and along their walls (D_s), with local equilibrium between pore liquid and wall.
`packed_bed` lumps all of that into one rate k toward equilibrium, k (q* - q). Use `porous_bed` when
particle size or diffusivity is known or is the question, `packed_bed` when k was fitted.

  physics:
    - {type: porous_bed, solute: c, velocity: [u_sup], eps: 0.4, D_L: "1e-7", R_p: "0.15[mm]", rho_p: 800,
       eps_p: 0.6, D_p: "1.2e-10", D_s: 0, k_f: "1.5e-5", isotherm: langmuir, qm: 0.4, b: 8,
       initial: {c: 0}, boundaries: {left: {type: inflow, c_in: c_feed}}}

- Definitions. The velocity is superficial (flow over the empty cross section). rho_p is dry mass per
  volume of particle, so the void fraction is 1 - mass/(rho_p*bed volume). D_p is per area of
  particle: porosity * liquid diffusivity / tortuosity (programs that divide by the pore area, such
  as CADET, use D_p/eps_p). D_s acts on the gradient of q.
- Isotherms: linear (KH), langmuir (qm, b), freundlich (Kf, nf, q = Kf c^nf), sips (qm, b, m), toth
  (qm, b, m), redlich_peterson (qm, b, m), dual_langmuir (qm, b, qm2, b2), or custom with q_star. `concursus
  describe porous_bed` gives the formulas. c is in mol/m3 and q in mol/kg, or g/m3 and g/kg throughout.
- Several solutes: one porous_bed each, with the same eps, R_p, rho_p and n_r. They compete when
  each has isotherm: custom and a q_star that names the others, such as "qa*ba*a/(1 + ba*a + bb*b)".
  Freundlich with one exponent n: "Ka*a*((a + r*b)^2 + tiny^2)^((n - 1)/2)" and "Kb*b*(...)", r = Kb/Ka,
  tiny about 1e-4 of the feed. Without the square the sum can dip below zero and the time step collapses.
- Points along the radius. n_r is 5 by default, good to about 0.001 of the feed for moderate
  isotherms. A steep one makes a sharp front inside the particle: with b*c0 = 50 five points were off by
  up to 0.014 and ten by 0.003. Raise n_r to 10 and compare. The first hundredth of the uptake in a
  batch test needs more points as well.
- A jar instead of a column (example adsorption_jar): velocity: none, eps the liquid fraction of the
  volume, any small line as the geometry, and initial: {c: c0}. The result is the uptake curve of a well
  stirred batch test. Once nothing moves any more, the balance divides rounding by rounding and its gap
  means nothing: compare the loading with what the liquid has lost.
- Washing out: cp_start sets the liquid in the pores at the start, with the loading in equilibrium.
- Open liquid: particles_in: bed leaves the end spaces empty. Glass wool or a frit is a domain
  without particles with its own eps, and its own permeability in the flow physics.
- A coated particle: a thin coat that takes up nothing is a resistance in series with the film,
  1/k_f = 1/k_film + thickness/D_coat, with D_coat the permeability of the coat (diffusivity times
  partition). This is an estimate and has not been verified against a coated particle.
- Names for outputs: q_c is the loading averaged over the particle, cp_c the same for the pore
  liquid, held_c everything held per volume of bed, and q_c_1 ... q_c_s and cp_c_1 ... cp_c_s the values
  at the points from the centre to the surface.

FITTING ISOTHERMS

  concursus isotherm data.csv -o fit/                       # table on screen, isotherms.json, .csv and a plot
  concursus isotherm data.csv --only sample=A --forms langmuir,freundlich --json
  concursus isotherm data.csv --into m.yaml --molar-mass 414   # write the best one into a model, in mol

The table is a CSV with units in the headings: either Ce [ug/L] and q [mg/g], or C0, Ce, V and m of each
jar, such as C0 [mg/L], Ce [mg/L], V [mL], m [mg]. Give the jars when you can: q is then not a second
measurement but follows from Ce, and the fit takes the error where it is, in Ce. Repeats are separate
rows. Errors are taken as the same percentage everywhere. `--errors absolute` takes them as the same
amount, and a column sd gives them one by one.

The seven isotherms are ranked by AICc, which charges for every extra constant. Within 2 of the best
the data cannot tell them apart, and up to 7 they are not ruled out. With few samples that charge alone
can put a form far down the list; when it follows the samples as well as the first one does, the text
says that it is not ruled out either. The text says all this in words, how far
apart the candidates are inside and outside the measured range, and whether the choice turns on
the assumption about the errors. The 95 % intervals follow the actual shape of the misfit, so they may be lopsided or have no
upper end: "no limit" on qm means that the data never came near saturation, and then the capacity is
not a result. Read the ranking as a statement about these samples only. It does not test the
measurement itself: samples not yet at equilibrium give a curve that fits well and is wrong.

POLYMERS: CREEP, RELAXATION, NEARLY INCOMPRESSIBLE PARTS

- Poisson's ratio above about 0.48 (rubber, gels): set incompressible: true on the solid. Without it the
  displacement is right and the stress is not.
- Creep and relaxation: relax_g: [0.25, 0.25] and relax_tau: ["1[min]", "1[h]"] are the shares of the shear stiffness
  that go and their relaxation times. E and nu are then those of a sudden load. This needs a time-dependent study.
  Ask for times over many decades (times: ["1[s]", "1[min]", "1[h]"]); the steps adjust by themselves.
- Temperature: shift: wlf with T_shift, C1, C2, or arrhenius with T_shift, Ea, or custom with aT.
- Small strains only, a few percent: relaxation and incompressible do not go together with large: true.
- Constants from measurements:

  concursus relaxation dma.csv --nu 0.38 -o fit/                   # table on screen, JSON, CSV and a plot
  concursus relaxation dma.csv --nu 0.38 --ref 100[degC] --into m.yaml --domain coating

The table needs f [Hz], E' [MPa], E'' [MPa] (DMA) or t [s], E [MPa] (stress relaxation), and T [degC] for
several temperatures. G in place of E means shear. Read the sentences below the table: they say when storage
and loss modulus contradict each other, when a shift is only a guess, and which times the data cover.

SWEEPS

A sweep runs the model once for each row of values. Any parameter, geometry dimension or dotted
setting (mesh.h, physics.0.k) can be swept, and each run rebuilds the shape and the mesh. Values are
written as first:last:count (0.05:0.15:5), log:first:last:count, or a list (2,4,6). They may carry
units: 10[mm],20[mm].

  concursus sweep m.yaml --param D=0.05:0.15:5 --param n=2,4,6 -o sweep/
  concursus sweep m.yaml --param U=0.1,0.2,0.4 --param L=1,2,3 --combine paired
  concursus sweep m.yaml --param D=1,2 --dry-run          # list the runs, solve nothing

There are two ways to combine the lists. `--combine all` (the default) runs every combination:
5 values of D and 3 of n make 15 runs. `--combine paired` takes the lists together row by row: the
first run uses the first value of each, the second run the second, and so on. Paired lists must be
equally long, and three lists of 3 make 3 runs. Use paired for chosen combinations, such as a
flow rate that goes with each length.

The table of values and named outputs is written to sweep.csv in the output folder (-o, by default
<model>_sweep/). A run that fails gets its message in the column 'error' and the sweep carries on.

A sweep can live in the model file, so that it can be run again by name:

  concursus sweep m.yaml --param U=0.1,0.2 --param L=1,2 --combine paired --save-as flow_and_length
  concursus sweep m.yaml --name flow_and_length

--save-as writes the section below into the file and leaves your comments alone. You can also
write it by hand. `keep: true` keeps every run's full result in the campaign (the same as --keep).

  sweeps:
    flow_and_length:
      parameters: {U: "0.1,0.2", L: "1,2"}
      combine: paired
      keep: true

THE CAMPAIGN OF RUNS

`concursus run m.yaml -o out/` saves one result folder where you say. `--keep` stores the run in
the campaign instead: the folder m.runs/ beside m.yaml, one numbered folder per run, such as
m.runs/0007-wider-gap/. Each is a normal result folder, so query and plot work on it, plus a
run.json with the label, the start time, the seconds it took, the status (running, done, stopped or
failed), what the solver warns of, the values changed with --set, the sweep it belongs to, the last value of every named
output, and a short hash of the model text that was run.

  concursus run m.yaml --keep --label "wider gap" --set gap=2[mm]
  concursus sweep m.yaml --name flow_and_length          # with keep: true every run is kept
  concursus runs m.yaml                    # one line per run
  concursus runs m.yaml --json             # everything in run.json, and the folder of each run
  concursus runs m.yaml --table -o runs.csv              # one flat row per run: edits, values, outputs
  concursus runs m.yaml --table --sweep flow_and_length  # only the runs of one saved sweep
  concursus runs m.yaml --rename 7 "baseline"
  concursus runs m.yaml --delete 3         # removes the folder for good
  concursus query m.runs/0007-baseline --outputs --json

A kept run writes pictures only for --plot. Draw others later with `concursus plot <run folder>`.
The desktop window lists the same campaign under Results. Nothing else is stored anywhere: delete
m.runs/ and the campaign is gone, copy it with the model file and it comes along.

RUNNING THIS FROM ANOTHER PROGRAM

With --progress, run, sweep and refine print lines that start with @ between the ordinary ones:

  @progress 0.4250 t = 1.7 s of 4 s        # a fraction from 0 to 1 that never goes backwards
  @run m.runs/0007-wider-gap done          # after each kept run: its folder, then done, stopped or failed

`run --progress` always ends with one @run line. Its folder is empty when nothing was saved.
To stop a run and keep what it has so far, send Ctrl-C or a terminate signal, or with --progress
write the line `stop` to its stdin (that works on every system). A time-dependent run is then
saved up to the last stored time with status stopped, and the exit code is 3.

WHAT TO TRUST

`concursus verify` lists what has been compared with known answers. An example model running
without error is not such a comparison. For a new model, run `concursus refine` and look at the
balance before believing a number.
"""
