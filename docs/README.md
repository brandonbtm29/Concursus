# Concursus manual

Concursus solves coupled physics on parametric shapes with the finite element method. A model is one YAML file. You can
work on it in the desktop window, from the command line, or both, because the two read and write the same file.

<!-- covers-commit: 79d8ac2 -->
This edition was read through against commit `79d8ac2` of 26 December 2026, version 0.1.0.

## Start here

1. [Install](install.md) the program and prove that it works on your computer.
2. [A first model](first-model.md) takes a cooling fin from an empty file to a checked answer in about fifteen minutes.
3. [The window](window.md) shows the same model in the desktop window.

## How a model is written

- [The model file](model-file.md): the sections and how they fit together.
- [Expressions and units](expressions.md): formulas, units, and the few places where they surprise people.
- [Shapes and meshes](shapes-and-meshes.md): templates, shape lists, STEP files and element sizes.

## The physics

| Chapter | Modules |
|---|---|
| [Heat](heat.md) | `heat` |
| [Flow](flow.md) | `flow`, `darcy` |
| [Species and reactions](species.md) | `species`, `state`, `pde` |
| [Adsorption columns and isotherms](adsorption.md) | `packed_bed`, `porous_bed` |
| [Solids](solids.md) | `solid` |
| [Electric and magnetic fields](electric-and-magnetic.md) | `currents`, `electrostatics`, `magnetic` |
| [Light](light.md) | `beam`, `diffuse_light` |
| [Heat radiation and waves](radiation-and-waves.md) | `surface_radiation`, `waves` |

Each chapter gives the equation, what it assumes, a model that runs as printed, and the limits.

## Solving and looking at results

- [Studies and solvers](solving.md): steady, time-dependent, vibration, several steps, large 3D models.
- [Results, sweeps and kept runs](results.md): numbers, pictures, parameter sweeps and the campaign.
- [What has been checked](verification.md): which answers have been compared with something, and which have not. Read this
  before you rely on a number.
- [When something goes wrong](troubleshooting.md)
- [Security and threat model](SECURITY.md): what can go wrong with a model file from somebody else, and how to report a problem.
- [Changes in meaning](changes.md): cases where the same model file gives another answer than an earlier version did.

## Reference

These pages are written by the program itself, so they always match the code they came with.

[Physics modules](reference/physics.md) · [Shapes](reference/shapes.md) · [Model file settings](reference/model-file.md) ·
[Units, constants and functions](reference/expressions.md) · [Materials](reference/materials.md) ·
[Isotherms](reference/isotherms.md) · [Commands](reference/commands.md) · [Examples](reference/examples.md) ·
[Verification cases](reference/verification.md)

If you are writing a script, or an AI agent is driving the program, `concursus guide` prints a shorter text made for that.

## Keeping this manual current

A change to the program and the change to its manual belong in the same commit.

1. After changing a setting, a shape, a command, an example or a verification case, run `python docs/generate.py`. It
   writes the reference pages again.
2. If behaviour changed, edit the chapter that describes it. If an old model file now gives another answer, add a line to
   [Changes in meaning](changes.md).
3. Run `pytest tests/test_manual.py`. It solves every complete model printed in the chapters and compares the outputs
   printed below it. It reads every command and setting in them, follows the links, and fails when a new module, example or
   command is not mentioned in any chapter.

The tests cannot tell when a sentence has become untrue. For that, `python docs/generate.py --behind` lists what changed
in the program since the commit named at the top of this page. Whoever reads the chapters through against those changes
moves the commit forward, in the comment and in the sentence below it.
