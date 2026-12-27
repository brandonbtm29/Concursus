# Security and threat model

Concursus runs on your own computer, with your own rights, on model files you chose. It has no accounts, no server and no
stored passwords, and it listens on no port. That makes most of the usual worries small. Four others remain.

## What matters

**1. A wrong number that looks right.** Somebody sizes a column, a heater or a part with it. This is the worst thing the program
can do, and it needs no attacker.

- Every physics has cases with an outside answer (`concursus verify`), and a second program solves some problems again
  (`concursus crosscheck`).
- Doubtful results carry a warning: a balance that does not close, a temperature below 0 K, a setting that nothing reads.
- What has not been compared with a measurement is said in [what has been checked](verification.md).
- A change that weakens a check, such as a wider allowed error, is treated like a security problem.

**2. Private data in a public repository.** What is pushed here can be copied within minutes, and deleting it later does not
bring it back.

- Unpublished measurements, personal paths, names of computers and email addresses stay out of files, branches, commit messages and pull requests.
- Examples use made-up numbers or a named, published source.
- A result folder holds the whole model file, with every number in it. Look at it before you share it.

**3. A model file from somebody else.** It should be able to waste your time, and nothing worse.

- Formulas are taken apart and only arithmetic, known names and known functions are allowed. Nothing is passed to Python's `eval`.
- Model files are read with a loader that cannot create Python objects, and saved results with one that refuses pickled objects.
- Known gap: the `file` name of a plot is used as written, so `file: ../../name` puts a picture outside the result folder, and replaces a `.png` or `.gif` of that
  name there. Look for `file:` in a model you did not write.
- `step:` opens any STEP file the model names, and so does the shape preview of the window. It is read by Open CASCADE, a large
  library in C++. A damaged or hostile STEP file may crash the program, or worse. Open only STEP files whose origin you know.

**4. The code you install.** Concursus brings in NGSolve, PySide6 and others from PyPI, and their versions are not pinned.

- `Update Concursus` in the window runs `git pull` and then `pip install`, so it trusts this repository and PyPI completely. It runs only when you ask for it.
- The `main` branch cannot be deleted or rewritten. Pull requests are tested on three systems, by a job that can only read the repository.

## What does not matter here

- **Models that take forever or fill the memory.** A fine mesh does that without bad intent. Stop the run.
- **Somebody who already uses your account.** They can change the program itself.
- **Attacks over the network, stolen logins, one user reading another's data.** There is no server and there are no users.
  This changes on the day somebody puts Concursus behind a website: it is not built for that, and it would need a sandbox, limits on time and memory, and
  a new version of this page.
- **Secrecy of results on your disk.** They are ordinary files. Use the disk encryption of your computer.

## Reporting a problem

A wrong number: [open an issue](https://github.com/brandonbtm29/Concursus/issues) with the model file, the answer you got and the one you
expected, with a source.

Something that could harm other people who use the program: open an issue that says only that you found a security problem and
where to reach you, without the details. This is a free project without a promised response time. Only the newest `main` is corrected.
