<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Example models

24 complete models that come with the program. Run one by its name with `concursus run <name> -o out/`, or copy it with `concursus new <name> -o model.yaml` and change it.

An example shows how a model is written. It is not a check of the numbers. What has been checked is in [verification cases](verification.md).

| Name | Title | Physics | Shape | Study |
|---|---|---|---|---|
| `adsorption_column` | Adsorption column of porous particles, from lab numbers | `porous_bed` | `line` | transient |
| `adsorption_jar` | Stirred jar with porous grains, from lab numbers | `porous_bed` | `line` | transient |
| `antibody_tumor` | Antibody binding in a tumour | `species` | `coated_sphere` | transient |
| `bracket_stress` | Stress in an L bracket | `solid` | `l_bracket` | stationary |
| `busbar` | Busbar heated by its current, with thermal stress | `currents`, `heat`, `solid` | shape list | stationary |
| `coated_particle` | Uptake by a coated adsorbent particle | `packed_bed` | `coated_sphere` | transient |
| `composite_cure` | Cure of a composite laminate in an oven | `state`, `heat` | `bilayer_beam` | transient |
| `cylinder_flow` | Flow past a cylinder (benchmark) | `flow` | `channel_cylinder` | stationary |
| `heat_sink` | Finned heat sink on a chip | `heat` | `finned_heat_sink` | stationary |
| `infrared_heating` | Infrared lamps heating a plastic sheet | `heat`, `surface_radiation` | shape list | transient |
| `laminate_cure_im7` | Cure of a thick carbon/epoxy laminate | `state`, `heat` | `layered_wall` | transient |
| `laser_spot_heating` | Laser spot heating a tinted plastic block | `beam`, `heat` | `cylinder_axi` | transient |
| `laser_welding` | Laser transmission welding of a clear sheet to a black one | `beam`, `heat` | shape list | transient |
| `microwave_heating` | Microwave heating of a polymer slab in front of a metal wall | `waves`, `heat` | `layered_wall` | transient |
| `natural_convection` | Natural convection of air between a warm and a cool wall | `flow`, `heat` | `rectangle` | stationary |
| `packed_column` | Adsorption column with inlet and outlet spaces | `flow`, `packed_bed` | `packed_column` | stationary then transient |
| `pin_fin_3d` | Pin-fin heat sink (3D) | `heat` | `pin_heat_sink` | stationary |
| `pipe_insulation` | Hot water in an insulated pipe | `flow`, `heat` | `pipe_with_wall` | stationary |
| `polymer_die` | Shear-thinning melt through a die, with viscous heating | `flow`, `heat` | `venturi` | stationary |
| `porous_column_2d` | Packed column of porous particles, with inlet and outlet spaces | `flow`, `porous_bed` | `packed_column` | stationary then transient |
| `solenoid` | Coil with an iron core | `magnetic` | `solenoid` | stationary |
| `t_mixer_reaction` | Two streams reacting in a microfluidic T | `flow`, `species` | `t_mixer` | stationary |
| `turbid_slab` | Laser light in a turbid slab (beam, diffuse light and heat) | `beam`, `diffuse_light`, `heat` | `line` | stationary |
| `uv_cure_coating` | UV cure of a clear acrylate coating | `beam`, `state`, `heat` | `layered_wall` | transient |

## Notes

**adsorption_column**: A fixed bed in steady flow, along its length only, so it solves in seconds. Type in what is known at the bench (column, dry mass, flow, particle size, feed) and the rest follows: bed void fraction, contact time, film coefficient (Wilson and Geankoplis 1966) and dispersion (Chung and Wen 1968). The solute crosses the liquid film, then diffuses into the pores of every particle. Amounts are in mol; with g everywhere instead of mol nothing else changes. The adsorbent constants are illustrative: fit your own with `concursus isotherm data.csv --into model.yaml`.

**adsorption_jar**: A batch test: a known mass of adsorbent in a stirred bottle, sampled over time. Type in what is known at the bench (volume, dry mass, grain size, starting concentration) and read off what is left in the liquid. The jar is well mixed, so the geometry is only a short line that carries no meaning. The solute crosses the liquid film, then diffuses into the pores and along their walls. Amounts are in mol; with ug everywhere (ug/m3 is ng/L, ug/kg) nothing else changes. The constants are illustrative: the isotherm comes from `concursus isotherm data.csv --into model.yaml`, the film coefficient from the first hour of a test.

**antibody_tumor**: An antibody diffuses from the surrounding tissue into a spherical tumour and binds reversibly to antigen there. The question is when the bound complex peaks. The constants are illustrative. The tumour is the core and the tissue is the coating of the "coated sphere" shape.

**bracket_stress**: A bracket clamped at one end and loaded at the other. The peak stress sits in the inner corner and depends strongly on its radius: `concursus sweep bracket_stress --param Rf=2[mm]:12[mm]:6`.

**busbar**: Three physics in one solve: the current through a copper bar with a notch heats it, the heat leaves by convection, and the bar expands against its clamped ends. The copper's conductivity falls as it warms, which feeds back on the current.

**coated_particle**: A porous adsorbent core inside a permeable polymer coating, dropped into a solution. The solute must cross the coating before it can load the core, which slows the uptake. Compare coating thicknesses with `concursus sweep coated_particle --param tc=5[um],25[um],100[um]`. The constants are illustrative.

**composite_cure**: A resin laminate on an aluminium tool plate, heated by oven air that follows a ramp-and-hold cycle. The cure reaction releases heat, so the middle of a thick laminate can overshoot the oven temperature. In the manner of Anandan et al. (2018), but with a generic autocatalytic rate law and illustrative constants, not the paper's fitted kinetics.

**cylinder_flow**: The Schafer-Turek 2D-1 benchmark at Reynolds number 20. Published values: drag coefficient 5.5795, lift coefficient 0.0106, pressure difference 0.1175 Pa.

**heat_sink**: Steady conduction from a heat-generating chip into an aluminium sink cooled by air. Try `concursus sweep heat_sink --param n=4,6,8,10,12 --param Hf=10[mm]:30[mm]:3` to compare fin layouts.

**infrared_heating**: Five tungsten lamps under a polished reflector heat a 2 mm sheet from above for 60 seconds. The model is the right half of the arrangement, seen along the lamps, and a mirror plane at x = 0 stands for the other half. Lamps, reflector and sheet exchange radiation in two wavelength bands, because the hot filaments shine mostly below 2.5 um, where this sheet absorbs less than it does at longer waves. What is not another surface is the room at T_room. The filaments get a fixed electrical power and find their own temperature. The properties are typical values, not measurements. The sheet is taken as opaque: all radiation stops at its surface.

**laminate_cure_im7**: After Anandan et al. (2018): a Cycom 5320-1 prepreg laminate between an aluminium tool and caul plate, heated by oven air through the manufacturer's cure cycle. Cure kinetics are the four-term model with diffusion control, heat of reaction 529.9 J/g. Solved through the thickness (1D). The constants, properties and curves come from an earlier COMSOL model of the same laminate. Its thickness was not recorded: 34 mm is the value at which the centre peak matches its 130 degC curve, so that one number is fitted and the rest are predictions. The thin consumables layer is left out. Sweep the cure temperature with `concursus sweep laminate_cure_im7 --param T_cure=110:140:7`.

**laser_spot_heating**: A diode laser beam with a Gaussian profile shines straight down on a block of polycarbonate that carries a little absorber, as in laser welding of plastics. The light is not stopped at the surface: it is absorbed over a depth of 1/mu_a = 0.33 mm (Beer-Lambert), so the heat appears inside the material, spread over that depth. Axisymmetric: r is the distance from the beam axis, the beam enters at z = L and travels towards z = 0. Values are illustrative: absorption coefficient 3 per mm (lightly pigmented thermoplastics are reported between about 1 and 10 per mm in the near infrared), 5 percent of the light reflected at the surface (refractive index near 1.58), handbook values for polycarbonate. The beam carries P_laser in total and w0 is its 1/e^2 radius, so the irradiance on the axis is 2 P_laser/(pi w0^2). Checks the model makes on itself: the absorbed power should come to 0.95 P_laser (1 - exp(-mu_a L)) less the little that falls outside the block, and the light balance says whether the mesh resolves the absorption depth. Nothing here has been compared with an outside answer. Try `concursus sweep laser_spot_heating --param mu_abs=1000,3000,10000` to see the heat move towards the surface as the plastic gets darker (refine the mesh at the top for the last one).

**laser_welding**: A near-infrared laser line passes through a clear polymer sheet, which absorbs a little of it, and is stopped by the black sheet underneath. The black sheet takes the light up within a few micrometres, so its surface is given to the beam as an opaque boundary: what arrives there becomes heat at the joint. The beam heats the model directly (heats: true), so the energy is right without a mesh that resolves those few micrometres. A cross-section of the seam in 2D, per metre of seam, with the laser on for half a second. The values are round numbers of the right order for polycarbonate and not a real process. The sheets are taken to be in perfect contact, nothing melts or flows, and light scattering in the clear sheet is left out. Nothing here has been compared with an outside answer.

**microwave_heating**: A plane microwave of 2.45 GHz falls on a 40 mm slab. An air gap separates the slab from a metal wall, which sends the wave back, so a standing wave forms and the heat comes in stripes. The width of the gap moves the stripes and changes how much the slab takes up: run the sweep to see it. The loss factor grows with temperature, so hot places absorb more. The properties are typical of a rubbery polymer, not measurements.

**natural_convection**: A closed 5 cm air gap, one side 10 K warmer than the other. Buoyancy drives a circulation that carries several times the heat that still air would conduct. The force uses the Boussinesq form.

**packed_column**: A small packed column drawn with its real end spaces and narrow ports, so the flow has to spread before it reaches the bed. Flow (Brinkman in the bed) is solved first, then the breakthrough of a solute with Langmuir uptake. The outlet curve can be compared with a plug-flow estimate. The adsorbent constants are illustrative.

**pin_fin_3d**: A 3D model. The base takes a heat flux and every other face loses heat to air.

**pipe_insulation**: Water at 380 K flows through a pipe whose wall is insulation; the outside is held at room temperature. Flow and heat are solved together, and the water's density, viscosity and conductivity follow its temperature.

**polymer_die**: A polymer melt is pushed through a converging die. Its viscosity falls with shear rate (power law) and with temperature, and the shearing itself heats the melt near the wall. Flow and heat are solved together. Illustrative constants of the order of a polyolefin melt.

**porous_column_2d**: The column of packed_column.yaml with real particles in the bed: the flow spreads from a narrow port, passes the bed, and at every point of it the solute crosses the liquid film and diffuses into the pores. Use it when the end spaces, the ports or an uneven bed matter; adsorption_column.yaml solves the same uptake along the length only, in seconds. The end spaces can stand for glass wool or a frit: give them their own permeability and eps. The adsorbent constants are illustrative.

**solenoid**: Magnetic field of a coil around a core, in an axisymmetric section. Set the core's relative permeability to 1 for an air coil; the centre field then matches the Biot-Savart formula used in the verification suite.

**t_mixer_reaction**: Reactant A enters one arm and B the other. They meet, diffuse into each other and react by two parallel routes: A + B -> C (unwanted) and A + B -> D (wanted). Creeping flow with species transport. The rate constants are illustrative. Try `concursus sweep t_mixer_reaction --param U=log:2e-5:2e-3:5` to see residence time against yield.

**turbid_slab**: A near-infrared beam enters a 10 mm slab that scatters much more than it absorbs, like soft tissue or a filled resin. The beam module carries the light that has not yet been scattered; what is scattered out of the beam becomes the source of the diffuse light, which the P1 approximation spreads through the slab. Both heat the slab, which is cooled by air on both faces. Solved through the thickness (1D), so the numbers are for a wide beam. The optical properties are round numbers of the right order for soft tissue near 800 nm, not measurements. The front face has the refractive index step of water against air (A_surf). Expect the total fluence rate just below the surface to be several times the beam's own irradiance: that build-up is what scattering does. The diffuse part is least accurate within a transport length (about 1 mm here) of the lit face.

**uv_cure_coating**: A 100 micrometre clear coat on a polycarbonate sheet under a 395 nm UV LED lamp, solved through the thickness (1D). Four things happen together. The light is absorbed by the photo-initiator (Beer-Lambert). Each absorbed photon can split an initiator molecule, so the initiator bleaches and the light reaches deeper with time. The cure rate follows the square root of the rate at which radicals are made, as for a steady radical concentration with termination in pairs. The heat of reaction and the absorbed light warm the coating, which loses heat to the sheet and the air, and a warmer coating cures a little faster. The values are illustrative, of the size found in handbooks and not measured on any resin: an acylphosphine oxide initiator at 2 percent by weight (about 63 mol/m3), molar absorptivity 400 L/(mol cm) in base 10 at 395 nm (92 m2/mol in base e), quantum yield 0.55; 4 mol of acrylate double bonds per kg at about 85 kJ/mol gives 340 kJ/kg; kcure stands for kp/sqrt(2 kt). The sheet is clear, so light that passes the coating is lost. The sheet is drawn as two layers only because the template has three. t95 is a clock that stops where the cure passes 95 percent, so its value at a depth is the time that depth took to cure (or the whole run if it never got there). If something else in the coating absorbs as well, `photons` counts those photons too: then write the initiator's own share, eps*c*photon_flux, in the two rates. Nothing here has been compared with an outside answer: the numbers show the mechanics, not a real coating. Try `concursus sweep uv_cure_coating --param I_lamp=500,1000,2000,4000`.
