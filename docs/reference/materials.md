<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Material library

15 materials. Solids carry nominal room-temperature handbook values, which vary with the grade, so check the ones your answer depends on.

| Property | Meaning | Unit |
|---|---|---|
| `k` | Thermal conductivity | W/(m K) |
| `rho` | Density | kg/m3 |
| `cp` | Heat capacity | J/(kg K) |
| `mu` | Viscosity | Pa s |
| `sigma` | Electrical conductivity | S/m |
| `eps_r` | Relative permittivity |  |
| `mu_r` | Relative permeability |  |
| `E` | Young's modulus | Pa |
| `nu` | Poisson's ratio |  |
| `alpha` | Thermal expansion, linear | 1/K |
| `beta` | Thermal expansion of a fluid, by volume | 1/K |

## Values

| Material | `k` | `rho` | `cp` | `mu` | `sigma` | `eps_r` | `mu_r` | `E` | `nu` | `alpha` | `beta` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| water | varies with T | varies with T | 4182 | varies with T | 5.5e-06 | 78.4 | 1 |  |  |  | 0.000207 |
| air | varies with T | varies with T | 1006 | varies with T | 0 | 1.0006 | 1 |  |  |  | varies with T |
| copper | 400 | 8960 | 385 |  | 5.96e+07 | 1 | 1 | 1.17e+11 | 0.34 | 1.65e-05 |  |
| aluminum | 237 | 2700 | 897 |  | 3.77e+07 | 1 | 1 | 6.9e+10 | 0.33 | 2.31e-05 |  |
| steel | 45 | 7850 | 475 |  | 4e+06 | 1 | 100 | 2e+11 | 0.29 | 1.2e-05 |  |
| stainless 316 | 14 | 8000 | 500 |  | 1.35e+06 | 1 | 1 | 1.93e+11 | 0.27 | 1.6e-05 |  |
| titanium | 21.9 | 4506 | 523 |  | 2.4e+06 | 1 | 1 | 1.16e+11 | 0.32 | 8.6e-06 |  |
| silicon | 148 | 2329 | 700 |  | 0.001 | 11.7 | 1 | 1.6e+11 | 0.22 | 2.6e-06 |  |
| glass (borosilicate) | 1.14 | 2230 | 830 |  | 1e-12 | 4.6 | 1 | 6.3e+10 | 0.2 | 3.3e-06 |  |
| PDMS | 0.16 | 970 | 1460 |  | 1e-13 | 2.75 | 1 | 1.5e+06 | 0.49 | 0.0003 |  |
| PTFE | 0.25 | 2200 | 1000 |  | 1e-16 | 2.1 | 1 | 5e+08 | 0.46 | 0.00012 |  |
| HDPE | 0.46 | 950 | 1900 |  | 1e-15 | 2.3 | 1 | 1e+09 | 0.42 | 0.00015 |  |
| polypropylene | 0.2 | 905 | 1920 |  | 1e-14 | 2.2 | 1 | 1.5e+09 | 0.42 | 0.0001 |  |
| PMMA | 0.19 | 1180 | 1470 |  | 1e-14 | 3 | 1 | 3e+09 | 0.37 | 7e-05 |  |
| epoxy (FR4) | 0.3 | 1900 | 1100 |  | 1e-13 | 4.5 | 1 | 2.2e+10 | 0.15 | 1.8e-05 |  |

## Sources of the temperature-dependent ones

- water: rho: Kell (1975) fit, 0-100 C; mu: Vogel form 2.414e-5*10^(247.8/(T-140)), about 2.5 %; k: quadratic fit to the IAPWS reference table, 0-100 C; cp constant (within 1 %, 0-100 C)
- air: ideal gas at 1 atm; Sutherland viscosity and conductivity; valid about 200-600 K

No library material has `eps_loss` (loss factor eps'' at the working frequency), `mu_a` (absorption of light, base e), `mu_s` (reduced scattering of light), because these depend on the wavelength or the grade. Give your own.
