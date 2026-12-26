<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Units, constants and functions

What an expression may use. The chapter [Expressions and units](../expressions.md) has the rules and the traps.

## Units

Written in square brackets, also combined as in `[W/(m^2*K)]`.

| Unit | In SI units |
|---|---|
| `m` | 1 |
| `s` | 1 |
| `kg` | 1 |
| `K` | 1 |
| `A` | 1 |
| `mol` | 1 |
| `rad` | 1 |
| `km` | 1000 |
| `cm` | 0.01 |
| `mm` | 0.001 |
| `um` | 1e-06 |
| `nm` | 1e-09 |
| `angstrom` | 1e-10 |
| `inch` | 0.0254 |
| `ft` | 0.3048 |
| `min` | 60 |
| `h` | 3600 |
| `hr` | 3600 |
| `day` | 86400 |
| `ms` | 0.001 |
| `us` | 1e-06 |
| `g` | 0.001 |
| `mg` | 1e-06 |
| `ug` | 1e-09 |
| `ng` | 1e-12 |
| `lb` | 0.45359237 |
| `mmol` | 0.001 |
| `umol` | 1e-06 |
| `nmol` | 1e-09 |
| `kmol` | 1000 |
| `M` | 1000 |
| `mM` | 1 |
| `uM` | 0.001 |
| `nM` | 1e-06 |
| `L` | 0.001 |
| `mL` | 1e-06 |
| `uL` | 1e-09 |
| `gal` | 0.003785411784 |
| `N` | 1 |
| `kN` | 1000 |
| `mN` | 0.001 |
| `J` | 1 |
| `kJ` | 1000 |
| `cal` | 4.184 |
| `kcal` | 4184 |
| `eV` | 1.602176634e-19 |
| `W` | 1 |
| `kW` | 1000 |
| `mW` | 0.001 |
| `MW` | 1000000 |
| `Pa` | 1 |
| `kPa` | 1000 |
| `MPa` | 1000000 |
| `GPa` | 1000000000 |
| `bar` | 100000 |
| `mbar` | 100 |
| `atm` | 101325 |
| `psi` | 6894.757293 |
| `P` | 0.1 |
| `cP` | 0.001 |
| `V` | 1 |
| `mV` | 0.001 |
| `kV` | 1000 |
| `ohm` | 1 |
| `S` | 1 |
| `mS` | 0.001 |
| `uS` | 1e-06 |
| `F` | 1 |
| `uF` | 1e-06 |
| `nF` | 1e-09 |
| `pF` | 1e-12 |
| `C` | 1 |
| `T` | 1 |
| `mT` | 0.001 |
| `H` | 1 |
| `mH` | 0.001 |
| `uH` | 1e-06 |
| `mA` | 0.001 |
| `uA` | 1e-06 |
| `kA` | 1000 |
| `Hz` | 1 |
| `kHz` | 1000 |
| `MHz` | 1000000 |
| `GHz` | 1000000000 |
| `THz` | 1e+12 |
| `deg` | 0.01745329252 |
| `percent` | 0.01 |
| `rpm` | 0.1047197551 |
| `ppm` | 1e-06 |

`degC` and `degF` work only straight after a plain number, as in `25[degC]`.

## Constants

| Name | Value |
|---|---|
| `pi` | 3.14159265359 |
| `R_gas` | 8.31446261815 |
| `F_const` | 96485.3321233 |
| `eps0` | 8.8541878188e-12 |
| `mu0` | 1.25663706127e-06 |
| `sigma_sb` | 5.670374419e-08 |
| `g_const` | 9.80665 |

## Functions

| Function | Arguments |
|---|---|
| `sin` | 1 |
| `cos` | 1 |
| `tan` | 1 |
| `asin` | 1 |
| `acos` | 1 |
| `atan` | 1 |
| `atan2` | 2 |
| `sinh` | 1 |
| `cosh` | 1 |
| `tanh` | 1 |
| `exp` | 1 |
| `log` | 1 |
| `log10` | 1 |
| `sqrt` | 1 |
| `abs` | 1 |
| `min` | 2 |
| `max` | 2 |
| `if` | 3 |
| `step` | 1 |
| `smoothstep` | 2 |
| `blackbody_below` | 1 |

Besides these there are `pw(x, x0,y0, x1,y1, ...)` for a table of points joined by straight lines, `d(f, x)` for a derivative in space and `dt(f)` for a rate of change.
