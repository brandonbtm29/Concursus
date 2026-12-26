<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Verification cases

The 134 cases of `concursus verify`, each a model solved and compared with a known answer. A case marked slow is left out by `--fast`. `concursus verify <name> --detail` prints every number of one case. What none of them covers is in the chapter [What has been checked](../verification.md).

None of these answers is a measurement. There are three kinds:

- **exact** (113 cases): a formula or series that solves the same equations
- **benchmark** (11 cases): numbers published for a test problem
- **program** (10 cases): another program, or the same equations solved in a separate way

The numbers in the last column are the [sources](#sources) below the table.

| Name | What is solved | Physics | Kind | Compared with | Sources |
|---|---|---|---|---|---|
| `kohlrausch` | Bar heated by its own current | `currents`, `heat` | exact | Constant properties: T_max - T0 = sigma V^2/(8 k). With sigma = s0/(1 + a (T - T0)): theta + a theta^2/2 = s0 V^2/(8 k) (Kohlrausch) | 1, 2 |
| `coax_capacitance` | Capacitance of a coaxial cable | `electrostatics` | exact | C per length = 2 pi eps0 eps_r / ln(b/a) | 3 |
| `wire_field` | Magnetic field of a straight wire | `magnetic` | exact | Ampere: B = mu0 I r/(2 pi R^2) inside, mu0 I/(2 pi r) outside | 3 |
| `solenoid_field` | Field at the centre of a thick coil | `magnetic` | exact | Biot-Savart for a finite coil: B = mu0 J (L/2) ln((Ro + sqrt(Ro^2 + L^2/4))/(Ri + sqrt(Ri^2 + L^2/4))) | 4 |
| `rf_heating` | Radio-frequency heating of a lossy slab between electrodes | `electrostatics`, `heat` | exact | Q = omega eps0 eps'' E_rms^2 averaged over a cycle. Slab with faces held cold: rise Q L^2/(8 k). Loss that grows with temperature, eps'' = e0 (1 + b theta): theta = (cos(m (x - L/2))/cos(m L/2) - 1)/b, m^2 = b Q0/k. Two layers in series from the complex voltage divider; coaxial cable from E = V/(r ln(b/a)) | 5 |
| `poiseuille_plane` | Flow between parallel plates | `flow` | exact | dp = 12 mu L U / H^2, u_max = 1.5 U | 6, 7 |
| `poiseuille_pipe` | Flow in a round pipe, driven by pressure | `flow` | exact | Hagen-Poiseuille: Q = pi R^4 dp / (8 mu L) | 6, 7 |
| `cylinder_benchmark` | Flow past a cylinder at Re = 20 | `flow` | benchmark | Schafer and Turek (1996) benchmark 2D-1; reference values from Nabh / FeatFlow: cd = 5.57953523384, cl = 0.010618948146, dp = 0.11752016697 | 8, 9, 10 |
| `brinkman_channel` | Channel filled with a porous medium | `flow` | exact | Brinkman: u = (K/mu)(dp/L)(1 - cosh((y - H/2)/sqrt(K)) / cosh(H/(2 sqrt(K)))) | 11 |
| `power_law_pipe` | Shear-thinning fluid in a pipe | `flow` | exact | Power law: Q = pi n/(3n+1) (dp/(2 K L))^(1/n) R^((3n+1)/n) | 12 |
| `cavity` | Natural convection in a heated square cavity | `flow`, `heat` | benchmark | Hortmann, Peric and Scheuerer (1990), air (Pr 0.71): Nu = 2.245 at Ra 1e4 and 4.522 at Ra 1e5 (de Vahl Davis 1983 gave 2.243 and 4.519) | 13, 14 |
| `cavity_strong` | Strong natural convection in a heated square cavity | `flow`, `heat` | benchmark | Hortmann, Peric and Scheuerer (1990), air (Pr 0.71): Nu = 8.825 at Ra 1e6 | 13 |
| `duct_3d` | Flow in a square duct (3D) | `flow` | exact | Series solution: Q = 0.0351443 a^4 dp / (mu L) | 15 |
| `darcy_radial` | Radial flow through a porous ring | `darcy` | exact | Q = 2 pi kappa dp H / (mu ln(Ro/Ri)) | 16 |
| `wall_composite` | Three-layer wall with a convective side | `heat` | exact | Series thermal resistances, q = dT / (sum L/k + 1/h) | 17 |
| `cylinder_conduction` | Conduction through a pipe wall, planar and axisymmetric | `heat` | exact | Q per length = 2 pi k dT / ln(Ro/Ri) | 18, 17 |
| `erfc_heating` | Sudden heating of a thick slab | `heat` | exact | T = Ts + (Ti - Ts) erf(x / (2 sqrt(alpha t))) (Carslaw and Jaeger) | 18 |
| `graetz_isothermal` | Developed pipe flow, wall at fixed temperature | `heat` | exact | Graetz problem: Nu = 3.6568 far downstream | 19 |
| `graetz_flux` | Developed pipe flow, wall with fixed heat flux | `heat` | exact | Nu = 48/11 far downstream; energy balance on the fluid | 19 |
| `slab_radiation` | Slab cooled by radiation | `heat` | exact | k (T1 - Ts)/L = eps sigma (Ts^4 - Ta^4), solved by root finding | 17 |
| `mms_heat` | Nonlinear conduction with a made-up exact solution | `heat` | exact | Method of manufactured solutions; error must fall at the element's design rate | 20 |
| `sphere_generation_3d` | Heat-generating sphere in 3D | `heat` | exact | T(centre) - T(surface) = Q R^2 / (6 k) | 18, 17 |
| `lame_cylinder` | Thick-walled cylinder under internal pressure | `solid` | exact | Lame: hoop stress at the bore = p (Ro^2 + Ri^2)/(Ro^2 - Ri^2); plane strain radial displacement | 21 |
| `kirsch` | Stress concentration at a hole in a wide plate | `solid` | exact | Kirsch (1898): peak stress = 3 x applied in an infinite plate. The plate here is 100 hole radii wide. | 21 |
| `cantilever` | End-loaded cantilever | `solid` | exact | Timoshenko beam: tip deflection = P L^3/(3 E I) + P L/(kappa G A), kappa = 5/6 | 21, 22 |
| `bimetal` | Two-layer strip bending when heated | `solid` | exact | Timoshenko (1925) bimetal curvature | 23 |
| `thermal_cylinder` | Thermal stress in a pipe wall with a temperature drop | `heat`, `solid` | exact | Timoshenko and Goodier: hoop stress at the bore = E alpha dT/(2 (1-nu) ln(b/a)) (1 - 2 b^2/(b^2-a^2) ln(b/a)) | 21 |
| `large_cantilever` | Cantilever bent far beyond small deflections | `solid` | benchmark | Elastica (Mattiasson 1981): at P L^2/(E I) = 4 the tip moves 0.66996 L sideways and 0.32894 L back | 24 |
| `cantilever_modes` | Vibration frequencies of a cantilever | `solid` | exact | Euler-Bernoulli: f = (beta L)^2/(2 pi L^2) sqrt(E I/(rho A)), beta L = 1.8751, 4.6941, 7.8548 | 25 |
| `bar_3d` | Bar pulled in 3D | `solid` | exact | Uniform stress: elongation = F L/(E A), sides contract by nu x strain | 21 |
| `thiele_sphere` | First-order reaction in a porous sphere | `species` | exact | Effectiveness factor = 3/phi^2 (phi coth(phi) - 1); centre c/c0 = phi / sinh(phi) | 26, 6 |
| `ogata_banks` | Front moving through a column with dispersion | `species` | exact | Ogata and Banks (1961): c/c0 = 0.5 [erfc((x - vt)/(2 sqrt(Dt))) + exp(vx/D) erfc((x + vt)/(2 sqrt(Dt)))] | 27 |
| `taylor_aris` slow | Spreading of a pulse in pipe flow | `species` | exact | Taylor (1953), Aris (1956): D_eff = D (1 + Pe^2/48), Pe = U R / D | 28, 29 |
| `prater` | Exothermic reaction in a catalyst pellet | `species`, `heat` | exact | Prater (1958): T - Ts = (-dH) D (cs - c) / k at every point, for any rate law | 30 |
| `double_layer` | Electric double layer at a charged wall | `species`, `electrostatics` | exact | Gouy-Chapman: tanh(F psi/4RT) = tanh(F psi0/4RT) exp(-kappa x); charge = sqrt(8 eps R T c0) sinh(F psi0/2RT) | 31, 32 |
| `linear_ldf_column` | Breakthrough of a column, linear isotherm | `packed_bed` | exact | Anzelius (1926) / Hougen-Marshall J function for linear driving force uptake, no dispersion | 33, 34 |
| `langmuir_column` | Breakthrough of a column, Langmuir isotherm | `packed_bed` | exact | Constant-pattern front for linear driving force uptake: k (1-R)(t2 - t1) = R ln(phi2/phi1) + ln((1-phi1)/(1-phi2)), R = 1/(1 + b c0); mid-point at the stoichiometric time | 35, 36 |
| `frank_kamenetskii` | Self-heating slab (nonlinear source) | `pde` | exact | Frank-Kamenetskii: theta'' + delta exp(theta) = 0 has centre value theta_m when delta = 2 exp(-theta_m) arccosh(exp(theta_m/2))^2 | 37 |
| `adiabatic_cure` | Runaway cure of a resin without heat loss | `state`, `heat` | program | Same rate law integrated as an ordinary differential equation (SciPy, tolerance 1e-10) | 38, 39 |
| `adsorption_heat` | Heat released by adsorption in a closed, insulated bed | `packed_bed`, `heat` | exact | Energy balance: temperature rise = (-dH) rho_b q_end / (rho cp), with q_end from the mass balance | 34 |
| `heat_anisotropic` | Wall that conducts differently along and across | `heat` | exact | Heat flow = k_x dT H/W along x and k_y dT W/H along y | 18 |
| `heat_coated_sphere` | Heat-generating sphere with a coating | `heat` | exact | Centre rise = Q Rc^2/(6 kc) + Q Rc^3/(3 ks) (1/Rc - 1/Ro) | 18, 17 |
| `heat_convection_2d_axi` | Heated rod that loses heat by convection or by radiation | `heat` | exact | Axis rise = Q R/(2 h) + Q R^2/(4 k). By radiation: eps sigma (Tw^4 - Ta^4) = Q R/2 | 17 |
| `heat_thickness_area` | Depth of a 2D model and area of a 1D model | `heat` | exact | Totals grow with the depth and the area: 2 pi k dT d/ln(Ro/Ri) and k A dT/L | 17 |
| `heat_transient_convection` | Slab cooling by convection | `heat` | exact | Series over the roots of z tan z = h L/k: sum of 4 sin z/(2 z + sin 2z) exp(-z^2 Fo) cos(z x/L) | 18, 17 |
| `heat_viscous_couette` | Heat from friction between sliding plates | `flow`, `heat` | exact | Middle speed = U/2, middle rise = mu U^2/(8 k) | 6 |
| `species_danckwerts_reactor` | Reaction along a tube with dispersion | `species` | exact | c_out/c0 = 4 a exp(Pe/2)/((1+a)^2 exp(a Pe/2) - (1-a)^2 exp(-a Pe/2)), a = sqrt(1 + 4 Da/Pe), for closed ends | 40, 41 |
| `species_flux_and_transfer` | Diffusion with a given flux, and through a film | `species` | exact | c = N L/D at the fed wall. With a film in series: N = c0/(L/D + 1/k) | 42, 6 |
| `species_two_species_reaction` | A turns into B while both diffuse | `species` | exact | A at the closed end = A0/cosh(L sqrt(k/D)), and A + B = A0 everywhere | 26, 6 |
| `darcy_drives_species` | Reacting solute carried by flow through a porous body | `darcy`, `species` | exact | The same as species_danckwerts_reactor, with the speed kappa dp/(mu L) from Darcy's law | 40, 41 |
| `darcy_gravity_and_sources` | Porous flow under gravity, with inflow and with a source | `darcy` | exact | p = rho g H, U mu L/kappa and Qm mu L^2/(8 kappa) | 16 |
| `flow_hydrostatic` | Water at rest under gravity | `flow` | exact | Pressure difference = rho g H, speed = 0 | 7 |
| `flow_inlet_axi_and_3d` | Developed inlet of a round pipe, axisymmetric and 3D | `flow` | exact | Hagen-Poiseuille: dp = 8 mu L U/R^2 | 6, 7 |
| `flow_radial_source` | Flow outward from a cylinder | `flow` | exact | u = U Ri/r, and Bernoulli's pressure rise | 7 |
| `flow_startup` | Start of flow between plates | `flow` | exact | Steady parabola minus the series 4 G H^2/(mu (n pi)^3) sin(n pi y/H) exp(-(n pi)^2 nu t/H^2) over odd n | 7 |
| `flow_taylor_couette` | Flow between a turning and a still cylinder | `flow` | exact | Speed = A r + B/r, pressure from dp/dr = rho u^2/r | 6, 7 |
| `solid_3d_bending` | End-loaded cantilever in 3D | `solid` | exact | Timoshenko beam: P L^3/(3 E I) + P L/(kappa G A), kappa = 5/6. Bending stress = M y/I | 21, 22 |
| `solid_axial_modes` | Bar vibrating along its length | `solid` | exact | f = sqrt(E/rho)/(4 L) | 25 |
| `solid_constrained_thermal_and_swelling` | Heated or swelling bar held at its ends | `solid` | exact | -E alpha dT in plane stress, -E alpha dT/(1 - nu) in plane strain. Free swelling: e0 L | 43, 21 |
| `solid_large_with_poisson` | Block stretched by 30 % | `solid` | exact | St. Venant-Kirchhoff in plane strain: S = lambda tr(E) + 2 G E, with the sides free | 44 |
| `solid_pure_shear` | Square in pure shear | `solid` | exact | Stress = G gamma, von Mises stress = sqrt(3) G gamma | 21 |
| `solid_self_weight` | Column under its own weight | `solid` | exact | Settling = rho g H^2/(2 E), stress at the base = -rho g H | 21 |
| `solid_spring_and_displacement` | Block on springs, and block pulled to a given length | `solid` | exact | Traction/stiffness. E d/L in plane stress, E d/(L (1 - nu^2)) in plane strain | 21 |
| `bed_freundlich_and_dispersion` slow | Columns: Freundlich isotherm, and fast uptake with dispersion | `packed_bed` | exact | Mass balance: mean breakthrough time = L (eps + rho q0/c0)/u. Fast uptake: front in a dispersing column with a flux inlet by van Genuchten and Alves | 35, 45 |
| `currents_bc_and_2d` | Current through a bar and a ring, with its heat | `currents` | exact | V = J L/sigma, I = 2 pi sigma V/ln(Ro/Ri), rise of the insulated inner wall = sigma V^2/(2 k) | 2, 17 |
| `es_layers_and_charge` | Insulating layers between plates, and a charged surface | `electrostatics` | exact | Charge = eps0 V/sum(L/eps_r), V = s L/eps | 3 |
| `magnetic_material_and_eddy` | Wire in a magnetic medium, eddy currents, current sheet | `magnetic` | exact | Ampere: B = mu0 mu_r I/(2 pi r). Diffusion into a conductor: A = A0 erfc(x/(2 sqrt(t/(mu sigma)))). Sheet: B = mu0 Js | 3, 4 |
| `pde_transient_convection` | General equation set up as a moving front | `pde` | exact | The Ogata and Banks front with v = b/da and D/da | 27, 45 |
| `conjugate_pipe` slow | Pipe with a solid wall heated from outside | `flow`, `heat` | exact | Nu = 48/11, drop across the wall = q R ln(Ro/R)/k, rise from the energy balance | 19, 17 |
| `nernst_planck_drift` | Ion in a uniform electric field | `species` | exact | c = 1 - (exp(P x/L) - 1)/(exp(P) - 1), P = F V/(R T) | 46 |
| `solved_flow_graetz_species` | Solute taken up by the wall of a pipe, with solved flow | `flow`, `species` | exact | Sh = 3.6568 far downstream | 19 |
| `time_dependent_bc_and_piecewise` | Surface heated steadily hotter, and heat in one half only | `heat` | exact | Rise = b t ((1 + 2 e^2) erfc(e) - 2 e exp(-e^2)/sqrt(pi)), e = x/(2 sqrt(alpha t)). Half-heated slab: Q L^2/(16 k) | 18 |
| `units` | Units |  | exact | Definitions of the units | 47 |
| `bed_freundlich_feed` slow | Breakthrough of a column, Freundlich isotherm | `packed_bed` | exact | Constant-pattern front for linear driving force uptake: dt = dphi/(k (phi^n - phi)), by quadrature | 35, 34 |
| `beam_slab` | Beam through a slab and through three layers | `beam` | exact | Beer-Lambert law: I = (1 - R) I0 exp(-sum mu_i d_i); absorbed in a layer = I in - I out | 48 |
| `beam_oblique` | Beam crossing a block at an angle, in 2D and 3D | `beam` | exact | tau = mu x (path length from the face where the ray entered). Absorbed power by numerical integration: in 2D of mu I0 exp(-tau) over the block, in 3D of I0 \|e.n\| (1 - exp(-mu chord)) over the lit faces | 48 |
| `beam_gaussian_axi` | Gaussian beam along the axis of a cylinder | `beam` | exact | Power of a Gaussian inside radius R: I00 (pi w0^2 / 2)(1 - exp(-2 R^2/w0^2)); absorbed fraction 1 - exp(-mu L); with mu varying in r and z, tau = integral of mu along the ray | 48, 49 |
| `beam_point_source` | Light spreading from a line source and from a point source | `beam` | exact | Inverse-distance and inverse-square spreading with absorption: I = P exp(-mu (r - Ri))/(2 pi r) per length in 2D, I = P exp(-mu (rho - Ri))/(4 pi rho^2) in 3D; absorbed = P (1 - exp(-mu (Ro - Ri))) | 48, 50 |
| `beam_heating_steady` | Slab heated by the light it absorbs | `beam`, `heat` | exact | k T'' = -mu I exp(-mu x) integrated twice, with convection on the lit face and a fixed temperature on the other; the heat out of the two faces equals the light absorbed | 48, 18 |
| `beam_heating_transient` | Thick solid heated by a beam absorbed over a depth | `beam`, `heat` | exact | Half-space with an insulated surface heated at the rate mu I exp(-mu z): Carslaw and Jaeger, Conduction of Heat in Solids, 2nd ed. (1959), p. 80, eq. (13) (page and equation from K. D. Cole's index of the book; the book itself was not seen). T = (I/k)[2 s ierfc(u) - exp(-mu z)/mu + (exp(mu^2 s^2 - mu z) erfc(mu s - u) + exp(mu^2 s^2 + mu z) erfc(mu s + u))/(2 mu)], s = sqrt(kappa t), u = z/(2 s). Confirmed against the Green's function integral and against eqs. (34) and (35) of arXiv:2610.27274. Strong absorption tends to the surface-flux result 2 I sqrt(kappa t/pi)/k | 18, 51 |
| `beam_gaussian_spot` | Steady hot spot under a Gaussian beam on a thick solid | `beam`, `heat` | exact | Lax, J. Appl. Phys. 48, 3919 (1977), eqs. (1.3) and (3.10), checked against the paper's Table I: centre rise = P/(2 pi k a) N, N = W int_0^inf exp(-s^2/4)/(W + s) ds, W = mu a, for irradiance P/(pi a^2) exp(-r^2/a^2), a being the radius where the irradiance is 1/e of its peak. N tends to sqrt(pi) for surface absorption, giving P/(2 sqrt(pi) k a). Re-derived by Hankel transform and confirmed against the Green's function integral | 52 |
| `beam_self_heating` | Absorption that rises with temperature, heating that follows the absorption | `beam`, `heat` | program | Two-way coupling tau' = mu(T), k T'' = -mu(T) I0 exp(-tau), solved independently by shooting with scipy.integrate.solve_ivp from the lit face | 39 |
| `beam_options` | Beam settings: scattering, heat fraction, filters, shadows, photons, two beams | `beam`, `heat` | exact | Beer-Lambert law with each setting in turn; photon rate = absorbed power x wavelength/(h c N_A); two beams add (linear conduction) | 48, 47 |
| `beam_shadow` | Shadow of an opaque disc, and a strongly absorbing disc, in a lit plate | `beam` | exact | Straight rays: behind an opaque disc there is no light, beside it I = I0 exp(-mu depth). Absorbed power by numerical integration over the rays (scipy quad) of I0 (1 - exp(-mu path)) along each ray's path in the plate and in the disc | 48 |
| `beam_direct_heating` | Beam that heats the model directly, on meshes far too coarse for its depth | `beam`, `heat` | exact | Energy: heat out of the model = light entering minus light leaving, whatever the mesh. Temperatures: k T'' = -mu I exp(-mu x) integrated twice; for a rod moving at speed u, k T'' - rho cp u T' = -mu I exp(-mu x) with its closed form; surface absorption limits 2 I sqrt(kappa t/pi)/k and P/(2 sqrt(pi) k a) | 18, 52 |
| `beam_opaque_surface` | Clear layer on an opaque one: light that arrives becomes heat at the interface | `beam`, `heat` | exact | k1 T'' = -mu I exp(-mu x) in the clear layer, T linear in the opaque one, and at the interface the conducted heat jumps by the absorbed fraction of I exp(-mu L1); solved by hand. Energy of a lit plate with an opaque disc in it from straight rays | 48, 18 |
| `beam_dose` | Dose and depth of cure under a lamp that ramps up | `beam`, `state` | exact | Exposure of a resin that does not bleach: dose = exp(-mu z) times the integral of I0 over time, and the depth where it passes the critical dose Ec is ln(E0/Ec)/mu (the working curve; Jacobs, Proc. Solid Freeform Fabrication Symp. 1992, 196-211, eq. (22)). Entry loss from the refractive index by Fresnel's formula at normal incidence, ((n-1)/(n+1))^2 | 53, 54 |
| `photobleach_front` | Light bleaching its own absorber: the front that eats into a layer | `beam`, `state` | exact | Wegscheider, Z. Phys. Chem. 103, 273 (1922) (original not read), as restated by Glasser, arXiv:physics/0611296, eq. 4, and Terrones and Pearlstein, Macromolecules 34, 3195 (2001), eqs. (13) to (15): c/c0 = 1/(1 + exp(-A z)(exp(K t) - 1)), I/I0 = exp(K t)/(exp(A z) + exp(K t) - 1), A = eps c0, K = phi eps I0 lambda/(h c N_A), eps the base e absorptivity (2.3026 times the base 10 one), h c N_A = 0.119626566 J m/mol | 55, 56, 57 |
| `photobleach_background` | Bleaching absorber in a medium that also absorbs | `beam`, `state` | program | Same equations by an independent method of lines (Simpson's rule in depth, Runge-Kutta of order 8 in time, SciPy). Without the background that method reproduces Wegscheider's solution to 3e-10; with it, it agrees to 4e-11 with the exact implicit solution z = integral from theta to K t of d theta'/D(theta'), theta = -ln(c/c0), D = mu_bg theta + eps c0 (1 - exp(-theta)), I/I0 = D(theta)/D(K t), derived separately for this project (the mathematics of the partial bleaching case of Warren, Cabral and Douglas, Phys. Rev. E 72, 021801 (2005)) | 58, 39 |
| `photocure_depth` | Depth of cure against exposure: the working curve | `beam`, `state` | exact | Dose model: a = 1 - exp(-k I0 t exp(-mu z)), so the depth cured to a threshold is Cd = Dp ln(E/Ec) with Dp = 1/mu, the working curve of Jacobs (Proc. Solid Freeform Fabrication Symp. 1992, 196-211, eq. (22); see also Kolibaba et al., Addit. Manuf. 84, 104082 (2024)). Rate proportional to sqrt(I) (steady radical concentration with bimolecular termination: Jakubiak and Rabek, Polimery 45, 659 (2000); Lee, Prud'homme and Aksay, J. Mater. Res. 16, 3536 (2001)): the depth goes with ln(t^2 I0)/mu, twice the slope in time and the same in irradiance | 53, 59, 60, 61 |
| `photocure_film_heat` | Film curing under light on glass: light, bleaching, cure and heat together | `beam`, `state`, `heat` | program | Same equations by an independent method of lines (finite volumes for heat, Simpson's rule for the optical depth, BDF in time, SciPy), extrapolated from two grids; finer grids move it by less than 1e-7 | 39 |
| `diffuse_slab` | Diffuse light through a scattering slab | `diffuse_light` | exact | Diffusion equation with D = 1/(3(mu_a + mu_s')) and the partial-current boundary G + 2 A D dG/dn = 0 (Haskell et al., J. Opt. Soc. Am. A 11, 2727, 1994): G = G0 cosh(kx) + b sinh(kx), k = sqrt(mu_a/D) | 62 |
| `diffuse_surface` | Surfaces lit by diffuse light, with a refractive index step | `diffuse_light` | exact | Partial-current boundary with A = (1+R)/(1-R); R = 0.493 for n = 1.40 against air (Haskell et al., J. Opt. Soc. Am. A 11, 2727 (1994), table 2, to three digits; the Fresnel integrals give 0.4935). Slab solution a exp(-kx) + b exp(kx) | 62 |
| `diffuse_layers` | Diffuse light through three layers | `diffuse_light` | exact | Diffusion equation in each layer, a exp(-kx) + b exp(kx), joined by continuous fluence rate and flux (Haskell et al. 1994 for the equation and the surfaces); the six constants from a linear solve | 62 |
| `diffuse_point_source` | Small light source inside a scattering sphere | `diffuse_light` | exact | Point source in an infinite medium, G = P exp(-k r)/(4 pi D r), the Green's function of the diffusion equation (Haskell et al., J. Opt. Soc. Am. A 11, 2727 (1994), sec. 2.2, at zero frequency), with the exact factors for a source of finite radius and a sphere of finite size | 62 |
| `diffuse_marshak` | Radiation between two plates through a scattering medium | `diffuse_light` | exact | P1 with Marshak boundaries, radiative equilibrium: q = n^2 sigma (T1^4 - T2^4)/(3 tau/4 + 1/e1 + 1/e2 - 1), which follows from the P1 equations and wall condition as printed in the ANSYS Fluent Theory Guide, eqs. 5.3-2 to 5.3-6 and 5.3-21 (also in Modest, Radiative Heat Transfer; from memory, not re-read). Exact transfer for black plates at tau = 1: 0.553406, computed for this project by three separate transport solutions that agree to 2e-6 | 50, 63 |
| `diffuse_beam_source` | Beam scattered into diffuse light in a turbid slab | `beam`, `diffuse_light` | exact | Diffusion equation with the scattered beam as source, S = mu_s' I0 exp(-(mu_a + mu_s') x), and partial-current boundaries: the one-dimensional model of Farrell and Patterson, J. Biomed. Opt. 6, 468 (2001); boundaries after Haskell et al., J. Opt. Soc. Am. A 11, 2727 (1994). Particular solution mu_s' I0 exp(-mu_t x)/(mu_a - D mu_t^2) plus exp(+-kx) | 64, 62 |
| `diffuse_emission` | Heated slab that cools by radiation alone | `heat`, `diffuse_light` | exact | P1 with emission, uniform heating Q between cold walls and no conduction: G = 2 A Q h + Q (h^2 - x^2)/(2 D), 4 sigma T^4 = G + Q/mu_a, derived from the P1 equations and the Marshak wall condition (ANSYS Fluent Theory Guide, eqs. 5.3-2 to 5.3-6 and 5.3-21). Inside, T^4 follows the Rosseland conductivity 16 sigma T^3/(3 beta) (same guide, eq. 5.3-26). With conduction there is no closed form: the reference is a SciPy boundary value solve of the same two equations, which a second, separately written solve reproduces to 2e-11 | 50, 63 |
| `stirred_jar` | Uptake by porous spheres from a stirred jar | `porous_bed` | exact | Crank (1975), The Mathematics of Diffusion, sphere in a stirred solution of limited volume, series over the roots of tan x = 3 x / (3 + a x^2) | 42 |
| `porous_column_linear` | Breakthrough with film, pore and dispersion resistance | `porous_bed` | exact | Exact transfer function of the general rate model with a linear isotherm (Rosen 1952, with axial dispersion between closed ends), inverted by quadrature | 65 |
| `porous_column_langmuir` | Breakthrough of porous particles, Langmuir isotherm | `porous_bed` | program | CADET-Core 5.2.0, general rate model, 200 axial and 80 radial cells | 66 |
| `porous_column_two_solutes` | Two solutes competing for the same sites, one also moving along the pore walls | `porous_bed` | program | CADET-Core 5.2.0, general rate model with the multicomponent Langmuir isotherm, 200 axial and 80 radial cells | 66 |
| `porous_column_displacement` | A strongly held solute pushes a weakly held one out ahead of itself | `porous_bed` | exact | Theory of coherent fronts (Helfferich and Klein 1970): the plateau between the two fronts from the mass balance over the second one, for Freundlich isotherms with one exponent n in ideal adsorbed solution theory, q_i = K_i c_i S^(n - 1) with S = sum of K_j c_j | 67, 68 |
| `porous_column_freundlich` | Carbon column at trace level, Freundlich isotherm, months long | `porous_bed` | program | US EPA Water Treatment Models, pore and surface diffusion model (PSDM, Python), 14 radial and 7 axial points, 8 elements | 69 |
| `trace_jar_freundlich` | Uptake from a stirred jar at trace level, Freundlich isotherm, in two units | `porous_bed` | program | Mass balance with film diffusion only, one ordinary differential equation integrated by scipy (LSODA, 1e-12) | 34, 39 |
| `steep_jar_surface_diffusion` | Uptake from a stirred jar into grains with surface diffusion only, steep Freundlich isotherm | `porous_bed` | program | Finite volumes over the radius of the grain (200 shells, finer toward the surface) with the loading as unknown, integrated by scipy (BDF, 1e-7) | 34, 39 |
| `isotherm_columns` | Breakthrough width for the isotherms with more parameters | `packed_bed` | exact | Constant-pattern front for linear driving force uptake: k dt = dq / (q*(c) - q) with q = q0 c/c0, by quadrature | 35, 34 |
| `isotherm_fit` | Fitted isotherm constants and their uncertainty |  | benchmark | NIST Statistical Reference Datasets, Misra1d (certified values); R 4 nls and confint (profile intervals) on the Puromycin data of Bates and Watts (1988) | 70, 71 |
| `radiating_cylinders` | Radiation across the gap between two rings that also conduct | `heat`, `surface_radiation` | exact | Long concentric cylinders, grey and diffuse: Q = sigma 2 pi r1 (T1^4 - T2^4)/(1/e1 + (r1/r2)(1/e2 - 1)), in series with Q = 2 pi k dT/ln(ro/ri) in each ring (Incropera and DeWitt, Modest). With an emissivity that depends on temperature the same equations hold with its value at the surface | 17, 50 |
| `radiation_shield` | A shield that hangs free between two rings | `heat`, `surface_radiation` | exact | Three concentric rings, the middle one held by radiation alone: the two gap formulas and the three conduction formulas in series. The inner ring cannot see the outer one | 17, 50 |
| `radiating_plates` | Two facing plates open to the surroundings | `heat`, `surface_radiation` | exact | Black: Hottel's crossed strings, F12 = sqrt(1 + (H/W)^2) - H/W. Grey: the radiosity varies along the plates and follows from a pair of integral equations, solved here with 200 Gauss points. A plate half hidden by a bar: crossed strings through the two gaps beside it | 50 |
| `radiation_bands` | Surfaces whose emissivity depends on wavelength | `heat`, `surface_radiation` | exact | Share of black body radiation below a wavelength: tables in Incropera and DeWitt. Concentric cylinders with two wavelength bands: the gap formula in each band, with the band's share of sigma T^4 from Planck's law integrated numerically | 17, 50 |
| `mirror_groove` | Polished flat surfaces: a right-angled groove and a wall seen in a mirror | `heat`, `surface_radiation` | exact | Images in flat mirrors (Sparrow and Lin 1965, Int. J. Heat Mass Transfer 8, 769-779) with Hottel's crossed strings. A mirror groove of 90 degrees, as in Sparrow and Lin 1962 (Int. J. Heat Mass Transfer 5, 1111-1115): unfolded it is a square with the opening as one side, so light that enters is reflected once with probability 2 - sqrt(2) and twice with sqrt(2) - 1, and the opening emits 1 - (2 - sqrt(2)) r - (sqrt(2) - 1) r^2 of what a black one would | 72, 73, 50 |
| `mirror_tube` | A hot rod inside a polished tube | `heat`, `surface_radiation` | exact | Long concentric cylinders, the outer one a mirror: what leaves the rod is always reflected back to the rod, so the outer radius drops out and Q = sigma 2 pi r1 (T1^4 - T2^4)/(1/e1 + 1/e2 - 1). With even reflection the last part is 1/e1 + (r1/r2)(1/e2 - 1), which gives 31 % more here. Both are in Howell and Siegel 1969, Thermal Radiation Heat Transfer, volume 2, NASA SP-164, table 4-I and equation 4-1 (ntrs.nasa.gov/citations/19690020939) | 74, 50 |
| `radiation_cooling` | A hot rod cooling by radiation inside a cold tube | `heat`, `surface_radiation` | exact | Uniform rod: C dT/dt = -g (T^4 - Tw^4) with g = sigma 2 pi r1/(1/e1 + (r1/r2)(1/e2 - 1)), integrated in closed form: t = C/(4 g Tw^3) [ln((T + Tw)/(T - Tw)) + 2 atan(T/Tw)] from T0 to T | 17 |
| `wave_slab` | Interference and absorption in one layer | `waves` | exact | Airy: r = (r12 + r23 e^(2ib))/(1 + r12 r23 e^(2ib)), b = 2 pi n d/lambda. Quarter-wave coating: R = ((n0 ns - n1^2)/(n0 ns + n1^2))^2. A slab many absorption depths thick: Q = (1 - R1) I0 mu e^(-mu x), mu = 4 pi kappa/lambda | 54 |
| `wave_stack_oblique` | Stacks of thin layers at an angle, both polarisations | `waves` | exact | Characteristic matrices of the layers (Born and Wolf, section 1.6). Brewster's angle: a bare surface reflects no TM light. Light tunnelling through an air gap between two prisms: T = 1/(1 + a sinh^2(q d)) for TE | 54 |
| `wave_microwave_slab` | Microwave heating of a slab with a standing wave in it | `waves`, `heat` | exact | Slab against metal: E = A sin(k (d - x)), so Q goes with (cosh(2 b y) - cos(2 a y))/2 for k = a + ib, y = d - x, and the temperature follows by integrating twice. Lit alike from both sides: E = A cos(k (x - d/2)) | 5, 54 |
| `wave_heating_feedback` | Microwave heating with a loss factor that grows with temperature | `waves`, `heat` | program | E'' + k0^2 eps(T) E = 0 with k T'' + Q = 0, eps'' = e0 exp((T - T0)/s), solved apart from this program as a boundary value problem by collocation (scipy solve_bvp, tolerance 1e-9) | 39 |
| `lid_cavity` | Square cavity driven by its lid, Re = 100 and 1000 | `flow` | benchmark | Spectral solutions by Botella and Peyret (1998), as tabulated by Marchi, Suero and Araki (2009): extremes of the velocity on the two centre lines and the velocity at the centre, relative to the speed of the lid | 75, 76 |
| `flag_drag` | Flow around a cylinder with a stiff bar behind it, Re = 20 and 100 | `flow` | benchmark | Turek and Hron (2006), tests CFD1 and CFD2: drag 14.29 and 136.7 N/m, lift 1.119 and 10.53 N/m on cylinder and bar together | 77, 78 |
| `flag_bending` | Elastic bar behind a cylinder, bent by its own weight | `solid` | benchmark | Turek and Hron (2006), tests CSM1 and CSM2, large displacements of a St. Venant-Kirchhoff material in plane strain: the tip moves (-7.187, -66.10) mm and (-0.4690, -16.97) mm | 77, 78 |
| `nafems_heat` | Two NAFEMS heat problems: a swinging wall temperature, and a cooled plate | `heat` | benchmark | NAFEMS test T3: 36.60 degC at 0.08 m after 32 s in a bar whose end follows 100 sin(pi t/40). Test T4: 18.3 degC at a point of a plate cooled by convection on two sides | 79, 80 |
| `nafems_solids` | Two NAFEMS solid problems: stress in an elliptic plate, vibration of a tapered one | `solid` | benchmark | NAFEMS test LE1: 92.7 MPa beside the hole of an elliptic plate pulled at its edge. Test FV32: 44.623, 130.03, 162.70, 246.05, 379.90 and 391.44 Hz for a clamped tapered plate moving in its plane | 79, 80 |
| `power_law_couette` | Shear-thinning fluid between a turning and a still cylinder | `flow` | exact | Power law, creeping flow: angular velocity = W (r^(-2/n) - Ro^(-2/n))/(Ri^(-2/n) - Ro^(-2/n)), torque per length = 2 pi Ri^2 K (shear rate at Ri)^n. The viscosity varies and the streamlines are curved, so the full viscous stress is needed | 12 |
| `saturating_wire` | Wire in iron that saturates | `magnetic` | exact | Ampere: H = I/(2 pi r) whatever the material, and B follows from B = mu0 mu_r(B) H, solved by root finding for mu_r = 1 + 999/(1 + (B/0.8 T)^4) | 3 |
| `square_coax` | Capacitance of a square conductor inside a square one | `electrostatics` | benchmark | Capacitance per length over eps0, exact by conformal mapping, tabulated by Hakula, Rasila and Vuorinen (2011): 4.134487, 10.234093 and 34.234915 for an inner side of 0.2, 0.5 and 0.8 of the outer one | 81 |
| `fisher_wave` | Front that grows and spreads at a constant speed | `species` | exact | Ablowitz and Zeppetella (1979): dc/dt = c'' + c (1 - c) has the exact wave c = (1 + exp((x - 5 t/sqrt(6))/sqrt(6)))^(-2) | 82 |
| `incompressible_tube` | Tube under pressure, Poisson's ratio 0.4999 and 0.5 | `solid` | exact | Lame: radial stress = A (1 - Ro^2/r^2), hoop stress = A (1 + Ro^2/r^2), whatever Poisson's ratio is | 21 |
| `creeping_tube` | Polymer tube that creeps under a constant pressure | `solid` | exact | Correspondence principle on the Lame solution (Lee, Radok and Woodward 1959), inverted through its poles | 83, 21 |
| `held_bar` | Polymer bar stretched at once and held | `solid` | exact | Correspondence principle: E(s) = 9 K G(s)/(3 K + G(s)), inverted through its poles | 83 |
| `polymer_dma` | Polymer bar stretched back and forth | `solid` | exact | Ferry, Viscoelastic Properties of Polymers: E* = 9 K G*/(3 K + G*) with G* = G(s = i w). The heat made per second is w E'' e^2/2 | 84, 85 |
| `cooled_film` | Clamped polymer film that is cooled through its glass transition | `solid` | exact | Reduced time with the Williams-Landel-Ferry shift (Morland and Lee 1960): stress = - integral of R(xi - xi') alpha dT, R(s) = 18 K G/(3 K + 4 G) | 86, 87 |
| `large_stretch` | True stress in a block stretched far | `solid` | exact | St. Venant-Kirchhoff bar: S = E (L^2 - 1)/2, sideways stretch^2 = 1 - nu (L^2 - 1), true stress = S L/(sideways stretch^2) | 44 |

## Sources

The record of each work was checked against Crossref or a library catalogue in December 2026. That shows that the work exists and is cited correctly. The formulas were derived or checked by numbers for this project, and not every book was opened.

1. F. Kohlrausch, Ann. Phys. 306, 132-158 (1900). [doi:10.1002/andp.19003060107](https://doi.org/10.1002/andp.19003060107)
2. J. A. Greenwood and J. B. P. Williamson, Proc. R. Soc. Lond. A 246, 13-31 (1958). [doi:10.1098/rspa.1958.0103](https://doi.org/10.1098/rspa.1958.0103)
3. J. D. Jackson, Classical Electrodynamics, 3rd ed., Wiley, 1998. ISBN 978-0-471-30932-1
4. H. E. Knoepfel, Magnetic Fields, Wiley, 2000. [doi:10.1002/9783527617418](https://doi.org/10.1002/9783527617418)
5. A. C. Metaxas and R. J. Meredith, Industrial Microwave Heating, 1983, reprinted 1988. [doi:10.1049/PBPO004E](https://doi.org/10.1049/PBPO004E)
6. R. B. Bird, W. E. Stewart and E. N. Lightfoot, Transport Phenomena, revised 2nd ed., Wiley, 2007. ISBN 978-0-470-11539-8
7. G. K. Batchelor, An Introduction to Fluid Dynamics, Cambridge University Press, 2000. [doi:10.1017/CBO9780511800955](https://doi.org/10.1017/CBO9780511800955)
8. M. Schaefer and S. Turek, Benchmark computations of laminar flow around a cylinder, Notes Numer. Fluid Mech. 52, 547-566 (1996). [doi:10.1007/978-3-322-89849-4_39](https://doi.org/10.1007/978-3-322-89849-4_39)
9. G. Nabh, On High Order Methods for the Stationary Incompressible Navier-Stokes Equations, University of Heidelberg, Preprint 42/98 (1998)
10. FeatFlow, Benchmark computations of laminar flow around a cylinder, TU Dortmund. https://wwwold.mathematik.tu-dortmund.de/~featflow/en/benchmarks/cfdbenchmarking/flow/dfg_benchmark1_re20.html
11. H. C. Brinkman, Appl. Sci. Res. A 1, 27-34 (1949). [doi:10.1007/BF02120313](https://doi.org/10.1007/BF02120313)
12. R. B. Bird, R. C. Armstrong and O. Hassager, Dynamics of Polymeric Liquids, vol. 1, Fluid Mechanics, 2nd ed., Wiley, 1987. ISBN 978-0-471-80245-7
13. M. Hortmann, M. Peric and G. Scheuerer, Int. J. Numer. Methods Fluids 11, 189-207 (1990). [doi:10.1002/fld.1650110206](https://doi.org/10.1002/fld.1650110206)
14. G. de Vahl Davis, Int. J. Numer. Methods Fluids 3, 249-264 (1983). [doi:10.1002/fld.1650030305](https://doi.org/10.1002/fld.1650030305)
15. R. K. Shah and A. L. London, Laminar Flow Forced Convection in Ducts, Academic Press, 1978, pp. 196-222, Rectangular Ducts. [doi:10.1016/B978-0-12-020051-1.50012-7](https://doi.org/10.1016/B978-0-12-020051-1.50012-7)
16. J. Bear, Dynamics of Fluids in Porous Media, 1972, reprinted by Dover. ISBN 978-0-486-65675-5
17. F. P. Incropera, D. P. DeWitt, T. L. Bergman and A. S. Lavine, Fundamentals of Heat and Mass Transfer, 6th ed., Wiley, 2007. ISBN 978-0-471-45728-2
18. H. S. Carslaw and J. C. Jaeger, Conduction of Heat in Solids, 2nd ed., Clarendon Press, Oxford, 1959
19. R. K. Shah and A. L. London, Laminar Flow Forced Convection in Ducts, Academic Press, 1978, pp. 78-152, Circular Duct. [doi:10.1016/B978-0-12-020051-1.50010-3](https://doi.org/10.1016/B978-0-12-020051-1.50010-3)
20. P. J. Roache, J. Fluids Eng. 124, 4-10 (2002). [doi:10.1115/1.1436090](https://doi.org/10.1115/1.1436090)
21. S. P. Timoshenko and J. N. Goodier, Theory of Elasticity, 3rd ed., McGraw-Hill, 1970
22. G. R. Cowper, J. Appl. Mech. 33, 335-340 (1966). [doi:10.1115/1.3625046](https://doi.org/10.1115/1.3625046)
23. S. Timoshenko, J. Opt. Soc. Am. 11, 233-255 (1925). [doi:10.1364/JOSA.11.000233](https://doi.org/10.1364/JOSA.11.000233)
24. K. Mattiasson, Int. J. Numer. Methods Eng. 17, 145-153 (1981). [doi:10.1002/nme.1620170113](https://doi.org/10.1002/nme.1620170113)
25. R. D. Blevins, Formulas for Natural Frequency and Mode Shape, Van Nostrand Reinhold, 1979
26. E. W. Thiele, Ind. Eng. Chem. 31, 916-920 (1939). [doi:10.1021/ie50355a027](https://doi.org/10.1021/ie50355a027)
27. A. Ogata and R. B. Banks, U.S. Geological Survey Professional Paper 411-A (1961). [doi:10.3133/pp411A](https://doi.org/10.3133/pp411A)
28. G. I. Taylor, Proc. R. Soc. Lond. A 219, 186-203 (1953). [doi:10.1098/rspa.1953.0139](https://doi.org/10.1098/rspa.1953.0139)
29. R. Aris, Proc. R. Soc. Lond. A 235, 67-77 (1956). [doi:10.1098/rspa.1956.0065](https://doi.org/10.1098/rspa.1956.0065)
30. C. D. Prater, Chem. Eng. Sci. 8, 284-286 (1958). [doi:10.1016/0009-2509(58)85035-6](https://doi.org/10.1016/0009-2509%2858%2985035-6)
31. G. Gouy, J. Phys. Theor. Appl. 9, 457-468 (1910). [doi:10.1051/jphystap:019100090045700](https://doi.org/10.1051/jphystap:019100090045700)
32. D. L. Chapman, Philos. Mag. 25, 475-481 (1913). [doi:10.1080/14786440408634187](https://doi.org/10.1080/14786440408634187)
33. A. Anzelius, Z. Angew. Math. Mech. 6, 291-294 (1926). [doi:10.1002/zamm.19260060404](https://doi.org/10.1002/zamm.19260060404)
34. D. M. Ruthven, Principles of Adsorption and Adsorption Processes, Wiley, 1984. ISBN 978-0-471-86606-0
35. K. R. Hall, L. C. Eagleton, A. Acrivos and T. Vermeulen, Ind. Eng. Chem. Fundam. 5, 212-223 (1966). [doi:10.1021/i160018a011](https://doi.org/10.1021/i160018a011)
36. E. Glueckauf and J. I. Coates, J. Chem. Soc., 1315-1321 (1947). [doi:10.1039/JR9470001315](https://doi.org/10.1039/JR9470001315)
37. D. A. Frank-Kamenetskii, Diffusion and Heat Exchange in Chemical Kinetics, Princeton University Press, 1955. [doi:10.1515/9781400877195](https://doi.org/10.1515/9781400877195)
38. M. R. Kamal and S. Sourour, Polym. Eng. Sci. 13, 59-64 (1973). [doi:10.1002/pen.760130110](https://doi.org/10.1002/pen.760130110)
39. P. Virtanen et al., SciPy 1.0, Nat. Methods 17, 261-272 (2020). [doi:10.1038/s41592-019-0686-2](https://doi.org/10.1038/s41592-019-0686-2)
40. P. V. Danckwerts, Chem. Eng. Sci. 2, 1-13 (1953). [doi:10.1016/0009-2509(53)80001-1](https://doi.org/10.1016/0009-2509%2853%2980001-1)
41. J. F. Wehner and R. H. Wilhelm, Chem. Eng. Sci. 6, 89-93 (1956). [doi:10.1016/0009-2509(56)80014-6](https://doi.org/10.1016/0009-2509%2856%2980014-6)
42. J. Crank, The Mathematics of Diffusion, 2nd ed., Clarendon Press, Oxford, 1975. ISBN 978-0-19-853411-2
43. B. A. Boley and J. H. Weiner, Theory of Thermal Stresses, Wiley, 1960, reprinted by Dover. ISBN 978-0-486-69579-2
44. J. Bonet and R. D. Wood, Nonlinear Continuum Mechanics for Finite Element Analysis, 2nd ed., Cambridge University Press, 2008. [doi:10.1017/CBO9780511755446](https://doi.org/10.1017/CBO9780511755446)
45. M. T. van Genuchten and W. J. Alves, USDA Technical Bulletin 1661 (1982). https://ageconsearch.umn.edu/record/157268
46. J. Newman and K. E. Thomas-Alyea, Electrochemical Systems, 3rd ed., Wiley, 2004. ISBN 978-0-471-47756-3
47. P. J. Mohr et al., CODATA recommended values: 2022, Rev. Mod. Phys. 97, 025002 (2025). [doi:10.1103/RevModPhys.97.025002](https://doi.org/10.1103/RevModPhys.97.025002)
48. D. F. Swinehart, The Beer-Lambert law, J. Chem. Educ. 39, 333 (1962). [doi:10.1021/ed039p333](https://doi.org/10.1021/ed039p333)
49. A. E. Siegman, Lasers, University Science Books, 1986
50. M. F. Modest, Radiative Heat Transfer, 3rd ed., Academic Press, 2013. [doi:10.1016/C2010-0-65874-3](https://doi.org/10.1016/C2010-0-65874-3)
51. U. Jaime-Yepez and H. Wang, arXiv:2610.27274 (2026)
52. M. Lax, J. Appl. Phys. 48, 3919-3924 (1977). [doi:10.1063/1.324265](https://doi.org/10.1063/1.324265)
53. P. F. Jacobs, Fundamentals of Stereolithography, Proc. Solid Freeform Fabrication Symp., 196-211 (1992). https://repositories.lib.utexas.edu/handle/2152/64400
54. M. Born and E. Wolf, Principles of Optics, 7th ed., Cambridge University Press, 1999. [doi:10.1017/CBO9781139644181](https://doi.org/10.1017/CBO9781139644181)
55. R. Wegscheider, Z. Phys. Chem. 103, 273-306 (1922; often cited as 1923). [doi:10.1515/zpch-1922-10318](https://doi.org/10.1515/zpch-1922-10318)
56. L. Glasser, A non-linear equation from photopolymerization kinetics, arXiv:physics/0611296 (2006)
57. G. Terrones and A. J. Pearlstein, Macromolecules 34, 3195-3204 (2001). [doi:10.1021/ma001235y](https://doi.org/10.1021/ma001235y)
58. J. A. Warren, J. T. Cabral and J. F. Douglas, Phys. Rev. E 72, 021801 (2005). [doi:10.1103/PhysRevE.72.021801](https://doi.org/10.1103/PhysRevE.72.021801)
59. T. J. Kolibaba et al., Addit. Manuf. 84, 104082 (2024). [doi:10.1016/j.addma.2024.104082](https://doi.org/10.1016/j.addma.2024.104082)
60. J. Jakubiak and J. F. Rabek, Polimery 45, 659-663 (2000). [doi:10.14314/polimery.2000.659](https://doi.org/10.14314/polimery.2000.659)
61. J. H. Lee, R. K. Prud'homme and I. A. Aksay, J. Mater. Res. 16, 3536-3544 (2001). [doi:10.1557/jmr.2001.0485](https://doi.org/10.1557/jmr.2001.0485)
62. R. C. Haskell et al., J. Opt. Soc. Am. A 11, 2727-2741 (1994). [doi:10.1364/JOSAA.11.002727](https://doi.org/10.1364/JOSAA.11.002727)
63. Ansys Fluent Theory Guide, section on the P-1 radiation model
64. T. J. Farrell and M. S. Patterson, J. Biomed. Opt. 6, 468-473 (2001). [doi:10.1117/1.1412222](https://doi.org/10.1117/1.1412222)
65. J. B. Rosen, J. Chem. Phys. 20, 387-394 (1952). [doi:10.1063/1.1700431](https://doi.org/10.1063/1.1700431)
66. S. Leweke and E. von Lieres, Comput. Chem. Eng. 113, 274-294 (2018). [doi:10.1016/j.compchemeng.2018.02.025](https://doi.org/10.1016/j.compchemeng.2018.02.025)
67. F. Helfferich and G. Klein, Multicomponent Chromatography: Theory of Interference, Marcel Dekker, 1970. https://openlibrary.org/works/OL2913371W
68. A. L. Myers and J. M. Prausnitz, AIChE J. 11, 121-127 (1965). [doi:10.1002/aic.690110125](https://doi.org/10.1002/aic.690110125)
69. J. B. Burkhardt et al., J. Environ. Eng. 148, 04021086 (2022), the paper on the EPA's column model. [doi:10.1061/(ASCE)EE.1943-7870.0001964](https://doi.org/10.1061/%28ASCE%29EE.1943-7870.0001964)
70. NIST Statistical Reference Datasets, Misra1d. https://www.itl.nist.gov/div898/strd/nls/data/misra1d.shtml
71. D. M. Bates and D. G. Watts, Nonlinear Regression Analysis and Its Applications, Wiley, 1988. [doi:10.1002/9780470316757](https://doi.org/10.1002/9780470316757)
72. E. M. Sparrow and S. H. Lin, Int. J. Heat Mass Transfer 8, 769-779 (1965). [doi:10.1016/0017-9310(65)90023-2](https://doi.org/10.1016/0017-9310%2865%2990023-2)
73. E. M. Sparrow and S. H. Lin, Int. J. Heat Mass Transfer 5, 1111-1115 (1962). [doi:10.1016/0017-9310(62)90064-9](https://doi.org/10.1016/0017-9310%2862%2990064-9)
74. J. R. Howell and R. Siegel, Thermal Radiation Heat Transfer, volume 2, NASA SP-164 (1969). https://ntrs.nasa.gov/citations/19690020939
75. O. Botella and R. Peyret, Comput. Fluids 27, 421-433 (1998). [doi:10.1016/S0045-7930(98)00002-4](https://doi.org/10.1016/S0045-7930%2898%2900002-4)
76. C. H. Marchi, R. Suero and L. K. Araki, J. Braz. Soc. Mech. Sci. Eng. 31 (3) (2009). [doi:10.1590/S1678-58782009000300004](https://doi.org/10.1590/S1678-58782009000300004)
77. S. Turek and J. Hron, Lect. Notes Comput. Sci. Eng. 53, 371-385 (2006). [doi:10.1007/3-540-34596-5_15](https://doi.org/10.1007/3-540-34596-5_15)
78. FeatFlow, Fluid-structure benchmark, tests CFD and CSM, TU Dortmund, where the values were read. https://wwwold.mathematik.tu-dortmund.de/~featflow/en/benchmarks/cfdbenchmarking/fsi_benchmark.html
79. NAFEMS, The Standard NAFEMS Benchmarks, TNSB Rev. 3 (1990)
80. Abaqus 2016 Benchmarks Guide, the chapter on NAFEMS benchmarks, where the target values were read. https://ceae-server.colorado.edu/v2016/books/bmk/
81. H. Hakula, A. Rasila and M. Vuorinen, SIAM J. Sci. Comput. 33, 279-302 (2011), table 3 of arXiv:0906.1261. [doi:10.1137/090763603](https://doi.org/10.1137/090763603)
82. M. J. Ablowitz and A. Zeppetella, Bull. Math. Biol. 41, 835-840 (1979). [doi:10.1007/BF02462380](https://doi.org/10.1007/BF02462380)
83. E. H. Lee, J. R. M. Radok and W. B. Woodward, Trans. Soc. Rheol. 3, 41-59 (1959). [doi:10.1122/1.548842](https://doi.org/10.1122/1.548842)
84. J. D. Ferry, Viscoelastic Properties of Polymers, 3rd ed., Wiley, 1980. ISBN 978-0-471-04894-7
85. S. W. Park and R. A. Schapery, Int. J. Solids Struct. 36, 1653-1675 (1999). [doi:10.1016/S0020-7683(98)00055-9](https://doi.org/10.1016/S0020-7683%2898%2900055-9)
86. L. W. Morland and E. H. Lee, Trans. Soc. Rheol. 4, 233-263 (1960). [doi:10.1122/1.548856](https://doi.org/10.1122/1.548856)
87. M. L. Williams, R. F. Landel and J. D. Ferry, J. Am. Chem. Soc. 77, 3701-3707 (1955). [doi:10.1021/ja01619a008](https://doi.org/10.1021/ja01619a008)
