<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Isotherms

The forms that `packed_bed`, `porous_bed` and `concursus isotherm` share. `c` is the concentration in the liquid and `q` the loading in equilibrium with it. The bed modules also take `custom` with a formula of your own in `q_star`.

| Name | Isotherm | Formula | Constants | Notes |
|---|---|---|---|---|
| `linear` | Linear | `q = KH c` | `KH` |  |
| `langmuir` | Langmuir | `q = qm b c / (1 + b c)` | `qm`, `b` | one kind of site, no interaction, a finite capacity qm |
| `freundlich` | Freundlich | `q = Kf c^nf` | `Kf`, `nf` | a wide spread of site strengths, no capacity limit |
| `sips` | Sips (Langmuir-Freundlich) | `q = qm (b c)^m / (1 + (b c)^m)` | `qm`, `b`, `m` | Freundlich at low concentration with a finite capacity qm |
| `toth` | Toth | `q = qm b c / (1 + (b c)^m)^(1/m)` | `qm`, `b`, `m` | linear at low concentration, a finite capacity qm, a spread of site strengths |
| `redlich_peterson` | Redlich-Peterson | `q = qm b c / (1 + (b c)^m)` | `qm`, `b`, `m` | linear at low concentration, Freundlich-like above; qm is a capacity only when m = 1. In the usual symbols K_R = qm b, a_R = b^m and beta = m |
| `dual_langmuir` | Two-site Langmuir | `q = qm b c / (1 + b c) + qm2 b2 c / (1 + b2 c)` | `qm`, `b`, `qm2`, `b2` | strong and weak sites, each with its own capacity |
