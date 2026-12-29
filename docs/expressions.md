# Expressions and units

Wherever the model file takes a number it also takes a formula. The full list of units, constants and functions is in the
[reference](reference/expressions.md).

## Units

A unit goes in square brackets after the quantity: `"3[mm]"`, `"25[degC]"`, `"2[mL/min]"`, `"50[W/(m^2*K)]"`. The program works
in SI units, and a plain number is taken as SI. Temperatures are in kelvin.

A unit belongs to the one quantity right before it.

| You write | It means |
|---|---|
| `1/5[mm]` | 1 divided by 5 mm, which is 200 1/m |
| `(1/5)[mm]` | a fifth of a millimetre |
| `10^2[mm]` | 100 mm |
| `2[mm^2]` | two square millimetres |
| `(2[mm])^2` | four square millimetres |
| `2[mm]^2` | refused, because it can be read both ways |

`degC` and `degF` need a plain number in front. For a temperature difference write `5[K]`, because `5[degC]` is 278.15 K. `20[degC] + 5[degC]` is therefore refused.

### A unit has to fit

A unit that cannot be right for its setting is refused before anything is meshed, in `concursus check`, in a run and in the window:

```
error at geometry.params.W: 25[kg] is a mass. Width takes a length in m.
```

The program works out what a whole formula measures, so `P/A` with `P: 100[W]` and `A: 4[cm^2]` fits a heat flux, and `P` alone does
not. Adding a length to a time is refused too, and so is a swept value that does not fit where it is used. What it cannot know, it
lets through or only warns about:

| You write for a heat flux | What happens |
|---|---|
| `100` | taken as 100 W/m² |
| `P/A` | fits |
| `P` | refused: a power |
| `P/0.25` | a warning: it fits only if 0.25 is an area. Write `P/0.25[m^2]` |
| `100*x` | let through. Nothing in it has a unit |

A few settings have no fixed unit and are not checked: the Freundlich constant `Kf`, and the general equation and the local rate
equation, whose field can be anything. Species and beds count in mol. If you work in mass, as in `5[mg/L]`, you get one warning,
because every amount in the model then has to be in kg. Mass in one setting of a bed and mol in another is refused.

Some units are not what you might guess: `M` is mol/L, `P` is poise, `C` is coulomb, `F` is farad and `T` is tesla. The
minute is `min` and the hour is `h`. You can also write `µm`, `m²`, `°C` and `%`.

## Names you can use

- your parameters and the dimensions of the shape
- the coordinates `x`, `y`, `z`, or `r` and `z` in an axisymmetric model, and the time `t`
- solved fields such as `T`, `u`, `p`, `c` or `V`
- quantities worked out from them, such as `speed`, `qx`, `Q_joule` or `mises`, listed for each module in the
  [reference](reference/physics.md)
- material properties as `mat.k`, `mat.rho` and so on
- `nx`, `ny`, `nz` on a boundary, the direction pointing out of the model

## Formulas

Powers are written `x^2`. Useful functions beyond the usual ones:

| Function | Meaning |
|---|---|
| `if(x < 5[mm], 1, 0)` | one value or the other |
| `pw(t, 0,20, 600,80, 1800,80)` | a table of points joined by straight lines: 20 at 0 s, 80 at 600 s, 80 at 1800 s |
| `step(t - 60)` | 0 before, 1 after |
| `smoothstep(t - 60, 5)` | the same without the jump. It is 0.12 at 55, a half at 60 and 0.88 at 65 |
| `d(T, x)` | the slope of a solved field along an axis |
| `dt(T)` | its rate of change |

A comparison can be used as a number. It is 1 where it holds and 0 elsewhere, so `180*(r < 5e-3)` is a disc of 180.
Conditions are joined with `and`. There is no `or` and no `==`. Between fields, `<` and `<=` are the same.

`min` and `max` take exactly two values.

## Two formulas that cause trouble

**A root of something that starts at zero.** The slope of `sqrt(c)` is infinite at zero and the solve fails. Write
`sqrt(max(c, 0) + 1e-9)`. The same goes for powers below 1.

**A jump in time.** The solver steps over a source that switches on in an instant, and part of its energy gets lost. Use
`smoothstep` or `pw` with a short ramp, or a small `dt_max`. A two second heat pulse lost 6 % at the default settings.
