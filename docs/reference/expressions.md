<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Units, constants and functions

What an expression may use. The chapter [Expressions and units](../expressions.md) has the rules and the traps.

## Units

Written in square brackets, also combined as in `[W/(m^2*K)]`.

| Unit | Measures | In SI units |
|---|---|---|
| `m` | a length | 1 m |
| `kg` | a mass | 1 kg |
| `s` | a time | 1 s |
| `A` | an electric current | 1 A |
| `K` | a temperature | 1 K |
| `mol` | an amount | 1 mol |
| `rad` | an angle | 1 rad |
| `km` | a length | 1000 m |
| `dm` | a length | 0.1 m |
| `cm` | a length | 0.01 m |
| `mm` | a length | 0.001 m |
| `um` | a length | 1e-06 m |
| `nm` | a length | 1e-09 m |
| `pm` | a length | 1e-12 m |
| `angstrom` | a length | 1e-10 m |
| `in` | a length | 0.0254 m |
| `inch` | a length | 0.0254 m |
| `mil` | a length | 2.54e-05 m |
| `ft` | a length | 0.3048 m |
| `ms` | a time | 0.001 s |
| `us` | a time | 1e-06 s |
| `ns` | a time | 1e-09 s |
| `ps` | a time | 1e-12 s |
| `min` | a time | 60 s |
| `h` | a time | 3600 s |
| `hr` | a time | 3600 s |
| `day` | a time | 86400 s |
| `g` | a mass | 0.001 kg |
| `mg` | a mass | 1e-06 kg |
| `ug` | a mass | 1e-09 kg |
| `ng` | a mass | 1e-12 kg |
| `tonne` | a mass | 1000 kg |
| `lb` | a mass | 0.45359237 kg |
| `mK` | a temperature | 0.001 K |
| `mA` | an electric current | 0.001 A |
| `uA` | an electric current | 1e-06 A |
| `nA` | an electric current | 1e-09 A |
| `kA` | an electric current | 1000 A |
| `mmol` | an amount | 0.001 mol |
| `umol` | an amount | 1e-06 mol |
| `nmol` | an amount | 1e-09 mol |
| `kmol` | an amount | 1000 mol |
| `mrad` | an angle | 0.001 rad |
| `deg` | an angle | 0.01745329252 rad |
| `percent` | a plain number | 0.01 |
| `ppm` | a plain number | 1e-06 |
| `ppb` | a plain number | 1e-09 |
| `M` | a concentration | 1000 mol/m^3 |
| `mM` | a concentration | 1 mol/m^3 |
| `uM` | a concentration | 0.001 mol/m^3 |
| `nM` | a concentration | 1e-06 mol/m^3 |
| `L` | a volume | 0.001 m^3 |
| `mL` | a volume | 1e-06 m^3 |
| `uL` | a volume | 1e-09 m^3 |
| `gal` | a volume | 0.003785411784 m^3 |
| `N` | a force | 1 N |
| `kN` | a force | 1000 N |
| `MN` | a force | 1000000 N |
| `mN` | a force | 0.001 N |
| `uN` | a force | 1e-06 N |
| `lbf` | a force | 4.448221615 N |
| `J` | an energy | 1 J |
| `mJ` | an energy | 0.001 J |
| `kJ` | an energy | 1000 J |
| `MJ` | an energy | 1000000 J |
| `cal` | an energy | 4.184 J |
| `kcal` | an energy | 4184 J |
| `Wh` | an energy | 3600 J |
| `kWh` | an energy | 3600000 J |
| `eV` | an energy | 1.602176634e-19 J |
| `W` | a power | 1 W |
| `kW` | a power | 1000 W |
| `mW` | a power | 0.001 W |
| `uW` | a power | 1e-06 W |
| `MW` | a power | 1000000 W |
| `Pa` | a pressure or stress | 1 Pa |
| `hPa` | a pressure or stress | 100 Pa |
| `kPa` | a pressure or stress | 1000 Pa |
| `MPa` | a pressure or stress | 1000000 Pa |
| `GPa` | a pressure or stress | 1000000000 Pa |
| `mPa` | a pressure or stress | 0.001 Pa |
| `bar` | a pressure or stress | 100000 Pa |
| `mbar` | a pressure or stress | 100 Pa |
| `atm` | a pressure or stress | 101325 Pa |
| `torr` | a pressure or stress | 133.3223684 Pa |
| `mmHg` | a pressure or stress | 133.3223874 Pa |
| `psi` | a pressure or stress | 6894.757293 Pa |
| `ksi` | a pressure or stress | 6894757.293 Pa |
| `P` | a viscosity | 0.1 Pa*s |
| `cP` | a viscosity | 0.001 Pa*s |
| `darcy` | an area | 9.869233e-13 m^2 |
| `C` | an electric charge | 1 C |
| `mC` | an electric charge | 0.001 C |
| `uC` | an electric charge | 1e-06 C |
| `nC` | an electric charge | 1e-09 C |
| `V` | an electric potential | 1 V |
| `mV` | an electric potential | 0.001 V |
| `uV` | an electric potential | 1e-06 V |
| `kV` | an electric potential | 1000 V |
| `ohm` | a resistance | 1 ohm |
| `kohm` | a resistance | 1000 ohm |
| `Mohm` | a resistance | 1000000 ohm |
| `S` |  | 1 A^2*s^3/(kg*m^2) |
| `mS` |  | 0.001 A^2*s^3/(kg*m^2) |
| `uS` |  | 1e-06 A^2*s^3/(kg*m^2) |
| `F` | a capacitance | 1 F |
| `uF` | a capacitance | 1e-06 F |
| `nF` | a capacitance | 1e-09 F |
| `pF` | a capacitance | 1e-12 F |
| `Wb` |  | 1 kg*m^2/(A*s^2) |
| `T` | a magnetic flux density | 1 T |
| `mT` | a magnetic flux density | 0.001 T |
| `gauss` | a magnetic flux density | 0.0001 T |
| `H` | an inductance | 1 H |
| `mH` | an inductance | 0.001 H |
| `uH` | an inductance | 1e-06 H |
| `Hz` | a rate | 1 1/s |
| `kHz` | a rate | 1000 1/s |
| `MHz` | a rate | 1000000 1/s |
| `GHz` | a rate | 1000000000 1/s |
| `THz` | a rate | 1e+12 1/s |
| `rpm` | an angular speed | 0.1047197551 rad/s |

`degC` and `degF` work only straight after a plain number, as in `25[degC]`.

## Units offered in the window

The list beside a field holds these for its measure. Any other unit that fits can be typed.

| Measure | SI unit | Other units |
|---|---|---|
| length | `m` | `cm`, `mm`, `um`, `nm`, `in`, `ft` |
| area | `m^2` | `cm^2`, `mm^2`, `um^2`, `in^2` |
| volume | `m^3` | `L`, `mL`, `uL`, `cm^3`, `mm^3` |
| time | `s` | `ms`, `us`, `min`, `h`, `day` |
| mass | `kg` | `g`, `mg`, `ug`, `lb` |
| temperature | `K` | `degC`, `degF` |
| amount | `mol` | `mmol`, `umol`, `nmol` |
| speed | `m/s` | `cm/s`, `mm/s`, `um/s`, `m/h`, `cm/h`, `ft/s` |
| flow rate | `m^3/s` | `L/min`, `mL/min`, `mL/h`, `uL/min` |
| mass flow | `kg/s` | `g/s`, `g/min`, `kg/h` |
| rate | `1/s` | `1/min`, `1/h`, `1/day` |
| frequency | `Hz` | `kHz`, `MHz`, `GHz`, `THz` |
| angular speed | `rad/s` | `rpm`, `deg/s` |
| angle | `rad` | `deg`, `mrad` |
| density | `kg/m^3` | `g/cm^3`, `g/mL`, `g/L`, `mg/L` |
| concentration | `mol/m^3` | `mol/L`, `mmol/L`, `umol/L`, `nmol/L` |
| amount per mass | `mol/kg` | `mmol/g`, `umol/g` |
| volume per mass | `m^3/kg` | `L/kg`, `L/g`, `mL/g`, `cm^3/g` |
| volume per amount | `m^3/mol` | `L/mol`, `L/mmol`, `cm^3/mol` |
| diffusivity | `m^2/s` | `cm^2/s`, `mm^2/s`, `um^2/s` |
| molar flux | `mol/(m^2*s)` | `mmol/(m^2*s)`, `mol/(cm^2*s)`, `umol/(cm^2*s)` |
| reaction rate | `mol/(m^3*s)` | `mol/(L*s)`, `mmol/(L*s)`, `mol/(L*min)`, `mmol/(L*h)` |
| pressure or stress | `Pa` | `kPa`, `MPa`, `GPa`, `bar`, `mbar`, `atm`, `psi`, `torr` |
| force | `N` | `mN`, `kN`, `lbf` |
| viscosity | `Pa*s` | `mPa*s`, `cP`, `P` |
| force per volume | `N/m^3` | `kN/m^3`, `MN/m^3`, `N/cm^3`, `N/mm^3` |
| force per length | `N/m` | `mN/m`, `N/mm`, `kN/m` |
| energy | `J` | `mJ`, `kJ`, `MJ`, `cal`, `kcal`, `Wh`, `kWh`, `eV` |
| power | `W` | `mW`, `uW`, `kW`, `MW` |
| power per length | `W/m` | `W/cm`, `W/mm`, `kW/m` |
| heat flux | `W/m^2` | `kW/m^2`, `W/cm^2`, `mW/cm^2`, `W/mm^2` |
| heat source | `W/m^3` | `kW/m^3`, `MW/m^3`, `W/cm^3`, `W/mm^3`, `W/L` |
| heat transfer coefficient | `W/(m^2*K)` | `kW/(m^2*K)`, `W/(cm^2*K)` |
| thermal conductivity | `W/(m*K)` | `W/(cm*K)`, `mW/(m*K)` |
| heat capacity | `J/(kg*K)` | `kJ/(kg*K)`, `J/(g*K)`, `cal/(g*K)` |
| energy per amount | `J/mol` | `kJ/mol`, `cal/mol`, `kcal/mol` |
| energy per mass | `J/kg` | `J/g`, `kJ/kg`, `cal/g` |
| energy per volume | `J/m^3` | `kJ/m^3`, `MJ/m^3`, `J/cm^3` |
| energy per area | `J/m^2` | `mJ/cm^2`, `J/cm^2`, `kJ/m^2` |
| value per kelvin | `1/K` | `ppm/K`, `percent/K` |
| value per length | `1/m` | `1/cm`, `1/mm`, `1/um` |
| electric potential | `V` | `mV`, `kV` |
| electric field | `V/m` | `V/cm`, `V/mm`, `kV/mm` |
| electric current | `A` | `mA`, `uA`, `kA` |
| current density | `A/m^2` | `A/cm^2`, `mA/cm^2`, `A/mm^2` |
| current per volume | `A/m^3` | `A/cm^3`, `mA/cm^3` |
| current per length | `A/m` | `kA/m`, `A/cm`, `A/mm` |
| electric charge | `C` | `mC`, `uC`, `nC` |
| charge density | `C/m^3` | `mC/m^3`, `uC/cm^3` |
| charge per area | `C/m^2` | `mC/m^2`, `uC/cm^2` |
| electrical conductivity | `S/m` | `S/cm`, `mS/cm`, `uS/cm` |
| resistance | `ohm` | `kohm`, `Mohm` |
| resistivity | `ohm*m` | `ohm*cm`, `ohm*mm` |
| capacitance | `F` | `uF`, `nF`, `pF` |
| inductance | `H` | `mH`, `uH` |
| magnetic flux density | `T` | `mT`, `gauss` |
| vector potential | `Wb/m` | `T*mm` |
| permeability of a porous body | `m^2` | `um^2`, `darcy`, `cm^2` |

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
