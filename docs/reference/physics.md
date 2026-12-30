<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Physics modules

Every setting and boundary condition of every module, as `concursus describe <module>` prints them. A default such as `mat.k` means the property `k` of the domain's material. The chapters explain what the modules are for and where they stop being right.

- [`heat`](#heat) Heat transfer
- [`flow`](#flow) Laminar flow
- [`darcy`](#darcy) Porous flow (Darcy)
- [`species`](#species) Species transport
- [`packed_bed`](#packed_bed) Packed bed with adsorption
- [`porous_bed`](#porous_bed) Packed bed of porous particles
- [`solid`](#solid) Solid mechanics
- [`currents`](#currents) Electric currents
- [`electrostatics`](#electrostatics) Electrostatics
- [`magnetic`](#magnetic) Magnetic fields (2D)
- [`beam`](#beam) Light beam (absorption)
- [`diffuse_light`](#diffuse_light) Diffuse light (scattering media)
- [`surface_radiation`](#surface_radiation) Radiation between surfaces
- [`waves`](#waves) Light and microwaves as waves (flat layers)
- [`state`](#state) Local rate equation
- [`pde`](#pde) General equation

## Settings every module has

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `domains` | Domains |  |  | where this physics is solved; every domain when blank |
| `name` | Name |  |  | a name of your own for study steps to refer to; the type when blank |
| `order` | Element order |  |  | for this physics only; the model's order when blank |
| `initial` | Starting values |  |  | a value per field, e.g. T: 300; time-dependent runs start from these |
| `per_domain` | Settings per domain |  |  | settings that differ in one domain, e.g. chip: {Q: 1e6} |

## heat

Heat transfer.

```text
rho cp (dT/dt + u.grad T) = div(k grad T) + Q
```

Solves for `T` temperature (K).

### Settings of heat

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `k` | Thermal conductivity | `mat.k` | W/(m K) | one value, or [k1, k2, k3] per axis |
| `rho` | Density | `mat.rho` | kg/m3 |  |
| `cp` | Heat capacity | `mat.cp` | J/(kg K) |  |
| `Q` | Heat source | `0` | W/m3 | e.g. Q_joule, Q_viscous, or -dH*rate |
| `velocity` | Velocity | `auto` | m/s | auto uses solved flow; none; or [u, v, w] |
| `stabilise` | Stabilise convection | `true` |  |  |

### Boundary conditions of heat

| Type | Meaning | Settings |
|---|---|---|
| `temperature` | Temperature | `T` Temperature, K, default `293.15` |
| `flux` | Heat flux in | `q` Inward heat flux, W/m2, default `0` |
| `convection` | Convective cooling | `h` Heat transfer coefficient, W/(m2 K), default `10`<br>`T_ext` External temperature, K, default `293.15` |
| `radiation` | Radiation to surroundings | `emissivity` Emissivity, default `0.9`<br>`T_amb` Ambient temperature, K, default `293.15` |
| `insulated` | Insulated or outflow. No conducted heat; fluid may still carry heat out |  |

### Quantities from heat

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `qx` | Conducted heat flux, x (W/m2) |
| `qy` | Conducted heat flux, y (W/m2) |

Checked by `wall_composite`, `cylinder_conduction`, `erfc_heating`, `graetz_isothermal`, `graetz_flux`, `kohlrausch`, `cavity`, `slab_radiation`, `mms_heat`, `nafems_heat`. See [verification cases](verification.md).

## flow

Laminar flow.

```text
rho (du/dt + u.grad u) = -grad p + div(mu grad u) - (mu/kappa) u + F,  div u = 0
```

Solves for `u` velocity, x (m/s), `v` velocity, y (m/s), `p` pressure (Pa).

### Settings of flow

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `rho` | Density | `mat.rho` | kg/m3 |  |
| `mu` | Viscosity | `mat.mu` | Pa s | may depend on T or shear_rate |
| `inertia` | Include inertia | `true` |  | off gives Stokes (creeping) flow |
| `permeability` | Permeability |  | m2 | set in porous regions (Brinkman); blank is open fluid |
| `force` | Body force | `[0, 0, 0]` | N/m3 | buoyancy, y up: [0, rho0*g_const*beta*(T-T0)] |
| `stress` | Viscous stress form | `auto` |  | full is needed when viscosity varies; auto picks it then. One of `auto`, `laplace`, `full` |

### Boundary conditions of flow

| Type | Meaning | Settings |
|---|---|---|
| `wall` | Wall (no slip) |  |
| `velocity` | Velocity | `u` Velocity components, m/s, default `[0, 0, 0]` |
| `inlet` | Developed inlet. Parabolic profile on a straight 2D, axisymmetric or round 3D inlet | `U_mean` Mean velocity in, m/s, default `0.01` |
| `pressure` | Pressure (inlet or outlet) | `p` Pressure, Pa, default `0`<br>`normal_flow` Flow leaves at a right angle, default `true`. recommended; switch off for a free outflow behind an obstacle<br>`stabilise_inflow` Stabilise where fluid enters, default `false`. for time-dependent runs at high Reynolds number; sets the total pressure where fluid enters |
| `slip` | Slip or symmetry. No flow through, no shear |  |

### Quantities from flow

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `speed` | Speed (m/s) |
| `shear_rate` | Shear rate (1/s) |
| `Q_viscous` | Viscous heating (W/m3) |
| `vorticity` | Vorticity (1/s) |

Checked by `poiseuille_plane`, `poiseuille_pipe`, `cylinder_benchmark`, `brinkman_channel`, `cavity`, `power_law_pipe`, `duct_3d`, `flow_startup`, `flow_taylor_couette`, `flow_hydrostatic`, `solved_flow_graetz_species`, `conjugate_pipe`, `lid_cavity`, `flag_drag`, `power_law_couette`. See [verification cases](verification.md).

## darcy

Porous flow (Darcy).

```text
div(-(kappa/mu) (grad p - rho g)) = Qm,  velocity is superficial
```

Solves for `pd` pore pressure (Pa).

### Settings of darcy

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `permeability` | Permeability | `1e-12` | m2 |  |
| `mu` | Viscosity | `mat.mu` | Pa s |  |
| `rho_g` | Weight per volume | `[0, 0, 0]` | N/m3 | e.g. [0, -rho*g_const] |
| `Qm` | Volume source | `0` | 1/s |  |

### Boundary conditions of darcy

| Type | Meaning | Settings |
|---|---|---|
| `pressure` | Pressure | `p` Pressure, Pa, default `0` |
| `inflow` | Inflow velocity | `U` Superficial velocity in, m/s, default `0` |
| `no_flow` | No flow |  |

### Quantities from darcy

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `ud_x` | Superficial velocity, x (m/s) |
| `ud_y` | Superficial velocity, y (m/s) |

Checked by `darcy_radial`, `darcy_gravity_and_sources`, `darcy_drives_species`. See [verification cases](verification.md).

## species

Species transport.

```text
dc/dt + u.grad c = div(D grad c + z D F/(R T) c grad V) + R
```

Solves for `c` concentration of c (mol/m3).

### Settings of species

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `species` | Species | `{c: {D: 1e-9, R: 0, z: 0}}` |  | per species: D diffusivity (m2/s), R production rate (mol/(m3 s)), z charge number |
| `velocity` | Velocity | `auto` | m/s | auto uses solved flow; none; or [u, v, w] |
| `stabilise` | Stabilise convection | `true` |  |  |

### Boundary conditions of species

| Type | Meaning | Settings |
|---|---|---|
| `concentration` | Concentration | `c` Concentration, mol/m3, default `1`<br>`species` Applies to, default `all`. one species, or all of them when left out |
| `flux` | Flux in | `N` Inward flux, mol/(m2 s), default `0`. e.g. -k*c for a wall reaction<br>`species` Applies to, default `all`. one species, or all of them when left out |
| `inflow` | Inflow (Danckwerts). Total flux fixed at velocity times feed concentration | `c_in` Feed concentration, mol/m3, default `1`<br>`species` Applies to, default `all`. one species, or all of them when left out |
| `transfer` | Mass transfer to a bulk | `k` Transfer coefficient, m/s, default `1e-5`<br>`c_ext` Bulk concentration, mol/m3, default `0`<br>`species` Applies to, default `all`. one species, or all of them when left out |
| `no_flux` | No flux or outflow. No diffusive flux; flow may still carry species out |  |

### Quantities from species

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `Nx_c` | Diffusive flux of c, x (mol/(m2 s)) |
| `Ny_c` | Diffusive flux of c, y (mol/(m2 s)) |

Checked by `thiele_sphere`, `ogata_banks`, `taylor_aris`, `prater`, `double_layer`, `species_danckwerts_reactor`, `species_flux_and_transfer`, `solved_flow_graetz_species`, `fisher_wave`. See [verification cases](verification.md).

## packed_bed

Packed bed with adsorption.

```text
eps dc/dt + rho_b dq/dt + u.grad c = div(eps D_L grad c),  dq/dt = k (q*(c) - q)
```

Solves for `c` concentration of c (mol/m3), `q_c` loading of c (mol/kg).

### Settings of packed_bed

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `solute` | Solute name | `c` |  |  |
| `eps` | Bed void fraction | `0.4` |  |  |
| `rho_b` | Bulk (bed) density | `500` | kg/m3 |  |
| `D_L` | Dispersion coefficient | `1e-7` | m2/s | axial and radial, on interstitial velocity |
| `k` | Uptake rate constant | `1e-3` | 1/s | linear driving force |
| `isotherm` | Isotherm | `langmuir` |  | linear: q = KH c; langmuir: q = qm b c / (1 + b c); freundlich: q = Kf c^nf; sips: q = qm (b c)^m / (1 + (b c)^m); toth: q = qm b c / (1 + (b c)^m)^(1/m); redlich_peterson: q = qm b c / (1 + (b c)^m); dual_langmuir: q = qm b c / (1 + b c) + qm2 b2 c / (1 + b2 c); custom: q_star. One of `linear`, `langmuir`, `freundlich`, `sips`, `toth`, `redlich_peterson`, `dual_langmuir`, `custom` |
| `KH` | Linear: K | `1` | m3/kg | q* = K c |
| `qm` | Capacity | `1` | mol/kg | Langmuir, Sips, Toth, Redlich-Peterson and the first site of dual_langmuir |
| `b` | Affinity | `1` | m3/mol | goes with the capacity |
| `m` | Spread exponent | `1` |  | Sips, Toth, Redlich-Peterson; 1 gives Langmuir back |
| `qm2` | Second site: capacity | `0` | mol/kg | dual_langmuir |
| `b2` | Second site: affinity | `1` | m3/mol | dual_langmuir |
| `Kf` | Freundlich: K | `1` | mol/kg (m3/mol)^n |  |
| `nf` | Freundlich: exponent n | `0.5` |  | q* = Kf c^n |
| `q_star` | Custom: q* |  | mol/kg | any expression in the solutes and T |
| `dH` | Heat of adsorption | `0` | J/mol | negative releases heat; available as Q_ads |
| `velocity` | Superficial velocity | `auto` | m/s | auto uses solved flow; or [u, v, w] |
| `stabilise` | Stabilise convection | `true` |  |  |

### Boundary conditions of packed_bed

| Type | Meaning | Settings |
|---|---|---|
| `concentration` | Concentration | `c` Concentration, mol/m3, default `1` |
| `inflow` | Inflow (Danckwerts) | `c_in` Feed concentration, mol/m3, default `1` |
| `no_flux` | Wall or outflow |  |

### Quantities from packed_bed

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `qstar_c` | Equilibrium loading of c (mol/kg) |
| `held_c` | Total c held (mol/m3) |
| `Q_ads` | Heat released by adsorption (W/m3) |

Checked by `linear_ldf_column`, `langmuir_column`, `bed_freundlich_and_dispersion`, `bed_freundlich_feed`, `adsorption_heat`, `isotherm_columns`. See [verification cases](verification.md).

## porous_bed

Packed bed of porous particles.

```text
eps dc/dt + u.grad c = div(eps D_L grad c) - (1-eps) (3/R_p) k_f (c - cp at the surface),  eps_p dcp/dt + rho_p dq/dt = 1/r^2 d/dr[r^2 (D_p dcp/dr + rho_p D_s dq/dr)],  q = q*(cp)
```

Solves for `c` concentration of c (mol/m3), `cp_c_1` pore concentration of c at 0.249 of the particle radius (mol/m3), `cp_c_2` pore concentration of c at 0.483 of the particle radius (mol/m3), `cp_c_3` pore concentration of c at 0.686 of the particle radius (mol/m3), `cp_c_4` pore concentration of c at 0.846 of the particle radius (mol/m3), `cp_c_5` pore concentration of c at 0.953 of the particle radius (mol/m3), `cp_c_s` pore concentration of c at the particle surface (mol/m3), `q_c_1` loading of c at 0.249 of the particle radius (mol/kg), `q_c_2` loading of c at 0.483 of the particle radius (mol/kg), `q_c_3` loading of c at 0.686 of the particle radius (mol/kg), `q_c_4` loading of c at 0.846 of the particle radius (mol/kg), `q_c_5` loading of c at 0.953 of the particle radius (mol/kg), `q_c_s` loading of c at the particle surface (mol/kg).

### Settings of porous_bed

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `solute` | Solute name | `c` |  |  |
| `eps` | Bed void fraction | `0.4` |  | space between the particles |
| `D_L` | Dispersion coefficient | `1e-7` | m2/s | axial and radial, on interstitial velocity |
| `R_p` | Particle radius | `0.25[mm]` | m |  |
| `rho_p` | Particle density | `800` | kg/m3 | dry adsorbent per volume of particle with its pores; bed density / (1 - eps) |
| `eps_p` | Particle porosity | `0.5` |  | liquid-filled pores per volume of particle |
| `D_p` | Pore diffusivity (effective) | `1e-10` | m2/s | per area of particle: porosity times diffusivity over tortuosity |
| `D_s` | Surface diffusivity | `0` | m2/s | of the adsorbed solute along the pore walls |
| `k_f` | Film coefficient | `1e-5` | m/s | from the liquid to the outer surface of the particles |
| `isotherm` | Isotherm | `langmuir` |  | linear: q = KH c; langmuir: q = qm b c / (1 + b c); freundlich: q = Kf c^nf; sips: q = qm (b c)^m / (1 + (b c)^m); toth: q = qm b c / (1 + (b c)^m)^(1/m); redlich_peterson: q = qm b c / (1 + (b c)^m); dual_langmuir: q = qm b c / (1 + b c) + qm2 b2 c / (1 + b2 c); custom: q_star. One of `linear`, `langmuir`, `freundlich`, `sips`, `toth`, `redlich_peterson`, `dual_langmuir`, `custom` |
| `KH` | Linear: K | `1` | m3/kg | q* = K c |
| `qm` | Capacity | `1` | mol/kg | Langmuir, Sips, Toth, Redlich-Peterson and the first site of dual_langmuir |
| `b` | Affinity | `1` | m3/mol | goes with the capacity |
| `m` | Spread exponent | `1` |  | Sips, Toth, Redlich-Peterson; 1 gives Langmuir back |
| `qm2` | Second site: capacity | `0` | mol/kg | dual_langmuir |
| `b2` | Second site: affinity | `1` | m3/mol | dual_langmuir |
| `Kf` | Freundlich: K | `1` | mol/kg (m3/mol)^n |  |
| `nf` | Freundlich: exponent n | `0.5` |  | q* = Kf c^n |
| `q_star` | Custom: q* |  | mol/kg | any expression in the solutes and T |
| `cp_start` | Concentration in the pores at the start | `0` | mol/m3 | the loading starts in equilibrium with it |
| `n_r` | Points along the radius | `5` |  | between centre and surface; more for a sharp front inside |
| `particles_in` | Domains with particles |  |  | all when left out; elsewhere it is open liquid |
| `dH` | Heat of adsorption | `0` | J/mol | negative releases heat; available as Q_ads |
| `velocity` | Superficial velocity | `auto` | m/s | auto uses solved flow; or [u, v, w] |
| `stabilise` | Stabilise convection | `true` |  |  |

### Boundary conditions of porous_bed

| Type | Meaning | Settings |
|---|---|---|
| `concentration` | Concentration | `c` Concentration, mol/m3, default `1` |
| `inflow` | Inflow (Danckwerts) | `c_in` Feed concentration, mol/m3, default `1` |
| `no_flux` | Wall or outflow |  |

### Quantities from porous_bed

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `q_c` | Loading of c, average over the particles (mol/kg) |
| `cp_c` | Pore concentration of c, average over the particles (mol/m3) |
| `qstar_c` | Loading in equilibrium with the liquid around the particles (mol/kg) |
| `qstart_c` | Loading of c at the start (mol/kg) |
| `held_c` | Total c held (mol/m3) |
| `Q_ads` | Heat released by adsorption (W/m3) |

Checked by `stirred_jar`, `porous_column_linear`, `porous_column_langmuir`, `porous_column_two_solutes`, `porous_column_displacement`, `porous_column_freundlich`, `trace_jar_freundlich`, `steep_jar_surface_diffusion`. See [verification cases](verification.md).

## solid

Solid mechanics.

```text
div(sigma) + F = 0,  sigma = C : (strain - alpha (T - T0) I)
```

Solves for `ux` displacement, x (m), `uy` displacement, y (m).

### Settings of solid

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `E` | Young's modulus | `mat.E` | Pa |  |
| `nu` | Poisson's ratio | `mat.nu` |  |  |
| `rho` | Density (vibration only) | `mat.rho` | kg/m3 |  |
| `alpha` | Thermal expansion | `0` | 1/K | use mat.alpha to switch thermal strain on |
| `T_strain_ref` | Stress-free temperature | `293.15` | K |  |
| `swelling` | Extra isotropic strain | `0` |  | e.g. swelling or cure shrinkage |
| `force` | Body force | `[0, 0, 0]` | N/m3 |  |
| `plane` | 2D assumption | `strain` |  | One of `strain`, `stress` |
| `large` | Large displacements | `false` |  | total Lagrangian, St. Venant-Kirchhoff material |
| `incompressible` | Nearly incompressible | `false` |  | solves for the mean stress too; for nu near or at 0.5 |
| `relax_g` | Relaxation: shares |  |  | viscoelastic: the part of the shear stiffness each term loses, for example 0.3, 0.5. E and nu are then those of a sudden load |
| `relax_tau` | Relaxation: times |  | s | one relaxation time per share, at the reference temperature |
| `shift` | Time-temperature shift | `none` |  | wlf: log10 aT = -C1 (T - Tr)/(C2 + T - Tr); arrhenius: ln aT = Ea/R (1/T - 1/Tr); custom: aT. One of `none`, `wlf`, `arrhenius`, `custom` |
| `T_shift` | Shift: reference temperature Tr | `293.15` | K | where the relaxation times apply |
| `C1` | WLF: C1 | `17.44` |  | this value goes with Tr at the glass transition |
| `C2` | WLF: C2 | `51.6` | K | this value goes with Tr at the glass transition |
| `Ea` | Arrhenius: activation energy | `0` | J/mol |  |
| `aT` | Custom: aT | `1` |  | multiplies every relaxation time, below 1 when hot |

### Boundary conditions of solid

| Type | Meaning | Settings |
|---|---|---|
| `fixed` | Fixed |  |
| `displacement` | Prescribed displacement | `u` Components (blank is free), m, default `[0, blank, blank]` |
| `roller` | Roller or symmetry. No displacement along the normal |  |
| `pressure` | Pressure | `p` Pressure pushing on the surface, Pa, default `0` |
| `traction` | Force per area | `f` Components, Pa, default `[0, 0, 0]` |
| `spring` | Elastic foundation | `k` Stiffness per area, N/m3, default `1e6` |
| `free` | Free |  |

### Quantities from solid

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `sxx` | Stress xx (Pa) |
| `exx` | Strain xx |
| `sxy` | Stress xy (Pa) |
| `exy` | Strain xy |
| `syy` | Stress yy (Pa) |
| `eyy` | Strain yy |
| `szz` | Stress zz (Pa) |
| `ezz` | Strain zz |
| `mises` | Von Mises stress (Pa) |
| `disp` | Displacement magnitude (m) |

Checked by `lame_cylinder`, `kirsch`, `cantilever`, `bimetal`, `thermal_cylinder`, `large_cantilever`, `cantilever_modes`, `bar_3d`, `flag_bending`, `nafems_solids`, `incompressible_tube`, `creeping_tube`, `held_bar`, `polymer_dma`, `cooled_film`, `large_stretch`. See [verification cases](verification.md).

## currents

Electric currents.

```text
div(sigma grad V) = 0
```

Solves for `V` electric potential (V).

### Settings of currents

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `sigma` | Electrical conductivity | `mat.sigma` | S/m | may depend on T |
| `Qi` | Current source | `0` | A/m3 |  |

### Boundary conditions of currents

| Type | Meaning | Settings |
|---|---|---|
| `potential` | Voltage | `V` Potential, V, default `1` |
| `ground` | Ground |  |
| `current` | Current density in | `J` Inward current density, A/m2, default `0`. may depend on V, e.g. an electrode reaction |
| `insulated` | Insulated |  |

### Quantities from currents

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `Ex` | Electric field, x (V/m) |
| `Ey` | Electric field, y (V/m) |
| `Jx` | Current density, x (A/m2) |
| `Jy` | Current density, y (A/m2) |
| `Q_joule` | Joule heating (W/m3) |

Checked by `kohlrausch`, `currents_bc_and_2d`. See [verification cases](verification.md).

## electrostatics

Electrostatics.

```text
-div(eps0 eps_r grad V) = rho_e
```

Solves for `V` electric potential (V).

### Settings of electrostatics

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `eps_r` | Relative permittivity | `mat.eps_r` |  |  |
| `rho_e` | Charge density | `0` | C/m3 | with ions: F_const*(z1*c1 + z2*c2) |
| `frequency` | Frequency |  | Hz | set this when the voltage alternates, to get the heating Q_dielectric of a lossy material (radio-frequency heating) |
| `loss` | Loss factor eps'' | `mat.eps_loss` |  | relative; eps_r times the loss tangent. May depend on T. Used with a frequency |
| `voltage` | Voltages are given as | `peak` |  | peak value or root mean square. One of `peak`, `rms` |

### Boundary conditions of electrostatics

| Type | Meaning | Settings |
|---|---|---|
| `potential` | Voltage | `V` Potential, V, default `1` |
| `ground` | Ground |  |
| `charge` | Surface charge | `s` Surface charge density, C/m2, default `0` |
| `no_charge` | No charge |  |

### Quantities from electrostatics

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `Ex` | Electric field, x (V/m) |
| `Ey` | Electric field, y (V/m) |
| `we` | Electric energy density (J/m3) |
| `Q_dielectric` | Dielectric heating, averaged over a cycle (W/m3) |

Checked by `coax_capacitance`, `double_layer`, `es_layers_and_charge`, `rf_heating`, `square_coax`. See [verification cases](verification.md).

## magnetic

Magnetic fields (2D).

```text
curl(1/mu curl A) + sigma dA/dt = J,  A and J perpendicular to the plane
```

Solves for `A` magnetic vector potential (Wb/m).

### Settings of magnetic

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `mu_r` | Relative permeability | `mat.mu_r` |  | may depend on Bnorm for saturation |
| `J` | Current density | `0` | A/m2 | out of plane, or around the axis |
| `sigma` | Conductivity for eddy currents | `0` | S/m | used in time-dependent studies |

### Boundary conditions of magnetic

| Type | Meaning | Settings |
|---|---|---|
| `insulation` | Magnetic insulation (A = 0) |  |
| `potential` | Vector potential | `A` Vector potential, Wb/m, default `0` |
| `surface_current` | Surface current | `Js` Surface current density, A/m, default `0` |
| `natural` | Field crosses at a right angle |  |

### Quantities from magnetic

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `Bx` | Flux density, x (T) |
| `By` | Flux density, y (T) |
| `Bnorm` | Flux density magnitude (T) |
| `wm` | Magnetic energy density, linear material (J/m3) |

Checked by `wire_field`, `solenoid_field`, `magnetic_material_and_eddy`, `saturating_wire`. See [verification cases](verification.md).

## beam

Light beam (absorption).

```text
e.grad(tau) = mu_a + mu_s,  I = (1-R) I0 exp(-tau),  Q_light = mu_a I
```

Solves for `tau` optical depth.

### Settings of beam

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `I0` | Irradiance without absorption | `1000` | W/m2 | what the beam would deliver at each point if nothing absorbed it. A profile is written in the coordinates across the beam, e.g. 2*P/(pi*w0^2)*exp(-2*(x/w0)^2) for a Gaussian of power P and 1/e^2 radius w0 |
| `direction` | Direction of travel |  |  | [ex, ey, ez]; any length. May depend on position for light spreading from a point outside the model, as long as I0 spreads with it |
| `absorption` | Absorption coefficient | `mat.mu_a` | 1/m | base e: 1/(penetration depth). With a dye of molar absorptivity eps (base 10): log(10)*eps*c |
| `scattering` | Scattering loss coefficient | `0` | 1/m | light scattered out of the beam is treated as lost: it weakens the beam but heats nothing |
| `reflectance` | Fraction reflected on entry | `0` |  |  |
| `heat_fraction` | Fraction of absorbed light that becomes heat | `1` |  |  |
| `heats` | Heat the model directly | `false` |  | puts the absorbed light into the heat equation so that no energy is lost on a coarse mesh. Leave Q_light out of the heat source then |
| `wavelength` | Wavelength |  | m | needed for the photon quantities |
| `beam` | Beam name |  |  | set this when a model has more than one beam: the names then become tau_<name>, I_<name>, Q_light_<name> |

### Boundary conditions of beam

| Type | Meaning | Settings |
|---|---|---|
| `open` | Open. Where the beam points into the model it enters at full strength; elsewhere it leaves freely. This is what every outside boundary does unless told otherwise |  |
| `blocked` | Blocked (shadow). No light enters through this boundary. This is what the surface of a domain the beam is not given does unless told otherwise |  |
| `attenuated` | Enters already weakened | `tau` Optical depth on entry, default `0`. e.g. a filter in front: -log(transmittance) |
| `opaque` | Absorbs what arrives. Light reaching this surface from inside the beam's domains turns into heat there, and no light enters through it. Needs heats: true | `absorptivity` Fraction absorbed at the surface, default `1`. the rest is lost, it is not sent back |

### Quantities from beam

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `I` | Irradiance (W/m2) |
| `Q_light` | Heat from absorbed light (W/m3) |
| `P_abs` | Absorbed light, all of it (W/m3) |
| `tau_cell` | Optical depth across one element (keep below about 2 where the light enters) |
| `photons` | Absorbed photons, by everything that absorbs (mol/(m3 s)) |
| `photon_flux` | Photon flux (mol/(m2 s)); times a napierian molar absorptivity and a concentration it is the photons one species absorbs |

Checked by `beam_slab`, `beam_oblique`, `beam_gaussian_axi`, `beam_point_source`, `beam_heating_steady`, `beam_heating_transient`, `beam_gaussian_spot`, `beam_self_heating`, `beam_options`, `beam_shadow`, `beam_direct_heating`, `beam_opaque_surface`, `beam_dose`, `photobleach_front`, `photobleach_background`, `photocure_depth`, `photocure_film_heat`. See [verification cases](verification.md).

## diffuse_light

Diffuse light (scattering media).

```text
-div(D grad G) + mu_a G = S (+ 4 mu_a n^2 sigma_sb T^4),  D = 1/(3 (mu_a + mu_s'))
```

Solves for `G` fluence rate (W/m2).

### Settings of diffuse_light

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `absorption` | Absorption coefficient | `mat.mu_a` | 1/m | base e |
| `scattering` | Reduced scattering coefficient | `mat.mu_s` | 1/m | mu_s (1 - g): the scattering coefficient times one minus the mean cosine of the scattering angle |
| `source` | Light source | `0` | W/m3 | light released in the medium, in all directions. For a beam scattered out of its path: mat.mu_s*I, with scattering: mat.mu_s set on the beam so that the beam loses what this field gains |
| `emission` | Thermal emission by the medium | `false` |  | on for heat radiation in a hot medium: it then emits 4 mu_a n^2 sigma_sb T^4 |
| `T` | Temperature of the medium | `T` | K | used for emission only |
| `index` | Refractive index | `1` |  | used for emission only (the factor n^2) |
| `wavelength` | Wavelength |  | m | only needed for the absorbed photon rate |
| `field` | Field name | `G` |  | give a second diffuse field another name, e.g. G_uv; its derived quantities then end in that name |

### Boundary conditions of diffuse_light

| Type | Meaning | Settings |
|---|---|---|
| `surface` | Surface to a clear outside or a wall. The net flux leaving is (G - G_ext)/(2 A): Marshak's condition | `emissivity` Emissivity of the wall, default `1`. 1 for a black wall or an open surface. A grey diffuse wall sends back the fraction 1 - e<br>`A` Boundary factor A. instead of the emissivity. For a step in refractive index A = (1+R)/(1-R), with R the fraction of diffuse light reflected back inside (Fresnel's law averaged over directions): R = 0.431 and A = 2.52 for water against air (n = 1.33), R = 0.493 and A = 2.95 for n = 1.40<br>`T_wall` Wall temperature, K. a hot wall radiates into the medium; leave empty for a cold or open surface<br>`incident` Diffuse light arriving from outside, W/m2, default `0`. irradiance on the surface, from all directions of the outside half space |
| `fluence` | Fluence rate | `G` Fluence rate, W/m2, default `0` |
| `flux` | Net flux in | `q` Inward net radiative flux, W/m2, default `0` |
| `mirror` | Mirror or symmetry. No net flux; this is what a boundary does if nothing is set |  |

### Quantities from diffuse_light

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `Q_rad` | Heat from absorbed light, less what the medium emits (W/m3) |
| `P_abs_G` | Absorbed diffuse light (W/m3) |
| `qradx` | Net radiative flux, x (W/m2) |
| `qrady` | Net radiative flux, y (W/m2) |
| `photons_G` | Absorbed photons (mol/(m3 s)) |

Checked by `diffuse_slab`, `diffuse_surface`, `diffuse_layers`, `diffuse_point_source`, `diffuse_marshak`, `diffuse_beam_source`, `diffuse_emission`. See [verification cases](verification.md).

## surface_radiation

Radiation between surfaces.

```text
q = eps (sigma T^4 - G),  G = sum of F J + F_amb sigma T_amb^4,  J = eps sigma T^4 + (1 - eps - rho_s) G, with F counting what is seen by way of mirrors
```

### Settings of surface_radiation

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `T_amb` | Temperature seen through openings | `none` | K | none for a closed cavity; otherwise whatever is not another surface counts as black at this temperature |
| `above` | Only wavelengths above |  | m | for surfaces whose emissivity depends on wavelength: one entry per band |
| `below` | Only wavelengths below |  | m | the upper end of the band |
| `mirror_x` | Mirror plane at x = |  | m | the model is one half of a symmetric arrangement |
| `mirror_y` | Mirror plane at y = |  | m | the same for y |
| `tag` | Name of this entry |  |  | added to its quantities, as in G_rad_short; needed when there are several entries |

### Boundary conditions of surface_radiation

| Type | Meaning | Settings |
|---|---|---|
| `surface` | Radiating surface. Opaque and grey within the band. Reflects evenly in all directions unless specular is given | `emissivity` Emissivity, default `0.9`. may depend on T<br>`specular` Mirror reflectivity. the share of the arriving radiation reflected as from a mirror, for polished metal; a number. What is left after the emissivity is reflected evenly |

### Quantities from surface_radiation

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `q_rad` | Net heat radiated away from a surface (W/m2) |
| `G_rad` | Radiation arriving at a surface (W/m2) |
| `J_rad` | Radiation leaving a surface, emitted and reflected (W/m2) |

Checked by `radiating_cylinders`, `radiation_shield`, `radiating_plates`, `radiation_bands`, `mirror_groove`, `mirror_tube`. See [verification cases](verification.md).

## waves

Light and microwaves as waves (flat layers).

```text
TE: E'' + (k0^2 eps - kx^2) E = 0;  TM: ((1/eps) H')' + (k0^2 - kx^2/eps) H = 0;  eps = eps' + i eps''
```

Solves for `E_re` electric field along the layers, real part (V/m), `E_im` electric field along the layers, imaginary part (V/m).

### Settings of waves

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `frequency` | Frequency |  | Hz | give this or the wavelength |
| `wavelength` | Wavelength in vacuum |  | m | give this or the frequency |
| `eps_r` | Relative permittivity | `mat.eps_r` |  | at this frequency, not the static value. May depend on T |
| `loss` | Loss factor eps'' | `mat.eps_loss` |  | relative; eps_r times the loss tangent, or sigma/(2*pi*f*8.854e-12) for a conductor. May depend on T |
| `n` | Refractive index |  |  | instead of eps_r and loss, e.g. mat.n |
| `kappa` | Extinction coefficient | `0` |  | with a refractive index: the imaginary part of the index. An absorption coefficient mu (base e) is 4*pi*kappa/wavelength |
| `polarisation` | Polarisation | `TE` |  | TE: the electric field lies along the layers. TM: the magnetic field does. At normal incidence both are the same. One of `TE`, `TM` |
| `angle` | Angle of incidence | `0` | rad | from the normal, in the medium the wave comes from: 30[deg] |
| `tag` | Name of this wave |  |  | added to its quantities, as in Q_wave_red; needed when a model has several waves |

### Boundary conditions of waves

| Type | Meaning | Settings |
|---|---|---|
| `incident` | A wave comes in. What is reflected leaves the same way | `I0` Intensity, W/m2, default `1`. measured across the direction of travel. The surface gets I0*cos(angle)<br>`n` Refractive index outside, default `1`. of the clear medium the wave comes from<br>`phase` Phase, rad, default `0`. of the electric field along the layers. Matters only with waves from both sides |
| `open` | Open. The wave leaves and nothing returns: the medium outside is taken as endless. This is what an outer boundary does unless told otherwise, with air outside | `n` Refractive index outside, default `1`<br>`kappa` Extinction coefficient outside, default `0` |
| `conductor` | Metal wall. A perfect reflector: the electric field along it is zero |  |
| `symmetry` | Symmetry plane. The model is one half of a stack lit alike from both sides |  |

### Quantities from waves

Names that work in any expression, next to the solved fields. Shown for a 1D model in x.

| Name | Meaning |
|---|---|
| `Q_wave` | Heat from the absorbed wave (W/m3) |
| `E_amp` | Amplitude of the electric field, peak value (V/m) |
| `S_wave` | Net power flow along x (W/m2) |
| `wave_out` | Share of the incoming power that leaves through an end of the stack: reflected where the wave comes in, transmitted at the far side |

Checked by `wave_slab`, `wave_stack_oblique`, `wave_microwave_slab`, `wave_heating_feedback`. See [verification cases](verification.md).

## state

Local rate equation.

```text
ds/dt = rate at every point (cure, conversion, damage)
```

Solves for `alpha_c` alpha_c.

### Settings of state

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `field` | Variable name | `alpha_c` |  |  |
| `rate` | Rate | `0` | 1/s | e.g. (k1 + k2*alpha_c^0.5)*(1-alpha_c)^1.5 |

### Quantities from state

Names that work in any expression, next to the solved fields. Shown for a 2D model in x and y. Names that end in an axis follow the axes of the model.

| Name | Meaning |
|---|---|
| `rate_alpha_c` | Rate of alpha_c, per second |

Checked by `adiabatic_cure`. See [verification cases](verification.md).

## pde

General equation.

```text
da df/dt + b.grad f = div(D grad f) + S
```

Solves for `f` f.

### Settings of pde

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `field` | Field name | `f` |  |  |
| `D` | Diffusion coefficient | `1` |  |  |
| `da` | Storage coefficient | `1` |  |  |
| `S` | Source | `0` |  |  |
| `b` | Convection | `none` |  |  |

### Boundary conditions of pde

| Type | Meaning | Settings |
|---|---|---|
| `value` | Value | `f` Value, default `0` |
| `flux` | Flux in | `g` Inward flux, default `0` |
| `none` | No flux |  |

Checked by `frank_kamenetskii`, `pde_transient_convection`. See [verification cases](verification.md).
